"""Interception and duel maps with numbered dots and a key (no labels on the pitch, so nothing overlaps).

Each point is drawn at its logged position (svg_x = pitch_x * 5001, svg_y = pitch_y * 3258) with its number in time
order; the key beside the pitch gives player and time (and, for duels, type and outcome). Replaces the labelled
versions for the match report: a half with 30+ interceptions or duels is too crowded to label on the pitch.

Writes visualizations/interceptions_{1st,2nd}_half_numbered.svg and duels_{1st,2nd}_half_numbered.svg.
make_report.py then turns them into PNGs (2400 px wide).
"""
import math
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, TEAM, VIS, clock, load_events  # noqa: E402

W, H, STRIP = 5001, 3258, 430
KEY_W, KEY_GAP = 1420, 130


def layout(n):
    """(lines per column, columns, total width): two columns of 16 lines; more lines per column (then more columns) when a half
    has more than 32 points."""
    if n <= 32:
        rows, cols = 16, 2
    elif n <= 48:
        rows, cols = -(-n // 2), 2
    else:
        rows = 24
        cols = -(-n // 24)
    return rows, cols, W + KEY_GAP + cols * KEY_W


BASE = open(os.path.join(DATA, 'pitch.svg')).read()
EV = load_events()
MINE = EV[EV['team_name'] == TEAM].copy()
BLUE, RED, GREY = '#2563eb', '#dc2626', '#9ca3af'
from common import DIRECTION, FLIP_HALF  # noqa: E402


def text(x, y, s, size=100, anchor='middle', bold=True, fill='white', stroke='black', sw=4):
    weight = ' font-weight="bold"' if bold else ''
    stroke_attr = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ''
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}"{weight} font-family="sans-serif" '
            f'fill="{fill}"{stroke_attr}>{s}</text>')


def numbered_circle(x, y, n, color, r=64):
    return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" stroke="black" stroke-width="9"/>'
            + text(x, y + 30, n, size=84, sw=3))


def numbered_triangle(x, y, n, color):
    pts = f'{x:.1f},{y - 112:.1f} {x + 102:.1f},{y + 70:.1f} {x - 102:.1f},{y + 70:.1f}'
    return (f'<polygon points="{pts}" fill="{color}" stroke="black" stroke-width="9" stroke-linejoin="round"/>'
            + text(x, y + 46, n, size=84, sw=3))


def legend_shape(kind, x, y, color):
    if kind == 'triangle':
        return f'<polygon points="{x},{y - 60} {x + 55},{y + 40} {x - 55},{y + 40}" fill="white" stroke="black" stroke-width="7"/>'
    return f'<circle cx="{x}" cy="{y}" r="48" fill="{color}" stroke="black" stroke-width="7"/>'


def legend_strip(items, note):
    parts = [f'<rect x="0" y="{-STRIP}" width="{W}" height="{STRIP}" fill="white"/>']
    x, y, font = 110, -STRIP / 2 + 5, 100
    for draw, label in items:
        parts.append(draw(x + 60, y))
        parts.append(text(x + 150, y + 35, label, size=font, anchor='start', bold=False, fill='#111827', stroke=None))
        x += 150 + font * 0.56 * len(label) + 130
    parts.append(text(W - 90, y + 35, note, size=85, anchor='end', bold=False, fill='#444444', stroke=None))
    return ''.join(parts)


def key_block(rows, title):
    """Columns of 'n  label' lines (time order) in the white area right of the pitch."""
    ROWS, _, TOTAL_W = layout(len(rows))
    parts = [f'<rect x="{W}" y="{-STRIP}" width="{TOTAL_W - W}" height="{H + STRIP}" fill="white"/>']
    x0 = W + KEY_GAP
    parts.append(text(x0 + 20, -STRIP / 2 + 40, title, size=96, anchor='start', bold=True, fill='#222222', stroke=None))
    row_h = (H - 40) / ROWS
    for i, (n, label) in enumerate(rows):
        col, r = divmod(i, ROWS)
        x = x0 + col * KEY_W
        y = 40 + r * row_h + row_h * 0.62
        parts.append(text(x + 120, y, str(n), size=108, anchor='end', bold=True, fill=MAROON_KEY, stroke=None))
        parts.append(text(x + 160, y, label, size=108, anchor='start', bold=False, fill='#111827', stroke=None))
    return ''.join(parts)


MAROON_KEY = '#8C1D40'


def thirds(direction, counts):
    parts = [f'<line x1="{x:.1f}" y1="346" x2="{x:.1f}" y2="2912" stroke="white" stroke-width="8" stroke-dasharray="40 30"/>'
             for x in (W / 3, 2 * W / 3)]
    order = ['Low', 'Mid', 'High'] if direction == 'right' else ['High', 'Mid', 'Low']
    for i, z in enumerate(order):
        parts.append(text(W / 6 + i * W / 3, 285, f'{z.upper()}: {counts[z]}', size=130))
    return ''.join(parts)


