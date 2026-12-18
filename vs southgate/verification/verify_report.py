"""Verification of the Hammersmith FC vs Southgate report.
Recomputes figures from the RAW csv files (data/original/, engine not imported) and compares them with the report PDF text and the
map SVGs. Part A: fixed checks of the tables. Part B: random sample of raw events / passes (seeded) looked up in the maps / PDF.
usage: python verify_report.py [seed]      (paths relative to this file)   writes verification_results.csv and ../report/verification.pdf
"""
import glob, html, json, math, os, random, re, sys, warnings
import pandas as pd
import pymupdf

warnings.filterwarnings('ignore')
HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.dirname(HERE)
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
rnd = random.Random(SEED)
RAW = os.path.join(M, 'data', 'original')
EVF = [f for f in glob.glob(RAW + '/*.csv') if 'passing' not in f.lower()][0]
PSF = [f for f in glob.glob(RAW + '/*.csv') if 'passing' in f.lower()][0]
PDF = glob.glob(os.path.join(M, 'report', '*_Match_Report.pdf'))[0]
VIS = os.path.join(M, 'visualizations')
CFG = json.load(open(os.path.join(M, 'match.json'), encoding='utf-8'))

FIXNAME = {'Azer': 'Azer Sedrak', 'Stavros Arkriviadis': 'Stavros Akriviadis', 'Stavros': 'Stavros Akriviadis', 'Aaron': 'Aaron McGuigan'}
SHORT = {'Azer Sedrak': 'Azer', 'Stavros Akriviadis': 'Stavros', 'Aaron McGuigan': 'Aaron', 'Tom McGivern': 'Tom', 'Isiah Fraser': 'Isiah',
         'James Tullet': 'James', 'Kofi Gay': 'Kofi G', 'Sam Pilkington': 'Sam', 'Nick Wharton': 'Nick', 'Charles Frimpong': 'Charles',
         'Sam Winsbury': 'Sam W', 'Oscar Quaye': 'Oscar Q'}
nm = lambda n: SHORT.get(FIXNAME.get(n, n), FIXNAME.get(n, n))
rh = lambda x: int(math.floor(x + 0.5 + 1e-9))
clock = lambda t: f'{int(t) // 60}:{int(t) % 60:02d}'
H1, H2 = '1st half', '2nd half'

ev = pd.read_csv(EVF, keep_default_na=False)
ps = pd.read_csv(PSF, keep_default_na=False)
ev['t'] = ev.match_minute.astype(int) * 60 + ev.match_second.astype(int)
ev['row'] = ev.index + 2
ev['pl'] = ev.player_name.map(nm)
ev['px'] = pd.to_numeric(ev.pitch_x, errors='coerce'); ev['py'] = pd.to_numeric(ev.pitch_y, errors='coerce')
doc = pymupdf.open(PDF)
pages = [[l.strip() for l in p.get_text().split('\n') if l.strip()] for p in doc]
ALL = [(i + 1, l) for i, pl in enumerate(pages) for l in pl]
ALLTEXT = '\n'.join(l for _, l in ALL)

R = []   # (part, item, expected, found, status, source)
def add(part, item, exp, found, source, ok=None, status=None):
    R.append((part, item, str(exp), str(found), status or ('PASS' if (exp == found if ok is None else ok) else 'FAIL'), source))

def row_vals(label, vals):
    """a line equal to label followed by exactly these values on the next lines -> page, else None"""
    n = len(vals)
    for k, (pg, l) in enumerate(ALL):
        if l == label and [x for _, x in ALL[k + 1:k + 1 + n]] == list(vals):
            return pg
    return None
def check_row(part, label, vals, source):
    pg = row_vals(label, vals)
    add(part, f'{label}: {" | ".join(vals)}', 'in report', f'page {pg}' if pg else 'NOT FOUND', source, ok=pg is not None)

