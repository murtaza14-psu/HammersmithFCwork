# %% [markdown]
# # Verification of the Hammersmith FC vs Wandsworth match report
#
# **Purpose.** Every number in the PDF report is re-calculated here *from the two raw CSV files only* (the engine that built the
# report is not imported) and compared with the text of the PDF. Any difference is listed as a discrepancy.
#
# * Source of truth: the event CSV and the passing CSV in `data/` (the files with the jersey #13 -> #15 correction).
# * Report under test: `report/Hammersmith_FC_vs_Wandsworth_Match_Report.pdf` (text extracted page by page).
# * Not in the CSVs, so taken from the analyst: Wandsworth's goal (93:28, 2nd half, #7) and the attacking directions
#   (Hammersmith attacked **right to left in the 1st half, left to right in the 2nd half**).
# * Where a figure depends on a definition (possession, windows, key pass ...) the definition printed in the report is used.

# %% setup
import glob, math, os, re, sys, warnings
from pathlib import Path
import numpy as np
import pandas as pd
import fitz                                   # PyMuPDF: reads the PDF text
warnings.filterwarnings('ignore')
pd.set_option('display.width', 220); pd.set_option('display.max_columns', 50); pd.set_option('display.max_rows', 200)

MATCH = Path(os.environ.get('MATCH_DIR') or Path.cwd()).resolve()
if not (MATCH / 'data').exists():                      # notebook lives in <match>/verification
    MATCH = MATCH.parent
EV_FILE = [f for f in glob.glob(str(MATCH / 'data' / '*.csv')) if 'passing' not in f.lower()][0]
PS_FILE = [f for f in glob.glob(str(MATCH / 'data' / '*.csv')) if 'passing' in f.lower()][0]
PDF_FILE = glob.glob(str(MATCH / 'report' / '*_Match_Report.pdf'))[0]
print('events :', os.path.basename(EV_FILE)); print('passing:', os.path.basename(PS_FILE)); print('report :', os.path.basename(PDF_FILE))

H1, H2 = '1st half', '2nd half'
SHORT = {'Sean Foster': 'Sean', 'Charles Frimpong': 'Charles', 'Tom McGivern': 'Tom', 'Angus Lintern': 'Angus', 'Isiah Fraser': 'Isiah',
         'James Tullet': 'James', 'Charlie Joyce': 'Charlie', 'Stavros Akriviadis': 'Stavros', 'Sam Pilkington': 'Sam',
         'Nick Wharton': 'Nick', 'Oscar Kofi': 'Oscar K', 'Dan Taylor': 'Dan', 'Sami Omaar': 'Sami'}
sh = lambda n: SHORT.get(n, n)
# attacking direction (analyst's statement): 1st half right -> left, 2nd half left -> right
ATTACK_RIGHT = {H1: False, H2: True}
def attack_x(period, x):  return x if ATTACK_RIGHT[period] else 1 - x          # 0 = own goal line, 1 = opposition goal line
def attack_y(period, y):  return y if ATTACK_RIGHT[period] else 1 - y          # 0 = Hammersmith's left touchline
def third(ax):   return 'Own third' if ax < 1/3 else 'Middle third' if ax < 2/3 else 'Attacking third'
def channel(ay): return 'Left' if ay < 1/3 else 'Centre' if ay < 2/3 else 'Right'
def rnd(x):      return int(math.floor(x + 0.5 + 1e-9))                          # round half up, as a person would
def pct(a, b):   return f'{rnd(100 * a / b)}%' if b else '-'
def clock(s):    return f'{int(s) // 60}:{int(s) % 60:02d}'
def dash(n):     return str(n) if n else '-'

ev = pd.read_csv(EV_FILE, dtype=str, keep_default_na=False)
ps = pd.read_csv(PS_FILE, dtype=str, keep_default_na=False)
ev['_row'] = np.arange(len(ev))
ev['t'] = ev.match_minute.astype(int) * 60 + ev.match_second.astype(int)
ev['px'] = pd.to_numeric(ev.pitch_x, errors='coerce'); ev['py'] = pd.to_numeric(ev.pitch_y, errors='coerce')
ev['pl'] = ev.player_name.map(sh)
ps['_row'] = np.arange(len(ps))
ps['px'] = pd.to_numeric(ps.pitch_x, errors='coerce'); ps['py'] = pd.to_numeric(ps.pitch_y, errors='coerce')
ps['pl'] = ps.player_name.map(sh)
print(len(ev), 'event rows,', len(ps), 'passing rows')

