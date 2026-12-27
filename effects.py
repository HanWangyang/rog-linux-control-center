"""G835LW direct lighting, called by the unprivileged session worker.

The caller owns the verified Lights transport and the frame clock. All repeated
writes are volatile RGB data or AniMe frame data. No configuration save, power
policy, wake/sleep animation selection or generic HID command is exposed here.

Protocol and layout references:
https://github.com/seerge/g-helper/blob/main/app/USB/Aura.cs
https://github.com/seerge/g-helper/blob/main/app/Peripherals/Keyboard/AuraKeyboardLayouts.cs
https://github.com/OpenGamingCollective/asusctl/blob/6.5.0/rog-anime/src/diagonal.rs
https://github.com/OpenGamingCollective/asusctl/blob/6.5.0/asusd/src/aura_anime/mod.rs
"""
from functools import lru_cache
import math
import re
import time


def _key_positions():
    """RGB indices in Strix18 order, lamp centres in deck.js coordinates."""
    positions = [None] * 167

    def row(y, first, xs):
        for i, x in enumerate(xs, first):
            positions[i] = (x / 615, (y - 16) / 253)

    def span(x, n, pitch=34):
        return [x + pitch * i for i in range(n)]

    row(25, 2, span(82, 5, 34.2))                 # M1–M5
    row(56, 21, [14])                             # Esc
    for group in range(3):
        row(56, 23 + group * 5, span(82 + group * 148, 4, 34.2))
    row(56, 38, span(518, 4, 28.4))               # Del through Home
    row(92, 42, span(14, 13) + [451, 469, 487])   # Number row, Backspace
    row(132, 63, [22] + span(65, 12) + [477])     # Tab through backslash
    row(172, 84, [27] + span(74, 11))             # Caps through quote
    row(172, 97, [444, 464, 485])                 # Enter
    row(212, 105, [35, 60] + span(91, 10) + [424, 439, 454])
    row(212, 121, [481])                           # Up
    row(252, 126, [18, 56, 90, 124] + span(160, 5, 33) + [328, 362, 396])
    row(252, 141, [447, 481, 515, 547, 575])       # Other arrows, Num 0 and .
    for i in range(4):
        row(92 + i * 40, 59 + i * 21, span(518, 3, 28.4))
    for y, start in ((92, 62), (152, 83), (232, 125)):
        row(y, start, [604])                        # Num -, + and Enter
    return tuple(positions)


_KEYS = _key_positions()
# Eight independent strip colours in physical left-to-right order. The G835
# also takes a twelve-segment report, repeating adjacent colours at the bends.
_STRIP = (176, 174, 173, 172, 171, 170, 169, 177)
_BENDS = (176, 176, 174, 173, 173, 172, 171, 171, 170, 169, 169, 177)
# Both direct RGB renderers use the same eleven keyboard reports, followed
# by the bends and external segments. Only the RGB payload changes.
_KEY_REPORTS = tuple(
    (first, min(first+16,167), bytes((0x5d,0xbc,0,1,1,1,first,min(16,167-first),0)))
    for first in range(0,167,16))