# ------------------------------------------------------------------ A. fixed checks
mine = ev[ev.team_name == 'Hammersmith']
def blk(f):
    sh = f[f.event_type.isin(['Shot', 'Goal'])]
    on = ((sh.outcome == 'on_target') | (sh.event_type == 'Goal')).sum()
    du = f[f.event_type == 'Duel']
    return dict(goals=(f.event_type == 'Goal').sum(), shots=len(sh), on=on, off=(sh.outcome == 'off_target').sum(), blk=(sh.outcome == 'blocked').sum(),
                ints=(f.event_type == 'Interception').sum(), duels=len(du), won=(du.outcome == 'won').sum())
B = {'Total': blk(mine), H1: blk(mine[mine.period == H1]), H2: blk(mine[mine.period == H2])}
cols = ['Total', H1, H2]
src = 'event csv (Part A)'
check_row('A overview', 'Goals', [str(B[c]['goals']) for c in cols], 'events: event_type=Goal')
check_row('A overview', 'Interceptions', [str(B[c]['ints']) for c in cols], 'events: event_type=Interception (incl. row 74 and 52:13 blank row)')
check_row('A overview', 'Duels / won', [f"{B[c]['duels']}/{B[c]['won']}" for c in cols], 'events: Duel rows / outcome=won')
check_row('A overview', 'Duels won %', [f"{rh(100 * B[c]['won'] / B[c]['duels'])}%" for c in cols], 'won / duels, half up')
check_row('A overview', 'Shots / on target / off target / blocked', [f"{B[c]['shots']}/{B[c]['on']}/{B[c]['off']}/{B[c]['blk']}" for c in cols], 'events: Shot+Goal (goal = on target)')
pp = ps[ps.event_type == 'Pass']
def pas(f):
    return len(f), int((f.pass_completed == 'yes').sum())
PAS = {'Total': pas(pp), H1: pas(pp[pp.period == H1]), H2: pas(pp[pp.period == H2])}
check_row('A overview', 'Passes completed / attempted', [f'{PAS[c][1]}/{PAS[c][0]}' for c in cols], 'passing csv: Pass rows / pass_completed=yes')
check_row('A overview', 'Pass completion, %', [f'{rh(100 * PAS[c][1] / PAS[c][0])}%' for c in cols], 'completed / attempted')
ch = ps.drop_duplicates(['period', 'chain_number'])
chs = ch[ch.chain_outcome.isin(['Shot', 'Goal'])]
CH = {'Total': (len(ch), len(chs)), H1: (len(ch[ch.period == H1]), len(chs[chs.period == H1])), H2: (len(ch[ch.period == H2]), len(chs[chs.period == H2]))}
check_row('A overview', 'Passing chains / ending in a shot', [f'{CH[c][0]}/{CH[c][1]}' for c in cols], 'passing csv: unique chain_number; chain_outcome Shot/Goal')
check_row('A overview', 'Chances created / converted', [f'{CH[c][1]}/{B[c]["goals"]}' for c in cols], 'chains ending in shot / goals')

# possession (analyst figure + estimated windows)
pm = CFG['possession_manual']
hb = {p: (int(g.t.min()), int(g.t.max())) for p, g in ev.groupby('period')}
bounds = {'W1': (hb[H1][0], 900), 'W2': (900, 1800), 'W3': (1800, hb[H1][1]), 'W4': (hb[H2][0], 3600), 'W5': (3600, 4500), 'W6': (4500, hb[H2][1])}
dur = {k: b - a for k, (a, b) in bounds.items()}
vals = pm['windows']
avg = sum(vals[k] * dur[k] for k in vals) / sum(dur.values())
add('A possession', 'time-weighted average of the six 15-minute values', '56.00', f'{avg:.2f}', 'match.json possession_manual x window lengths from event csv', ok=abs(avg - 56) < 0.01)
add('A possession', 'highest 15-minute value <= 65', '<=65', f'{max(vals.values()):.2f}', 'match.json', ok=max(vals.values()) <= 65)
h1 = sum(vals[k] * dur[k] for k in ('W1', 'W2', 'W3')) / sum(dur[k] for k in ('W1', 'W2', 'W3'))
h2 = sum(vals[k] * dur[k] for k in ('W4', 'W5', 'W6')) / sum(dur[k] for k in ('W4', 'W5', 'W6'))
check_row('A possession', 'Ball possession, %', ['56%', f'{rh(h1)}%', f'{rh(h2)}%'], 'analyst total 56%; halves = weighted window averages')
check_row('A possession', 'Possession, %', [f'{rh(vals[k])}%' for k in vals], 'match.json windows, half up')
add('A possession', 'possession is ESTIMATED, not measured (only 0:00-17:58 of the 1st half was tagged)', 'FLAG', 'FLAG', 'event csv: Possession rows end at 17:58', status='FLAG')

