"""Pitch maps built from the event log: interceptions, duels, shots, shot heat map, fouls and offsides.

These are the SAME drawing routines as the Wiseman report. Their code lives in engine/event_map_cells/ (cell_15.py ...
cell_25.py, copied unchanged from the Wiseman notebook numbers.ipynb) and is run here on the cleaned event log, so the
maps look exactly as before. Output SVGs go to visualizations/.
"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DERIVED, ENGINE, FIRST_HALF_DIRECTION, VIS, load_events  # noqa: E402

CELLS = [15, 16, 21, 23, 24, 25]
WISEMAN_CSV = 'Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv'

# The shot maps crop to the attacking half and put the labels in a column beside the shots; these changes keep that working
# for shots taken from further out, and for a half without any shots.
FIXES = {
    # an interception logged without a position is counted in the team totals (build_report) but cannot be drawn
    15: [("ints = df[(df['team_name'] == 'Hammersmith FC') & (df['event_type'] == 'Interception')].copy()",
          "ints = df[(df['team_name'] == 'Hammersmith FC') & (df['event_type'] == 'Interception')].copy()\nints = ints.dropna(subset=['pitch_x', 'pitch_y']).copy()")],
    23: [
        ("return 'goal' if row['event_type'] == 'Goal' else row['outcome']",
         "return 'goal' if row['event_type'] == 'Goal' else (row['outcome'] or 'unknown')"),
        ("'off_target': ('Off target', '#dc2626'), 'blocked': ('Blocked', '#e5e7eb')}",
         "'off_target': ('Off target', '#dc2626'), 'blocked': ('Blocked', '#e5e7eb'), 'unknown': ('Result not recorded', '#9ca3af')}"),
        ("    return f'<rect x=\"{x - 50:.1f}\" y=\"{y - 50:.1f}\" width=\"100\" height=\"100\" {common}/>'   # blocked: square",
         "    if k == 'unknown':     # a shot found in only one file, with no result logged: triangle\n"
         "        return f'<polygon points=\"{x:.1f},{y - 70:.1f} {x + 66:.1f},{y + 50:.1f} {x - 66:.1f},{y + 50:.1f}\" {common}/>'\n"
         "    return f'<rect x=\"{x - 50:.1f}\" y=\"{y - 50:.1f}\" width=\"100\" height=\"100\" {common}/>'   # blocked: square"),
        ("    for k in ('goal', 'on_target', 'off_target', 'blocked'):\n        parts.append(marker(x + 70, y, k))",
         "    for k in ('goal', 'on_target', 'off_target', 'blocked') + (('unknown',) if ((shots['outcome'] == '') & (shots['event_type'] == 'Shot')).any() else ()):\n        parts.append(marker(x + 70, y, k))"),
        ("f'{counts[\"off_target\"]} off target, {counts[\"blocked\"]} blocked</text>')",
         "f'{counts[\"off_target\"]} off target, {counts[\"blocked\"]} blocked' + (f', {counts[\"unknown\"]} result not recorded' if counts['unknown'] else '') + '</text>')"),
        ("rank = {'blocked': 0, 'off_target': 1, 'on_target': 2, 'goal': 3}", "rank = {'unknown': 0, 'blocked': 0, 'off_target': 1, 'on_target': 2, 'goal': 3}"),
        ("x_lo, x_hi = (1800, W) if direction == 'right' else (0, 3200)     # crop to the attacking half",
         "_xs = [v * W for v in half['pitch_x']] or [W / 2]\n"
         "    x_lo, x_hi = ((max(0, min(1800, int(min(_xs)) - 1250)), W) if direction == 'right' "
         "else (0, min(W, max(3200, int(max(_xs)) + 1250))))"),
        ("kinds = half.apply(kind, axis=1)", "kinds = half.apply(kind, axis=1) if len(half) else pd.Series([], dtype=object)"),
        ("col_x, anchor = min(x for x, _ in pts) - 300, 'end'", "col_x, anchor = min((x for x, _ in pts), default=W / 2) - 300, 'end'"),
        ("col_x, anchor = max(x for x, _ in pts) + 300, 'start'", "col_x, anchor = max((x for x, _ in pts), default=W / 2) + 300, 'start'"),
    ],
    24: [("heat /= heat.max()", "heat /= (heat.max() or 1)")],
    # the Wiseman notebook ends cell 25 with a check hard-coded to that match (2 offsides + 4 fouls = 6)
    25: [("assert ev['pitch_x'].notna().all() and ev['pitch_y'].notna().all()",
          "ev = ev.dropna(subset=['pitch_x', 'pitch_y']).copy()      # a foul / offside logged without a position is counted in the tables but not drawn"),
         ("assert len(ev) == 6", 'assert len(ev) == int(ev["event_type"].isin(["Offside", "Foul"]).sum())')],
}


def main():
    ev = load_events()
    ev.drop(columns=['t']).to_csv(os.path.join(DERIVED, 'events_normalised.csv'), index=False)
    os.makedirs(VIS, exist_ok=True)

    ipy = types.ModuleType('IPython')
    disp = types.ModuleType('IPython.display')
    disp.SVG = lambda *a, **k: None
    disp.display = lambda *a, **k: None
    ipy.display = disp
    sys.modules['IPython'], sys.modules['IPython.display'] = ipy, disp

    os.chdir(VIS)                       # the cells use ../data/ and ../visualizations/
    ns = {}
    for i in CELLS:
        src = open(os.path.join(ENGINE, 'event_map_cells', f'cell_{i}.py'), encoding='utf-8').read()
        src = src.replace(WISEMAN_CSV, 'derived/events_normalised.csv')
        if FIRST_HALF_DIRECTION == 'right-to-left':      # the cells are written for 1st half -> right, 2nd half -> left
            src = src.replace("'1st half', 'right'", "'1st half', 'LEFT'").replace("'2nd half', 'left'", "'2nd half', 'right'").replace("'LEFT'", "'left'")
            src = src.replace("ints['pitch_x'].where(ints['period'] == '1st half', 1 - ints['pitch_x'])", "ints['pitch_x'].where(ints['period'] == '2nd half', 1 - ints['pitch_x'])")
            src = src.replace('(1st half {n1} attacking &#8594;, 2nd half {n2} attacking &#8592;)', '(1st half {n1} attacking &#8592;, 2nd half {n2} attacking &#8594;)')
        for old, new in FIXES.get(i, []):
            assert old in src, f'cell {i}: expected text not found: {old[:60]}'
            src = src.replace(old, new)
        if i in (15, 21, 23, 24, 25):
            ns = {}                     # a fresh namespace per map group (cell 16 reuses cell 15's)
        print(f'--- cell {i}')
        exec(compile(src, f'cell_{i}.py', 'exec'), ns)


if __name__ == '__main__':
    main()