_BEND_HEADER = bytes.fromhex('5d bc 02 01 00 00 00 00 00')
_EXTERNAL_HEADER = bytes.fromhex('5d bc 00 01 04 00 00 00 00')
_BLACK = b'\0\0\0'
_ROW_WIDTHS = tuple(min(15, 1 + r // 2) for r in range(68))


def _rate(config):
    rate = config.get('rate', 40)
    if type(rate) is not int or not 25 <= rate <= 200:
        raise ValueError("速度范围为每秒 0.25 至 2 个周期。")
    return rate / 100


def _rainbow(turns):
    """Same six ramps as the UI preview. A channel always stays fully on."""
    hue = turns % 1 * 6
    sector = int(hue)
    rising = round(14 + 241 * (hue - sector))
    falling = 269 - rising
    return bytes(((255, rising, 14), (falling, 255, 14), (14, 255, rising),
                  (14, falling, 255), (rising, 14, 255), (255, 14, falling))[sector % 6])


def _direction(config):
    d = config.get('direction')
    if (config.get('mode') != 'turbo' or 'rate' not in config or
            d not in ('up', 'down', 'right', 'left')):
        raise ValueError("高速彩虹波参数不正确。")
    return d


def start_aura(lights, config):
    """Enter direct mode once. The caller sets hardware brightness separately."""
    _direction(config)
    _rate(config)
    lights.send('19b6', b'\x5d\xbc\x00', True)
    time.sleep(.05)


def frame_aura(lights, config, elapsed_seconds):
    """One complete volatile frame. The caller schedules up to 25 frames/s."""
    direction = _direction(config)
    vertical = direction in ('down', 'up')
    phase = elapsed_seconds * _rate(config)
    if direction in ('down', 'right'):
        phase = -phase

    def sample(x, y):
        return _rainbow(-.065 + .86 * (y if vertical else x) + phase)

    # Avoid sending partially generated frames on invalid time/colour input.
    rgb = [sample(*p) if p else _BLACK for p in _KEYS] + [_BLACK] * 11
    rgb[167] = sample(.80, 0)                    # ROG eye
    for i, led in enumerate(_STRIP):
        rgb[led] = sample(i / 7, 1)
    send_rgb(lights, rgb)


def send_rgb(lights, rgb):
    # 168 and 175 are unassigned. Feature reports are padded by Lights.send.
    # Use the direct transport with the 1 ms inter-group delay used on G835,
    # instead of the longer pause intended for individual preset commands.
    for first, end, header in _KEY_REPORTS:
        lights.send('19b6', header + b''.join(rgb[first:end]), True)
        time.sleep(.001)
    lights.send('19b6', _BEND_HEADER + b''.join(rgb[i] for i in _BENDS), True)
    time.sleep(.001)
    lights.send('19b6', _EXTERNAL_HEADER + b''.join(rgb[167:]), True)


def start_matrix(lights, config):
    """Select a panel mode once, and send any fixed drawing immediately.

    'builtin' releases display ownership to firmware. The C5 selector changes
    boot/shutdown/sleep themes together, so we deliberately leave it alone.
    """
    mode = config.get('mode')
    level = config.get('brightness')
    if (mode not in ('builtin', 'off', 'custom', 'scroll', 'alternate') or
            type(level) is not int or level not in (1, 2, 3)):
        raise ValueError("点阵模式或亮度无效。")
    pixels = None
    if mode == 'custom':
        encoded = config.get('pixels')
        if type(encoded) is not str or not re.fullmatch('[0-9a-fA-F]{1620}', encoded):
            raise ValueError("每帧需要 810 个独立的灰度值。")
        pixels = bytes.fromhex(encoded)
    if mode in ('scroll', 'alternate'):
        _band_settings(config)

    _select_panel(lights,level,mode)
    if pixels is not None:
        lights.frame(pixels)


def direct_panel(lights, level):
    # Text and icon rates are independent of the stripe animation rate.
    if type(level) is not int or level not in (1,2,3):
        raise ValueError("点阵亮度无效。")
    _select_panel(lights,level,'direct')


def _select_panel(lights,level,mode):
    lights.init_panel()
    if mode == 'off':
        lights.panel('off')
        return
    animation = bytes((0xc4, 1, 0 if mode == 'builtin' else 0x80))
    lights.matrix(animation)
    lights.matrix(b'\xc3\x01\x00')
    lights.matrix(bytes((0xc0, 4, level)))
    lights.matrix(animation)


# The wire-order rows are staggered. Unfolding them leaves 15 scanlines,
# each with a different horizontal range d..67-d. All share axis u=33.5.
_BAND_GRID = tuple((r-d, d-7) for r,w in enumerate(_ROW_WIDTHS) for d in reversed(range(w)))
_UNIT = 4096  # fractional LED positions, shared with bands.js


def _band_settings(config):
    mode = config.get('mode')
    direction = config.get('direction','right')
    angle = config.get('angle',0)
    width = config.get('width',8)
    gap = config.get('gap',0)
    low, high = config.get('floor',0), config.get('peak',225)
    if (mode not in ('scroll','alternate') or direction not in ('left','right')
            or type(angle) is not int or not 0 <= angle <= 180
            or type(width) is not int or not 1 <= width <= 24
            or type(gap) is not int or not 0 <= gap <= 48
            or type(low) is not int or type(high) is not int or not 0 <= low < high <= 255):
        raise ValueError("光带模式、方向、角度、宽度、间距或灰度范围无效。")
    return (mode, direction, angle, width, gap, low, high, _rate(config))


@lru_cache(maxsize=8)
def _band_positions(mode, angle):
    # Project onto the normal of the stripe. Use the equivalent inclination
    # with positive x so that "right" never starts moving left past 90°.
    radians = (angle if angle <= 90 else angle-180) * math.pi / 180
    x = math.floor(_UNIT*math.cos(radians)+.5)
    y = math.floor(_UNIT*math.sin(radians)+.5)
    # The first LED on either side of the mirror is at distance zero.
    positions = tuple((abs(2*u-67)//2 if mode=='alternate' else u)*x + v*y
                      for u,v in _BAND_GRID)
    # At steep angles a 32-column period could leave the entire lid dark.
    span = min(32*_UNIT, max(positions)-min(positions)+_UNIT)
    return positions,span


@lru_cache(maxsize=8)
def _band_projection(mode, angle):
    # Many LEDs lie on the same stripe, especially at 0, 45 and 90 degrees.
    # Evaluate each exact projection once and scatter with a byte lookup.
    # Keep all 810 positions for oblique angles that need more than 256 keys.
    positions, span = _band_positions(mode, angle)
    unique = dict.fromkeys(positions)
    if len(unique) > 256:
        return positions, span, None
    indexes = {pos:i for i,pos in enumerate(unique)}
    return tuple(unique), span, bytes(indexes[pos] for pos in positions)


def band_pixels(config, elapsed_seconds):
    """Width and gap are bright and dark intervals at half contrast."""
    mode, direction, angle, width, gap, low, high, rate = _band_settings(config)
    positions,span,addresses = _band_projection(mode,angle)
    # Zero keeps the adaptive spacing of earlier presets. The explicit gap
    # is measured perpendicular to the stripes, even when they are tilted.
    period = (width+gap)*_UNIT if gap else max((width+8)*_UNIT,span)
    shift = math.floor((elapsed_seconds*rate % 1)*period+.5)
    if direction=='left':
        shift = -shift
    radius = width*_UNIT//2
    # Limit the soft edge so even a narrow trough reaches its dark level.
    feather = min(radius,4*_UNIT,period//2-radius)
    outer = radius+feather
    inner = radius-feather
    frame = bytearray(256 if addresses is not None else len(positions))
    for index,pos in enumerate(positions):
        distance = (pos-shift) % period
        if distance > period-distance:
            distance = period-distance
        if distance >= outer:
            frame[index] = low
        elif distance <= inner:
            frame[index] = high
        else:
            a = (outer-distance)/(2*feather)
            frame[index] = low + math.floor((high-low)*a*a*(3-2*a)+.5)
    return addresses.translate(frame) if addresses is not None else bytes(frame)


def frame_matrix(lights, config, elapsed_seconds):
    """Transport the 810 intensities in wire order; Lights.frame splits at 490."""
    frame = band_pixels(config,elapsed_seconds)
    lights.frame(frame)
