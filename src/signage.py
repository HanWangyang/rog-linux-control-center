"""SCAR 18 sign renderer, using the 810 wire addresses, never opening a device.

Viewed from outside the open lid, rows grow down from the upper left. (u, v) are integer axes along the two
diagonals. (x, y) are staggered, upright screen coordinates. Each glyph
row below uses its low-order bits with the leftmost pixel most significant.
"""
from pathlib import Path
from bisect import bisect_right
from functools import lru_cache
import importlib.machinery
import importlib.util
import math
import os
import sys

spec=importlib.util.spec_from_file_location('lighting_dials', Path(__file__).resolve().with_name('dials.py'))
dials=importlib.util.module_from_spec(spec)
spec.loader.exec_module(dials)
spec=importlib.util.spec_from_file_location('lighting_gravity', Path(__file__).resolve().with_name('gravity.py'))
gravity=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gravity)

ICONS = {
    'heart': [0, 3612, 7998, 16383, 16383, 16383, 8190, 4092, 2040, 1008, 480, 192, 0],
    'coffee': [1088, 2176, 1088, 0, 8190, 8187, 8179, 8190, 4080, 2016, 0, 16380, 8184],
    'game': [0, 0, 3612, 8190, 16383, 15351, 12767, 15359, 15903, 15375, 14343, 0, 0],
    'smile': [1008, 4092, 7182, 6150, 13107, 13107, 12291, 13323, 13299, 6150, 7182, 4092, 1008],
    'bolt': [252, 504, 1008, 2016, 4032, 8190, 8188, 504, 1008, 960, 1920, 1536, 2048],
    'music': [14, 254, 2022, 1542, 1542, 1542, 1542, 1566, 1598, 7740, 15872, 15360, 0],
    'car': [0, 2040, 4092, 3084, 6150, 16383, 16383, 10233, 10233, 16383, 6150, 6150, 0],
    'moon': [224, 964, 1934, 3844, 7936, 7936, 7936, 8064, 4066, 4094, 2044, 1016, 224],
}

