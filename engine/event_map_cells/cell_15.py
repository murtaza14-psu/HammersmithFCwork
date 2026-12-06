import pandas as pd
from IPython.display import SVG, display

# Load the match event data
df = pd.read_csv('../data/Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv')
ints = df[(df['team_name'] == 'Hammersmith FC') & (df['event_type'] == 'Interception')].copy()

# LOGIC
# pitch_x runs 0 -> 1 across the pitch length. Hammersmith attacked left to right (towards x = 1)
# in the 1st half and right to left (towards x = 0) in the 2nd half. To compare the halves, flip
# the 2nd half so x always means 'distance up the pitch in the attacking direction':
#     attack_x = pitch_x          (1st half)
#     attack_x = 1 - pitch_x      (2nd half)
# Then the pitch is split into equal thirds by attack_x:
#     Low  (own third)        : attack_x < 1/3     (deep, near Hammersmith's own goal)
#     Mid  (middle third)     : 1/3 <= attack_x < 2/3
#     High (opposition third) : attack_x >= 2/3    (near the opponent's goal)
ints['attack_x'] = ints['pitch_x'].where(ints['period'] == '1st half', 1 - ints['pitch_x'])
ints['zone'] = pd.cut(ints['attack_x'], [-0.001, 1/3, 2/3, 1.001], right=False, labels=['Low', 'Mid', 'High'])
assert ints['pitch_x'].notna().all() and ints['pitch_y'].notna().all()

table = pd.crosstab(ints['zone'], ints['period']).reindex(['Low', 'Mid', 'High'], fill_value=0)
table['Overall'] = table.sum(axis=1)
print('Hammersmith FC interceptions by pitch zone')
print(table)
assert table['Overall'].sum() == len(ints)

# PITCH VISUALISATIONS built on pitch.svg (5001 x 3258).
# Same mapping as the other marked pitches: svg_x = pitch_x * 5001, svg_y = pitch_y * 3258,
# so the points sit at their real positions (1st half attacks left -> right, 2nd half right -> left).
W, H = 5001, 3258
base = open('../data/pitch.svg').read()

def clock(row):
    return f"{int(row['match_minute'])}:{int(row['match_second']):02d}"

# Every interception can be labelled with player and recorded time (mm:ss) so each one can be
# checked against the CSV. Both halves label every point (label_all=False labels only the earliest).
# Labels are placed greedily: for each point the first of right / left / above / below that does
# not overlap an already placed label or another point is used.
FONT = 80
def box(x, y, text, anchor):
    w = FONT * 0.56 * len(text)
    x0 = x if anchor == 'start' else x - w
    return (x0, y - FONT, x0 + w, y + 20)

def overlaps(a, b):
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])

def make_svg(period, direction, filename, label_all):
    half = ints[ints['period'] == period].sort_values(['match_minute', 'match_second'])
    parts = []
    for x in (W / 3, 2 * W / 3):   # dashed lines marking the thirds
        parts.append(f'<line x1="{x:.1f}" y1="346" x2="{x:.1f}" y2="2912" stroke="white" stroke-width="8" stroke-dasharray="40 30"/>')
    counts = {z: int((half['zone'] == z).sum()) for z in ['Low', 'Mid', 'High']}
    order = ['Low', 'Mid', 'High'] if direction == 'right' else ['High', 'Mid', 'Low']
    for i, z in enumerate(order):
        parts.append(f'<text x="{W / 6 + i * W / 3:.1f}" y="230" text-anchor="middle" font-size="110" font-weight="bold" '
                     f'font-family="sans-serif" fill="white" stroke="black" stroke-width="3">{z.upper()}: {counts[z]}</text>')
    arrow = '&#8594;' if direction == 'right' else '&#8592;'
    parts.append(f'<text x="{W / 2:.1f}" y="3120" text-anchor="middle" font-size="100" font-family="sans-serif" '
                 f'fill="white" stroke="black" stroke-width="3">{period}: Hammersmith FC attacking {arrow} ({len(half)} interceptions)</text>')

    pts = [(row['pitch_x'] * W, row['pitch_y'] * H) for _, row in half.iterrows()]
    taken = [(x - 55, y - 55, x + 55, y + 55) for x, y in pts]   # circles are obstacles for labels
    labels = []
    for n, (idx, row) in enumerate(half.iterrows()):
        cx, cy = pts[n]
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="45" fill="#2563eb" stroke="black" stroke-width="8"/>')
        if not label_all and n > 0:
            continue
        name = row['player_name'] if isinstance(row['player_name'], str) else 'Unknown'
        text = f'{name} {clock(row)}'
        w = FONT * 0.56 * len(text)
        options = [(cx + 65, cy + 28, 'start'), (cx - 65, cy + 28, 'end'),
                   (cx - w / 2, cy - 70, 'start'), (cx - w / 2, cy + 125, 'start'),
                   (cx + 65, cy - 70, 'start'), (cx + 65, cy + 125, 'start'),
                   (cx - 65, cy - 70, 'end'), (cx - 65, cy + 125, 'end')]
        chosen = options[0]
        for o in options:
            b = box(o[0], o[1], text, o[2])
            if b[0] > 0 and b[2] < W and not any(overlaps(b, t) for t in taken):
                chosen = o
                break
        taken.append(box(chosen[0], chosen[1], text, chosen[2]))
        parts.append(f'<text x="{chosen[0]:.1f}" y="{chosen[1]:.1f}" text-anchor="{chosen[2]}" font-size="{FONT}" font-weight="bold" '
                     f'font-family="sans-serif" fill="white" stroke="black" stroke-width="4">{text}</text>')
    open(filename, 'w').write(base.replace('</svg>', ''.join(parts) + '</svg>'))
    print(f'{period}: {len(half)} points plotted, {len(half) if label_all else 1} labelled; saved {filename}')
    display(SVG(filename))

make_svg('1st half', 'right', '../visualizations/interceptions_1st_half.svg', label_all=True)
make_svg('2nd half', 'left', '../visualizations/interceptions_2nd_half.svg', label_all=True)
