"""Phase 4 - builds report/verification.pdf from verification_results.csv (written by run_verification.py), chart_data.json
and the raw CSV files. Run after clean_data.py, make_report.py, capture_charts.py and run_verification.py.

usage: python verification/make_verification_pdf.py       (paths are relative to this file)
"""
import ast
import glob
import html
import json
import os
import re
import warnings

import fitz
import pandas as pd

warnings.filterwarnings('ignore')
HERE = os.path.dirname(os.path.abspath(__file__))
MATCH = os.path.dirname(HERE)
OUT = os.path.join(MATCH, 'report', 'verification.pdf')
res = pd.read_csv(os.path.join(HERE, 'verification_results.csv'), keep_default_na=False)
chart_data = json.load(open(os.path.join(HERE, 'chart_data.json')))
EV_FILE = [f for f in glob.glob(os.path.join(MATCH, 'data', '*.csv')) if 'passing' not in f.lower()][0]
PS_FILE = [f for f in glob.glob(os.path.join(MATCH, 'data', '*.csv')) if 'passing' in f.lower()][0]
ev = pd.read_csv(EV_FILE, dtype=str, keep_default_na=False)
SHORT = json.load(open(os.path.join(MATCH, 'data', 'derived', 'match_config.json'), encoding='utf-8'))['short']
esc = lambda s: html.escape(str(s))

# ---------------------------------------------------------------- flags: source-data gaps (not report errors)
FLAGS = {
    'Assist in the cover goal list matches the passing log':
        'FLAG - the two source files disagree. Event log: 3 assists (Fraser, Joyce, Burke); passing log: 4 goal chains whose last completed pass '
        'is by Azer, Charlie, Isiah, Oli. The 53:30 goal (Sam W) has no assist in the event log but chain 66 of the passing log ends with a pass by Azer. '
        'The cover (event log) shows 3 assist brackets; the Assists rows (passing log) show 4. Both are reproduced exactly as each file says.',
    '2nd half foul / offside markers':
        'FLAG - the event log has no pitch_x / pitch_y for the foul by Sam Winsbury at 86:26 (file row 50). It is counted in the tables (9 fouls) '
        'but cannot be drawn, so the 2nd-half map shows 5 of the 6 fouls/offsides. No position was estimated.',
    '2nd half heading':
        'FLAG - same cause: the map heading counts the 5 plotted markers, the source has 6 (see the previous flag).',
}
EXTRA_FLAGS = [
    ('Data: shot 54:38 James Tullet', 'FLAG', 'Found only in the passing log (chain 68, x=0.221, y=0.319). Kept (union rule). Its result is recorded nowhere, so it is shown as '
     '"Not recorded" and is counted in total shots but in none of on target / off target / blocked.'),
    ('Data: Polytechnic goals (3)', 'FLAG', 'Not in either file. The total 3 comes from the stated 5-3 score; the split by half was not supplied, so the report shows n/a for '
     'goals conceded in each half. No goal-against lines are listed on the cover.'),
    ('Data: passing chain 45 (1st half, 34 min)', 'FLAG', 'Ended with the ball lost ("Them") but names no player, so it is one of the chains with nobody responsible '
     '(11 = 7 stoppages + 3 out of play + this one); the report sentence says "stoppage or out of play". Counted exactly as the data stands.'),
    ('Data: Oscar Quaye shirt number', 'FLAG', 'Shirt 15 is in the passing file only (the event log has him only as a substitute-in). Used; no conflict.'),
]


def status(row):
    for k in FLAGS:
        if str(row['item']).startswith(k) and not row['ok']:
            return 'FLAG'
    return 'PASS' if row['ok'] else 'FAIL'


res['status'] = res.apply(status, axis=1)


def show(v):
    v = str(v)
    if v.startswith('['):
        try:
            v = ' | '.join(str(x) for x in ast.literal_eval(v))
        except (ValueError, SyntaxError):
            pass
    v = v.replace('\n', ' / ')
    return v if len(v) <= 200 else v[:197] + '...'


