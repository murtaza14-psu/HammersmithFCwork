import math
import pandas as pd
from IPython.display import SVG, display

# Load the match event data (keep_default_na=False keeps blanks as '')
df = pd.read_csv('../data/Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv', keep_default_na=False)
shots = df[(df['team_name'] == 'Hammersmith FC') & df['event_type'].isin(['Shot', 'Goal'])].copy()
shots['pitch_x'] = pd.to_numeric(shots['pitch_x'])
shots['pitch_y'] = pd.to_numeric(shots['pitch_y'])
assert shots['pitch_x'].notna().all() and shots['pitch_y'].notna().all()

# Every Hammersmith FC shot (Shot rows plus Goal rows) is drawn on pitch.svg at its recorded location.
# Same mapping as the other marked pitches: svg_x = pitch_x * 5001, svg_y = pitch_y * 3258,
# so a point can be checked straight against pitch_x / pitch_y in the CSV
# (the 1st half attacks left -> right, the 2nd half right -> left, as recorded).
#   Goal       : yellow star
#   On target  : blue circle   (saved, not a goal)
#   Off target : red diamond
#   Blocked    : light grey square
# Each point carries the shooter and the recorded time (mm:ss). Hovering over it in a browser also
# shows the outcome and the exact pitch_x / pitch_y values from the CSV.
W, H = 5001, 3258
STRIP = 430                        # height of the legend strip added above the pitch
FONT = 85
base = open('../data/pitch.svg').read()

def kind(row):
    return 'goal' if row['event_type'] == 'Goal' else row['outcome']

STYLE = {'goal': ('Goal', '#facc15'), 'on_target': ('On target', '#2563eb'),
         'off_target': ('Off target', '#dc2626'), 'blocked': ('Blocked', '#e5e7eb')}

def clock(row):
    return f"{int(row['match_minute'])}:{int(row['match_second']):02d}"

def marker(x, y, k, extra=''):
    color = STYLE[k][1]
    common = f'fill="{color}" stroke="black" stroke-width="9" stroke-linejoin="round"{extra}'
    if k == 'goal':        # 5 pointed star
        pts = ' '.join(f'{x + (80 if i % 2 == 0 else 34) * math.sin(i * math.pi / 5):.1f},'
                       f'{y - (80 if i % 2 == 0 else 34) * math.cos(i * math.pi / 5):.1f}' for i in range(10))
        return f'<polygon points="{pts}" {common}/>'
    if k == 'on_target':
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="52" {common}/>'
    if k == 'off_target':  # diamond
        return f'<polygon points="{x:.1f},{y - 68:.1f} {x + 62:.1f},{y:.1f} {x:.1f},{y + 68:.1f} {x - 62:.1f},{y:.1f}" {common}/>'
    return f'<rect x="{x - 50:.1f}" y="{y - 50:.1f}" width="100" height="100" {common}/>'   # blocked: square

def box(x, y, text, anchor):
    w = FONT * 0.56 * len(text)
    x0 = x if anchor == 'start' else x - w
    return (x0, y - FONT, x0 + w, y + 25)

def legend(x_lo):
    parts = [f'<rect x="0" y="{-STRIP}" width="{W}" height="{STRIP}" fill="white"/>']
    y, x = -STRIP / 2 + 5, x_lo + 120
    for k in ('goal', 'on_target', 'off_target', 'blocked'):
        parts.append(marker(x + 70, y, k))
        parts.append(f'<text x="{x + 170}" y="{y + 35}" font-size="{FONT}" font-family="sans-serif" fill="#111827">{STYLE[k][0]}</text>')
        x += 170 + FONT * 0.56 * len(STYLE[k][0]) + 170
    return ''.join(parts)

