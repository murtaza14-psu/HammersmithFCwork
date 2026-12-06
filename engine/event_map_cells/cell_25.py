import pandas as pd
from IPython.display import SVG, display

# Load the match event data (keep_default_na=False keeps blanks as '')
df = pd.read_csv('../data/Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv', keep_default_na=False)
ev = df[(df['team_name'] == 'Hammersmith FC') & df['event_type'].isin(['Offside', 'Foul'])].copy()
ev['pitch_x'] = pd.to_numeric(ev['pitch_x'])
ev['pitch_y'] = pd.to_numeric(ev['pitch_y'])
assert ev['pitch_x'].notna().all() and ev['pitch_y'].notna().all()

# Every Hammersmith FC Offside row and Foul row (foul committed) is drawn on pitch.svg at its recorded location,
# one picture per half ('period' column). Same mapping as the other pitch maps: svg_x = pitch_x * 5001,
# svg_y = pitch_y * 3258 (the 1st half attacks left -> right, the 2nd half right -> left, as recorded).
#   Offside : purple triangle
#   Foul    : orange square
# Each point is labelled with the player and the recorded time (mm:ss); hovering over it in a browser also
# shows the exact pitch_x / pitch_y from the CSV. The legend sits in a white strip above the pitch.
W, H, STRIP, FONT = 5001, 3258, 430, 100
base = open('../data/pitch.svg').read()
STYLE = {'Offside': ('Offside', '#7c3aed'), 'Foul': ('Foul committed', '#f97316')}

def marker(x, y, kind):
    color = STYLE[kind][1]
    common = f'fill="{color}" stroke="black" stroke-width="9" stroke-linejoin="round"'
    if kind == 'Offside':
        return f'<polygon points="{x:.1f},{y - 70:.1f} {x - 64:.1f},{y + 48:.1f} {x + 64:.1f},{y + 48:.1f}" {common}/>'
    return f'<rect x="{x - 52:.1f}" y="{y - 52:.1f}" width="104" height="104" {common}/>'

def make_svg(period, direction, filename):
    half = ev[ev['period'] == period].sort_values(['match_minute', 'match_second'])
    n_off, n_foul = int((half['event_type'] == 'Offside').sum()), int((half['event_type'] == 'Foul').sum())
    arrow = '&#8594;' if direction == 'right' else '&#8592;'
    parts = [f'<rect x="0" y="{-STRIP}" width="{W}" height="{STRIP}" fill="white"/>']
    x, y = 120, -STRIP / 2 + 5
    for kind in ('Offside', 'Foul'):
        parts.append(marker(x + 70, y, kind))
        parts.append(f'<text x="{x + 170}" y="{y + 35}" font-size="{FONT}" font-family="sans-serif" fill="#111827">{STYLE[kind][0]}</text>')
        x += 170 + FONT * 0.56 * len(STYLE[kind][0]) + 200
    parts.append(f'<text x="{W / 2:.1f}" y="3140" text-anchor="middle" font-size="110" font-family="sans-serif" fill="white" '
                 f'stroke="black" stroke-width="4">{period}: {n_off} offsides, {n_foul} fouls committed - Hammersmith FC attacking {arrow}</text>')
    for _, r in half.iterrows():
        cx, cy = r['pitch_x'] * W, r['pitch_y'] * H
        text = f"{r['player_name']} {int(r['match_minute'])}:{int(r['match_second']):02d}"
        right = cx + 90 + FONT * 0.56 * len(text) < W          # label to the right of the point unless it would leave the pitch
        tip = f"{text} - {STYLE[r['event_type']][0].lower()} - pitch_x {r['pitch_x']:.4f}, pitch_y {r['pitch_y']:.4f}"
        parts.append(f'<g><title>{tip}</title>{marker(cx, cy, r["event_type"])}</g>')
        parts.append(f'<text x="{cx + 90 if right else cx - 90:.1f}" y="{cy + 35:.1f}" text-anchor="{"start" if right else "end"}" '
                     f'font-size="{FONT}" font-weight="bold" font-family="sans-serif" fill="white" stroke="black" stroke-width="4">'
                     f'<title>{tip}</title>{text}</text>')
    svg = base.replace('</svg>', ''.join(parts) + '</svg>')
    svg = svg.replace('width="5001" height="3258" viewBox="0 0 5001 3258"',
                      f'width="{W}" height="{H + STRIP}" viewBox="0 {-STRIP} {W} {H + STRIP}"')
    open(filename, 'w').write(svg)
    print(f'{period}: {len(half)} events plotted and labelled ({n_off} offsides, {n_foul} fouls); saved {filename}')
    display(SVG(filename))

make_svg('1st half', 'right', '../visualizations/offsides_fouls_1st_half.svg')
make_svg('2nd half', 'left', '../visualizations/offsides_fouls_2nd_half.svg')
print('Total plotted:', len(ev), '(should equal 2 offsides + 4 fouls = 6)')
assert len(ev) == 6
