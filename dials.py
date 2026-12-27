"""Zone-aware LED clock for the calibrated G835LW. Paired with dials.js."""
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_ZONE = 'Asia/Shanghai'
_LOCALTIME = Path('/etc/localtime')
_ZONE_NAME = re.compile(r'(?:UTC|GMT|[A-Z][A-Za-z_]+(?:/[A-Za-z0-9_+-]+){1,2})')


@lru_cache(maxsize=1)
def _local_zone(identity):
    # Reload only when the file (or its symlink target) changes. No process-wide
    # TZ variable or tzset, so playing a clock cannot affect other threads.
    with _LOCALTIME.open('rb') as data:
        return ZoneInfo.from_file(data, key='local')


@lru_cache(maxsize=1)
def _aliases():
    # Ubuntu may omit legacy symlinks still advertised by WebKit's ICU,
    # e.g. Asia/Calcutta. Use the installed IANA Link records in that case.
    links = {}
    try:
        with open('/usr/share/zoneinfo/tzdata.zi', encoding='utf-8') as data:
            for line in data:
                if line.startswith('L '):
                    fields = line.split()
                    if len(fields) >= 3:
                        links[fields[2]] = fields[1]
    except OSError:
        return {}
    return links


@lru_cache(maxsize=32)
def _named_zone(name):
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        if name == DEFAULT_ZONE:
            return timezone(timedelta(hours=8))  # Legacy clock without tzdata.
        target = _aliases().get(name)
        if target:
            return ZoneInfo(target)
        raise


def clock_zone(name):
    """Accept only local or named zones, never pathnames or POSIX TZ rules."""
    if type(name) is str and len(name) <= 64:
        if name == 'local':
            try:
                info = _LOCALTIME.stat()
                return _local_zone((info.st_dev, info.st_ino, info.st_mtime_ns))
            except FileNotFoundError:
                return timezone.utc
        if _ZONE_NAME.fullmatch(name):
            try:
                return _named_zone(name)
            except (OSError, ZoneInfoNotFoundError):
                pass
    raise ValueError('时区无效，请选择 local 或 IANA 时区名称。')


def time(zone=DEFAULT_ZONE):
    return datetime.now(clock_zone(zone)).strftime("%H:%M:%S")


# Hand-drawn monospaced numerals, optimized individually for each height.
# The leftmost dot of each row is the highest bit. At small resolutions a
# centered two and an open four distinguish digits even on staggered LEDs.
_CLEAN = {
    5: (
        (7,5,5,5,7), (2,6,2,2,7), (7,1,7,4,7), (7,1,3,1,7),
        (5,5,7,1,1), (7,4,7,1,7), (3,4,7,5,7), (7,1,2,2,2),
        (7,5,7,5,7), (7,5,7,1,6),
    ),
    6: (
        (6,9,9,9,9,6), (2,6,2,2,2,7), (6,9,1,2,4,15), (14,1,6,1,1,14),
        (2,6,10,15,2,2), (15,8,14,1,1,14), (6,8,14,9,9,6), (15,1,2,2,4,4),
        (6,9,6,9,9,6), (6,9,9,7,1,6),
    ),
    7: (
        (6,9,9,9,9,9,6), (2,6,2,2,2,2,7), (6,9,1,2,4,8,15), (14,1,1,6,1,1,14),
        (2,6,10,10,15,2,2), (15,8,8,14,1,1,14), (6,8,8,14,9,9,6), (15,1,1,2,2,4,4),
        (6,9,9,6,9,9,6), (6,9,9,7,1,1,6),
    ),
    9: (
        (14,17,17,17,17,17,17,17,14), (4,12,20,4,4,4,4,4,31),
        (14,17,1,1,2,4,8,16,31), (30,1,1,2,12,2,1,1,30),
        (2,6,6,10,18,18,31,2,2), (31,16,16,16,30,1,1,17,14),
        (6,8,16,16,30,17,17,17,14), (31,1,2,2,4,4,8,8,8),
        (14,17,17,17,14,17,17,17,14), (14,17,17,17,15,1,1,2,12),
    ),
    11: (
        (14,17,17,17,17,17,17,17,17,17,14), (4,12,20,4,4,4,4,4,4,4,31),
        (14,17,1,1,1,2,2,4,4,8,31), (30,1,1,1,2,12,2,1,1,17,14),
        (2,2,6,6,10,10,18,31,2,2,2), (31,16,16,16,30,1,1,1,1,17,14),
        (6,8,16,16,16,30,17,17,17,17,14), (31,1,1,2,2,4,4,8,8,8,8),
        (14,17,17,17,17,14,17,17,17,17,14), (14,17,17,17,17,15,1,1,1,2,12),
    ),
    13: (
        (28,34,65,65,65,65,65,65,65,65,65,34,28),
        (8,24,40,72,8,8,8,8,8,8,8,8,127),
        (62,65,1,1,1,2,4,8,16,32,64,64,127),
        (62,65,1,1,1,2,28,2,1,1,1,65,62),
        (4,4,12,12,20,20,36,36,68,127,4,4,4),
        (127,64,64,64,64,126,1,1,1,1,1,65,62),
        (14,16,32,64,64,92,98,65,65,65,65,34,28),
        (127,1,1,2,2,4,4,8,8,16,16,16,16),
        (62,65,65,65,65,34,28,34,65,65,65,65,62),
        (28,34,65,65,65,65,35,29,1,1,2,4,56),
    ),
}

