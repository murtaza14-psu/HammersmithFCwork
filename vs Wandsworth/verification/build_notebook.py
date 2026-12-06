"""Assemble verify_report.ipynb from the cell files and execute it (python build_notebook.py)."""
import re, sys
from pathlib import Path
import nbformat
from nbformat.v4 import new_notebook, new_code_cell, new_markdown_cell
from nbconvert.preprocessors import ExecutePreprocessor

here = Path(__file__).resolve().parent
src = ''.join((here / f).read_text(encoding='utf-8') for f in ['verify_cells.py', 'part2.py', 'part3.py', 'part4.py', 'part5.py', 'part6.py', 'part7.py'])
cells, cur, kind = [], [], None
def flush():
    global cur, kind
    text = '\n'.join(cur).strip('\n')
    if text.strip():
        if kind == 'md':
            cells.append(new_markdown_cell('\n'.join(l[2:] if l.startswith('# ') else l.lstrip('#') for l in text.split('\n'))))
        else:
            cells.append(new_code_cell(text))
    cur = []
for line in src.split('\n'):
    m = re.match(r'# %%( \[markdown\])?', line)
    if m:
        flush(); kind = 'md' if m.group(1) else 'code'; continue
    cur.append(line)
flush()
nb = new_notebook(cells=cells, metadata={'kernelspec': {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}})
out = here / 'verify_report.ipynb'
ExecutePreprocessor(timeout=600, kernel_name='python3').preprocess(nb, {'metadata': {'path': str(here)}})
nbformat.write(nb, out)
print('written', out, len(cells), 'cells')
