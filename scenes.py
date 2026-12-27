"""G835L direct RGB scenes in hardware order. Called only after privilege drop.

Keep the continuous light field in sync with scenes.js. The physical keyboard
sites, body strip bends, and unused HID slots come from the tested effects.py.
All writes are volatile direct-mode feature reports; no EEPROM or power writes.
"""
import importlib.util
from math import atan2, cos, exp, floor, hypot, sin, tau
from pathlib import Path
import time


def _load_layout():
    spec = importlib.util.spec_from_file_location('scene_layout', Path(__file__).resolve().with_name('effects.py'))
    layout = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(layout)
    return layout


_LAYOUT = _load_layout()
_BLACK = bytes(3)
_EYE = (.8, 0)
_KEY_SITES = tuple((i,*pos) for i,pos in enumerate(_LAYOUT._KEYS) if pos)
_KEY_ROWS = tuple((y,tuple(i for i,_,row in _KEY_SITES if row==y))
                  for y in sorted({row for _,_,row in _KEY_SITES}))
_AXES = {
    'right': (1, 0), 'left': (-1, 0), 'up': (0, -1), 'down': (0, 1),
    'se': (1, 1), 'sw': (-1, 1), 'ne': (1, -1), 'nw': (-1, -1)
}
_PALETTES = {
    name: tuple(bytes.fromhex(s) for s in colors.split())
    for name, colors in {
        'rainbow': 'FF2452 FFAF15 91EF25 00E7CE 3284FF AE35FF',
        'ocean': '2744ED 138DFA 04E5EB 77FFCE 31B7F8 6551FF',
        'sunset': 'EE316E FF5127 FFBE23 FFA766 FF508F 9F43FF',
        'forest': '008770 00D986 9DEE29 E7FA6F 3EE670 05B7AB',
        'neon': '933AFF FE2BD7 FF6698 FB29EA 16EEFF 314DFF'
    }.items()
}


def _crest(phase):
    return .5 + .5*cos(tau*phase)


def _light(color, level):
    # Channels are interpolated in [0,255], with a normalized level. Keep
    # the preview's half-up rounding without a generator for each LED.
    r,g,b = color
    return bytes((floor(.5+r*level),floor(.5+g*level),floor(.5+b*level)))


def _shade(colors, tone):
    p = (tone % 1)*6
    i = int(p)
    f = p-i
    a, b = colors[i % 6], colors[(i+1) % 6]
    return (a[0]+(b[0]-a[0])*f, a[1]+(b[1]-a[1])*f, a[2]+(b[2]-a[2])*f)