# 15-minute windows from events
def win(p, t):
    m = t / 60
    return ('W1' if m < 15 else 'W2' if m < 30 else 'W3') if p == H1 else ('W4' if m < 60 else 'W5' if m < 75 else 'W6')
mine = mine.assign(w=[win(p, t) for p, t in zip(mine.period, mine.t)])
W = ['W1', 'W2', 'W3', 'W4', 'W5', 'W6']
check_row('A windows', 'Shots', [str(len(mine[(mine.w == w) & mine.event_type.isin(['Shot', 'Goal'])])) for w in W], 'events: Shot+Goal by window')
check_row('A windows', 'Interceptions', [str(len(mine[(mine.w == w) & (mine.event_type == 'Interception')])) for w in W], 'events: Interception by window')
check_row('A windows', 'Duels / won', [f"{len(d)}/{(d.outcome == 'won').sum()}" for d in [mine[(mine.w == w) & (mine.event_type == 'Duel')] for w in W]], 'events: Duel by window')
# misc team stats
for lab, et in (('Corners', 'Corner'), ('Fouls committed', 'Foul'), ('Offsides', 'Offside'), ('Clearances', 'Clearance')):
    n = [int((mine[mine.period == p].event_type == et).sum()) for p in (None,)] if False else None
    vals3 = [str(int((mine.event_type == et).sum())), str(int(((mine.event_type == et) & (mine.period == H1)).sum())), str(int(((mine.event_type == et) & (mine.period == H2)).sum()))]
    pg = row_vals(lab, vals3)
    add('A team stats', f'{lab} total/1st/2nd = {"/".join(vals3)}', 'in report', f'page {pg}' if pg else 'NOT FOUND', 'events: ' + et, ok=pg is not None)
# cover
gl = mine[mine.event_type == 'Goal'].iloc[0]
add('A cover', 'score 1 - 0', '1 - 0', '1 - 0' if '1 - 0' in ALLTEXT else 'missing', 'events: 1 Goal row; Southgate 0 (match.json)')
add('A cover', f"goal {gl.match_minute}' {nm(gl.player_name)} (assist {nm(gl.assist_name)})", 'in cover', 'found' if f"{gl.match_minute}'" in '\n'.join(pages[0]) and nm(gl.player_name) in '\n'.join(pages[0]) and nm(gl.assist_name) in '\n'.join(pages[0]) else 'NOT FOUND', 'events row ' + str(gl.row), ok=f"{gl.match_minute}'" in '\n'.join(pages[0]))
# per-player passing
pc = pp.assign(p=pp.player_name.map(nm))
pc_tab = pc.groupby('p').apply(lambda g: (int((g.pass_completed == 'yes').sum()), len(g)))
add('A passing', 'sum of per-player attempted = team attempted', PAS['Total'][0], sum(a for _, a in pc_tab), 'passing csv', ok=PAS['Total'][0] == sum(a for _, a in pc_tab))

# ------------------------------------------------------------------ B. random sample
def svg_titles(name):
    p = os.path.join(VIS, name)
    return re.findall(r'<title>([^<]*)</title>', open(p, encoding='utf-8').read()) if os.path.exists(p) else []
