import math
import pandas as pd
from IPython.display import SVG, display

# Load the match event data (keep_default_na=False keeps blanks as '')
df = pd.read_csv('../data/Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv', keep_default_na=False)
duels = df[(df['team_name'] == 'Hammersmith FC') & (df['event_type'] == 'Duel')].copy()
duels['pitch_x'] = pd.to_numeric(duels['pitch_x'])
duels['pitch_y'] = pd.to_numeric(duels['pitch_y'])
assert duels['pitch_x'].notna().all() and duels['pitch_y'].notna().all()

# Every Hammersmith FC duel is drawn on pitch.svg at its recorded location.
# Same mapping as the other marked pitches: svg_x = pitch_x * 5001, svg_y = pitch_y * 3258
# (the 1st half attacks left -> right, the 2nd half right -> left, as recorded).
#   Shape  : triangle = aerial duel, circle = grounded duel
#   Colour : blue = won, red = lost, grey = no outcome recorded
# Each point carries the player and the recorded time (mm:ss); hovering over it in a browser also
# shows the duel type and outcome. The legend sits in a white strip above the pitch.
W, H = 5001, 3258
STRIP = 430                       # height of the legend strip added above the pitch
FONT = 100
base = open('../data/pitch.svg').read()
COLORS = {'won': '#2563eb', 'lost': '#dc2626', '': '#9ca3af'}
LABELS = {'won': 'Won', 'lost': 'Lost', '': 'No outcome recorded'}

def clock(row):
    return f"{int(row['match_minute'])}:{int(row['match_second']):02d}"

def marker(x, y, shape, color, extra=''):
    if shape == 'aerial':
        pts = f'{x:.1f},{y - 66:.1f} {x - 60:.1f},{y + 44:.1f} {x + 60:.1f},{y + 44:.1f}'
        return f'<polygon points="{pts}" fill="{color}" stroke="black" stroke-width="9" stroke-linejoin="round"{extra}/>'
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="50" fill="{color}" stroke="black" stroke-width="9"{extra}/>'

def box(x, y, text, anchor):
    w = FONT * 0.56 * len(text)
    x0 = x if anchor == 'start' else x - w
    return (x0, y - FONT, x0 + w, y + 25)

def legend():
    parts = [f'<rect x="0" y="{-STRIP}" width="{W}" height="{STRIP}" fill="white"/>']
    y = -STRIP / 2 + 5
    x = 120
    for label, shape in (('Aerial duel', 'aerial'), ('Grounded duel', 'grounded')):
        parts.append(marker(x + 60, y, shape, 'white'))
        parts.append(f'<text x="{x + 150}" y="{y + 35}" font-size="{FONT}" font-family="sans-serif" fill="#111827">{label}</text>')
        x += 150 + FONT * 0.56 * len(label) + 120
    x += 60
    for key in ('won', 'lost', ''):
        parts.append(f'<circle cx="{x + 50}" cy="{y}" r="42" fill="{COLORS[key]}" stroke="black" stroke-width="7"/>')
        parts.append(f'<text x="{x + 125}" y="{y + 35}" font-size="{FONT}" font-family="sans-serif" fill="#111827">{LABELS[key]}</text>')
        x += 125 + FONT * 0.56 * len(LABELS[key]) + 110
    return ''.join(parts)

def make_duel_svg(period, direction, filename):
    half = duels[duels['period'] == period].sort_values(['match_minute', 'match_second'])
    n_won, n_lost = int((half['outcome'] == 'won').sum()), int((half['outcome'] == 'lost').sum())
    n_air = int((half['duel_type'] == 'aerial').sum())
    arrow = '&#8594;' if direction == 'right' else '&#8592;'
    parts = [legend()]
    parts.append(f'<text x="{W / 2:.1f}" y="3140" text-anchor="middle" font-size="110" font-family="sans-serif" '
                 f'fill="white" stroke="black" stroke-width="4">{period} duels: {len(half)} ({n_air} aerial, {len(half) - n_air} grounded; '
                 f'{n_won} won, {n_lost} lost) - Hammersmith FC attacking {arrow}</text>')

    pts = [(row['pitch_x'] * W, row['pitch_y'] * H) for _, row in half.iterrows()]
    taken = [(x - 70, y - 70, x + 70, y + 70) for x, y in pts]    # points are obstacles for labels
    for n, (idx, row) in enumerate(half.iterrows()):
        cx, cy = pts[n]
        text = f"{row['player_name']} {clock(row)}"
        # Label spots: right / left first, then rings further away (with a leader line), trying first
        # the directions pointing away from the nearest other point so leader lines do not cross.
        others = [q for k, q in enumerate(pts) if k != n]
        nx, ny = min(others, key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2) if others else (cx, cy)
        away = lambda a: math.cos(math.radians(a)) * (nx - cx) + math.sin(math.radians(a)) * (ny - cy)
        angles = sorted((-90, 90, -45, 45, -135, 135, -20, 20, -160, 160), key=away)
        options = [(cx + 80, cy + 35, 'start', False), (cx - 80, cy + 35, 'end', False)]
        for d in (180, 300, 420, 540):
            for a in angles:
                dx, dy = d * math.cos(math.radians(a)), d * math.sin(math.radians(a))
                options.append((cx + dx, cy + dy + 35, 'start' if dx >= 0 else 'end', True))
        chosen = options[0]
        for o in options:
            b = box(o[0], o[1], text, o[2])
            inside = b[0] > 0 and b[2] < W and b[1] > 0 and b[3] < H
            if inside and not any(not (b[2] < t[0] or t[2] < b[0] or b[3] < t[1] or t[3] < b[1]) for t in taken):
                chosen = o
                break
        if chosen[3]:
            lb = box(chosen[0], chosen[1], text, chosen[2])
            parts.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{(lb[0] + lb[2]) / 2:.1f}" y2="{(lb[1] + lb[3]) / 2:.1f}" '
                         f'stroke="white" stroke-width="6"/>')
        taken.append(box(chosen[0], chosen[1], text, chosen[2]))
        outcome = row['outcome']
        tip = f"{row['player_name']} {clock(row)} - {row['duel_type']} duel - {LABELS[outcome].lower()}"
        parts.append(f'<g><title>{tip}</title>{marker(cx, cy, row["duel_type"], COLORS[outcome])}</g>')
        parts.append(f'<text x="{chosen[0]:.1f}" y="{chosen[1]:.1f}" text-anchor="{chosen[2]}" font-size="{FONT}" font-weight="bold" '
                     f'font-family="sans-serif" fill="white" stroke="black" stroke-width="4">{text}</text>')
    svg = base.replace('</svg>', ''.join(parts) + '</svg>')
    svg = svg.replace('width="5001" height="3258" viewBox="0 0 5001 3258"',
                      f'width="{W}" height="{H + STRIP}" viewBox="0 {-STRIP} {W} {H + STRIP}"')
    open(filename, 'w').write(svg)
    print(f'{period}: {len(half)} duels plotted and labelled; saved {filename}')
    display(SVG(filename))

make_duel_svg('1st half', 'right', '../visualizations/duels_1st_half.svg')
make_duel_svg('2nd half', 'left', '../visualizations/duels_2nd_half.svg')
