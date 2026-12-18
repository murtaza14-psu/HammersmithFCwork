"""Run the report's chart code with Figure.savefig intercepted and dump what each chart really plots (bars, lines, labels,
image matrices) to chart_data.json, so the notebook can compare the plotted values with the CSV. No picture file is written or changed.

usage:  python capture_charts.py <match folder> <engine folder> <out json>
"""
import json
import os
import runpy
import sys

match, engine, out = sys.argv[1:4]
os.environ['MATCH_DIR'] = match
os.environ['MPLBACKEND'] = 'Agg'
sys.path.insert(0, engine)
import matplotlib
matplotlib.use('Agg')
import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.colors import to_hex

CAPTURED = {}


def fl(v):
    return [float(x) for x in np.asarray(v, dtype=float).ravel()]


def fake_savefig(self, path, *a, **k):
    name = os.path.basename(str(path))
    axes = []
    for ax in self.axes:
        d = {'lines': [], 'bars': [], 'texts': [], 'images': [], 'collections': [], 'xticklabels': [t.get_text() for t in ax.get_xticklabels()],
             'yticklabels': [t.get_text() for t in ax.get_yticklabels()], 'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel()}
        for l in ax.lines:
            d['lines'].append({'x': fl(l.get_xdata()), 'y': fl(l.get_ydata()), 'label': l.get_label(), 'color': to_hex(l.get_color())})
        for p in ax.patches:
            if isinstance(p, Rectangle):
                d['bars'].append({'x': p.get_x(), 'y': p.get_y(), 'w': p.get_width(), 'h': p.get_height(), 'color': to_hex(p.get_facecolor()), 'label': p.get_label()})
        for t in ax.texts:
            d['texts'].append({'s': t.get_text(), 'x': float(t.get_position()[0]), 'y': float(t.get_position()[1])})
        for im in ax.images:
            d['images'].append(np.asarray(im.get_array()).tolist())
        for c in ax.collections:
            item = {'type': type(c).__name__}
            try:
                item['offsets'] = np.asarray(c.get_offsets()).tolist()
            except Exception:
                pass
            if hasattr(c, 'get_segments'):
                item['segments'] = [np.asarray(s).tolist() for s in c.get_segments()]
                item['colors'] = [to_hex(x) for x in c.get_colors()] if len(c.get_colors()) else []
            item['facecolors'] = [to_hex(x) for x in c.get_facecolor()] if len(c.get_facecolor()) else []
            d['collections'].append(item)
        axes.append(d)
    CAPTURED[name] = axes


Figure.savefig = fake_savefig
runpy.run_path(os.path.join(engine, 'charts.py'), run_name='__main__')
json.dump(CAPTURED, open(out, 'w'), default=lambda o: o.item() if hasattr(o, 'item') else str(o))
print('captured', len(CAPTURED), 'charts:', ', '.join(sorted(CAPTURED)))
