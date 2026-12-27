"""Progressive pouring and rising in calibrated outer-lid or strip columns."""
from functools import lru_cache


@lru_cache(maxsize=2)
def _columns(grid):
    # The physical LEDs are staggered. Never cross columns, including at
    # the tapered ends where a path can consist of a single emitter.
    paths = {}
    for index, (_, _, x, y) in enumerate(grid):
        paths.setdefault(x, []).append((y, index))
    return tuple((x, tuple(sorted(points))) for x, points in sorted(paths.items()))


@lru_cache(maxsize=6)
def _plan(data, effect, grid, order='sweep', depths=None):
    # Static targets share one deterministic schedule over repeated loops.
    layered = effect == 'sand' and order != 'sweep'
    lanes = []
    top, bottom = 1 << 16, 0
    for x, path in _columns(grid):
        grains = []
        for dest in reversed(range(len(path))):
            y, index = path[dest]
            if data[index]:
                # A path fixes how a grain falls. Its arrival layer is
                # independent: strip row d or outer-lid height y = u + d.
                u, d, _, _ = grid[index]
                layer = y
                if layered:
                    layer = u+d if order == 'height' else d
                    if order == 'rows' and depths is not None:
                        layer = -depths[index]  # distance above this glyph's bottom
                grains.append((dest, layer, data[index]))
                top, bottom = min(top, layer), max(bottom, layer)
        if grains:
            if depths is not None:
                # A single path may intersect several independent letters.
                grains.sort(key=lambda grain: -grain[1])
            lanes.append((x, path, grains))
    program = []
    for col, (x, path, grains) in enumerate(lanes):
        last = len(path)-1
        # Sweep the visible subject, including narrow icons and sparse text.
        # Empty columns should not cost a whole interval of dead time.
        across = col/max(1, len(lanes)-1)
        stream = ((113*x+41*x*x+5) % 149)/149
        start = .445*across+.031*stream
        previous = -1
        for rank, (dest, y, level) in enumerate(grains):
            if effect == 'rise':
                # Lower rows begin first. Each lifts from below and eases
                # into its assigned row without disturbing rows already set.
                launch = .41*(bottom-y)/max(1, bottom-top)
                duration = .29
                source = min(last, dest+9)
            elif layered:
                # Each level lands across the entire sign at the same time.
                # Stagger release times rather than illuminating a top row.
                land = .15 + .56*(bottom-y)/max(1, bottom-top)
                if land-previous < .064:
                    duration = .022
                    source = max(0, dest-2)
                else:
                    duration = .076 + .071*stream
                    source = 0
                    previous = land
                launch = land-duration
            else:
                jitter = ((43*x+101*y+17*x*y+29*y*y) % 211)/211
                # Schedule *arrivals* from the bottom up. Shorter falls must
                # not overtake the grains bound for the bottom of a column.
                fraction = (rank+.42*jitter)/len(grains)
                land = start+.124+.149*fraction
                duration = (.076+.048*dest/14)*(.9+.10*jitter)
                source = 0
                if len(lanes)==1 and len(grains)==1:
                    duration = land = .26
                elif land-previous < .057:
                    # A dense pour travels in small packets. Followers are
                    # resolved separately only at the foot of the stream.
                    duration = .022
                    source = max(0, dest-2)
                else:
                    previous = land
                launch = land-duration
            program.append((launch, duration, path, source, dest, level))
    return tuple(program)


def render(data, effect, p, grid, order='sweep', depths=None):
    """Animate a final target frame, including any illuminated background."""
    if effect not in ('rise', 'sand'):
        raise ValueError('Unknown vertical motion')
    if order not in ('sweep', 'rows', 'height'):
        raise ValueError('Unknown sand order')
    if p <= 0:
        return bytes(len(data))
    if p >= .75:
        if p <= .90:
            return bytes(data)
        gain = max(0, 10*(1-p))
        return bytes(int(v*gain+.5) for v in data)

    out = bytearray(len(data))
    settled = []
    for launch, duration, path, source, dest, level in _plan(bytes(data),effect,tuple(grid),order,depths):
        if p <= launch:
            continue
        t = (p-launch)/duration
        if t >= 1:
            settled.append((path[dest][1],level))
            continue
        # Do not put waiting grains in a luminous holding row. They enter
        # only as the spout reaches their column, with gravitational easing.
        f = t*t if effect == 'sand' else 1-(1-t)*(1-t)
        pos = source+(dest-source)*f
        # Keep moving grains softer than settled ones. A topmost grain
        # with no fall distance still needs its own arrival time.
        level *= min(1,t*4)*(.68+.32*t if effect=='sand' else 1)
        at = int(pos)
        frac = pos-at
        slot = path[at][1]
        out[slot] = max(out[slot], int(level*(1-frac)+.5))
        if frac and at+1 < len(path):
            slot = path[at+1][1]
            out[slot] = max(out[slot], int(level*frac+.5))
    # Preserve settled grayscale values even if a moving highlight overlaps.
    for index, level in settled:
        out[index] = level
    return bytes(out)