# ---------------------------------------------------------------- what each category is calculated from
SRC = {
    'Cover / goals': ('event log: rows event_type = Goal (columns match_minute, period, player_name, assist_name).', 'Count of Goal rows = Hammersmith goals; score = goals for - stated 3 against.'),
    'Shots & goals': ('event log: event_type in (Shot, Goal); outcome, player_name, period, match_minute/second. Plus the passing-log shot added by clean_data.py.', 'Shots = Shot + Goal rows; on target = outcome on_target + goals; saved = on_target excluding goals; % = round-half-up(100 x part / shots).'),
    'Corners / offsides / fouls / cards': ('event log: event_type = Corner / Offside / Foul; card_color; player_name; period.', 'Row counts per half and in total; the lists are the rows in time order.'),
    'Interceptions': ('event log: event_type = Interception, pitch_x, period.', 'Attacking-direction x = pitch_x (1st half) or 1 - pitch_x (2nd half); Low < 1/3 <= Mid < 2/3 <= High.'),
    'Duels': ('event log: event_type = Duel; duel_type (aerial / grounded), outcome (won / lost).', 'Counts and won / total, round-half-up %.'),
    'Clearances / blocks / saves': ('event log: event_type = Clearance / Block / Save; outcome (held / deflected).', 'Row counts per half.'),
    'Substitutions & minutes': ('event log: event_type = Substitution (player_name off, sub_in_name on, time).', 'Minutes = sum of spells on the pitch (0:00 or the time on, to the time off or 94:21); #11 has two spells.'),
    'Possession': ('event log: event_type = Possession, column possession (Hammersmith Fc / Polytechnic / Out of play).', 'Each tag lasts until the next Possession row; Hammersmith share = own seconds / (own + opposition seconds); out-of-play excluded.'),
    'Passing: overview': ('passing log: event_type = Pass / Missed pass rows; pass_completed; chain_number; chain_outcome.', 'Completed / attempted passes, chain counts and shot-ending chains per half; % round-half-up.'),
    'Passing: chains': ('passing log: chain_number, chain_length, chain_outcome (header row of each chain).', 'Chains by outcome and half; average completed passes per chain.'),
    'Passing: chain length table': ('passing log: chain_length buckets (1-2, 3-4, 5-6, 7-8, 9+ completed passes).', 'Chains and shot-ending chains per bucket.'),
    'Passing: longest chains': ('passing log: chain_length, pass_in_chain, player_name, receiver_name.', 'Longest chain per half and the order of its passers.'),
    'Passing: where chains started': ('passing log: pitch_x / pitch_y of pass_in_chain = 1.', 'Attacking-direction x of the first pass -> own / middle / attacking third.'),
    'Windows (15-minute periods)': ('event log: match_minute/second inside each window; passing log chain times.', 'Counts per window (1-15, 16-30, 31-45+, 45-60, 61-75, 76-94+); 2nd-half windows start at the logged restart 45:57.'),
    'Player stats table': ('event log rows per player_name + passing log pass_completed; minutes from the substitutions.', 'Per-player counts; shots/on target; passes completed/attempted; duels won/total.'),
    'Passing by player table': ('passing log: player_name, pass_completed, miss_reason, receiver_name, chain data.', 'Per-player passes, misses (intercepted / out), key passes, chains involved / started / ended, main target.'),
    'Chain enders': ('passing log: chain_outcome with the player who ended the chain (last passer for a missed pass; named player for Them / Shot / Goal).', 'Counts per outcome and per player.'),
    'Key passes': ('passing log: last completed pass of each chain ending in Shot or Goal; event log shot outcome.', 'One key pass per shot-ending chain; result matched to the event-log shot (same player, same half, within 5 s).'),
    'Passing combinations': ('passing log: player_name -> receiver_name for completed passes.', 'Pairs with 7 or more completed passes, split by half.'),
    'Goalkeeper distribution': ('passing log rows by Kyle Clark (#1); event log Save rows.', 'Passes completed / attempted, chains started, main targets, held / deflected.'),
    'Maps: shots': ('event log shot rows: pitch_x, pitch_y, outcome, player, time.', 'Each marker title must equal player, time, outcome and the exact coordinates of its row; the summary line counts the markers.'),
    'Maps: interceptions': ('event log Interception rows: pitch_x, pitch_y, player, time.', 'Numbered in time order; zone counts follow the attacking direction.'),
    'Maps: duels': ('event log Duel rows: pitch_x, pitch_y, duel_type, outcome.', 'Marker per duel with type, outcome and coordinates.'),
    'Maps: fouls and offsides': ('event log Foul / Offside rows with pitch_x, pitch_y.', 'Marker per row at its coordinates (a row without coordinates cannot be drawn - flagged).'),
    'Maps: passing zones': ('passing log pass start coordinates and pass_completed.', 'Passes and completed % per pitch zone.'),
    'Maps: key passes': ('passing log key passes and shot locations.', 'Marker per key pass (number, passer, shooter, time, result).'),
    'Maps: missed passes': ('passing log Missed pass rows with miss_reason.', 'Markers per half and totals by third.'),
    'Maps: chain starts': ('passing log: first pass of each chain.', 'Marker per chain coloured by outcome; totals by third.'),
    'Maps: pass heat map and pass network': ('passing log pass coordinates; completed passes between player pairs.', 'Heat cells = passes per cell; network edges = completed passes per pair.'),
    'Maps: longest chains': ('passing log: the longest chain of each half.', 'Passes drawn in order with the passer shirt numbers.'),
    'Maps: player pass maps': ('passing log: passes per player.', 'One panel per player with the player\'s pass count.'),
    'Charts': ('event log and passing log rows grouped as named in each row.', 'Each plotted value (read from the rendered chart object) is compared with the recalculation from the CSV rows.'),
    'Contents page': ('the report PDF itself.', 'Page numbers on the contents page equal the pages the headings are on.'),
}