# At five columns a blind dilation would close the counters of 0, 6, 8 and 9.
# Reserve a one-dot channel and keep the diagonal of 2 two dots wide.
_HEAVY = (
    (14,31,27,27,27,27,27,27,27,31,14), (6,14,30,6,6,6,6,6,6,31,31),
    (30,31,3,3,7,6,12,24,24,31,31), (30,31,3,3,14,14,3,3,3,31,30),
    (3,3,7,7,15,11,27,31,31,3,3), (31,31,24,24,30,31,3,3,3,31,30),
    (14,30,24,24,30,31,27,27,27,31,14), (31,31,3,3,6,6,12,12,12,12,12),
    (14,31,27,27,27,14,27,27,27,31,14), (14,31,27,27,27,31,15,3,3,15,14),
)

# Segment labels follow the standard seven-segment display convention.
_SEGMENTS = ('abcdef','bc','abdeg','abcdg','bcfg','acdfg','acdefg','abc',
             'abcdefg','abcdfg')


def _seven(number, w, h, x, y):
    active = _SEGMENTS[number]
    mid = h//2
    edge = x == 0 or x == w-1
    if y in (0, mid, h-1):
        segment = 'a' if y == 0 else 'g' if y == mid else 'd'
        if not edge:
            return 255 if segment in active else 0
        hi, lo = 'fe' if x == 0 else 'bc'
        if y == mid and hi in active and lo in active and segment not in active:
            return 255
        joined = (y != h-1 and hi in active) or (y != 0 and lo in active)
        if joined:
            return (180 if h < 9 else 100) if segment in active else 130
        return 0
    if not edge:
        return 0
    segment = ('f' if x == 0 else 'b') if y < mid else ('e' if x == 0 else 'c')
    return 255 if segment in active else 0


@lru_cache(maxsize=180)
def _glyph(face, w, h, n):
    rows = _HEAVY[n] if face == 'bold' and h == 11 else _CLEAN[h][n]
    def ink(x, y):
        return 0 <= x < w and 0 <= y < h and rows[y] & (1 << (w-1-x))

    def sample(x, y):
        if face == 'digital':
            return _seven(n, w, h, x, y)
        if ink(x, y):
            return 255
        if face == 'bold' and h != 11:
            # Dark counters are retained even in the 3×5 horizontal face.
            if ink(x-1,y) or ink(x+1,y):
                if w < 5:
                    return 115 if n == 1 else 80
                if n == 1 and ink(x-1,y):
                    return 225
                left = x < w//2
                if (left and ink(x-1,y)) or (not left and ink(x+1,y)):
                    return 206
                return 90
            if ink(x,y-1) or ink(x,y+1):
                return 142 if h >= 9 else 70
        return 0
    return tuple(bytes(sample(x,y) for x in range(w)) for y in range(h))


def frame(label, layout, face, size, grid):
    """Render a four- or six-digit label without reading or changing the clock."""
    groups = len(label)//2
    large = size == 'large'
    flat = layout == 'horizontal'
    if flat:
        w, h = (4,6) if large else (3,5)
    elif groups == 2:
        w, h = (7,13) if large else (5,9)
    else:
        w, h = (5,11) if large else (4,7)
    digits = [_glyph(face,w,h,int(n)) for n in label]
    out = bytearray(len(grid))
    if flat:
        # Each group occupies a rectangle within 0 <= y-x <= 28. Sample
        # 2×2 blocks so both staggered rows contribute to every logical dot.
        for i in range(groups):
            offset = (2*i-groups+1)*8
            x0, y0 = 27-(2*w+1)+offset, 41-h+offset
            for addr, (_, _, x, y) in enumerate(grid):
                col, row = (x-x0)//2, (y-y0)//2
                if 0 <= col < 2*w+1 and 0 <= row < h and col != w:
                    out[addr] = digits[2*i+col//(w+1)][row][col%(w+1)]
    else:
        # Center the entire label within the 40 complete columns. Equal
        # sidebearings prevent clock digits from jumping as seconds change.
        gap = 2 if w == 7 else 1
        colon = 2 if w == 7 else 1
        field = 2*w+gap
        advance = field+2*gap+colon
        left = (68-(groups-1)*advance-field)//2
        top = (15-h)//2
        for addr,(u,d,_,_) in enumerate(grid):
            y = d-top
            if u<left or not 0<=y<h:
                continue
            i,x = divmod(u-left,advance)
            if i>=groups:
                continue
            if x<w:
                out[addr]=digits[2*i][y][x]
            elif w+gap<=x<field:
                out[addr]=digits[2*i+1][y][x-w-gap]
            elif i+1<groups and field+gap<=x<field+gap+colon:
                if y in (h//3,h-1-h//3):
                    out[addr]=205
    return bytes(out)


# Sample wall time on every tick. Only the rasterization of an unchanged
# label, format and orientation can be shared by adjacent ticks.
_cached_frame = lru_cache(maxsize=2)(frame)


def render(cfg, grid):
    label=time(cfg.get('timezone', DEFAULT_ZONE)).replace(':','')[:6 if cfg.get('seconds',True) else 4]
    return _cached_frame(label,cfg.get('layout','diagonal'),cfg.get('face','clean'),
                         cfg.get('size','large'),tuple(grid))
