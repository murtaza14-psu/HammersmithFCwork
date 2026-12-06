"""Pitch maps built from the event log (interceptions, duels, shots, shot heat map, fouls and offsides).

These are the SAME drawing routines as the Wiseman report: the code cells of vs wiseman/notebooks/numbers.ipynb
(cells 15, 16, 21, 23, 24, 25) are run unchanged on the Enfield event log (written to data/derived/ with the team
written 'Hammersmith FC' and player names shortened). Output SVGs go to visualizations/; scripts/passing_svg_to_png.py
turns them into PNGs for the Word file.

Run from the match folder:  python scripts/event_maps.py
"""
import json
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, EVENTS_FILE, HERE, VIS, load_events  # noqa: E402

NOTEBOOK = os.path.join(HERE, '..', 'vs wiseman', 'notebooks', 'numbers.ipynb')
CELLS = [15, 16, 21, 23, 24, 25]
WISEMAN_CSV = 'Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv'


def main():
    ev = load_events()
    os.makedirs(os.path.join(DATA, 'derived'), exist_ok=True)
    ev.drop(columns=['t']).to_csv(os.path.join(DATA, 'derived', 'events_normalised.csv'), index=False)
    os.makedirs(VIS, exist_ok=True)

    nb = json.load(open(NOTEBOOK, encoding='utf-8'))
    ipy = types.ModuleType('IPython')
    disp = types.ModuleType('IPython.display')
    disp.SVG = lambda *a, **k: None
    disp.display = lambda *a, **k: None
    ipy.display = disp
    sys.modules['IPython'], sys.modules['IPython.display'] = ipy, disp

    os.chdir(os.path.join(HERE, 'notebooks'))           # the cells use ../data/ and ../visualizations/
    ns = {}
    for i in CELLS:
        src = ''.join(nb['cells'][i]['source']).replace(WISEMAN_CSV, 'derived/events_normalised.csv')
        if i in (15, 21, 23, 24, 25):
            ns = {}                                       # a fresh namespace per map group (cell 16 reuses cell 15's)
        # the Wiseman notebook ends cell 25 with a check hard-coded to that match (2 offsides + 4 fouls = 6)
        # the shot maps crop to the attacking half; Enfield has shots from further out, so widen the crop to keep the label column in view
        src = src.replace("x_lo, x_hi = (1800, W) if direction == 'right' else (0, 3200)     # crop to the attacking half",
                          "_xs = [v * W for v in half['pitch_x']]\n"
                          "    x_lo, x_hi = ((max(0, min(1800, int(min(_xs)) - 1250)), W) if direction == 'right' "
                          "else (0, min(W, max(3200, int(max(_xs)) + 1250))))")
        src = src.replace('assert len(ev) == 6', 'assert len(ev) == int(ev["event_type"].isin(["Offside", "Foul"]).sum())')
        print(f'--- cell {i}')
        exec(compile(src, f'numbers.ipynb cell {i}', 'exec'), ns)


if __name__ == '__main__':
    main()