def save(parts, name, n):
    TOTAL_W = layout(n)[2]
    svg = BASE.replace('</svg>', ''.join(parts) + '</svg>')
    old = 'width="5001" height="3258" viewBox="0 0 5001 3258"'
    assert old in svg
    svg = svg.replace(old, f'width="{TOTAL_W}" height="{H + STRIP}" viewBox="0 {-STRIP} {TOTAL_W} {H + STRIP}"')
    path = os.path.join(VIS, name)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(svg)
    return path


def ordered(frame):
    f = frame.copy()
    f['order'] = -f.index                       # the log is newest-first, so a higher row is earlier within the same second
    f['pitch_x'] = pd.to_numeric(f['pitch_x'], errors='coerce')
    f['pitch_y'] = pd.to_numeric(f['pitch_y'], errors='coerce')
    return f.sort_values(['t', 'order'])


def interceptions(period):
    allint = ordered(MINE[(MINE['event_type'] == 'Interception') & (MINE['period'] == period)])
    d = allint[allint['pitch_x'].notna()]
    unrec = allint[allint['pitch_x'].isna()]           # logged without player or position: not drawn, listed in the key
    ax = d['pitch_x'] if period != FLIP_HALF else 1 - d['pitch_x']
    zone = pd.cut(ax, [-0.001, 1 / 3, 2 / 3, 1.001], right=False, labels=['Low', 'Mid', 'High'])
    counts = {z: int((zone == z).sum()) for z in ['Low', 'Mid', 'High']}
    direction = DIRECTION[period]
    parts = [legend_strip([(lambda x, y: numbered_circle(x, y, '1', BLUE, r=52), 'Interception')], 'Number = order in the key')]
    parts.append(thirds(direction, counts))
    rows = []
    for n, r in enumerate(d.itertuples(), 1):
        tip = f'#{n} {r.player_name} {clock(r.t)} - pitch_x {r.pitch_x:.4f}, pitch_y {r.pitch_y:.4f}'
        parts.append(f'<g><title>{tip}</title>{numbered_circle(r.pitch_x * W, r.pitch_y * H, n, BLUE)}</g>')
        rows.append((n, f'{r.player_name} {clock(r.t)}'))
    arrow = '&#8594;' if direction == 'right' else '&#8592;'
    for r in unrec.itertuples():
        rows.append(('-', f'{clock(r.t)}  not recorded'))
    extra = f', {len(unrec)} not drawn' if len(unrec) else ''
    parts.append(text(W / 2, 3120, f'{period}: attacking {arrow} ({len(allint)} interceptions{extra})', size=120))
    parts.append(key_block(rows, 'Key (time order)'))
    return save(parts, f'interceptions_{period[:3]}_half_numbered.svg', len(rows)), len(allint)


def duels(period):
    d = ordered(MINE[(MINE['event_type'] == 'Duel') & (MINE['period'] == period)])
    direction = DIRECTION[period]
    color = {'won': BLUE, 'lost': RED}
    n_won, n_lost = int((d['outcome'] == 'won').sum()), int((d['outcome'] == 'lost').sum())
    leg = [(lambda x, y: legend_shape('triangle', x, y, 'white'), 'Aerial'), (lambda x, y: legend_shape('circle', x, y, 'white'), 'Ground'),
           (lambda x, y: legend_shape('circle', x, y, BLUE), 'Won'), (lambda x, y: legend_shape('circle', x, y, RED), 'Lost'),
           (lambda x, y: legend_shape('circle', x, y, GREY), 'No outcome')]
    parts = [legend_strip(leg, 'Number = order in the key')]
    rows = []
    for n, r in enumerate(d.itertuples(), 1):
        col = color.get(r.outcome, GREY)
        shape = numbered_triangle if r.duel_type == 'aerial' else numbered_circle
        tip = f'#{n} {r.player_name} {clock(r.t)} - {r.duel_type} duel, {r.outcome or "no outcome"} - pitch_x {r.pitch_x:.4f}, pitch_y {r.pitch_y:.4f}'
        parts.append(f'<g><title>{tip}</title>{shape(r.pitch_x * W, r.pitch_y * H, n, col) if shape is numbered_triangle else numbered_circle(r.pitch_x * W, r.pitch_y * H, n, col, r=72)}</g>')
        code = ('A' if r.duel_type == 'aerial' else 'G') + ('·W' if r.outcome == 'won' else '·L' if r.outcome == 'lost' else '·-')
        rows.append((n, f'{r.player_name} {clock(r.t)}  {code}'))
    arrow = '&#8594;' if direction == 'right' else '&#8592;'
    parts.append(text(W / 2, 3120, f'{period} duels: {len(d)} ({int((d["duel_type"] == "aerial").sum())} aerial, '
                                   f'{int((d["duel_type"] == "grounded").sum())} ground; {n_won} won, {n_lost} lost) - attacking {arrow}', size=105))
    parts.append(key_block(rows, 'Key (A/G = aerial/ground, W/L = won/lost)'))
    return save(parts, f'duels_{period[:3]}_half_numbered.svg', len(d)), len(d)


if __name__ == '__main__':
    for p in ('1st half', '2nd half'):
        print(interceptions(p), duels(p))
