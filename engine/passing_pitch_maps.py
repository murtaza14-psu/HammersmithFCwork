"""Pitch maps for the passing pages, drawn on pitch.svg in the same style as the report's other pitch maps.

For a passing log that records missed passes: PA = every pass attempt, P = completed passes
(the maps that say "completed" use P). Shirt numbers come from the jlabel column (12a / 12b for a shared number).

Run passing_analysis.py first (it writes passing/passes_enriched.csv and passing/chains_enriched.csv).
Same mapping as the other marked pitches: svg_x = pitch_x * 5001, svg_y = pitch_y * 3258, so every
point sits exactly where the passing log puts it (as tagged; the attacking direction of each half is in match.json).
Every map asserts its counts against passing/passing_metrics.json before it is saved.
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import HERE, OPP, PASS_DIR  # noqa: E402

OUT = PASS_DIR
W, H = 5001, 3258
STRIP = 430                        # white legend strip above the pitch
FONT = 100
BASE = open(os.path.join(HERE, 'data', 'pitch.svg')).read()
INNER = BASE[BASE.index('>', BASE.index('<svg')) + 1:BASE.rindex('</svg>')]     # pitch drawing without the <svg> wrapper
HALVES = ['1st half', '2nd half']
from common import DIRECTION, FLIP_HALF, round_half_up  # noqa: E402  (which way each half attacks, from match.json)
MAROON, NAVY, BLUE, RED, GREY, YELLOW = '#8C1D40', '#1F4E79', '#2563eb', '#dc2626', '#9ca3af', '#facc15'
ORANGE = '#f97316'

PA = pd.read_csv(os.path.join(OUT, 'passes_enriched.csv'))
P = PA[PA['completed']].copy()
C = pd.read_csv(os.path.join(OUT, 'chains_enriched.csv'))
M = json.load(open(os.path.join(OUT, 'passing_metrics.json')))
SHOT_RESULT = pd.read_csv(os.path.join(OUT, 'shot_results.csv'), index_col=0, keep_default_na=False).iloc[:, 0].to_dict()


def clock(sec):
    return f'{int(sec) // 60}:{int(sec) % 60:02d}'


def arrow(half):
    return '&#8594;' if DIRECTION[half] == 'right' else '&#8592;'


def text(x, y, s, size=FONT, anchor='middle', bold=True, fill='white', stroke='black', sw=4, extra=''):
    weight = ' font-weight="bold"' if bold else ''
    stroke_attr = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ''
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}"{weight} font-family="sans-serif" '
            f'fill="{fill}"{stroke_attr}{extra}>{s}</text>')


def marker(x, y, shape, color, size=1.0, extra=''):
    common = f'fill="{color}" stroke="black" stroke-width="{9 * size:.1f}" stroke-linejoin="round"{extra}'
    if shape == 'star':
        pts = ' '.join(f'{x + (80 if i % 2 == 0 else 34) * size * math.sin(i * math.pi / 5):.1f},'
                       f'{y - (80 if i % 2 == 0 else 34) * size * math.cos(i * math.pi / 5):.1f}' for i in range(10))
        return f'<polygon points="{pts}" {common}/>'
    if shape == 'diamond':
        return (f'<polygon points="{x:.1f},{y - 68 * size:.1f} {x + 62 * size:.1f},{y:.1f} {x:.1f},{y + 68 * size:.1f} '
                f'{x - 62 * size:.1f},{y:.1f}" {common}/>')
    if shape == 'square':
        return f'<rect x="{x - 50 * size:.1f}" y="{y - 50 * size:.1f}" width="{100 * size:.1f}" height="{100 * size:.1f}" {common}/>'
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{52 * size:.1f}" {common}/>'


def numbered(x, y, number, color, r=60, tip=''):
    """Circle carrying a shirt number (or an order number)."""
    t = f'<title>{tip}</title>' if tip else ''
    dark = color not in (YELLOW, 'white', GREY)
    return (f'<g>{t}<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" stroke="black" stroke-width="9"/>'
            + text(x, y + r * 0.42, number, size=int(r * (1.25 if len(str(number)) < 3 else 0.98)), fill='white' if dark else '#111827', stroke=None) + '</g>')


def legend_strip(items, x_lo=0, x_hi=W, note='', font=FONT, gap=150):
    """items: list of (svg_snippet_fn(x, y), label). Laid out left to right in a white strip above the pitch."""
    parts = [f'<rect x="{x_lo}" y="{-STRIP}" width="{x_hi - x_lo}" height="{STRIP}" fill="white"/>']
    y, x = -STRIP / 2 + 5, x_lo + 110
    for draw, label in items:
        parts.append(draw(x + 70, y))
        parts.append(text(x + 160, y + 35, label, size=font, anchor='start', bold=False, fill='#111827', stroke=None))
        x += 160 + font * 0.56 * len(label) + gap
    if note:
        parts.append(text(x_hi - 90, y + 35, note, size=85, anchor='end', bold=False, fill='#444444', stroke=None))
    return ''.join(parts)


def caption(s, x_lo=0, x_hi=W, y=3140, size=110):
    return text((x_lo + x_hi) / 2, y, s, size=size, bold=False)


def thirds_lines(direction, counts=None, fmt=None, size=110):
    """Dashed lines marking the thirds (same as the interception maps) and an optional count above each third."""
    parts = [f'<line x1="{x:.1f}" y1="346" x2="{x:.1f}" y2="2912" stroke="white" stroke-width="8" stroke-dasharray="40 30"/>'
             for x in (W / 3, 2 * W / 3)]
    if counts:
        order = ['Own third', 'Middle third', 'Attacking third']
        if direction == 'left':
            order = order[::-1]
        for i, z in enumerate(order):
            parts.append(text(W / 6 + i * W / 3, 270, fmt(z, counts[z]), size=size, sw=4))
    return ''.join(parts)


def box(x, y, s, anchor, font):
    w = font * 0.56 * len(s)
    x0 = x if anchor == 'start' else x - w if anchor == 'end' else x - w / 2
    return (x0, y - font, x0 + w, y + 25)


def place_labels(pts, labels, font, bounds, radius=70):
    """Greedy label placement used for the report's duel / interception maps: right or left of the point first,
    then rings further out (with a leader line), trying the directions away from the nearest point first."""
    taken = [(x - radius, y - radius, x + radius, y + radius) for x, y in pts]
    out = []
    for n, ((cx, cy), s) in enumerate(zip(pts, labels)):
        others = [q for k, q in enumerate(pts) if k != n]
        nx, ny = min(others, key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2) if others else (cx, cy)
        away = lambda a: math.cos(math.radians(a)) * (nx - cx) + math.sin(math.radians(a)) * (ny - cy)
        angles = sorted((-90, 90, -45, 45, -135, 135, -20, 20, -160, 160), key=away)
        options = [(cx + radius + 15, cy + 35, 'start', False), (cx - radius - 15, cy + 35, 'end', False)]
        for d in (190, 310, 430, 550, 680):
            for a in angles:
                dx, dy = d * math.cos(math.radians(a)), d * math.sin(math.radians(a))
                options.append((cx + dx, cy + dy + 35, 'start' if dx >= 0 else 'end', True))
        chosen = options[0]
        for o in options:
            b = box(o[0], o[1], s, o[2], font)
            inside = b[0] > bounds[0] and b[2] < bounds[2] and b[1] > bounds[1] and b[3] < bounds[3]
            if inside and not any(not (b[2] < t[0] or t[2] < b[0] or b[3] < t[1] or t[3] < b[1]) for t in taken):
                chosen = o
                break
        taken.append(box(chosen[0], chosen[1], s, chosen[2], font))
        out.append(chosen)
    return out


def label_parts(pts, labels, font, bounds, radius=70):
    lines, texts = [], []
    for (cx, cy), s, (x, y, anchor, leader) in zip(pts, labels, place_labels(pts, labels, font, bounds, radius)):
        if leader:
            b = box(x, y, s, anchor, font)
            lines.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{(b[0] + b[2]) / 2:.1f}" y2="{(b[1] + b[3]) / 2:.1f}" '
                         f'stroke="white" stroke-width="6"/>')
        texts.append(text(x, y, s, size=font, anchor=anchor))
    return lines, texts


def save(parts, name, x_lo=0, x_hi=W, strip=STRIP):
    svg = BASE.replace('</svg>', ''.join(parts) + '</svg>')
    svg = svg.replace('width="5001" height="3258" viewBox="0 0 5001 3258"',
                      f'width="{x_hi - x_lo}" height="{H + strip}" viewBox="{x_lo} {-strip} {x_hi - x_lo} {H + strip}"')
    path = os.path.join(OUT, name)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(svg)
    return path


# ---------------------------------------------------------------- 1. pass network
def pass_network(half):
    """Node = average position from which a player passed in this half (size = completed passes made).
    Line = passes between the two players in either direction (recorded receivers plus the identified
    shooter of a key pass; a player's pass to himself is ignored). Pairs with 2+ passes are drawn."""
    q = P[P['half'] == half]
    nodes = q.groupby('player_name').agg(x=('pitch_x', 'mean'), y=('pitch_y', 'mean'), n=('pitch_x', 'size'),
                                         j=('jlabel', 'first'))
    pairs = q[q['receiver_full'].notna() & (q['receiver_full'] != q['player_name'])]
    und = pairs.apply(lambda r: tuple(sorted((r['player_name'], r['receiver_full']))), axis=1).value_counts()
    for (a, b) in und.index:
        assert a in nodes.index and b in nodes.index
    shown = und[und >= 2]
    width = lambda k: 6 + 4.5 * k
    radius = lambda n: 45 + 10 * math.sqrt(n)
    parts = []
    for (a, b), k in shown.sort_values().items():
        xa, ya, xb, yb = nodes.loc[a, 'x'] * W, nodes.loc[a, 'y'] * H, nodes.loc[b, 'x'] * W, nodes.loc[b, 'y'] * H
        parts.append(f'<g><title>{a} - {b}: {k} passes</title><line x1="{xa:.1f}" y1="{ya:.1f}" x2="{xb:.1f}" y2="{yb:.1f}" '
                     f'stroke="{YELLOW}" stroke-opacity="0.85" stroke-width="{width(k):.1f}" stroke-linecap="round"/></g>')
    circles = [(r['x'] * W, r['y'] * H, radius(r['n'])) for _, r in nodes.iterrows()]
    taken = [(x - rad, y - rad, x + rad, y + rad) for x, y, rad in circles]
    for name, r in nodes.sort_values('n').iterrows():
        cx, cy, rad = r['x'] * W, r['y'] * H, radius(r['n'])
        parts.append(numbered(cx, cy, r['j'], MAROON, r=round(rad),
                              tip=f"{name}: {int(r['n'])} passes, average pitch_x {r['x']:.4f}, pitch_y {r['y']:.4f}"))
    names = []
    for name, r in nodes.iterrows():          # name below the node, else above / right / left, clear of nodes and names
        cx, cy, rad = r['x'] * W, r['y'] * H, radius(r['n'])
        options = [(cx, cy + rad + 110, 'middle'), (cx, cy - rad - 35, 'middle'),
                   (cx + rad + 20, cy + 35, 'start'), (cx - rad - 20, cy + 35, 'end')]
        chosen = options[0]
        for o in options:
            b = box(o[0], o[1], name, o[2], 95)
            if not any(not (b[2] < t[0] or t[2] < b[0] or b[3] < t[1] or t[3] < b[1]) for t in taken):
                chosen = o
                break
        taken.append(box(chosen[0], chosen[1], name, chosen[2], 95))
        names.append(text(chosen[0], chosen[1], name, size=95, anchor=chosen[2], sw=4))
    parts += names
    leg = [(lambda x, y: f'<circle cx="{x}" cy="{y}" r="60" fill="{MAROON}" stroke="black" stroke-width="9"/>',
            'Player (shirt no.), size = completed passes made')]
    for k in (2, 8, 16):
        leg.append((lambda x, y, k=k: f'<line x1="{x - 30}" y1="{y}" x2="{x + 30}" y2="{y}" stroke="{YELLOW}" '
                    f'stroke-width="{width(k)}" stroke-linecap="round"/>', f'{k} passes'))
    parts.insert(0, legend_strip(leg))
    total = int(und.sum())
    parts.append(caption(f'{half} pass network: {len(nodes)} players, {total} passes with a known receiver - '
                         f'Hammersmith FC attacking {arrow(half)}'))
    return save(parts, f'pass_network_{half[:3]}.svg'), {'pairs_shown': int(len(shown)), 'passes_in_network': total}


# ---------------------------------------------------------------- 2. pass zones
def pass_zones(half):
    """3 x 3 grid in canvas thirds (the same thirds as the interception maps). Each zone shows the completed passes
    played from it; shade = number of passes (same scale for both halves)."""
    q = P[P['half'] == half]
    xs, ys = [0, W / 3, 2 * W / 3, W], [0, H / 3, 2 * H / 3, H]
    cell = lambda v, edges: min(int(v // (edges[1])), 2)
    q = q.assign(cx=[cell(x * W, xs) for x in q['pitch_x']], cy=[cell(y * H, ys) for y in q['pitch_y']])
    peak = max(v for h in HALVES for v in M['zones'][h].values())
    parts = []
    for i in range(3):
        for k in range(3):
            s = q[(q['cx'] == i) & (q['cy'] == k)]
            n = len(s)
            # the same zone in the attacking-direction labels used by passing_metrics.json
            third = ['Own third', 'Middle third', 'Attacking third'][i if half != FLIP_HALF else 2 - i]
            chan = ['Left', 'Centre', 'Right'][k if half != FLIP_HALF else 2 - k]
            ref = M['zones'][half][f'{third}|{chan}']
            assert n == ref, (half, third, chan, n, ref)
            op = 0.08 + 0.82 * n / peak
            mx, my = (xs[i] + xs[i + 1]) / 2, (ys[k] + ys[k + 1]) / 2
            ink = 'white' if op > 0.45 else MAROON
            parts.append(f'<g><title>{third}, {chan.lower()} channel: {n} completed passes</title>'
                         f'<rect x="{mx - 620:.1f}" y="{my - 330:.1f}" width="1240" height="620" rx="40" fill="white" '
                         f'stroke="black" stroke-width="8"/>'
                         f'<rect x="{mx - 620:.1f}" y="{my - 330:.1f}" width="1240" height="620" rx="40" fill="{MAROON}" '
                         f'fill-opacity="{op:.2f}"/></g>')
            parts.append(text(mx, my + 20, str(n), size=270, fill=ink, stroke=None))
            parts.append(text(mx, my + 200, 'passes', size=115, bold=False, fill=ink, stroke=None))
    for x in xs[1:3]:
        parts.append(f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{H}" stroke="white" stroke-width="8" stroke-dasharray="40 30"/>')
    for y in ys[1:3]:
        parts.append(f'<line x1="0" y1="{y:.1f}" x2="{W}" y2="{y:.1f}" stroke="white" stroke-width="8" stroke-dasharray="40 30"/>')
    leg = [(lambda x, y, o=o: f'<rect x="{x - 55}" y="{y - 55}" width="110" height="110" fill="white" stroke="black" '
            f'stroke-width="6"/><rect x="{x - 55}" y="{y - 55}" width="110" height="110" fill="{MAROON}" fill-opacity="{o}"/>', lab)
           for o, lab in ((0.15, 'Fewer passes'), (0.5, 'More'), (0.9, 'Most'))]
    parts.insert(0, legend_strip(leg, note='Number = completed passes played from the zone'))
    parts.append(caption(f'{half}: {len(q)} completed passes by zone - Hammersmith FC attacking {arrow(half)}'))
    return save(parts, f'pass_zones_{half[:3]}.svg')


# ---------------------------------------------------------------- 3. heat map
SHADES = [(0.70, '#b91c1c', 0.85), (0.40, '#f97316', 0.75), (0.12, '#fde047', 0.55)]   # as the shot heat map


def pass_heatmap(half):
    """Smooth density of the places passes were played from (same method and shades as the shot heat map: a
    Gaussian bump per pass on 50 x 50 cells, scaled so the hottest cell is 1.0). Every pass is a black dot."""
    q = P[P['half'] == half]
    cell, sigma = 50, 230
    gx, gy = np.meshgrid((np.arange(W // cell + 1) + 0.5) * cell, (np.arange(H // cell + 1) + 0.5) * cell)
    heat = np.zeros_like(gx)
    for px, py in zip(q['pitch_x'] * W, q['pitch_y'] * H):
        heat += np.exp(-((gx - px) ** 2 + (gy - py) ** 2) / (2 * sigma ** 2))
    heat /= heat.max()
    shade = lambda t: next(((c, o) for lo, c, o in SHADES if t >= lo), None)
    parts = [f'<rect x="{x - cell / 2:.0f}" y="{y - cell / 2:.0f}" width="{cell}" height="{cell}" fill="{shade(t)[0]}" '
             f'fill-opacity="{shade(t)[1]}"/>' for x, y, t in zip(gx.ravel(), gy.ravel(), heat.ravel()) if shade(t)]
    for r in q.itertuples():
        parts.append(f'<g><title>{r.player_name} (chain ending {clock(r.t)}) - pitch_x {r.pitch_x:.4f}, pitch_y {r.pitch_y:.4f}'
                     f'</title><circle cx="{r.pitch_x * W:.1f}" cy="{r.pitch_y * H:.1f}" r="20" fill="black" stroke="white" '
                     f'stroke-width="5"/></g>')
    leg = [(lambda x, y, c=c, o=o: f'<rect x="{x - 55}" y="{y - 55}" width="110" height="110" fill="{c}" fill-opacity="{o}" '
            f'stroke="black" stroke-width="4"/>', lab) for (_, c, o), lab in zip(SHADES[::-1], ('Some passes', 'More', 'Most'))]
    leg.append((lambda x, y: f'<circle cx="{x}" cy="{y}" r="26" fill="black" stroke="white" stroke-width="6"/>', 'Pass location'))
    parts.insert(0, legend_strip(leg))
    parts.append(caption(f'{half}: {len(q)} completed passes - Hammersmith FC attacking {arrow(half)}'))
    return save(parts, f'pass_heatmap_{half[:3]}.svg')


# ---------------------------------------------------------------- 5. key passes
SHOT_STYLE = {'goal': ('star', YELLOW, 'Goal'), 'on_target': ('circle', BLUE, 'On target'),
              'off_target': ('diamond', RED, 'Off target'), 'blocked': ('square', '#e5e7eb', 'Blocked'),
              None: ('circle', 'white', 'Not in shot log'), '': ('circle', 'white', 'Not recorded')}   # '' = in the shot log, result not logged


def key_pass_list():
    """Every key pass (last pass of a chain that ended in a shot or goal) in match order, numbered 1..n as in the
    report's key pass list; the time is the chain's end time in the passing log."""
    q = P[P['key_pass']].sort_values(['half', 't']).reset_index(drop=True)
    rows = []
    for i, r in enumerate(q.itertuples(), 1):
        res = SHOT_RESULT.get(f'{r.half}|{r.chain_number}')
        rows.append({'n': i, 'half': r.half, 'chain': int(r.chain_number), 'time': clock(r.t), 'passer': r.player_name,
                     'passer_no': r.jlabel, 'shooter': r.receiver_full if isinstance(r.receiver_full, str) else None,
                     'result': SHOT_STYLE[res if isinstance(res, str) else None][2], 'chain_length': int(r.chain_length)})
    with open(os.path.join(OUT, 'key_pass_list.json'), 'w') as f:
        json.dump(rows, f, indent=1)
    return rows


def key_passes(half):
    """Last pass of every chain that ended in a shot or goal: white circle at the pass location carrying its number
    in the key pass list, a dashed line to where the shot was taken (passing log), and the shot drawn as on the
    shot maps (outcome from the shot log; 'not in shot log' when the shot has no match there)."""
    rows = [r for r in key_pass_list() if r['half'] == half]
    q = P[(P['half'] == half) & P['key_pass']].sort_values('t')
    assert len(q) == len(rows) == M['by_half'][half]['key_passes']
    lines, marks, shots = [], [], []
    for row, r in zip(rows, q.itertuples()):
        assert row['chain'] == r.chain_number
        shape, color, lab = next(v for v in SHOT_STYLE.values() if v[2] == row['result'])
        x0, y0, x1, y1 = r.pitch_x * W, r.pitch_y * H, r.end_x * W, r.end_y * H
        tip = f"#{row['n']} {r.player_name} to {row['shooter'] or 'shooter not in shot log'}, {row['time']} - {lab.lower()}"
        lines.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="white" stroke-width="7" '
                     f'stroke-dasharray="26 16"/>')
        rank = {'Blocked': 0, 'Not in shot log': 0, 'Not recorded': 0, 'Off target': 1, 'On target': 2, 'Goal': 3}[lab]
        shots.append((rank, f'<g><title>{tip}</title>{marker(x1, y1, shape, color, 0.8)}</g>'))
        marks.append(numbered(x0, y0, row['n'], 'white', r=60, tip=tip))
    present = {r['result'] for r in rows}
    leg = [(lambda x, y: numbered(x, y, '1', 'white', r=52), 'Key pass (list no.)')]
    for res in ('goal', 'on_target', 'off_target', 'blocked', None, ''):
        shape, color, lab = SHOT_STYLE[res]
        if lab in present:
            leg.append((lambda x, y, s=shape, c=color: marker(x, y, s, c, 0.8), lab))
    parts = [legend_strip(leg, font=92, gap=95)] + lines + [m for _, m in sorted(shots, key=lambda t: t[0])] + marks
    n_goal = sum(1 for r in rows if r['result'] == 'Goal')
    parts.append(caption(f'{half}: {len(rows)} key passes ({n_goal} assists) - Hammersmith FC attacking {arrow(half)}'))
    return save(parts, f'key_passes_{half[:3]}.svg')


# ---------------------------------------------------------------- 6. chain starts
START_STYLE = {'to_shot': (YELLOW, 'Ended in a shot / goal'), 'Missed pass': (RED, 'Ended on a missed pass'),
               'Them': (ORANGE, f'Ball lost to {OPP}'), 'Out of play': (GREY, 'Out of play'), 'Stoppage': ('white', 'Stoppage')}


def chain_starts(half):
    """Where each chain started (the first pass), coloured by how the chain ended; number = shirt no. of the first passer."""
    c = C[C['half'] == half].sort_values('t')
    js = PA[(PA['half'] == half) & (PA['pass_in_chain'] == 1)].set_index('chain_number')['jlabel']
    ref = M['chain_starts'][half]
    third = lambda ax: 'Own third' if ax < 1 / 3 else 'Middle third' if ax < 2 / 3 else 'Attacking third'
    c = c.assign(zone=c['start_attack_x'].map(third))
    for z, v in ref.items():
        assert v['chains'] == int((c['zone'] == z).sum()) and v['to_shot'] == int(((c['zone'] == z) & c['to_shot']).sum())
    parts = [thirds_lines(DIRECTION[half], ref, lambda z, v: f"{z.upper()}: {v['chains']} ({v['to_shot']} to shot)", size=92)]
    for r in c.itertuples():
        key = 'to_shot' if r.to_shot else r.outcome
        color, lab = START_STYLE[key]
        parts.append(numbered(r.start_x * W, r.start_y * H, js[r.chain_number], color, r=60,
                              tip=f'{r.starter} - chain of {r.completed_passes} completed passes ending {clock(r.t)}: {r.outcome}'))
    leg = [(lambda x, y, col=col: numbered(x, y, '6', col, r=52), lab) for col, lab in START_STYLE.values()]
    parts.insert(0, legend_strip(leg))
    parts.append(caption(f'{half}: where the {len(c)} chains started - attacking {arrow(half)}'))
    return save(parts, f'chain_starts_{half[:3]}.svg')


# ---------------------------------------------------------------- 7. a single chain, pass by pass
def chain_path(half, chain, name, title, names=True):
    """Every pass of one chain in order: numbered circles at the pass locations joined by the ball's path; a chain
    that ended in a shot ends at the shot marker, one that ended on a missed pass ends at a red cross (where the
    pass ended, when logged) and the missed passer's circle is red."""
    q = PA[(PA['half'] == half) & (PA['chain_number'] == chain)].sort_values('pass_in_chain')
    c = C[(C['half'] == half) & (C['chain_number'] == chain)].iloc[0]
    pts = [(x * W, y * H) for x, y in zip(q['pitch_x'], q['pitch_y'])]
    tail = (c['shot_x'] * W, c['shot_y'] * H) if c['outcome'] in ('Shot', 'Goal', 'Missed pass') and pd.notna(c['shot_x']) else None
    path = pts + ([tail] if tail else [])
    parts = [f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in path)}" fill="none" stroke="white" stroke-width="12" '
             f'stroke-linejoin="round" stroke-dasharray="34 18"/>']
    lab_lines, lab_texts = label_parts(pts, list(q['player_name']), 95, (0, 0, W, H), radius=72) if names else ([], [])
    parts += lab_lines
    res = None
    if c['to_shot']:
        res = SHOT_RESULT.get(f'{half}|{chain}')
        shape, color, lab = SHOT_STYLE[res if isinstance(res, str) else None]
        parts.append(marker(tail[0], tail[1], shape, color, 1.0))
    elif tail:
        x, y = tail
        parts.append(f'<path d="M {x - 55:.1f} {y - 55:.1f} L {x + 55:.1f} {y + 55:.1f} M {x - 55:.1f} {y + 55:.1f} L {x + 55:.1f} {y - 55:.1f}" '
                     f'stroke="{RED}" stroke-width="30" stroke-linecap="round"/>'
                     f'<path d="M {x - 55:.1f} {y - 55:.1f} L {x + 55:.1f} {y + 55:.1f} M {x - 55:.1f} {y + 55:.1f} L {x + 55:.1f} {y - 55:.1f}" '
                     f'stroke="white" stroke-width="14" stroke-linecap="round"/>')
    for (x, y), r in zip(pts, q.itertuples()):
        parts.append(numbered(x, y, r.pass_in_chain, MAROON if r.completed else RED, r=60,
                              tip=f'Pass {r.pass_in_chain}: {r.player_name}{"" if r.completed else " (not completed)"} - '
                                  f'pitch_x {r.pitch_x:.4f}, pitch_y {r.pitch_y:.4f}'))
    parts += lab_texts
    leg = [(lambda x, y: numbered(x, y, '1', MAROON, r=52), 'Completed pass (order)'),
           (lambda x, y: f'<line x1="{x - 70}" y1="{y}" x2="{x + 70}" y2="{y}" stroke="black" stroke-width="12" stroke-dasharray="34 18"/>',
            'Ball path')]
    if c['to_shot']:
        shape, color, lab = SHOT_STYLE[res if isinstance(res, str) else None]
        leg.append((lambda x, y: marker(x, y, shape, color, 0.8), f'Shot ({lab.lower()})'))
    if c['outcome'] == 'Missed pass':
        leg.append((lambda x, y: numbered(x, y, str(int(c['attempts'])), RED, r=52), 'Pass not completed'))
    parts.insert(0, legend_strip(leg))
    tail_txt = f", lost to a missed pass by {c['ender']}" if c['outcome'] == 'Missed pass' else ''
    parts.append(caption(f'{half}: {int(c["completed_passes"])} completed passes, chain ending {clock(c["t"])}{tail_txt} - attacking {arrow(half)}',
                         size=92 if tail_txt else 110))
    return save(parts, name)


# ---------------------------------------------------------------- 8. player small multiples
def player_maps():
    """One small pitch per player with every pass he attempted, both halves together. The 2nd half is turned round
    (x -> 1 - x, y -> 1 - y) so Hammersmith always attack left to right. Blue = completed, red = not completed."""
    roster = PA.groupby('player_name').agg(j=('jersey_number', 'first'), lab=('jlabel', 'first'))
    order = sorted(roster.index, key=lambda n: (roster.loc[n, 'j'], roster.loc[n, 'lab']))
    cols, gap, title_h, row_gap, top = 3, 320, 560, 220, 640
    rows = math.ceil((len(order) + 1) / cols)
    tw, th = cols * W + (cols - 1) * gap, top + rows * (title_h + H + row_gap)
    parts = [f'<rect x="0" y="0" width="{tw}" height="{th}" fill="white"/>']
    lx = 60
    for col, lab in ((BLUE, 'Completed pass (where it was played from)'), (RED, 'Pass not completed')):
        parts.append(f'<circle cx="{lx + 90}" cy="{top / 2 - 40}" r="85" fill="{col}" stroke="black" stroke-width="10"/>')
        parts.append(text(lx + 220, top / 2 + 25, lab, size=190, anchor='start', bold=False, fill='#111827', stroke=None))
        lx += 220 + 190 * 0.56 * len(lab) + 260
    parts.append(text(tw - 60, top / 2 + 25, 'Both halves shown attacking left to right', size=190, anchor='end', bold=False,
                      fill='#444444', stroke=None))
    for n, name in enumerate(order):
        q = PA[PA['player_name'] == name]
        ref = next(r for r in M['players'] if r['name'] == name)
        assert len(q) == ref['attempted'] and int(q['completed'].sum()) == ref['completed']
        ox, oy = (n % cols) * (W + gap), top + (n // cols) * (title_h + H + row_gap)
        parts.append(text(ox + 20, oy + title_h - 140, f"{ref['label']}  {name}", size=260, anchor='start', fill='#222222', stroke=None))
        parts.append(text(ox + W - 20, oy + title_h - 140, f"{ref['completed']}/{ref['attempted']} completed",
                          size=200, anchor='end', bold=False, fill='#555555', stroke=None))
        dots = []
        for r in q.sort_values('completed', ascending=False).itertuples():      # missed passes drawn last, on top
            ax, ay = (r.pitch_x, r.pitch_y) if r.half != FLIP_HALF else (1 - r.pitch_x, 1 - r.pitch_y)
            dots.append(f'<circle cx="{ax * W:.1f}" cy="{ay * H:.1f}" r="78" fill="{BLUE if r.completed else RED}" stroke="black" stroke-width="10"/>')
        parts.append(f'<svg x="{ox}" y="{oy + title_h}" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{INNER}'
                     f'<path d="M {W - 150} {H / 2 - 120} l 120 120 l -120 120" fill="none" stroke="white" stroke-width="30"/>'
                     f'{"".join(dots)}</svg>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}" height="{th}" viewBox="0 0 {tw} {th}">'
           + ''.join(parts) + '</svg>')
    path = os.path.join(OUT, 'player_pass_maps.svg')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(svg)
    return path


# ---------------------------------------------------------------- 9. passes that were not completed
def missed_passes(half):
    """Every pass that was not completed: a dot where it was played from, a line to where it ended (logged for most),
    coloured by the reason in the log (intercepted / went out). Counts above each third = where the pass was played from."""
    q = PA[(PA['half'] == half) & ~PA['completed']].sort_values('t')
    ref = M['by_half'][half]
    assert len(q) == ref['missed']
    assert int((q['miss_reason'] == 'intercepted').sum()) == ref['missed_intercepted'] and int((q['miss_reason'] == 'out').sum()) == ref['missed_out']
    counts = {t: ref['thirds'][t]['missed'] for t in ref['thirds']}
    parts = [thirds_lines(DIRECTION[half], counts, lambda z, v: f'{z.upper()}: {v} missed', size=100)]
    cross = lambda x, y, col: (f'<path d="M {x - 42:.1f} {y - 42:.1f} L {x + 42:.1f} {y + 42:.1f} M {x - 42:.1f} {y + 42:.1f} L {x + 42:.1f} {y - 42:.1f}" '
                               f'stroke="black" stroke-width="30" stroke-linecap="round"/>'
                               f'<path d="M {x - 42:.1f} {y - 42:.1f} L {x + 42:.1f} {y + 42:.1f} M {x - 42:.1f} {y + 42:.1f} L {x + 42:.1f} {y - 42:.1f}" '
                               f'stroke="{col}" stroke-width="16" stroke-linecap="round"/>')
    lines, ends, dots = [], [], []
    for r in q.itertuples():
        col = RED if r.miss_reason == 'intercepted' else ORANGE
        x0, y0 = r.pitch_x * W, r.pitch_y * H
        tip = f'{r.player_name}, chain ending {clock(r.t)}: {r.miss_reason}'
        if pd.notna(r.end_x):
            x1, y1 = r.end_x * W, r.end_y * H
            lines.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="white" stroke-width="7" stroke-dasharray="26 16"/>')
            ends.append(f'<g><title>{tip}</title>{cross(x1, y1, col)}</g>')
        dots.append(f'<g><title>{tip}</title><circle cx="{x0:.1f}" cy="{y0:.1f}" r="52" fill="{col}" stroke="black" stroke-width="9"/></g>')
    leg = [(lambda x, y: f'<circle cx="{x}" cy="{y}" r="52" fill="{RED}" stroke="black" stroke-width="9"/>', 'Intercepted'),
           (lambda x, y: f'<circle cx="{x}" cy="{y}" r="52" fill="{ORANGE}" stroke="black" stroke-width="9"/>', 'Went out'),
           (lambda x, y: cross(x, y, 'white'), 'Where it ended (if logged)')]
    parts = [legend_strip(leg)] + parts + lines + ends + dots
    known = int(q['end_x'].notna().sum())
    parts.append(caption(f'{half}: {len(q)} passes not completed ({known} with a logged end point) - Hammersmith FC attacking {arrow(half)}', size=100))
    return save(parts, f'missed_passes_{half[:3]}.svg')


# ---------------------------------------------------------------- 10. pass accuracy by zone
def accuracy_zones(half):
    """Same 3 x 3 grid as the pass zones: completion % of the passes attempted from each zone (zones with fewer
    than 5 attempts are marked 'few'); shade = share of passes NOT completed (darker = more missed)."""
    q = PA[PA['half'] == half]
    xs, ys = [0, W / 3, 2 * W / 3, W], [0, H / 3, 2 * H / 3, H]
    cell = lambda v, edges: min(int(v // (edges[1])), 2)
    q = q.assign(cx=[cell(x * W, xs) for x in q['pitch_x']], cy=[cell(y * H, ys) for y in q['pitch_y']])
    parts = []
    for i in range(3):
        for k in range(3):
            s_ = q[(q['cx'] == i) & (q['cy'] == k)]
            n, d = len(s_), int(s_['completed'].sum())
            third = ['Own third', 'Middle third', 'Attacking third'][i if half != FLIP_HALF else 2 - i]
            chan = ['Left', 'Centre', 'Right'][k if half != FLIP_HALF else 2 - k]
            assert n == M['zones_attempted'][half][f'{third}|{chan}'] and d == M['zones'][half][f'{third}|{chan}']
            share_missed = (n - d) / n if n else 0
            op = 0.08 + 0.82 * min(share_missed / 0.5, 1)
            mx, my = (xs[i] + xs[i + 1]) / 2, (ys[k] + ys[k + 1]) / 2
            ink = 'white' if op > 0.45 else MAROON
            parts.append(f'<g><title>{third}, {chan.lower()} channel: {d} of {n} passes completed</title>'
                         f'<rect x="{mx - 620:.1f}" y="{my - 330:.1f}" width="1240" height="620" rx="40" fill="white" stroke="black" stroke-width="8"/>'
                         f'<rect x="{mx - 620:.1f}" y="{my - 330:.1f}" width="1240" height="620" rx="40" fill="{MAROON}" fill-opacity="{op:.2f}"/></g>')
            big = f'{round_half_up(100 * d / n)}%' if n else '-'
            parts.append(text(mx, my + 20, big, size=270, fill=ink, stroke=None))
            parts.append(text(mx, my + 200, f'{d} of {n}' + ('  (few)' if 0 < n < 5 else ''), size=115, bold=False, fill=ink, stroke=None))
    for x in xs[1:3]:
        parts.append(f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{H}" stroke="white" stroke-width="8" stroke-dasharray="40 30"/>')
    for y in ys[1:3]:
        parts.append(f'<line x1="0" y1="{y:.1f}" x2="{W}" y2="{y:.1f}" stroke="white" stroke-width="8" stroke-dasharray="40 30"/>')
    leg = [(lambda x, y, o=o: f'<rect x="{x - 55}" y="{y - 55}" width="110" height="110" fill="white" stroke="black" stroke-width="6"/>'
            f'<rect x="{x - 55}" y="{y - 55}" width="110" height="110" fill="{MAROON}" fill-opacity="{o}"/>', lab)
           for o, lab in ((0.15, 'Most completed'), (0.5, 'More missed'), (0.9, 'Many missed'))]
    parts.insert(0, legend_strip(leg))
    parts.append(caption(f'{half}: pass completion by zone ({int(q["completed"].sum())} of {len(q)}) - Hammersmith FC attacking {arrow(half)}'))
    return save(parts, f'pass_accuracy_zones_{half[:3]}.svg')


if __name__ == '__main__':
    made = []
    for h in HALVES:
        path, info = pass_network(h)
        print(h, 'network', info)
        made += [path, pass_zones(h), accuracy_zones(h), pass_heatmap(h), key_passes(h), chain_starts(h), missed_passes(h)]
    longest = {h: C[C['half'] == h].sort_values(['completed_passes', 't'], ascending=[False, True]).iloc[0] for h in HALVES}
    for h in HALVES:
        made.append(chain_path(h, int(longest[h]['chain_number']), f'longest_chain_{h[:3]}.svg', f'{h} longest chain', names=False))
        conf = C[(C['half'] == h) & C['to_shot']]
        conf = conf[[f'{h}|{n}' in SHOT_RESULT for n in conf['chain_number']]]
        if not len(conf):
            print(h, 'no chain ended in a shot that is also in the shot log: no longest-move map')
            continue
        best = conf.sort_values(['completed_passes', 't'], ascending=[False, True]).iloc[0]
        made.append(chain_path(h, int(best['chain_number']), f'longest_shot_move_{h[:3]}.svg', f'{h} longest move to a shot'))
        print(h, 'longest', int(longest[h]['chain_number']), int(longest[h]['completed_passes']),
              'longest to shot', int(best['chain_number']), int(best['completed_passes']))
    made.append(player_maps())
    print('\n'.join(made))