def _positions():
    for r in range(68):
        for v in reversed(range(min(15, 1 + r // 2))):
            yield r-v, v, r-2*v, r


_GRID = tuple(_positions())
_STRIP = tuple((u,d,u,d) for u,d,_,_ in _GRID)
# Sample each original wire address in the reader's coordinates. The center
# of the 40 complete columns (14..53) is (33.5,7) in strip coordinates.
# The tapered ends swap sides and lengths, so reversing the bytes cuts glyphs.
_TURNED = tuple((67-u,14-d,53-x,81-y) for u,d,x,y in _GRID)
_TURNED_STRIP = tuple((u,d,u,d) for u,d,_,_ in _TURNED)
# Keep physical gravity's noise and travel coordinates nonnegative.
_TURNED_GRAVITY = tuple((u,d,x+14,y-14) for u,d,x,y in _TURNED)
_ADDRESS = {(u,d):i for i,(u,d,_,_) in enumerate(_GRID)}
_EM = 40


@lru_cache(maxsize=2)
def _fonts(light=False):
    """Only load system Pillow once the GUI helper has dropped privileges."""
    if os.geteuid() == 0 or os.getuid() == 0:
        raise RuntimeError("请在普通用户账户下使用点阵文字。")
    if 'PIL' not in sys.modules:
        package = importlib.machinery.PathFinder.find_spec(
            'PIL', ['/usr/lib/python3/dist-packages'])
        if not package or not package.loader:
            raise RuntimeError("绘制文字需要系统软件包 python3-pil。")
        module = importlib.util.module_from_spec(package)
        sys.modules['PIL'] = module
        package.loader.exec_module(module)
    from PIL import Image, ImageDraw, ImageFont
    try:
        weight='Regular' if light else 'Bold'
        face = ImageFont.truetype(f'/usr/share/fonts/opentype/noto/NotoSansCJK-{weight}.ttc',
                                  _EM, index=2)
    except OSError as exc:
        raise RuntimeError("绘制中文需要系统软件包 fonts-noto-cjk。") from exc
    # Noto CJK lacks some of the eyes, mouths and arms used in kaomoji.
    # Use fixed system font locations for these missing symbols only.
    faces = [face]
    for path in ('dejavu/DejaVuSans.ttf' if light else 'dejavu/DejaVuSans-Bold.ttf',
                 f'noto/NotoSans-{weight}.ttf',
                 'noto/NotoSansSymbols2-Regular.ttf', 'noto/NotoSansThai-Bold.ttf'):
        try:
            faces.append(ImageFont.truetype('/usr/share/fonts/truetype/'+path, _EM))
        except OSError:
            continue
    missing = [bytes(f.getmask('\U0010FFFF')) for f in faces]

    @lru_cache(maxsize=512)
    def choose(char):
        if char.isascii() or 0x4e00 <= ord(char) <= 0x9fff:
            return face
        return next((f for f, empty in zip(faces, missing)
                     if bytes(f.getmask(char)) != empty), face)

    return Image, ImageDraw, choose


def _lines(text, n):
    text = text.strip()
    if n == 1 or len(text) < 2:
        return [text.replace('\n', ' ')]
    if '\n' in text:
        return [s.strip() for s in text.split('\n', 1)]
    # Prefer a word boundary over splitting a short English phrase.
    mid = (len(text)+1)//2
    boundary = min((i for i, c in enumerate(text) if c == ' '),
                   default=mid, key=lambda i: abs(i-mid))
    return [text[:boundary].strip(), text[boundary:].strip()]


def _measure(s):
    """Default text width in ems. Stable across FreeType and canvas shaping."""
    return sum(0.61 if ord(c) < 128 else 1.0 for c in s)


def _raster(text, width, height, vertical, flat, moving, cuts=None, light=False):
    Image, ImageDraw, choose = _fonts(light)
    if vertical:
        # One upright glyph per cell, including spaces.
        source = Image.new('L', (_EM+8, (_EM+8)*len(text)))
        draw = ImageDraw.Draw(source)
        for i, char in enumerate(text):
            draw.text(((_EM+8)//2, (_EM+8)*i+_EM), char, fill=255,
                      font=choose(char), anchor='ms')
        rows = min(height, 16*len(text)) if not moving else 18*len(text)
        cols = min(width, max(2, int(rows/len(text)/(1.44 if moving else 1.08)+.5)))
    else:
        runs = []
        for char in text:
            face = choose(char)
            if not runs or runs[-1][0] != face:
                runs.append([face, ''])
            runs[-1][1] += char
        widths = [face.getlength(s) for face,s in runs]
        source = Image.new('L', (math.ceil(sum(widths))+16, _EM*2))
        draw = ImageDraw.Draw(source)
        left = 8
        for (face, word), advance in zip(runs, widths):
            draw.text((left, _EM+8), word, fill=255, font=face, anchor='ls')
            left += advance
        rows = height
        cols = max(2, int(_measure(text)*rows/(1.44 if flat else 1)+.5))
        if not moving and cols > width:
            rows = max(5, int(rows*width/cols+.5))
            cols = width
    box = source.getbbox()
    if not box:
        return None
    if cuts is not None:
        # Measure on the actual baseline before cropping, not by Unicode width.
        if vertical:
            advances=[(_EM+8)*(i+1) for i in range(len(text))]
            start,end,span=box[1],box[3],rows
        else:
            advances=[]
            cursor=8
            for (face,run),advance in zip(runs,widths):
                advances.extend(cursor+face.getlength(run[:i+1]) for i in range(len(run)))
                cursor+=advance
            start,end,span=box[0],box[2],cols
        cuts.extend(max(0,min(span,math.floor((v-start)*span/(end-start)+.5))) for v in advances)
        cuts[-1]=span
    source = source.crop(box)
    # Box-filtered coverage preserves the counters of intricate CJK glyphs.
    bitmap = source.resize((cols, rows), Image.Resampling.BOX)
    data = bytes(max(0, min(255, int((v-10)*1.30+.5))) for v in bitmap.tobytes())
    return cols, rows, data


@lru_cache(maxsize=20)
def _strips(text, layout, n, moving, pixel=False, face='classic', size='large', turned=False):
    # Each cached sample pairs a wire address with its position along and
    # across the strip. The only animation work is moving the sampling head.
    lines = _lines(text, n)
    vertical = layout == 'vertical'
    flat = layout == 'horizontal'
    strips = []
    for i, line in enumerate(lines):
        if not line:
            continue
        if flat:
            large = moving or len(line)==1
            w, h = (14, 16) if large else (18, 12)
            x0 = (18 if len(lines)==1 else 9+18*i)+(2 if large else 0)
            y0 = x0+29-h
        elif vertical:
            large = moving or len(line)==1
            w, h = (12, 18) if large else (10, 20)
            x0 = (22 if len(lines)==1 else 29-14*i)-(1 if large else 0)
            y0 = x0+29-h
        else:
            w, h = 40, (13 if len(lines)==1 else 7)
            x0, y0 = 14, (1 if len(lines)==1 else i*8)
        raster = _text_bitmap(line,w,h,vertical,flat,moving,None,face,size,
                              allow_letters=pixel and (moving or len(line)<=6))
        if not raster:
            continue
        cols, rows, data = raster
        x0 += max(0, (w-cols)//2)
        y0 += max(0, (h-rows)//2)
        points = []
        for addr, (u, d, x, y) in enumerate(_TURNED if turned else _GRID):
            # All 15 diagonals share exactly these 40 columns. The tapered
            # ends otherwise show stray fragments from the previous loop.
            if not flat and not vertical and not 14 <= u <= 53:
                continue
            xi, yi = ((x-x0, y-y0) if flat or vertical else (u-x0, d-y0))
            if vertical:
                if 0 <= xi < cols:
                    points.append((addr, yi, xi))
            elif 0 <= yi < rows:
                points.append((addr, xi, yi*cols))
        span, stride = (rows, cols) if vertical else (cols, 1)
        cycle = max(32 if flat or vertical else 48, span+(9 if flat or vertical else 12))
        strips.append((points, span, stride, cycle, data))
    return strips


def _validate_text(text):
    if (not isinstance(text, str) or len(text)>60 or text.count('\n')>1 or
            any(0xd800 <= ord(c) <= 0xdfff for c in text)):
        raise ValueError('请使用最多 60 个字符和两行文字。')


def _text(cfg, t):
    text, layout, n, rate = cfg['text'], cfg['layout'], cfg['lines'], cfg['rate']
    out = bytearray(810)
    shift = t*rate/100*(8.5 if layout=='horizontal' else 12)
    base = math.floor(shift)
    phase = shift-base
    for points, span, stride, cycle, data in _strips(
            text, layout, n, rate>0, "motion" in cfg,
            cfg.get('face','classic'),cfg.get('size','large'),cfg.get('rotate180') is True):
        for addr, pos, start in points:
            head = pos+base
            if rate:
                head %= cycle
            a = data[start+head*stride] if 0 <= head < span else 0
            if phase:
                tail = (head+1)%cycle
                b = data[start+tail*stride] if tail<span else 0
                a = int(a+(b-a)*phase+.5)
            out[addr] = a
    return bytes(out)


@lru_cache(maxsize=8)
def _arrow_mask(name, turned):
    # The three moving arrow pairs are the only variable pixels.
    glyph = ICONS[name]
    out = bytearray(810)
    for addr,(u,d,_,_) in enumerate(_TURNED if turned else _GRID):
        if 27<=u<=40 and 1<=d<=13 and glyph[d-1] & (1 << (40-u)):
            out[addr] = 255
        elif 2<=d<=12:
            edge = min(u,67-u)+abs(d-7)
            if edge in (16,17,21,22,26,27):
                out[addr] = 1+(edge-16)//5
    return bytes(out)


def _icon(cfg,t,grid=_GRID):
    phase = t*cfg['rate']/100
    colors = bytearray(256)
    colors[255] = 255
    for k in range(3):
        colors[k+1] = (int(115+95*math.cos(math.tau*(phase-k/3))+.5)
                       if cfg['rate'] else 45+45*k)
    return _arrow_mask(cfg['icon'],grid is _TURNED).translate(colors)



# Five columns per letter. Each row begins at bit 4. Clean, fixed-width cells
# keep the i, g and C in Coding from changing size as the word appears.
_LETTERS = {
 'A':[14,17,17,31,17,17,17], 'B':[30,17,17,30,17,17,30],
 'C':[14,17,16,16,16,17,14], 'D':[30,17,17,17,17,17,30],
 'E':[31,16,16,30,16,16,31], 'F':[31,16,16,30,16,16,16],
 'G':[14,17,16,23,17,17,15], 'H':[17,17,17,31,17,17,17],
 'I':[14,4,4,4,4,4,14], 'J':[7,2,2,2,2,18,12],
 'K':[17,18,20,24,20,18,17], 'L':[16,16,16,16,16,16,31],
 'M':[17,27,21,21,17,17,17], 'N':[17,25,25,21,19,19,17],
 'O':[14,17,17,17,17,17,14], 'P':[30,17,17,30,16,16,16],
 'Q':[14,17,17,17,21,18,13], 'R':[30,17,17,30,20,18,17],
 'S':[15,16,16,14,1,1,30], 'T':[31,4,4,4,4,4,4],
 'U':[17,17,17,17,17,17,14], 'V':[17,17,17,17,17,10,4],
 'W':[17,17,17,21,21,21,10], 'X':[17,17,10,4,10,17,17],
 'Y':[17,17,10,4,4,4,4], 'Z':[31,1,2,4,8,16,31],
 'a':[0,0,14,1,15,17,15], 'b':[16,16,22,25,17,17,30],
 'c':[0,0,14,17,16,17,14], 'd':[1,1,13,19,17,17,15],
 'e':[0,0,14,17,31,16,14], 'f':[6,9,8,28,8,8,8],
 'g':[0,15,17,17,15,1,14], 'h':[16,16,22,25,17,17,17],
 'i':[4,0,12,4,4,4,14], 'j':[2,0,6,2,2,18,12],
 'k':[16,16,18,20,24,20,18], 'l':[12,4,4,4,4,4,14],
 'm':[0,0,26,21,21,17,17], 'n':[0,0,22,25,17,17,17],
 'o':[0,0,14,17,17,17,14], 'p':[0,30,17,17,30,16,16],
 'q':[0,15,17,17,15,1,1], 'r':[0,0,22,25,16,16,16],
 's':[0,0,15,16,14,1,30], 't':[8,8,28,8,8,9,6],
 'u':[0,0,17,17,17,19,13], 'v':[0,0,17,17,17,10,4],
 'w':[0,0,17,17,21,21,10], 'x':[0,0,17,10,4,10,17],
 'y':[0,17,17,17,15,1,14], 'z':[0,0,31,2,4,8,31],
 '0':[14,17,19,21,25,17,14], '1':[4,12,4,4,4,4,14],
 '2':[14,17,1,2,4,8,31], '3':[30,1,1,14,1,1,30],
 '4':[2,6,10,18,31,2,2], '5':[31,16,16,30,1,1,30],
 '6':[14,16,16,30,17,17,14], '7':[31,1,2,4,8,8,8],
 '8':[14,17,17,14,17,17,14], '9':[14,17,17,15,1,1,14],
 ' ':[0,0,0,0,0,0,0], '.':[0,0,0,0,0,6,6], '-':[0,0,0,14,0,0,0],
 '!':[4,4,4,4,4,0,4], '?':[14,17,1,2,4,0,4], ':':[0,4,4,0,4,4,0],
 '+':[0,4,4,31,4,4,0], '/':[1,1,2,4,8,16,16], '_':[0,0,0,0,0,0,31],
}
_INVERSE=bytes(range(255,-1,-1))


def _letter_bitmap(word, height, moving=False):
    if not all(char in _LETTERS for char in word):
        return None
    scale=2 if height>=13 and (moving or len(word)<=3) else 1
    cols=(len(word)*6-1)*scale
    rows=7*scale
    data=bytes(255 if x%6<5 and _LETTERS[word[x//6]][y//scale] & (16>>(x%6)) else 0
               for y in range(rows) for x in (c//scale for c in range(cols)))
    return cols,rows,data


_TEXT_SIZES = {'small':8, 'medium':10, 'large':12}


_PIXEL_FILE = Path(__file__).resolve().with_name('pixel-font.js')


@lru_cache(maxsize=3)
def _pixel_span(size):
    # Index just the three data lines, without retaining any of the JS asset.
    import mmap
    tag = f" {size}:'".encode('ascii')
    with _PIXEL_FILE.open('rb') as file, mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as data:
        start = data.find(tag)
        if start < 0:
            raise ValueError('缺少点阵字库。')
        start += len(tag)
        end = data.find(b"'",start)
        if end <= start or (end-start)%4:
            raise ValueError('点阵字库格式错误。')
        length = (end-start)//4*3 - data[end-2:end].count(b'=')
    return start,length


def _pixel_table(size):
    """Read the full data for offline validation only."""
    import base64
    start,length = _pixel_span(size)
    with _PIXEL_FILE.open('rb') as file:
        file.seek(start)
        return base64.b64decode(file.read((length+2)//3*4),validate=True)


@lru_cache(maxsize=1024)
def _pixel_glyph(size, char):
    """Sorted [Unicode << 4 | advance, row-major bitmap] records, 3-byte header."""
    import base64
    offset,length = _pixel_span(size)
    stride = 3 + (size*size+7)//8
    low,high = 0,length//stride
    code = ord(char)
    # Probe one record at a time. Each group of four base64 characters
    # encodes three bytes, so account for unaligned record boundaries.
    with _PIXEL_FILE.open('rb') as file:
        while low<high:
            index = (low+high)//2
            block,skip = divmod(index*stride,3)
            file.seek(offset+4*block)
            chunk = file.read((skip+stride+2)//3*4)
            record = base64.b64decode(chunk,validate=True)[skip:skip+stride]
            key = int.from_bytes(record[:3],'big')
            if key>>4 == code:
                return key & 15, int.from_bytes(record[3:],'little')
            if key>>4 < code:
                low=index+1
            else:
                high=index
    return None


def _resize_text(bitmap, width, height):
    # Integer area filtering preserves hairlines and exact browser parity.
    w,h,src=bitmap
    if (w,h)==(width,height):
        return bitmap
    if w!=width:
        out=bytearray(width*h)
        for y in range(h):
            for x in range(width):
                a=x*w
                b=a+w
                area=sum(src[y*w+i]*(min(b,(i+1)*width)-max(a,i*width))
                         for i in range(a//width,(b-1)//width+1))
                out[y*width+x]=(area+w//2)//w
        src=out
    if h!=height:
        out=bytearray(width*height)
        for y in range(height):
            a=y*h
            b=a+h
            for x in range(width):
                area=sum(src[i*width+x]*(min(b,(i+1)*height)-max(a,i*height))
                         for i in range(a//height,(b-1)//height+1))
                out[y*width+x]=(area+h//2)//h
        src=out
    return width,height,bytes(src)


def _pixel_raster(word, width, height, vertical, flat, moving, cuts, size):
    glyphs=[_pixel_glyph(size,c) for c in word]
    if any(g is None or (not g[1] and not c.isspace()) for g,c in zip(glyphs,word)):
        return None  # Keep one baseline by rendering the full line with Noto.
    cursor=0
    edges=[]
    points=[]
    for advance,mask in glyphs:
        x0=(size-advance)//2 if vertical else cursor
        y0=cursor if vertical else 0
        for y in range(size):
            for x in range(advance):
                if mask & (1 << (y*size+x)):
                    points.append((x0+x,y0+y))
        cursor+=size if vertical else advance
        edges.append(cursor)
    if not points:
        return None
    left,top=map(min,zip(*points))
    right,bottom=map(max,zip(*points))
    w,h=right-left+1,bottom-top+1
    ink=bytearray(w*h)
    for x,y in points:
        ink[(y-top)*w+x-left]=255
    # In upright coordinates LEDs are staggered with a 1.44:1 pitch ratio.
    # Avoid losing an entire single-dot horizontal stroke on alternate rows.
    cols=w if moving and not vertical else min(width,w)
    rows=(h*144+50)//100 if vertical or flat else h
    if not (moving and vertical):
        rows=min(height,rows)
    if cuts is not None:
        start,span,target=(top,h,rows) if vertical else (left,w,cols)
        cuts.extend(min(target,max(0,((v-start)*target+span//2)//span)) for v in edges)
        cuts[-1]=target
    _,_,data=_resize_text((w,h,bytes(ink)),cols,rows)
    if vertical or flat:
        out=bytearray(data)
        for j,level in enumerate(data):
            if level:
                y,x=divmod(j,cols)
                for k in (j-cols if y else j, j+cols if y+1<rows else j,
                          j-1 if x else j, j+1 if x+1<cols else j):
                    out[k]=max(out[k],(level+1)//3)
        data=bytes(out)
    return cols,rows,data


def _text_bitmap(word,w,h,vertical,flat,moving,cuts,face,size,allow_letters=True):
    em=_TEXT_SIZES[size]
    if face=='pixel':
        bitmap=_pixel_raster(word,w,h,vertical,flat,moving,cuts,em)
        if bitmap:
            return bitmap
    latin=(allow_letters and not (flat or vertical) and face=='classic'
           and _letter_bitmap(word,h,moving))
    if latin:
        cols,rows,_=latin
        if cuts is not None:
            cuts.extend(min(cols,(i+1)*6*(rows//7)) for i in range(len(word)))
        raster=latin
    else:
        raster=_raster(word,w,12 if h==14 else h,vertical,flat,moving,cuts,
                       light=face!='classic')
    if not raster:
        return None
    cols,rows,_=raster
    actual_width=cols if moving and not vertical else min(w,cols)
    target_w=max(1,(actual_width*em+6)//12)
    target_h=max(1,(rows*em+6)//12)
    if cuts is not None:
        src,dst=(rows,target_h) if vertical else (cols,target_w)
        cuts[:]=[(v*dst+src//2)//src for v in cuts]
        cuts[-1]=dst
    return _resize_text(raster,target_w,target_h)


@lru_cache(maxsize=64)
def _layer(word,layout,row,count,face='classic',size='large'):
    vertical=layout=='vertical'
    flat=layout=='horizontal'
    if flat:
        w,h=(14,16) if len(word)==1 else (18,12)
        x0=(18 if count==1 else 9+18*row)+(2 if len(word)==1 else 0)
        y0=x0+29-h
    elif vertical:
        w,h=(12,18) if len(word)==1 else (10,20)
        x0=(22 if count==1 else 29-14*row)-(1 if len(word)==1 else 0)
        y0=x0+29-h
    else:
        w,h=36,(14 if count==1 else 7)
        x0,y0=16,(0 if count==1 else row*8)
    boundaries=[]
    raster=_text_bitmap(word,w,h,vertical,flat,False,boundaries,face,size)
    if not raster:
        return None
    cols,rows,data=raster
    left=x0+(w-cols)//2
    top=y0+(h-rows)//2
    if not vertical and not flat:
        top=((15-rows)//2 if count==1 else top)
    return left,top,cols,rows,data,boundaries


@lru_cache(maxsize=8)
def _icon_layer(name):
    data=bytes(255 if mask & (1<<col) else 0 for mask in ICONS[name] for col in range(13,-1,-1))
    return 27,1,14,13,data,list(range(3,15))


def _paint(out,shape,layout,count,effect,p,depths=None,grid=_GRID):
    left,top,w,h,ink,edges=shape
    diagonal=layout=='diagonal'
    if depths is not None:
        bottoms=[-1]*len(edges)
        glyph_points=[]
    gain=1
    scale=1
    cut=None
    if effect=='bounce':
        # Start in the middle, travel to the right, then rebound at each wall.
        # A short impact compresses the silhouette about its *contact* edge.
        travel=1-abs(2*((p+.25)%1)-1)
        hit=max(0,1-min(travel,1-travel)/.16)
        scale=1-.29*hit*hit
        left=14+(40-w*scale)*travel  # Only icons squash on impact.
    elif effect=='scroll':
        left=14+(13+40*p)%40
    elif effect=='type':
        cut=edges[min(len(edges)-1,math.floor(p*len(edges)/.63))]
    if effect=='type':
        gain*=min(1,(1-p)/.1)
    for addr,(u,d,x,y) in enumerate(grid):
        if diagonal:
            if not 14<=u<=53:
                continue
            x,y=u,d
        yy=y-top
        if not 0<=yy<h:
            continue
        xx=(x-left+.5)/scale-.5
        if effect=='scroll' and xx < -1:
            xx+=40
        if not -1<xx<w:
            continue
        if cut is not None and (yy if layout=='vertical' else xx)>=cut:
            continue
        base=math.floor(xx)
        fraction=xx-base
        j=yy*w+base
        a=ink[j] if base>=0 else 0
        b=ink[j+1] if base+1<w else 0
        level=int((a+(b-a)*fraction)*gain+.5)
        out[addr]=max(out[addr],level)
        if depths is not None and level:
            # Use the LEDs that actually survive rasterization, so descenders,
            # punctuation and staggered upright text all start on the first beat.
            glyph=bisect_right(edges,yy if layout=='vertical' else xx)
            bottoms[glyph]=max(bottoms[glyph],yy)
            glyph_points.append((addr,glyph,yy))
    if depths is not None:
        for addr,glyph,yy in glyph_points:
            depths[addr]=bottoms[glyph]-yy


def _bounce(data,p,turned=False):
    # u increases along the diagonal. For row d the actual LEDs run from
    # u=d to u=67-d. Move all lines as one bitmap, using the tightest bounds.
    lit=[(u,d,value) for (u,d,_,_),value in zip(_GRID,data) if value]
    if not lit:
        return bytes(data)
    left=min(u-d for u,d,_ in lit)
    right=min(67-d-u for u,d,_ in lit)
    if turned:
        left,right=right,left
    # Start at center. Hold for a beat at both walls, then reverse.
    amount=1-abs(4*(p%0.5)-1)
    delta=math.floor((right if p<.5 else -left)*min(1,amount/.92)+.5)
    if turned:
        delta=-delta
    out=bytearray(810)
    for u,d,value in lit:
        out[_ADDRESS[u+delta,d]]=value
    return bytes(out)


def _reveal_text(target, shapes, layout, edge, gain, grid=_GRID):
    # Outside text, the background is a continuous sweep. Inside each
    # line, advance to the nearest glyph boundary so dark letters stay whole.
    diagonal, vertical = layout=='diagonal', layout=='vertical'
    if grid is _TURNED and not diagonal:
        edge+=14 if vertical else -14
    cuts={}
    for left,top,w,h,_,advances in shapes:
        origin, extent, start, span = (top,h,left,w) if vertical else (left,w,top,h)
        if origin < edge < origin+extent:
            boundary=min([0,*advances],key=lambda n:abs(origin+n-edge))
            cuts.update(dict.fromkeys(range(start,start+span),origin+boundary))
    pixels=bytearray(len(target))
    for i,(u,d,x,y) in enumerate(grid):
        along,cross=(u,d) if diagonal else (y,x) if vertical else (x,y)
        if along < cuts.get(cross,edge):
            pixels[i]=int(target[i]*gain+.5)
    return bytes(pixels)


def _compose(icon, content, layout, lines, face, size, turned, by_letter, draw, p):
    grid=_TURNED if turned else _GRID
    out=bytearray(810)
    depths=bytearray(810) if by_letter else None
    shapes=[]
    if icon:
        _paint(out,_icon_layer(content),'diagonal',1,draw,p,grid=grid)
    else:
        phrases=_lines(content,lines)
        for i,word in enumerate(phrases):
            shape=_layer(word,layout,i,len(phrases),face,size) if word else None
            if shape:
                shapes.append(shape)
                _paint(out,shape,layout,len(phrases),draw,p,depths,grid)
    return bytes(out),tuple(shapes),bytes(depths) if by_letter else None


@lru_cache(maxsize=8)
def _target(icon, content, layout, lines, face, size, turned, by_letter):
    # Gravity, impact and inverted reveals move a fixed set of pixels. Cache
    # only that target, never the varying time, speed or intermediate frames.
    return _compose(icon,content,layout,lines,face,size,turned,by_letter,'still',0)


def _motion(cfg,t):
    is_icon=cfg['mode']=='icon'
    turned=cfg.get('rotate180') is True
    grid=_TURNED if turned else _GRID
    rate=cfg['rate']
    effect=cfg.get('motion','arrows' if is_icon else 'scroll')
    if is_icon and effect=='arrows':
        return _icon(cfg,t,grid)
    if not is_icon:
        _validate_text(cfg['text'])
        if 'motion' not in cfg or (effect=='scroll' and rate):
            return _text(cfg,t)
    if rate==0:
        effect='still'
    duration={'bounce':2.6,'pulse':2.2,'scroll':3.2}.get(effect,3)
    p=0 if effect=='still' else (t*rate/100)/duration%1
    layout='diagonal' if is_icon else cfg['layout']
    vertical=effect in ('rise','sand')
    physical=vertical and cfg.get('axis')=='physical'
    reveal=effect=='pulse' or (effect=='type' and cfg.get('invert'))
    bounce=effect=='bounce' and not is_icon
    draw='still' if vertical or bounce or reveal else effect
    order=cfg.get('sandOrder','sweep')
    by_letter=effect=='sand' and order=='rows' and not is_icon and not cfg.get('invert')
    args=(is_icon,cfg['icon'] if is_icon else cfg['text'],layout,1 if is_icon else cfg['lines'],
          cfg.get('face','classic'),cfg.get('size','large'),turned,by_letter)
    out,shapes,depths=_target(*args) if draw=='still' else _compose(*args,draw,p)
    # For build-up animations the white background is material too.
    # Inverting an in-progress frame would flood every empty LED at t=0.
    if vertical or reveal:
        target=out.translate(_INVERSE) if cfg.get('invert') else out
        if vertical:
            paths=(_TURNED_GRAVITY if physical else _TURNED_STRIP) if turned else (_GRID if physical else _STRIP)
            return gravity.render(target,effect,p,paths,order,depths)
        if effect=='pulse':
            gain=.15+.85*(.5+.5*math.cos(math.tau*p))
            return target.translate(bytes(int(n*gain+.5) for n in range(256)))
        gain=min(1,10*(1-p))
        edge=68*min(1,p/.63)
        return _reveal_text(target,shapes,layout,edge,gain,grid)
    if bounce:
        return _bounce(out,p,turned)
    return out


def _levels(values):
    out = bytearray(810)
    for addr,(u,d,_,_) in enumerate(_GRID):
        x=u-14
        if 0<=x<40 and x%5!=4:
            band=(x//5)*2+(x%5)//2
            fraction=max(0,min(1,15*values[band]/255-(14-d)))
            out[addr]=int(fraction*(255-6*d)+.5)
    return bytes(out)


def render(cfg, elapsed):
    """Return 810 grayscale intensities, in hardware order. Elapsed is seconds."""
    mode = cfg['mode']
    if mode in ('text','icon'):
        pixels=_motion(cfg,elapsed)
        built=cfg.get('rate',0)>0 and cfg.get('motion') in ('sand','rise','type','pulse')
        return pixels.translate(_INVERSE) if cfg.get('invert') and not built else pixels
    if mode=='clock':
        return dials.render(cfg,_TURNED if cfg.get('rotate180') is True else _GRID)
    if mode=='levels':
        return _levels(cfg['levels'])
    raise ValueError('未知的点阵显示内容。')