def _field(zone, part, seconds):
    """One sampler per zone and frame; x and y range from 0 to 1."""
    mode = zone['mode']
    base = bytes.fromhex(zone['color'][1:])
    if mode in ('static','off'):
        lamp = base if mode=='static' else _BLACK
        return lambda x,y: lamp
    mono = zone['palette']=='mono'
    colors = _PALETTES.get(zone['palette'])
    dx, dy = _AXES[zone['direction']]
    ox, oy = zone['x']/100, zone['y']/100
    drift = zone['drift']*.006 if part=='keyboard' else 0
    phase = seconds*zone['rate']/100

    if mode=='curtain':
        # Both wings share one clock. Warp each half-stroke locally; elapsed
        # time never multiplies the row offset. Rows reunite at both ends.
        beat = phase % 1
        closing = beat < .5
        step = beat*2 if closing else beat*2-1
        lead = .25*zone['drift']/100*sin(.5*tau*step) if part=='keyboard' else 0
        # The eight-lamp strip has coarser spacing than the keyboard.
        width = .104 if part=='bar' else .062
        extent = .95 if part=='keyboard' else 1
        span = max(oy,1-oy)
        # Keys arrive in row order. Retain only the current row of this
        # frame, including the common colour outside the two bright shafts.
        last_y = None
        gap = left = right = focus = tone = 0
        tail = base

        def wings(x,y):
            nonlocal last_y, gap, left, right, focus, tone, tail
            if y!=last_y:
                last_y = y
                b = y-oy
                p = step + lead*b/span
                ease = p*p*(3-2*p)
                gap = (1-ease if closing else ease)*extent
                left, right = ox*(1-gap), ox+(1-ox)*gap
                focus = .78+.22*exp(-10*b*b)
                tone = beat+.28*b
                if not mono:
                    tail = _shade(colors,tone+.10)
            # Distance in deck units keeps both shafts the same width even
            # when the user moves the seam away from the midpoint.
            dl,dr = abs(x-left),abs(x-right)
            dist = (dl if dl<dr else dr)/width
            if part=='eye':
                # The single eye brightens once, when the wings meet.
                level = .22+.78*(1-gap)
            else:
                level = .014+focus*(.81*exp(-dist*dist)+.176*exp(-.18*dist*dist))
            color = tail if mono or dist>=1 else _shade(colors,tone+.10*dist)
            return _light(color,level)
        return wings

    def sample(x,y):
        # Positive drift advances the bottom row and slows the top row.
        t = phase*(1+drift*(2*y-1))
        if mode=='breathe':
            return _light(base,.07+.93*_crest(t))
        u = (dx*x + dy*y + (dx<0) + (dy<0))/(abs(dx)+abs(dy))
        a,b = x-ox, y-oy
        level = 1
        if mode in ('wave','cycle'):
            tone = .86*u-.065-t if mode=='wave' else -t-.08
            if mono:
                level = .10+.90*_crest(tone)
        elif mode in ('ripple','vortex'):
            # Slightly elliptical distance accounts for the wide keyboard.
            radius = hypot(a,b*.58)
            if mode=='ripple':
                q = 1.72*radius-t
                level = .12+.88*_crest(q)**2
                tone = q+.44*radius-.1
            else:
                q = atan2(b*.58,a)/tau + radius*.94-t
                level = .17+.83*_crest(q) if mono else .48+.52*_crest(2*q)
                tone = q
        elif mode=='aurora':
            # Two travelling waves bend the bright, persistent central band.
            wind = sin(tau*(u-t))
            height = y-.5-.29*wind-.12*sin(tau*(1.7*x+.16*y))
            level = .14+.72*exp(-6*height*height)+.14*_crest(2*u-t)
            tone = .22+.30*wind+.26*x+.10*y+.12*cos(tau*(.5*y+t))
        elif mode=='stars':
            if part=='bar':
                # Eight phases, jumping three lamps per peak. The four sites
                # repeated in the bend report also peak a quarter cycle apart.
                seed = (3*floor(x*7+.5) % 8)/8
            else:
                i,j = floor(x*8192+.5), floor(y*8192+.5)
                seed = (73*i+151*j+79*i*j+5*i*i) % 991 / 991
            level = .065+.935*_crest(seed-t)**7
            tone = 3*seed-t
        elif mode=='comet':
            # An asymmetric tail wraps around to meet the next head.
            gap = (t-.89*u) % 1
            trail = max(exp(-6*gap),exp(-290*(1-gap)**2))
            level = .05+.95*trail
            tone = t+.15*u+.10*sin(tau*gap)
        elif mode=='sweep':
            q = .91*u-t
            level = .08+.69*_crest(q)**8+.23*_crest(q+.19)**13
            tone = q+.53*u-.1
        else:
            raise ValueError('未知的分区灯效。')
        return _light(base if mono else _shade(colors,tone),level)
    return sample


def color(zone,x,y,t,part='keyboard'):
    """RGB bytes at a single normalized location, also used by parity tests."""
    return _field(zone,part,t)(x,y)


def pixels(cfg,t):
    zone = cfg['keyboard']
    key = _field(zone,'keyboard',t)
    rgb = [_BLACK]*178
    mode = zone['mode']
    # These fields depend only on y and time, including row drift.
    if mode in ('static','off','breathe','cycle') or (
            mode=='wave' and zone['direction'] in ('up','down')):
        for y,indices in _KEY_ROWS:
            color = key(0,y)
            for i in indices:
                rgb[i] = color
    else:
        for i,x,y in _KEY_SITES:
            rgb[i] = key(x,y)
    rgb[167] = _field(cfg['eye'],'eye',t)(*_EYE)
    bar = _field(cfg['bar'],'bar',t)
    for idx,wire_index in enumerate(_LAYOUT._STRIP):
        rgb[wire_index] = bar(idx/7,1)
    return rgb


def start(lights,cfg):
    """Enter direct mode once, after validating all three samplers."""
    pixels(cfg,0)
    lights.send('19b6', b'\x5d\xbc\x00', True)
    time.sleep(.05)


def frame(lights,cfg,t):
    _LAYOUT.send_rgb(lights, pixels(cfg,t))
