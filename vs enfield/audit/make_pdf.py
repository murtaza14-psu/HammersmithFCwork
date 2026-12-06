"""Renders audit/results.json into the credibility-audit PDF (HTML -> headless Chrome).  Run after run_audit.py."""
import base64
import csv
import html
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
R = json.load(open(os.path.join(HERE, 'results.json')))
A, A2, B, B2, C, D, E = R['A'], R['A2'], R['B'], R['B2'], R['C'], R['D'], R['E']
CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'
esc = html.escape
img = lambda n: 'data:image/png;base64,' + base64.b64encode(open(os.path.join(HERE, n), 'rb').read()).decode()
pct = lambda x: f'{100 * x:.0f}%'


def fmt_ci(v):
    return f"{100 * v['ci'][0]:.0f}-{100 * v['ci'][1]:.0f}%"


def tbl(headers, rows, widths=None, cls=''):
    h = ''.join(f'<th>{esc(str(x))}</th>' for x in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{c if str(c).startswith("<") else esc(str(c))}</td>' for c in r) + '</tr>' for r in rows)
    cg = ''.join(f'<col style="width:{w}">' for w in widths) if widths else ''
    return f'<table class="{cls}"><colgroup>{cg}</colgroup><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>'


def badge(text, kind):
    return f'<span class="badge {kind}">{esc(text)}</span>'


x4, x1, x2, x16, x17 = B['X4'], B['X1'], B['X2'], B['X16'], B['X17']
oop_share = 100 * B['oop']['oop'] / B['oop']['total']
planted_ok = A2['detected']
n_tables = len(A['by_table'])
claims_ok = sum(1 for c in D if c['ok'])

# ------------------------------------------------------------------ section pieces
tests_rows = []
desc = {
    'X0': 'Passing-log structure', 'X1': 'Chain end falls in a Hammersmith possession spell', 'X2': 'After a loss, possession log leaves Hammersmith',
    'X3': 'Shot chains match event-log shots', 'X18': 'Goal assists agree between logs', 'X4': 'After an interception, Hammersmith has the ball',
    'X5': 'Substitutions fall in stoppages', 'X6': 'Corners / fouls consistent with ball state', 'X7': 'Players are on the pitch (given the substitutions)',
    'X8': 'Coordinates inside the pitch', 'X9': 'Shots from the defending half / centre circle', 'X10': "Goalkeeper's passes start in his own half",
    'X11': 'Pass-to-pass distances plausible (<55 m)', 'X12': "Missed-pass end points fit the reason", 'X13': 'Chain numbers in time order',
    'X14': 'No duplicates / impossible movement', 'X15': 'Event-log row order', 'X16': 'Possession spells of 10 s+ contain a chain',
    'X17': 'Losses of possession explained by a chain'}
order = ['X0', 'X3', 'X18', 'X5', 'X6', 'X7', 'X8', 'X10', 'X11', 'X13', 'X14', 'X15', 'X1', 'X2', 'X12', 'X9', 'X16', 'X17', 'X4']
for k in order:
    v = B[k]
    grade = 'ok' if v['pass_rate'] >= 0.97 else 'warn' if v['pass_rate'] >= 0.85 else 'bad'
    tests_rows.append([k, desc[k], f"{v['n'] - v['fail']} / {v['n']}", pct(v['pass_rate']), fmt_ci(v), badge({'ok': 'agrees', 'warn': 'minor gaps', 'bad': 'weak'}[grade], grade)])

bench = [
    ['Interception followed by a Hammersmith possession tag (10 s)', f"{x4['n'] - x4['fail']}/{x4['n']}  ({pct(x4['pass_rate'])})", f"{B2['X4'][0] - B2['X4'][1]}/{B2['X4'][0]}  ({pct((B2['X4'][0] - B2['X4'][1]) / B2['X4'][0])})"],
    ['Chain end inside a Hammersmith possession spell (X1)', f"{x1['n'] - x1['fail']}/{x1['n']}  ({pct(x1['pass_rate'])})", f"{B2['X1'][0] - B2['X1'][1]}/{B2['X1'][0]}  ({pct((B2['X1'][0] - B2['X1'][1]) / B2['X1'][0])})"],
    ['Possession leaves Hammersmith after a loss / stoppage (X2)', f"{x2['n'] - x2['fail']}/{x2['n']}  ({pct(x2['pass_rate'])})", f"{B2['X2'][0] - B2['X2'][1]}/{B2['X2'][0]}  ({pct((B2['X2'][0] - B2['X2'][1]) / B2['X2'][0])})"],
    ['Share of the match tagged "out of play"', f'{oop_share:.0f}%', f"{B2['oop_share']:.0f}%"],
    ['Average length of an out-of-play spell', f"{R['B']['oop']['oop'] / 107:.0f} s (107 spells)", f"{B2['oop_mean']:.0f} s ({B2['oop_spells']} spells)"],
    ['Interceptions logged', '59', str(B2['n_interceptions'])],
]

headline = f"""
<div class="verdict">
<div class="vt">Verdict</div>
<p><b>The report's arithmetic is sound and most of its data is internally consistent. Two headline areas are not yet credible enough to quote without a check against the video: interceptions and possession.</b></p>
<table class="tl"><tr><td>{badge('Verified', 'ok')}</td><td><b>Tables and text match the raw data.</b> {A['cells']:,} numbers across {n_tables} tables were re-derived with separate code; 0 differ from the delivered Word file. {claims_ok} of {len(D)} statements in the report text also check out.</td></tr>
<tr><td>{badge('Consistent', 'ok')}</td><td><b>Passing, shots, goals, substitutions and set pieces agree across the two independently tagged logs</b> (e.g. 13 of 13 chain-ending shots match an event-log shot; 5 of 5 assists agree; 478 of 479 events and passes are by players who were on the pitch).</td></tr>
<tr><td>{badge('Weak', 'bad')}</td><td><b>Interceptions:</b> {x4['fail']} of {x4['n']} logged Hammersmith interceptions are not followed by Hammersmith possession in the possession log (the same test on the Wiseman match: {B2['X4'][1]} of {B2['X4'][0]}).</td></tr>
<tr><td>{badge('Weak', 'bad')}</td><td><b>Possession %:</b> the out-of-play share is {oop_share:.0f}% of the match here versus {B2['oop_share']:.0f}% in the Wiseman match, and under a plausible alternative reading of the {x4['fail']} flagged interceptions the reported 53% could be as high as 64%.</td></tr>
<tr><td>{badge('Unverified', 'warn')}</td><td><b>Anything only the video can confirm:</b> who made each event, duel and shot outcomes, and exact positions. My checks cannot detect those errors (see the planted-error test), so a video sample is the only way to settle them. A ready-to-use sample sheet is included.</td></tr></table>
</div>"""

scope = tbl(['Layer', 'Question', 'Method', 'What it cannot tell you'], [
    ['A  Report vs raw data', 'Does the Word file say what the data says?', f'Every table re-derived with separate code (plain csv, nothing shared with the report builder) and compared cell by cell; text claims checked; {A2["planted"]} planted errors to test the check itself.', 'Whether the raw data matches what happened on the pitch.'],
    ['B  Cross-log agreement', 'Do the two logs, tagged separately, agree with each other?', '19 tests (X0 to X18) with confidence intervals; the same event-log tests run on the Wiseman match as a benchmark.', 'Errors both logs share, or errors in attributes that only one log records (duel outcomes, interceptions by player).'],
    ['C  Planted errors', 'What would these checks actually catch?', f'{sum(r["n"] for r in C)} deliberate errors of 15 kinds planted in copies of the raw data; each time, did any test fire?', 'Real errors are not random; this estimates sensitivity, not the true error rate.'],
    ['D  Video sample', 'Is the tagging correct?', f'Seeded stratified sample ({E["rows"]} rows: census of rare events, random samples of common ones, plus every exception found above) for someone to check against the video.', 'Not done by me. I cannot watch the video; this layer is the user\'s to run.'],
], widths=['15%', '22%', '36%', '27%'])

# findings
findings = [
    ('F1', 'High', 'Interceptions do not line up with the possession log',
     f"{x4['fail']} of {x4['n']} Hammersmith interceptions ({100 * x4['fail'] / x4['n']:.0f}%) are followed by Enfield or out-of-play possession for more than 10 seconds, rather than Hammersmith possession ({len([i for i in x4['items'] if '1st half' in i])} in the 1st half, {len([i for i in x4['items'] if '2nd half' in i])} in the 2nd). The same test on the Wiseman match fails {B2['X4'][1]} of {B2['X4'][0]}. Either 'interception' was tagged more loosely this match (e.g. touches that did not win the ball), or possession tags lag the play. The log gives 59 interceptions against 26 in the Wiseman match, which also points to a different tagging convention.",
     "Team and player interception counts (59; Isiah 15), the Transitions table and the interception maps. The counts are arithmetically right; whether they all are interceptions in the sense used for Wiseman is unproven.",
     'Check the 22 listed interceptions on video first. Decide what counts as an interception and, if the definition differs from the Wiseman match, say so in the report before comparing the two.'),
    ('F2', 'High', 'The possession figure rests on tags that behave differently this match',
     f"Out-of-play time is {oop_share:.0f}% of the match ({R['B']['oop']['oop'] // 60}:{R['B']['oop']['oop'] % 60:02d} of {R['B']['oop']['total'] // 60}:{R['B']['oop']['total'] % 60:02d}) against {B2['oop_share']:.0f}% in the Wiseman match, and the average out-of-play spell is {R['B']['oop']['oop'] / 107:.0f} s against {B2['oop_mean']:.0f} s. Eleven spells last 60 s or more (the longest 183 s, 24:10 to 27:13, which starts at the yellow card to Azer). Reported possession is Hammersmith time divided by Hammersmith plus Enfield time (out-of-play excluded), so it is not directly inflated by long stoppages, but it is sensitive to how the ball-in-play time is split. If the time between each flagged interception and the next Hammersmith tag (capped at 15 s each) really belonged to Hammersmith, possession would be about 64% instead of 53%.",
     'Ball possession % (53%, 56%, 51% and every window), possession time (25:10), average possession duration (0:13) and out-of-play time (48:35).',
     'Check the 11 long out-of-play spells and the flagged interceptions on video. Until then, present possession as approximate or footnote it.'),
    ('F3', 'Medium', 'The passing log probably misses some passing in the middle of the 2nd half',
     f"{x16['fail']} Hammersmith possession spells of 10 s or more contain no passing chain, and {x17['fail']} of {x17['n']} possession losses have no 'Them' or 'Missed pass' chain within 12 s. Between 69:00 and 72:39 (219 s) the possession log gives Hammersmith 57 s of possession but the passing log records no chain; 79:46 to 83:35 (229 s) has 34 s. Passes per minute of Hammersmith possession fall to 9.6 and 10.5 in the 50-60 and 61-75 windows against 11 to 15 elsewhere. Some losses legitimately have no chain (a dribble lost with no pass), so this is a possible undercount, not proof.",
     'Passing totals (311 attempts), the 2nd-half window figures and the pass-per-chain statistics.',
     'Look at 69:00-72:39 and 79:46-83:35 on video. If passes are missing, add them and rebuild; the build is scripted.'),
    ('F4', 'Low', 'A few shots are recorded from unusual places',
     'Two shots are logged from the defending half or centre circle: Azer at 46:40 (58 m from goal) and Ruaridh at 29:02 (64 m); a third, Azer at 42:25, is logged on target from near the centre circle. Four of the 17 shots have no passing chain behind them (46:40, 42:25, 32:51, 29:02), which is the same four.',
     'Shot maps, heat map, "Shots not from a passing chain". Counts are unaffected; positions could be.',
     'Verify these four on video.'),
    ('F5', 'Low', "Missed-pass end points and a few other small things",
     f"{B['X12']['fail']} passes logged as going 'out' end 9 to 13 m inside the pitch (chains 1, 27, 49), and 10 of 51 missed passes have no end point. The event log has two rows slightly out of its newest-first order (64:48/64:52 and 46:37/46:40). One foul (Azer, 90:46) is stamped the same second as his substitution, so a strict on-pitch test flags it; that is a boundary effect.",
     'Missed-pass maps only.', 'None needed beyond a glance at chains 1, 27 and 49.'),
    ('F6', 'Info', 'What the checks cannot see',
     'The planted-error test (below) shows the raw-data checks catch nothing when a duel outcome or a shot outcome is wrong, almost nothing when an event is credited to the wrong player (17%) or placed in the wrong spot (7%). These cover most of the Player stats table (duels, interceptions, clearances, blocks, fouls) and the maps.',
     'Player-level event columns and pitch maps.', 'Only the video sample can verify them.'),
    ('F7', 'Info', 'Decisions in the report that are definitions, not facts',
     "Chances created = chains ending in a shot (13); chain length = completed passes; possession % excludes out-of-play time; windows follow the logged clock (the 2nd half resumed at 50:13); shirt numbers 12a/12b and 14a/14b are labels I chose because the logs give two players the same number; the 5-0 score and 0 goals conceded come from the user, not from the data. Substitution times and three retagged duels were set on the user's instruction; the passing log corroborates the substitution timeline (X7: 478 of 479).",
     'Wording of several tables.', 'Keep the notes in the report; change a definition only deliberately.'),
]

# appendix lists
def lst(key, title):
    items = B[key]['items']
    return f"<h4>{esc(title)} - {len(items)} items</h4><ul class='ex'>" + ''.join(f'<li>{esc(i)}</li>' for i in items) + '</ul>' if items else ''


alloc_rows = []
strata = {}
for r in E['sheet']:
    key = r['stratum'].split(',')[0] if not r['stratum'].startswith('Sample: completed') else 'Sample: completed passes'
    key = key.replace('Census: out-of-play spells of 60 s or more', 'Census: out-of-play spells >= 60 s')
    strata[key] = strata.get(key, 0) + 1
pop = {'Census: goals and shots': 17, 'Census: substitutions': 4, 'Census: goalkeeper saves': 4, 'Census: corners': 8, 'Census: fouls': 13,
       'Sample: ball lost (Them)': 27, 'Sample: missed passes (intercepted)': 43, 'Sample: missed passes (out)': 8, 'Sample: completed passes': 260,
       'Sample: interceptions (20 of 59)': 59, 'Sample: duels (20 of 55)': 55, 'Census: out-of-play spells >= 60 s': 11, 'Sample: other out-of-play spells (10)': 96}
for k, n in strata.items():
    if k.startswith('Priority'):
        alloc_rows.append([k, str(n), str(n), 'every exception'])
        continue
    name = k
    popn = pop.get(k, '')
    why = 'census (all)' if k.startswith('Census') else f'random sample'
    alloc_rows.append([name, str(popn), str(n), why])
accept_rows = []
for a in E['accept']:
    accept_rows.append([a['n'], a['c'], f"{100 * a['upper']:.1f}%"])

CSS = """
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
body { font-family: Arial, Helvetica, sans-serif; font-size: 9.3pt; color: #222; line-height: 1.38; }
h1 { font-size: 21pt; margin: 0 0 2px 0; color: #222; font-weight: 400; letter-spacing: .5px; }
h2 { font-size: 13pt; color: #8C1D40; margin: 20px 0 6px 0; border-bottom: 1px solid #D9D9D9; padding-bottom: 3px; page-break-after: avoid; }
h3 { font-size: 10.5pt; margin: 12px 0 4px 0; color: #222; page-break-after: avoid; }
h4 { font-size: 9.5pt; margin: 10px 0 3px 0; color: #444; }
p { margin: 4px 0 6px 0; }
.sub { color: #6B6B6B; font-size: 9pt; margin-bottom: 10px; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 10px 0; font-size: 8.4pt; page-break-inside: auto; }
th { background: #F2F2F2; text-align: left; padding: 4px 6px; font-size: 8pt; color: #444; border-bottom: 1px solid #D9D9D9; }
td { padding: 3.5px 6px; border-bottom: 1px solid #E8E8E8; vertical-align: top; }
tr { page-break-inside: avoid; }
.verdict { border: 1.5px solid #8C1D40; border-radius: 4px; padding: 10px 14px; background: #FBF3F6; margin: 8px 0 12px 0; }
.vt { font-size: 8.5pt; letter-spacing: 2px; text-transform: uppercase; color: #8C1D40; font-weight: bold; margin-bottom: 3px; }
table.tl td { border: none; padding: 3px 6px 3px 0; vertical-align: top; }
table.tl td:first-child { width: 80px; }
.badge { display: inline-block; font-size: 7.5pt; font-weight: bold; padding: 1.5px 7px; border-radius: 9px; color: white; white-space: nowrap; }
.badge.ok { background: #1F4E79; } .badge.warn { background: #D49A1A; } .badge.bad { background: #8C1D40; }
.sev { font-size: 7.5pt; font-weight: bold; padding: 1.5px 7px; border-radius: 9px; color: white; }
.sev.High { background: #8C1D40; } .sev.Medium { background: #D49A1A; } .sev.Low { background: #6B8E23; } .sev.Info { background: #6B6B6B; }
.finding { border: 1px solid #D9D9D9; border-left: 4px solid #8C1D40; padding: 6px 10px; margin: 8px 0; page-break-inside: avoid; }
.finding.Medium { border-left-color: #D49A1A; } .finding.Low { border-left-color: #6B8E23; } .finding.Info { border-left-color: #6B6B6B; }
.finding b.t { font-size: 10pt; }
.finding .k { color: #6B6B6B; font-size: 8pt; text-transform: uppercase; letter-spacing: .5px; }
.fig { text-align: center; margin: 6px 0; } .fig img { width: 92%; }
.note { color: #555; font-size: 8.3pt; }
ul.ex { columns: 1; margin: 2px 0 6px 16px; padding: 0; font-size: 8pt; } ul.ex li { margin-bottom: 1.5px; }
.cols { column-count: 2; column-gap: 18px; }
.small { font-size: 8pt; color: #444; }
.pb { page-break-before: always; }
"""

parts = []
parts.append(f"""<h1>Credibility audit</h1>
<div class="sub">Hammersmith FC 5-0 Enfield Old (31 Oct 2026) - match report, 25 pages &nbsp;|&nbsp; audit run 5 Nov 2026 &nbsp;|&nbsp; prepared by Claude, the assistant that built the report (see section 8 on independence)</div>
{headline}
<h2>1. What was tested, and what could not be</h2>
<p>I cannot watch the match video, so I cannot prove that any tag matches what happened. What I can do is test (A) whether the report faithfully says what the data says, (B) whether the two logs, which were tagged separately, agree with each other, and (C) how much those checks would catch. Where a complete check was possible I did a complete check (a census), because it beats a sample. Sampling is used where only a person with the video can verify, and I have prepared that sample (layer D) rather than pretend to run it.</p>
{scope}
""")

# section 2 layer A
by_rows = [[k, v[0], v[1]] for k, v in A['by_table'].items()]
half = (len(by_rows) + 1) // 2
parts.append(f"""<h2>2. Layer A - does the report say what the data says?</h2>
<p><b>Result: {A['cells']:,} numbers compared across {n_tables} tables; 0 differences.</b> Every numeric cell in the report's data tables is covered. The independent code reads the two raw CSVs with the standard csv module and shares no logic with the report builder, so a coding slip in one would show up as a difference.</p>
<p><b>Is the check itself any good?</b> I planted {A2['planted']} one-digit errors at random in numeric cells of the data tables of a copy of the Word file and re-ran the comparison. It flagged {planted_ok} of {A2['planted']}.</p>
<p><b>Statements in the text</b> ({len(D)} checked, {claims_ok} agree): the half-time clock note (50:04, 50:13, 96:03, window of 9:47), 17 shots and goals, 13 chain-ending shots all matched, 4 shots without a chain, 8 chains with nobody responsible, the single yellow card, four substitutions, five scorers on the cover, and no leftover Wiseman text. The 5-0 scoreline is taken from the user and cannot be tested against the data.</p>
<div class="cols">{tbl(['Table', 'Cells', 'Differences'], by_rows[:half], ['64%', '18%', '18%'])}{tbl(['Table', 'Cells', 'Differences'], by_rows[half:], ['64%', '18%', '18%'])}</div>
""")

# section 3 layer B
parts.append(f"""<h2>3. Layer B - do the two logs agree?</h2>
<p>The event log and the passing log were tagged separately, so where they describe the same moment they act as a check on each other. Each test below counts how many items agree, with a 95% confidence interval for the true agreement rate (Wilson). Tests X1 to X4 and X16 to X17 compare the passing log with the possession tags in the event log, allowing a few seconds of tagging lag.</p>
<div class="fig"><img src="{img('fig_crosscheck.png')}"></div>
{tbl(['Test', 'What it checks', 'Passed', 'Rate', '95% interval', 'Reading'], [[r[0], r[1], r[2], r[3], r[4], r[5]] for r in tests_rows], ['6%', '41%', '12%', '8%', '12%', '12%'])}
<p><b>Strong agreement:</b> the passing log is structurally clean (X0); every chain-ending shot and goal matches an event-log shot (X3) and the five assists agree (X18); substitution times sit inside stoppages (X5) and the substitution timeline fits both logs (X7); coordinates, goalkeeper positions and pass distances are plausible.</p>
<p><b>Weaker agreement</b> is concentrated in tests that bring in the possession tags (X4, X17, X16, X2). The next section puts those in context by running the same tests on the Wiseman match.</p>
<h3>Benchmark: the same tagger, the Wiseman match</h3>
{tbl(['Measure', 'Enfield Old', 'Wiseman'], bench, ['58%', '21%', '21%'])}
<p class="note">Reading: the chain-versus-possession mismatches in X1 and X2 are about as frequent in the Wiseman match, so they look like ordinary tagging lag. The interception result and the out-of-play share are very different, so those are specific to this match's tagging.</p>
""")

# section 4 findings
fx = ''
for fid, sev, title, ev, impact, act in findings:
    fx += (f"<div class='finding {sev}'><span class='sev {sev}'>{sev.upper()}</span> &nbsp;<b class='t'>{fid}. {esc(title)}</b>"
           f"<p>{esc(ev)}</p><p><span class='k'>Affects</span> {esc(impact)}</p><p><span class='k'>What to do</span> {esc(act)}</p></div>")
parts.append(f"""<h2 class="pb">4. Findings, most serious first</h2>
<p>Severity reflects how much the issue could change a number a reader would quote, not how likely it is to be an error. Nothing here shows the report is wrong; it shows where it is least well supported.</p>
{fx}
""")

# section 5 sensitivity of grades
grade_rows = [
    ['Match dynamics', 'Goals, shots, passes, duels: arithmetic verified, logs agree', 'Possession %, window possession: see F1/F2', badge('High / Medium', 'warn')],
    ['Team stats', 'General, chance creation, corners, fouls verified and consistent', 'Interceptions and transitions: see F1. Possession block: F2', badge('High / Medium', 'warn')],
    ['Player stats', 'Goals, assists, shots, passing columns, minutes: verified; sum of minutes = 11 x 96:03', 'Duels, interceptions, blocks, fouls by player: video only (F6)', badge('Medium', 'warn')],
    ['Goalkeeper', '4 saves and distribution verified', 'Goals conceded 0 is from the user\'s score', badge('High', 'ok')],
    ['Passing', 'Structure clean; shots, assists and substitutions agree across logs', 'Possible gaps 69-73 and 80-84 minutes (F3)', badge('High / Medium', 'warn')],
    ['Shots', '17 shots, 5 goals, scorers and assists agree across logs', 'Four shots with unusual positions / no chain (F4)', badge('High', 'ok')],
    ['Set pieces and discipline', 'Corners, fouls, offsides and the card consistent with ball state', 'Positions only', badge('High', 'ok')],
]
parts.append(f"""<h2>5. How much weight each section can bear</h2>
{tbl(['Section', 'Well supported', 'Less well supported', 'Grade'], grade_rows, ['16%', '38%', '33%', '13%'])}
<p class="note">Grades are my judgement from the evidence I could obtain. They are not a substitute for the video check.</p>
""")

# section 6 injection
c_rows = [[r['kind'], f"{r['detected']} / {r['n']}", pct(r['rate']), ', '.join(f'{k} x{v}' for k, v in sorted(r['by_test'].items(), key=lambda kv: -kv[1])[:3]) or 'nothing fires'] for r in sorted(C, key=lambda r: -r['rate'])]
parts.append(f"""<h2>6. Layer C - what would these checks actually catch?</h2>
<p>I planted {C[0]['n']} random errors of each of 15 kinds into copies of the raw data (seeded, so repeatable) and counted how often at least one test fired. This is what the cross-log tests can and cannot see.</p>
<div class="fig"><img src="{img('fig_injection.png')}"></div>
{tbl(['Planted error', 'Detected', 'Rate', 'Tests that fired'], c_rows, ['34%', '12%', '10%', '44%'])}
<p><b>Reading.</b> Structural errors in the passing log, wrong scorers, wrong substitutes and shifted times are caught almost every time. Wrong duel outcomes and wrong shot outcomes are never caught, and a wrong player on a duel, interception or foul is caught only {pct(next(r['rate'] for r in C if r['kind'] == 'Wrong player on an event'))} of the time. That is why a video sample is needed even though every table reconciles.</p>
""")

# section 7 sampling
parts.append(f"""<h2 class="pb">7. Layer D - video sampling plan (for you to run)</h2>
<p>The file <b>audit/video_check_sheet.csv</b> ({E['rows']} rows, seed 20261105) lists each item with its half, time, what to verify, rough pitch zone and source row, and blank columns for what the video shows and whether the tag was right. It is built from three kinds of rows.</p>
<ul>
<li><b>Census</b> of rare, high-stakes events: every goal and shot (17), substitution (4), save (4), corner (8), foul and offside (13), and every out-of-play spell of 60 s or more (11).</li>
<li><b>Random samples</b> of common events, stratified so no part of the match is missed: 42 completed passes spread over the six windows (more in the longer windows), 25 of the 51 missed passes (17 intercepted, 8 out), 12 of the 27 'ball lost' chain endings, 20 of 59 interceptions, 20 of 55 duels, 10 other out-of-play spells.</li>
<li><b>Every exception</b> found in section 3 ({sum(1 for r in E['sheet'] if r['stratum'].startswith('Priority'))} rows), which is where errors are most likely. Do these first.</li>
</ul>
{tbl(['Stratum', 'Population', 'Rows in sheet', 'Method'], alloc_rows, ['46%', '16%', '16%', '22%'])}
<h3>How to read the result</h3>
<p>Count errors in each sample (wrong player, wrong outcome, or a time more than 3 seconds out; position more than one pitch zone out). The table gives the 95% upper bound on the true error rate for a given sample size and number of errors found, so you can decide what is acceptable before you start.</p>
<div class="cols">{tbl(['Items checked', 'Errors found', '95% upper bound on error rate'], accept_rows, ['34%', '28%', '38%'])}</div>
<p>Example: 42 completed passes with no errors means the true error rate is very likely below 7%. If 2 of 42 are wrong, treat it as up to about 15% and widen the check. Any error in the goals, assists or substitution census should be fixed and the report rebuilt (the build is scripted).</p>
<p class="small">Suggested order: (1) the priority exceptions; (2) the out-of-play spells; (3) the missed-pass and 'ball lost' samples, because the new chain-ending analysis depends on them; (4) interceptions and duels; (5) the completed-pass sample. A second person independently tagging a 10 to 15 minute stretch would add an agreement statistic (Cohen's kappa) that sampling by the original tagger cannot.</p>
""")

# section 8 limits and independence
parts.append(f"""<h2>8. Limits, independence and bias</h2>
<ul>
<li><b>I could not test the data against reality.</b> Everything here is consistency within and between the logs. A wrong tag that both logs share, or an attribute only one log carries, is invisible to it.</li>
<li><b>Independence is partial.</b> I wrote the report builder and this audit. I mitigated that by using separate code that shares nothing with the builder, by testing across two logs I did not create, by planting errors to measure what the checks catch, and by benchmarking against the previous match. Misreading a definition in the same way twice would still pass, so the definitions in finding F7 are stated openly.</li>
<li><b>Data was corrected before the report was built.</b> The substitution times and the retagging of three duels from Oscar Quaye to Charles were applied on the user's instruction; the originals are kept in data/original and every change is listed in data/CHANGES.txt. The passing log supports the corrected timeline (X7), but that is corroboration, not proof.</li>
<li><b>Assumed pitch size</b> (105 x 68 m) is used only for plausibility distances; it is not in the data.</li>
<li><b>Thresholds</b> (8 s, 10 s, 12 s, 55 m) are generous judgement calls. Tightening them would flag more items, not fewer.</li>
</ul>
<h2>9. Recommended next steps</h2>
<ol>
<li>Run the priority rows of the video sheet (about 50 items). Settle F1 (what counts as an interception) and F2 (long out-of-play spells).</li>
<li>Until that is done, caveat the possession and interception figures in the report, or I can add a short note beside them.</li>
<li>Check the passing gaps at 69:00 to 72:39 and 79:46 to 83:35; add any missing passes and rebuild.</li>
<li>Run the random samples; if the error rate in any stratum is above your tolerance, widen that stratum.</li>
<li>Re-run the audit after any data change: <code>python audit/run_audit.py</code> then <code>python audit/make_pdf.py</code>.</li>
</ol>
<h2 class="pb">Appendix A - exceptions, with timestamps</h2>
<p class="small">Times are on the match clock as logged. These are the items to look at first; none is proven wrong.</p>
{lst('X4', 'X4  Interception not followed by Hammersmith possession')}
{lst('X17', 'X17  Possession lost with no chain in the passing log')}
{lst('X16', 'X16  Hammersmith possession of 10 s or more with no chain')}
{lst('X1', 'X1  Chain ends when the possession log shows no Hammersmith possession')}
{lst('X2', 'X2  Possession log still shows Hammersmith after a chain ended in a loss')}
{lst('X12', 'X12  Missed pass logged as out but ending inside the pitch')}
{lst('X9', 'X9  Shots logged from the defending half')}
{lst('X7', 'X7  Player not on the pitch')}
{lst('X15', 'X15  Event-log row order')}
{lst('X3b', 'Event-log shots with no passing chain')}
<h2>Appendix B - files</h2>
<p class="small">audit/independent_recompute.py (layer A) - audit/crosscheck.py (tests X0-X18) - audit/run_audit.py (runs everything, planted-error tests, sampling plan) - audit/make_pdf.py (this document) - audit/results.json (all results) - audit/video_check_sheet.csv (the sheet for the video check). Seed 20261105 makes every sample and planted-error run repeatable.</p>
""")

doc = f"<!doctype html><html><head><meta charset='utf-8'><title>Credibility audit - Hammersmith FC vs Enfield Old</title><style>{CSS}</style></head><body>{''.join(parts)}</body></html>"
html_path = os.path.join(HERE, 'audit_report.html')
open(html_path, 'w', encoding='utf-8').write(doc)
pdf_path = os.path.join(HERE, 'Credibility_Audit_Hammersmith_FC_vs_Enfield_Old.pdf')
if os.path.exists(pdf_path):
    os.remove(pdf_path)
subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--no-pdf-header-footer', f'--print-to-pdf={pdf_path}',
                'file:///' + html_path.replace(os.sep, '/')], check=True, capture_output=True, timeout=180)
print('written', pdf_path)