# %% pdf helpers
doc = fitz.open(PDF_FILE)
def norm(s): return re.sub(r'\s+', ' ', str(s).replace('–', '-').replace('−', '-').replace(' ', ' ')).strip()
LINES = [(pg, norm(l)) for pg, p in enumerate(doc, 1) for l in p.get_text().split('\n') if norm(l)]
TXT = [l for _, l in LINES]
print('PDF pages:', len(doc), '| text lines:', len(TXT))

def at(anchor, start=0, nth=0, exact=True):
    """index of the nth line (from `start`) equal to / starting with `anchor`"""
    n = -1
    for i in range(start, len(TXT)):
        if (TXT[i] == anchor) if exact else TXT[i].startswith(anchor):
            n += 1
            if n == nth: return i
    raise KeyError(f'not found in PDF: {anchor!r} (after line {start})')

def row(label, k, after=None, nth=0, exact=True, skip=0, after_nth=0):
    """the k cells that follow a row label in the PDF text (a table row), searched after the heading `after`"""
    s = at(after, 0, after_nth) if after else 0
    i = at(label, s, nth, exact)
    return TXT[i + 1 + skip:i + 1 + skip + k]

RES = []
def chk(cat, item, rep, calc):
    rep, calc = (norm(x) if not isinstance(x, list) else [norm(y) for y in x] for x in (rep, calc))
    ok = rep == calc
    RES.append(dict(category=cat, item=item, report=rep, csv=calc, ok=ok))
    if not ok: print(f'  DISCREPANCY [{cat}] {item}: report={rep!r}  csv={calc!r}')
    return ok

def summary():
    r = pd.DataFrame(RES)
    s = r.groupby('category', sort=False).agg(checks=('ok', 'size'), matched=('ok', 'sum'))
    s['discrepancies'] = s.checks - s.matched
    s.loc['TOTAL'] = s.sum()
    return s, r

# %% [markdown]
# ## 0. Input sanity (the CSVs themselves)

# %% input checks
print('teams in event log   :', sorted(ev.team_name.unique()), '| periods:', sorted(ev.period.unique()))
print('event types          :', ev.event_type.value_counts().to_dict())
jer = pd.concat([ev[ev.jersey_number != ''][['player_name', 'jersey_number']],
                 ps[ps.jersey_number != ''][['player_name', 'jersey_number']],
                 ps[ps.receiver_jersey != ''][['receiver_name', 'receiver_jersey']].set_axis(['player_name', 'jersey_number'], axis=1)]).drop_duplicates()
print(jer.sort_values('jersey_number', key=lambda s: s.astype(int)).to_string(index=False))
assert jer.player_name.is_unique, 'a player has two different jersey numbers'
assert jer.jersey_number.is_unique, 'two players share a jersey number'
assert '13' not in set(jer.jersey_number), 'jersey 13 still present'
assert jer.set_index('player_name').jersey_number['Sami Omaar'] == '15'
JERSEY = {sh(n): int(j) for n, j in zip(jer.player_name, jer.jersey_number)}
print('OK: one jersey per player, none shared, no #13 left, Sami Omaar = #15 in both files')
shots_x = ev[ev.event_type.isin(['Shot', 'Goal'])].groupby('period').px.mean()
print('mean x of Hammersmith shots  1st half %.2f (left goal)  2nd half %.2f (right goal)  -> consistent with 1st half right-to-left' % (shots_x[H1], shots_x[H2]))

# %% [markdown]
# ## 1. Cover: score and goals

# %% cover
cat = 'Cover / goals'
goals = ev[ev.event_type == 'Goal'].sort_values('t')
GF = len(goals); GA = 1                                 # Wandsworth's goal is entered by the analyst (not in the CSVs)
chk(cat, 'score', row('M A T C H R E P O R T', 1), [f'{GF} - {GA}'])
cover = [l for l in TXT[:14]]
for r in goals.itertuples():
    a = f' (assist: {sh(r.assist_name)})' if r.assist_name else ''
    chk(cat, f'goal {clock(r.t)}', f"{r.t // 60}' {r.pl}{a}" in cover, True)
