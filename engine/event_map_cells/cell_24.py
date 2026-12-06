import numpy as np
import pandas as pd
from IPython.display import SVG, display

# Load the match event data (keep_default_na=False keeps blanks as '')
df = pd.read_csv('../data/Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv', keep_default_na=False)
shots = df[(df['team_name'] == 'Hammersmith FC') & df['event_type'].isin(['Shot', 'Goal'])].copy()
shots['pitch_x'] = pd.to_numeric(shots['pitch_x'])
shots['pitch_y'] = pd.to_numeric(shots['pitch_y'])

# Heat map of where Hammersmith FC shots (Shot rows plus Goal rows) were taken, drawn on pitch.svg.
# Each shot is placed at svg_x = pitch_x * 5001, svg_y = pitch_y * 3258 (same mapping as the shot maps),
# exactly as recorded, so the 1st half shots are at the right-hand goal and the 2nd half shots at the left-hand goal.
# Heat = a smooth density: every shot adds a Gaussian bump (spread 280 units, about 6 m) to a grid of
# 50 x 50 unit cells, and the total is scaled so the hottest cell is 1.0. Individual shots are not marked.
# Every cell falls in one of three shades, bolder where more shots were taken:
#   light yellow : 12% - 40% of the peak heat  (a few shots nearby)
#   orange       : 40% - 70% of the peak heat
#   dark red     : 70% - 100% of the peak heat (where most shots were taken)
# Cells below 12% of the peak are left clear so the pitch lines show through.
# Each individual shot is then drawn on top as a black dot with a white ring at its recorded position;
# hovering over a dot in a browser shows the shooter, time (mm:ss) and exact pitch_x / pitch_y from the CSV.
W, H, CELL, SIGMA = 5001, 3258, 50, 280
xs = (np.arange(W // CELL + 1) + 0.5) * CELL
ys = (np.arange(H // CELL + 1) + 0.5) * CELL
gx, gy = np.meshgrid(xs, ys)
heat = np.zeros_like(gx)
for px, py in zip(shots['pitch_x'] * W, shots['pitch_y'] * H):
    heat += np.exp(-((gx - px) ** 2 + (gy - py) ** 2) / (2 * SIGMA ** 2))
heat /= heat.max()

SHADES = [(0.70, '#b91c1c', 0.85), (0.40, '#f97316', 0.75), (0.12, '#fde047', 0.55)]   # (lower bound, colour, opacity)
def shade(t):
    return next(((c, o) for lo, c, o in SHADES if t >= lo), None)

cells = [f'<rect x="{x - CELL / 2:.0f}" y="{y - CELL / 2:.0f}" width="{CELL}" height="{CELL}" fill="{shade(t)[0]}" fill-opacity="{shade(t)[1]}"/>'
         for x, y, t in zip(gx.ravel(), gy.ravel(), heat.ravel()) if shade(t)]
dots = [f'<g><title>{r.player_name} {int(r.match_minute)}:{int(r.match_second):02d} - pitch_x {r.pitch_x:.4f}, pitch_y {r.pitch_y:.4f}</title>'
        f'<circle cx="{r.pitch_x * W:.1f}" cy="{r.pitch_y * H:.1f}" r="26" fill="black" stroke="white" stroke-width="6"/></g>'
        for r in shots.itertuples()]
n1, n2 = int((shots['period'] == '1st half').sum()), int((shots['period'] == '2nd half').sum())
caption = (f'<text x="{W / 2}" y="3150" text-anchor="middle" font-size="110" font-family="sans-serif" fill="white" '
           f'stroke="black" stroke-width="4">Hammersmith FC shot locations: {len(shots)} shots '
           f'(1st half {n1} attacking &#8594;, 2nd half {n2} attacking &#8592;)</text>')
base = open('../data/pitch.svg').read()
open('../visualizations/shots_heatmap.svg', 'w').write(base.replace('</svg>', ''.join(cells + dots) + caption + '</svg>'))
print(f'{len(shots)} shots; heat map saved to shots_heatmap.svg')
display(SVG('../visualizations/shots_heatmap.svg'))
