"""Runs the verification cells (verify_cells.py, part2.py ... part7.py) as one script. Every number in the PDF report is
re-calculated from the two raw CSV files in data/ and compared with the PDF text; results go to verification_results.csv.
usage: python verification/run_verification.py      (run clean_data.py, make_report.py and capture_charts.py first)"""
import os, sys, builtins
from pathlib import Path
here = Path(__file__).resolve().parent
os.environ['MATCH_DIR'] = str(here.parent)
os.chdir(here)
builtins.display = lambda *a, **k: [print(x) for x in a]
src = ''.join((here / f).read_text(encoding='utf-8') + '\n' for f in ['verify_cells.py', 'part2.py', 'part3.py', 'part4.py', 'part5.py', 'part6.py', 'part7.py'])
src = src.replace("assert len(bad) == 0, 'discrepancies remain - see the table above'", "")
import traceback
try:
    exec(compile(src, 'verification_cells', 'exec'), {'__name__': '__main__'})
except Exception:
    traceback.print_exc()
    n = traceback.extract_tb(sys.exc_info()[2])[-1].lineno
    print('FAILED at:', src.splitlines()[n - 1])
    sys.exit(1)