chk(cat, 'goal against listed', "93' Wandsworth #7 (goal against)" in cover, True)
print(goals[['match_minute', 'match_second', 'period', 'player_name', 'assist_name', 'goal_type']].to_string(index=False))

# %% [markdown]
# ## 2. Shots and goals (event log)

# %% shots
cat = 'Shots & goals'
shots = ev[ev.event_type.isin(['Shot', 'Goal'])].copy()
shots['res'] = np.where(shots.event_type == 'Goal', 'goal', shots.outcome)
PART = {'Total': shots, H1: shots[shots.period == H1], H2: shots[shots.period == H2]}
def sc(d):
    return dict(n=len(d), on=int(d.res.isin(['on_target', 'goal']).sum()), goal=int((d.res == 'goal').sum()), saved=int((d.res == 'on_target').sum()),
                wide=int((d.res == 'off_target').sum()), blocked=int((d.res == 'blocked').sum()))
SC = {k: sc(v) for k, v in PART.items()}
print(pd.DataFrame(SC).T)
KEYS = ['Total', H1, H2]
trip = lambda f: [f(k) for k in KEYS]
chk(cat, 'Goals (team stats)', row('Goals', 3, after='General'), trip(lambda k: str(SC[k]['goal'])))
chk(cat, 'Shots / on target incl. goals', row('Shots / on target (incl. goals)', 3), trip(lambda k: f"{SC[k]['n']}/{SC[k]['on']} {pct(SC[k]['on'], SC[k]['n'])}"))
chk(cat, 'Saved / wide / blocked', row('Saved / wide / blocked', 3), trip(lambda k: f"{SC[k]['saved']}/{SC[k]['wide']}/{SC[k]['blocked']}"))
chk(cat, 'Shot conversion', row('Shot conversion', 3, exact=False, skip=0), trip(lambda k: pct(SC[k]['goal'], SC[k]['n'])))
chk(cat, 'Goals (overview)', row('Goals', 3, after='Overview'), trip(lambda k: str(SC[k]['goal'])))
chk(cat, 'Shots / on / off / blocked (overview)', row('Shots / on target / off target / blocked', 3), trip(lambda k: f"{SC[k]['n']}/{SC[k]['on']}/{SC[k]['wide']}/{SC[k]['blocked']}"))
t = SC['Total']
i = at('Goals', at('Blocked', at('On target')))
chk(cat, 'Shots tile row', TXT[i + 1:i + 7],
    [str(t['n']), f"{t['on']} {pct(t['on'], t['n'])}", f"{t['saved']} {pct(t['saved'], t['n'])}", f"{t['wide']} {pct(t['wide'], t['n'])}", f"{t['blocked']} {pct(t['blocked'], t['n'])}", str(t['goal'])])

# shots by player table
rows_ = []
for name, g in shots.groupby('pl'):
    rows_.append((JERSEY[name], name, len(g), int(g.res.isin(['on_target', 'goal']).sum()), int((g.res == 'goal').sum())))
rows_.sort(key=lambda r: (-r[2], -r[3], r[0]))                      # report order: shots, then on target
anchor = at('On target, %')
for j, name, n, on, gl in rows_:
    i = at(name, anchor)
    chk(cat, f'Shots by player: {name}', TXT[i + 1:i + 5], [str(n), str(on), dash(gl), pct(on, n)])

# shot list (every shot and goal, time order; two shots at the same second may appear in either order)
shot_list = shots.sort_values(['period', 't', 'pl']).reset_index(drop=True)
WORD = {'goal': 'Goal', 'on_target': 'On target (saved)', 'off_target': 'Wide / off target', 'blocked': 'Blocked'}
j = at('Key pass from')
SHOT_ROWS_PDF = []
for n, r in enumerate(shot_list.itertuples(), 1):
    SHOT_ROWS_PDF.append(TXT[j + 1:j + 7]); j += 6
rep_sorted = sorted(SHOT_ROWS_PDF, key=lambda c: (int(c[0])))
for n, (r, cells) in enumerate(zip(shot_list.itertuples(), SHOT_ROWS_PDF), 1):
    exp = [str(n), clock(r.t), r.period[:3], r.pl, WORD[r.res]]
    chk(cat, f'Shot list #{n} {clock(r.t)} {r.pl}', cells[:5], exp)
print('shots listed:', len(shot_list))