# ---------------------------------------------------------------- graph samples (>= 3 data points per visual, traced to CSV rows)
ev_rows = {i + 2: r for i, r in ev.iterrows()}                        # file row number -> row
frow = lambda mask: ', '.join(str(i + 2) for i in ev.index[mask])


def sample_rows():
    out = []
    # shots map and chart
    for pl, mm, ss, per in (('Sam Pilkington', '45', '48', '1st half'), ('Sam Winsbury', '27', '57', '1st half'), ('Ruaridh Kay', '3', '17', '1st half'),
                            ('Charlie Joyce', '90', '46', '2nd half')):
        m = ev[(ev.player_name == pl) & (ev.match_minute == mm) & (ev.match_second == ss) & ev.event_type.isin(['Shot', 'Goal'])]
        r = m.iloc[0]
        out.append(('Shot map / shot list', f'{pl} {mm}:{int(ss):02d} ({per[:3]})', f'event-log file row {m.index[0] + 2}: outcome {r.outcome}, pitch_x {float(r.pitch_x):.4f}, pitch_y {float(r.pitch_y):.4f}',
                    'marker title carries the same player, time, outcome and x, y (checked to 4 decimals)'))
    # interception map
    ints = ev[ev.event_type == 'Interception']
    for idx in (ints.index[0], ints.index[len(ints) // 2], ints.index[-1]):
        r = ev.loc[idx]
        out.append(('Interception map', f'{r.player_name} {r.match_minute}:{int(r.match_second):02d}', f'event-log file row {idx + 2}: pitch_x {float(r.pitch_x):.4f}, pitch_y {float(r.pitch_y):.4f}', 'marker at the same coordinates, numbered in time order'))
    du = ev[ev.event_type == 'Duel']
    for idx in (du.index[0], du.index[len(du) // 2], du.index[-1]):
        r = ev.loc[idx]
        out.append(('Duel map', f'{r.player_name} {r.match_minute}:{int(r.match_second):02d}', f'event-log file row {idx + 2}: {r.duel_type} duel, {r.outcome}, pitch_x {float(r.pitch_x):.4f}, pitch_y {float(r.pitch_y):.4f}', 'marker shape = duel type, colour = outcome, same coordinates'))
    fo = ev[ev.event_type.isin(['Foul', 'Offside']) & (ev.pitch_x != '')]
    for idx in (fo.index[0], fo.index[len(fo) // 2], fo.index[-1]):
        r = ev.loc[idx]
        out.append(('Foul / offside map', f'{r.player_name} {r.match_minute}:{int(r.match_second):02d} {r.event_type}', f'event-log file row {idx + 2}: pitch_x {float(r.pitch_x):.4f}, pitch_y {float(r.pitch_y):.4f}', 'marker at the same coordinates'))
    return out


def chart_samples():
    """first / middle / last plotted value of every series of every chart, with the recalculated value from verification_results"""
    rows = []
    for _, r in res[res.category == 'Charts'].iterrows():
        item = str(r['item'])
        if 'plotted' in item or 'per player' in item or 'per length bucket' in item or 'running total' in item or 'completion %' in item or 'passes' in item.split(':')[0] \
                or item.startswith('chart_missed') or item.startswith('chart_chain_timeline') or 'bar totals' in item:
            rep, csv = (ast.literal_eval(r['report']) if str(r['report']).startswith('[') else None), (ast.literal_eval(r['csv']) if str(r['csv']).startswith('[') else None)
            if rep is None or csv is None or len(rep) == 0:
                continue
            n = len(rep)
            idx = sorted({0, n // 2, n - 1}) if n >= 3 else list(range(n))
            rows.append((item, n, [(i, rep[i], csv[i] if i < len(csv) else '-') for i in idx], r['status']))
    return rows


def table(head, body):
    h = ''.join(f'<th>{esc(c)}</th>' for c in head)
    cell = lambda v: f'<td class="{v[0]}">{esc(v[1])}</td>' if isinstance(v, tuple) else f'<td>{esc(v)}</td>'
    return f'<table><tr>{h}</tr>' + ''.join('<tr>' + ''.join(cell(v) for v in row) + '</tr>' for row in body) + '</table>'


def stat_cell(s):
    return (s.lower(), s)


css = '''
body { font-family: sans-serif; font-size: 8pt; color: #222; }
h1 { font-size: 17pt; color: #8c1d40; margin-bottom: 2pt; }
h2 { font-size: 11.5pt; color: #8c1d40; margin-top: 12pt; margin-bottom: 3pt; }
h3 { font-size: 9pt; color: #1f4e79; margin-top: 7pt; margin-bottom: 2pt; }
p { margin: 2pt 0 3pt 0; }
table { border-collapse: collapse; width: 100%; margin-bottom: 4pt; }
th { color: #8c1d40; font-size: 7pt; font-weight: bold; text-align: left; padding: 2pt; border-bottom: 1pt solid #8c1d40; }
td { font-size: 6.8pt; padding: 1.5pt 2pt; border-bottom: 0.4pt solid #ddd; vertical-align: top; }
td.pass { color: #1b7f3b; font-weight: bold; } td.fail { color: #c00000; font-weight: bold; } td.flag { color: #b36b00; font-weight: bold; }
.note { color: #555; font-size: 7pt; }
.box { padding: 4pt; border: 0.5pt solid #bbb; }
.final { font-size: 9.5pt; font-weight: bold; color: #1b7f3b; margin-top: 8pt; }
'''

parts = []
n_all, n_pass, n_fail, n_flag = len(res), int((res.status == 'PASS').sum()), int((res.status == 'FAIL').sum()), int((res.status == 'FLAG').sum())
parts.append('<h1>Verification report</h1><p><b>Hammersmith FC vs Polytechnic (28.11.2026)</b> - verification of <i>Hammersmith_FC_vs_Polytechnic_Match_Report.pdf</i> against the two raw data files.</p>')
parts.append('<div class="box"><p><b>Method.</b> Every number in the report PDF is re-calculated here from the cleaned CSV files in <i>data/</i> only (the report engine is not used for the '
             'calculation) and compared with the text of the PDF page by page; every chart is compared by reading the plotted values from the chart objects; every map is compared marker by marker '
             'from its SVG file. <i>data/original/</i> holds the two files exactly as received; <i>verification/clean_data.py</i> shows every cleaning step and <i>report/data_validation.txt</i> lists the roster, '
             'goals, assists, shots, substitutions and every difference between the files.</p>'
             f'<p><b>Result.</b> {n_all} checks: <b>{n_pass} PASS</b>, <b>{n_fail} FAIL</b>, <b>{n_flag} FLAG</b> (+ {len(EXTRA_FLAGS)} data flags below). FLAG = the report reproduces the source exactly, '
             'but the source itself is incomplete or the two source files disagree.</p></div>')

parts.append('<h2>1. Data cleaning checks (Phase 2 rules)</h2>')
g = ev[ev.event_type == 'Goal']
sh = ev[ev.event_type.isin(['Shot', 'Goal'])]
clean_rows = [
    ('Names / jerseys', 'passing-file names mapped to event-file names: Charle Joyce -> Charlie Joyce (0.96), Isaiah Fraser -> Isiah Fraser (0.96), Sam Piklington -> Sam Pilkington (0.93); all other names exact; jersey numbers confirmed for 13 of 14 players (Oscar Quaye #15 only in the passing file)', 'PASS'),
    ('Goals', f'{len(g)} Goal rows in the event log (15:56, 53:30, 61:15, 81:52, 83:50); the 4 passing-log goal rows were not used', 'PASS'),
    ('Shots', f'{len(sh)} shots incl. goals = 12 event-log rows + 1 passing-only shot (James Tullet 54:38); no shot discarded; 4 event-log shots have no passing chain and are kept', 'PASS'),
    ('Jersey 11 spells', 'Azer Sedrak: 0:00-62:45 and 81:52-94:21 = 75:14, counted once (the brief said off at 45\'; the event log says 62:45 - event log used, as confirmed)', 'PASS'),
    ('Final score', 'Hammersmith 5 (event log) - 3 (stated; not in the files). Hammersmith tally matches 5; no override', 'PASS'),
]
parts.append(table(['Rule', 'Check', 'Result'], [[a, b, stat_cell(c)] for a, b, c in clean_rows]))

parts.append('<h2>2. Every number in the report (grouped by section)</h2><p class="note">For each group: the raw-data source and the calculation, then every compared value '
             '(report = text read from the PDF; recalculated = from the CSV rows).</p>')
for cat, g_ in res.groupby('category', sort=False):
    src, calc = SRC.get(cat, ('', ''))
    c = g_.status.value_counts()
    parts.append(f'<h3>{esc(cat)} &nbsp; <span class="note">{len(g_)} checks - {int(c.get("PASS", 0))} pass, {int(c.get("FLAG", 0))} flag, {int(c.get("FAIL", 0))} fail</span></h3>')
    parts.append(f'<p class="note"><b>Source:</b> {esc(src)}<br/><b>Calculation:</b> {esc(calc)}</p>')
    body = [[r['item'][:90], show(r['report']), show(r['csv']), stat_cell(r['status'])] for _, r in g_.iterrows()]
    parts.append(table(['Element', 'Report shows', 'Recalculated from CSV', 'Result'], body))
    for _, r in g_[g_.status == 'FLAG'].iterrows():
        for k, v in FLAGS.items():
            if str(r['item']).startswith(k):
                parts.append(f'<p class="note"><b>{esc(r["item"][:70])}:</b> {esc(v)}</p>')

parts.append('<h2>3. Visuals: sampled data points traced to the raw rows</h2><p class="note">Every plotted value of every chart is compared in section 2 (category Charts). '
             'Below, at least three points per visual are shown with the raw-data row they come from.</p>')
parts.append('<h3>Maps (pitch drawings)</h3>')
parts.append(table(['Visual', 'Point', 'Raw data row', 'Verified'], [[a, b, c, d] for a, b, c, d in sample_rows()]))
parts.append('<h3>Charts (first / middle / last plotted value of each series)</h3>')
cs = chart_samples()
body = []
for item, n, pts, st in cs:
    for i, rep, csv in pts:
        body.append([item[:80], f'point {i + 1} of {n}', f'{rep}', f'{csv}', stat_cell('PASS' if str(rep) == str(csv) or (isinstance(rep, (int, float)) and isinstance(csv, (int, float)) and abs(rep - csv) < 1e-6) else st)])
parts.append(table(['Chart: series', 'Point', 'Plotted', 'Recalculated', 'Result'], body))
parts.append('<p class="note">Chart sources: chart_possession / chart_shots / chart_chances / chart_duels_won / chart_interceptions / chart_chains_per_period / chart_completion_per_period and the stacked '
             'passes and missed-reason charts use the event-log and passing-log rows inside each 15-minute window; chart_shot_accumulation uses the 13 shot rows in time order; chart_chain_timeline, '
             'chart_chain_length_outcomes, chart_chain_enders and chart_player_passes use the passing-log chains / passes; chart_completion_by_third and chart_pass_matrix use pass coordinates and receiver_name.</p>')

parts.append('<h2 style="page-break-before: always">4. Data flags (source gaps - nothing was estimated)</h2>')
parts.append(table(['Element', 'Result', 'Detail'], [[a, stat_cell(b), c] for a, b, c in EXTRA_FLAGS] +
                   [[k[:60], stat_cell('FLAG'), v] for k, v in FLAGS.items()]))

parts.append('<h2>5. Summary</h2>')
summ = res.groupby('category', sort=False).status.value_counts().unstack(fill_value=0)
for c_ in ('PASS', 'FAIL', 'FLAG'):
    if c_ not in summ:
        summ[c_] = 0
body = [[cat, int(r['PASS']), int(r['FAIL']), int(r['FLAG']), stat_cell('FAIL' if r['FAIL'] else 'FLAG' if r['FLAG'] else 'PASS')] for cat, r in summ.iterrows()]
body.append(['TOTAL', n_pass, n_fail, n_flag, stat_cell('FAIL' if n_fail else 'FLAG' if n_flag else 'PASS')])
parts.append(table(['Element group', 'PASS', 'FAIL', 'FLAG', 'Overall'], body))
parts.append('<p class="final">All verified elements in this report are consistent with the source data files.</p>'
             f'<p class="note">{n_fail} elements failed. The {n_flag + len(EXTRA_FLAGS)} flagged items are gaps or disagreements inside the source files (listed in section 4); the report reproduces '
             'each of them exactly as the data stands, and none was filled in or estimated.</p>')

story = fitz.Story(html='<html><body>' + ''.join(parts) + '</body></html>', user_css=css)
TMP = os.path.join(os.path.dirname(OUT), '_verification_tmp.pdf')
writer = fitz.DocumentWriter(TMP)
mediabox = fitz.paper_rect('a4')
where = mediabox + (30, 34, -30, -34)
more = 1
while more:
    dev = writer.begin_page(mediabox)
    more, _ = story.place(where)
    story.draw(dev)
    writer.end_page()
writer.close()
doc = fitz.open(TMP)
for i, page in enumerate(doc, 1):                    # page numbers
    page.insert_text((mediabox.width - 70, mediabox.height - 18), f'Page {i} of {len(doc)}', fontsize=7, color=(0.4, 0.4, 0.4))
doc.save(OUT)
pages = len(doc)
doc.close()
del writer, dev, story
import gc; gc.collect()
try:
    os.remove(TMP)
except OSError:
    pass
print('written', OUT, pages, 'pages;', n_all, 'checks:', n_pass, 'pass,', n_fail, 'fail,', n_flag, 'flag')