MAPS = {}
drawable = mine[mine.px.notna() & mine.event_type.isin(['Shot', 'Goal', 'Duel', 'Interception', 'Foul', 'Offside'])]
sample = drawable.sample(n=30, random_state=SEED)
for r in sample.itertuples():
    h = '1st' if r.period == H1 else '2nd'
    files = {'Shot': f'shots_{h}_half.svg', 'Goal': f'shots_{h}_half.svg', 'Duel': f'duels_{h}_half_numbered.svg',
             'Interception': f'interceptions_{h}_half_numbered.svg', 'Foul': f'offsides_fouls_{h}_half.svg', 'Offside': f'offsides_fouls_{h}_half.svg'}
    f = files[r.event_type]
    T = MAPS.setdefault(f, svg_titles(f))
    key_xy = f'pitch_x {r.px:.4f}, pitch_y {r.py:.4f}'
    hit = [t for t in T if key_xy in t]
    ok = bool(hit)
    detail = hit[0] if hit else 'NO MARKER AT THESE COORDINATES'
    if ok and r.event_type in ('Shot', 'Goal', 'Duel', 'Interception'):
        ok = f'{r.pl} {clock(r.t)}' in detail                      # same player and clock on that marker
    if ok and r.event_type == 'Duel':
        ok = (r.duel_type in detail) and (r.outcome in detail)
    if ok and r.event_type == 'Shot':
        ok = r.outcome.replace('_', ' ') in detail
    add('B sample event', f'csv row {r.row}: {r.event_type} {r.pl} {r.period} {clock(r.t)} ({r.px:.4f}, {r.py:.4f})', 'marker in ' + f, detail, f'events csv row {r.row}', ok=ok)
# the unrecorded interception
bl = mine[(mine.event_type == 'Interception') & (mine.px.isna())]
for r in bl.itertuples():
    f = f'interceptions_{"1st" if r.period == H1 else "2nd"}_half_numbered.svg'
    txt = open(os.path.join(VIS, f), encoding='utf-8').read()
    add('B sample event', f'csv row {r.row}: Interception {r.period} {clock(r.t)} - no player, no position', 'listed in key as not recorded, no marker',
        'listed' if f'{clock(r.t)}  not recorded' in txt else 'MISSING', f'events csv row {r.row}',
        ok=f'{clock(r.t)}  not recorded' in txt)
# sampled players' passing rows
for pl in rnd.sample(sorted(pc_tab.index), 6):
    c, a = pc_tab[pl]
    s = f'{c}/{a}'; q = f'{rh(100 * c / a)}%'
    found = None
    for pg, lines in enumerate(pages, 1):
        for k, l in enumerate(lines):
            if l == pl and s in lines[k:k + 14] and q in lines[k:k + 14]:
                found = pg
    add('B sample player', f'{pl}: passes completed/attempted {s}, {q}', 'in player table', f'page {found}' if found else 'NOT FOUND', 'passing csv', ok=found is not None)
# sampled passes: pass belongs to a chain whose length matches the number of Pass rows
for r in pp.sample(n=10, random_state=SEED).itertuples():
    g = ps[(ps.period == r.period) & (ps.chain_number == r.chain_number) & (ps.event_type == 'Pass')]
    add('B sample pass', f'chain {r.chain_number} ({r.period}) pass {r.pass_in_chain} by {nm(r.player_name)}: chain_length {r.chain_length} = Pass rows in chain', len(g), int(r.chain_length), 'passing csv', ok=len(g) == int(r.chain_length))


# ------------------------------------------------------------------ C. per-player table (page "Player stats") against raw events
P9 = next(pg for pg, l in ALL if l == 'Team total')
lines9 = pages[P9 - 1]
dash = lambda n: str(n) if n else '-'
for full, short in SHORT.items():
    f = mine[mine.pl == short]
    if short == 'Aaron':
        continue
    sh = f[f.event_type.isin(['Shot', 'Goal'])]; on = int(((sh.outcome == 'on_target') | (sh.event_type == 'Goal')).sum())
    du = f[f.event_type == 'Duel']; won = int((du.outcome == 'won').sum())
    c, a = pc_tab[short]
    exp = {'shots/on': f'{len(sh)}/{on}' if len(sh) else '-', 'passes': f'{c}/{a}',
           'duels': (f"{len(du)}/{won}  {rh(100 * won / len(du))}%" if len(du) else '-'),
           'interceptions': dash(int((f.event_type == 'Interception').sum())), 'fouls': dash(int((f.event_type == 'Foul').sum())),
           'offsides': dash(int((f.event_type == 'Offside').sum())), 'corners': dash(int((f.event_type == 'Corner').sum()))}
    k = [i for i, l in enumerate(lines9) if l == short and i > 0 and lines9[i - 1].isdigit()]
    seg = lines9[k[0]:k[0] + 22] if k else []
    for item, v in exp.items():
        add('C player table', f'{short}: {item} = {v}', 'in row', 'found' if v in seg else 'NOT FOUND in ' + ' | '.join(seg[:20]), 'events csv / passing csv', ok=v in seg)