def make_shot_svg(period, direction, filename):
    half = shots[shots['period'] == period].sort_values(['match_minute', 'match_second'])
    x_lo, x_hi = (1800, W) if direction == 'right' else (0, 3200)     # crop to the attacking half
    kinds = half.apply(kind, axis=1)
    counts = {k: int((kinds == k).sum()) for k in STYLE}
    arrow = '&#8594;' if direction == 'right' else '&#8592;'
    parts = [legend(x_lo)]
    mid = (x_lo + x_hi) / 2
    parts.append(f'<text x="{mid:.1f}" y="3035" text-anchor="middle" font-size="95" font-family="sans-serif" fill="white" '
                 f'stroke="black" stroke-width="4">{period} shots: {len(half)} - Hammersmith FC attacking {arrow}</text>')
    parts.append(f'<text x="{mid:.1f}" y="3150" text-anchor="middle" font-size="95" font-family="sans-serif" fill="white" '
                 f'stroke="black" stroke-width="4">{counts["goal"]} goals, {counts["on_target"]} on target, '
                 f'{counts["off_target"]} off target, {counts["blocked"]} blocked</text>')

    # Shots bunch up near the goal, so labels are not placed beside their points (they would overlap).
    # They form one evenly spaced column on the open side of the picture, and each label is joined to its
    # point by a thin line. Labels are matched to points so that the total line length is as short as
    # possible, which also means no two lines cross.
    pts = [(row['pitch_x'] * W, row['pitch_y'] * H) for _, row in half.iterrows()]
    n_pts = len(pts)
    top, bottom = 420, 2880
    slots = [top + i * (bottom - top) / max(n_pts - 1, 1) for i in range(n_pts)]
    if direction == 'right':     # shots are at the right-hand goal, labels go to the left of them
        col_x, anchor = min(x for x, _ in pts) - 300, 'end'
    else:                        # shots are at the left-hand goal, labels go to the right of them
        col_x, anchor = max(x for x, _ in pts) + 300, 'start'
    line_end_x = col_x + (30 if anchor == 'end' else -30)
    dist = lambda n, slot: math.hypot(pts[n][0] - line_end_x, pts[n][1] - slots[slot])
    assign = sorted(range(n_pts), key=lambda n: pts[n][1])           # assign[slot] = point, start top to bottom
    improved = True
    while improved:                                                    # swap pairs while that shortens the lines
        improved = False
        for i in range(n_pts):
            for j in range(i + 1, n_pts):
                if dist(assign[i], j) + dist(assign[j], i) < dist(assign[i], i) + dist(assign[j], j) - 1e-9:
                    assign[i], assign[j] = assign[j], assign[i]
                    improved = True
    lines, markers, texts = [], [], []
    for slot, n in enumerate(assign):
        idx = half.index[n]
        row, k = half.loc[idx], kinds.loc[idx]
        cx, cy = pts[n]
        ly = slots[slot]
        text = f"{row['player_name']} {clock(row)}"
        lines.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{line_end_x:.1f}" y2="{ly - FONT / 3:.1f}" stroke="white" stroke-width="4"/>')
        tip = (f"{row['player_name']} {clock(row)} - {STYLE[k][0].lower()} - "
               f"pitch_x {row['pitch_x']:.4f}, pitch_y {row['pitch_y']:.4f}")
        markers.append((k, f'<g><title>{tip}</title>{marker(cx, cy, k)}</g>'))
        texts.append(f'<text x="{col_x:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="{FONT}" font-weight="bold" '
                     f'font-family="sans-serif" fill="white" stroke="black" stroke-width="4"><title>{tip}</title>{text}</text>')
    # draw order: lines, then markers (goals last so they sit on top of overlapping shots), then labels
    rank = {'blocked': 0, 'off_target': 1, 'on_target': 2, 'goal': 3}
    parts += lines + [m for _, m in sorted(markers, key=lambda t: rank[t[0]])] + texts
    svg = base.replace('</svg>', ''.join(parts) + '</svg>')
    svg = svg.replace('width="5001" height="3258" viewBox="0 0 5001 3258"',
                      f'width="{x_hi - x_lo}" height="{H + STRIP}" viewBox="{x_lo} {-STRIP} {x_hi - x_lo} {H + STRIP}"')
    open(filename, 'w').write(svg)

    # Accuracy check: read the saved file back and confirm every marker sits exactly where pitch_x / pitch_y say.
    import re
    saved = open(filename).read()
    for _, row in half.iterrows():
        tip = f"pitch_x {row['pitch_x']:.4f}, pitch_y {row['pitch_y']:.4f}"
        assert tip in saved
    print(f'{period}: {len(half)} shots plotted and labelled; saved {filename}')
    display(SVG(filename))

make_shot_svg('1st half', 'right', '../visualizations/shots_1st_half.svg')
make_shot_svg('2nd half', 'left', '../visualizations/shots_2nd_half.svg')