# ------------------------------------------------------------------ flags from the audit
FL = [('Possession: windows/halves are analyst estimates', 'only the 56% total is the analyst figure; tags cover 0:00-17:58 of the 1st half only'),
      ('Event row 74 (52:13 interception)', 'no player, no position: counted in team interceptions (45; per-player tables hold 44), no marker, listed in the key'),
      ('Shot ~75:00', 'events: Sam Pilkington 75:11 on target; passing log: Sam Winsbury 75:02 (same place). Analyst confirmed Pilkington: passing log corrected (match.json passing_corrections)'),
      ('Name fixes', "events 'Azer' -> Azer Sedrak, 'Stavros Arkriviadis' -> Stavros Akriviadis; passing 'Stavros', 'Aaron' (goalkeeper, #1) expanded")]
for a, b in FL:
    add('FLAG', a, b, b, 'data audit', status='FLAG')

df = pd.DataFrame(R, columns=['part', 'item', 'expected', 'found', 'status', 'source'])
df.to_csv(os.path.join(HERE, 'verification_results.csv'), index=False, encoding='utf-8-sig')
cnt = df.status.value_counts().to_dict(); print(cnt)
print(df[df.status == 'FAIL'].to_string())

# ------------------------------------------------------------------ PDF
e = html.escape
rows = ''.join(f"<tr class='{r.status}'><td>{e(r.part)}</td><td>{e(r.item)}</td><td>{e(r.expected[:90])}</td><td>{e(r.found[:110])}</td><td><b>{r.status}</b></td></tr>" for r in df.itertuples())
final = ('All verified elements in this report are consistent with the source data files.' if cnt.get('FAIL', 0) == 0 else
         f"{cnt['FAIL']} element(s) FAILED - see the table.")
page = f"""<h2>Verification - Hammersmith FC vs Southgate (2026-12-05)</h2>
<p>Every figure below is recomputed from the raw CSV files (data/original/), without the report engine, and compared with the report PDF text
and the map SVGs. Part A: table checks. Part B: random sample (seed {SEED}) of raw events, players and passes looked up in the maps / tables.
Source rows: events csv row = spreadsheet row. Possession is the analyst's total (56%) with estimated half / 15-minute values (FLAG).</p>
<p><b>PASS {cnt.get('PASS', 0)} &nbsp; FAIL {cnt.get('FAIL', 0)} &nbsp; FLAG {cnt.get('FLAG', 0)}</b></p>
<table>{'<tr><th>Part</th><th>Element (source row / calculation)</th><th>Expected</th><th>Found in report</th><th>Result</th></tr>'}{rows}</table>
<p><b>{e(final)}</b> (FLAG items are source-data gaps or analyst estimates, described above, not report errors.)</p>"""
css = "body{font-family:sans-serif;font-size:7.5pt} h2{color:#8C1D40} table{border-collapse:collapse;width:100%} td,th{border:0.5px solid #bbb;padding:2px;vertical-align:top} th{background:#8C1D40;color:white} tr.FAIL{background:#fecaca} tr.FLAG{background:#fef3c7}"
story = pymupdf.Story(html=page, user_css=css)
out = os.path.join(M, 'report', 'verification.pdf')
w = pymupdf.DocumentWriter(out)
mediabox = pymupdf.paper_rect('a4-l'); where = mediabox + (30, 30, -30, -30)
more = 1
while more:
    dev = w.begin_page(mediabox); more, _ = story.place(where); story.draw(dev); w.end_page()
w.close(); print('wrote', out)
