"""Runs the whole audit and writes audit/results.json, audit/video_check_sheet.csv and the figures used by make_pdf.py.

Parts
  A  report vs independent recomputation (every number in the 25 data tables)          independent_recompute.py
  A2 how good is check A?  (coverage of the report's numeric cells + planted-error test on a copy of the .docx)
  B  cross-log agreement and plausibility tests X0-X17                                  crosscheck.py
  B2 the same event-log tests on the Wiseman match (a benchmark for the same tagger)
  C  planted-error (injection) test of the raw-data checks: what would they catch?
  D  claims made in the report's text
  E  seeded stratified sampling plan for the video check, with the exceptions to look at first
"""
import copy
import csv
import json
import math
import os
import random
import re
import shutil
import statistics
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import crosscheck as cc  # noqa: E402
import independent_recompute as ir  # noqa: E402

BASE = os.path.dirname(HERE)
SEED = 20261105
rd = lambda p: list(csv.DictReader(open(p, newline='', encoding='utf-8')))
EV = rd(ir.EV_FILE)
PS = rd(ir.PS_FILE)
OUT = {}
MAROON, NAVY, GREY, AMBER = '#8C1D40', '#1F4E79', '#B8B8B8', '#D49A1A'


def clopper_upper(k, n, conf=0.95):
    """one-sided exact upper bound of an error rate after k errors in n checks"""
    if k >= n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        cdf = sum(math.comb(n, i) * mid ** i * (1 - mid) ** (n - i) for i in range(k + 1))
        if cdf > 1 - conf:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ------------------------------------------------------------------ A
def part_a():
    rows = ir.run()
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        by[r['table']][0] += 1
        by[r['table']][1] += 0 if r['ok'] else 1
    OUT['A'] = {'cells': len(rows), 'mismatches': [r for r in rows if not r['ok']], 'by_table': {k: v for k, v in by.items()}}
    # coverage: numeric cells in the data tables of the docx that the audit compared
    tabs = ir.docx_tables()
    numeric = 0
    for t in tabs:
        for row in t[1:]:
            for c in row[1:]:
                if re.search(r'\d', c):
                    numeric += 1
    OUT['A']['numeric_cells_in_tables'] = numeric
    return rows


def mutation_test(n=100):
    """Plant n random one-digit errors in numeric cells of the data tables of a copy of the .docx; the independent
    recomputation must flag each. Cells are classified so that misses can be explained (row-number columns carry no data)."""
    from lxml import etree
    W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    rng = random.Random(SEED)
    tmp = tempfile.mkdtemp()
    work = os.path.join(tmp, 'mut.docx')
    z = zipfile.ZipFile(ir.DOCX)
    parts = {i.filename: z.read(i.filename) for i in z.infolist()}
    cand = []
    root0 = etree.fromstring(parts['word/document.xml'])
    tables = [t for t in root0.iter(W + 'tbl') if not list(t.iter(W + 'drawing'))]
    for ti, t in enumerate(tables):
        rows = t.findall(W + 'tr')
        head = [''.join(x.text or '' for x in c.iter(W + 't')) for c in rows[0].findall(W + 'tc')]
        for ri, r in enumerate(rows[1:], 1):
            for ci, c in enumerate(r.findall(W + 'tc')):
                txt = ''.join(x.text or '' for x in c.iter(W + 't')).strip()
                if re.search(r'\d', txt):
                    cand.append((ti, ri, ci, txt, head[0] if head else '', head[ci] if ci < len(head) else ''))
    OUT['A2_cells_available'] = len(cand)
    pick = rng.sample(cand, n)
    orig = ir.DOCX
    base_mismatch = len(OUT['A']['mismatches'])
    results = []
    for ti, ri, ci, txt, h0, hc in pick:
        root = etree.fromstring(parts['word/document.xml'])
        t = [t for t in root.iter(W + 'tbl') if not list(t.iter(W + 'drawing'))][ti]
        cell = t.findall(W + 'tr')[ri].findall(W + 'tc')[ci]
        ts = [x for x in cell.iter(W + 't') if re.search(r'\d', x.text or '')]
        x = ts[0]
        k = max(i for i, ch in enumerate(x.text) if ch.isdigit())
        x.text = x.text[:k] + str((int(x.text[k]) + rng.randint(1, 8)) % 10) + x.text[k + 1:]
        with zipfile.ZipFile(work, 'w', zipfile.ZIP_DEFLATED) as zo:
            for name, data in parts.items():
                zo.writestr(name, etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True) if name == 'word/document.xml' else data)
        ir.DOCX = work
        try:
            flagged = sum(1 for r in ir.run() if not r['ok']) > base_mismatch
        except Exception:
            flagged = True
        ir.DOCX = orig
        results.append({'table': h0, 'col': hc, 'row': ri, 'text': txt, 'flagged': flagged, 'index_col': hc.strip() == '#'})
    shutil.rmtree(tmp, ignore_errors=True)
    data = [r for r in results if not r['index_col']]
    OUT['A2'] = {'planted': n, 'detected': sum(r['flagged'] for r in results), 'planted_data': len(data),
                 'detected_data': sum(r['flagged'] for r in data), 'missed': [r for r in results if not r['flagged']]}
    return results


# ------------------------------------------------------------------ B
def part_b():
    R = cc.checks(EV, PS)
    OUT['B'] = {}
    for k, v in R.items():
        if k == '_oop':
            OUT['B']['oop'] = v
            continue
        lo, hi = cc.wilson(v['n'] - v['fail'], v['n'])
        OUT['B'][k] = {'name': v['name'], 'n': v['n'], 'fail': v['fail'], 'items': v['items'], 'pass_rate': (v['n'] - v['fail']) / max(v['n'], 1),
                       'ci': [lo, hi]}
    return R


def part_b2():
    """Same event-log tests on the Wiseman match (same tagger, earlier match) as a benchmark."""
    ev = rd(os.path.join(BASE, '..', 'vs wiseman', 'data', 'Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv'))
    rows = []
    for i, r in enumerate(ev):
        r = dict(r)
        r['i'] = i
        try:
            r['t'] = int(r['match_minute']) * 60 + int(r['match_second'])
        except ValueError:
            r['t'] = None
        r['player'] = r['player_name'].strip()
        rows.append(r)
    HAM = 'Hammersmith FC'
    iv = []
    for half in ('1st half', '2nd half'):
        h = [r for r in rows if r['period'] == half and r['t'] is not None]
        last = max(r['t'] for r in h)
        pos = sorted([r for r in h if r['event_type'] == 'Possession'], key=lambda r: (r['t'], -r['i']))
        for k, r in enumerate(pos):
            iv.append((half, r['possession'], r['t'], pos[k + 1]['t'] if k + 1 < len(pos) else last))
    st = lambda half, a, b: {tag for h, tag, x, y in iv if h == half and x < b and y > a}
    ints = [r for r in rows if r['event_type'] == 'Interception' and r['team_name'] == HAM]
    f4 = [r for r in ints if HAM not in st(r['period'], r['t'], r['t'] + 10)]
    corners = [r for r in rows if r['event_type'] == 'Corner' and r['team_name'] == HAM]
    f6 = [r for r in corners if 'Out of play' not in st(r['period'], r['t'] - 20, r['t'] + 3)]
    subs = [r for r in rows if r['event_type'] == 'Substitution']
    oop = sum(b - a for h, tag, a, b in iv if tag == 'Out of play')
    tot = sum(b - a for h, tag, a, b in iv)
    sp = [b - a for h, tag, a, b in iv if tag == 'Out of play']
    # Wiseman chain endings vs possession log
    pf = [rd(os.path.join(BASE, '..', 'vs wiseman', 'data', n)) for n in ('Hammersmith_FC_vs_Wiseman_FC_2026-10-17_passing.csv',
                                                                         'Hammersmith_Smith_FC_2nd_Half_vs_Wiseman_2026-10-17_passing.csv')]
    x1 = x2 = n1 = n2 = 0
    for half, f in zip(('1st half', '2nd half'), pf):
        for r in f:
            if r['event_type'] == 'Pass':
                continue
            t = int(r['match_minute']) * 60 + int(r['match_second'])
            n1 += 1
            x1 += HAM not in st(half, t - 8, t)
            if r['event_type'] in ('Them', 'Out of play', 'Stoppage'):
                n2 += 1
                x2 += not any(s != HAM for s in st(half, t, t + 10))
    OUT['B2'] = {'X4': [len(ints), len(f4)], 'X6corners': [len(corners), len(f6)], 'X5': [len(subs), 0], 'oop_share': 100 * oop / tot,
                 'oop_mean': statistics.mean(sp), 'oop_spells': len(sp), 'X1': [n1, x1], 'X2': [n2, x2], 'n_interceptions': len(ints)}


# ------------------------------------------------------------------ C injection test
def inject(kind, ev, ps, rng):
    ev = [dict(r) for r in ev]
    ps = [dict(r) for r in ps]
    names = sorted({r['player_name'] for r in ev if r['player_name'] and r['event_type'] != 'Substitution'})
    other = lambda cur: rng.choice([n for n in names if n != cur])
    pick = lambda rows: rng.choice(rows)

    def shift(r, secs):
        t = int(r['match_minute']) * 60 + int(r['match_second']) + secs
        r['match_minute'], r['match_second'] = str(t // 60), str(t % 60)

    if kind == 'Wrong passer name (passing log)':
        r = pick([r for r in ps if r['event_type'] == 'Pass'])
        r['player_name'] = other(r['player_name'])
    elif kind == 'Pass wrongly marked missed':
        r = pick([r for r in ps if r['event_type'] == 'Pass' and r['pass_completed'] == 'yes'])
        r['pass_completed'] = 'no'
    elif kind == 'Missed pass: wrong reason':
        r = pick([r for r in ps if r['event_type'] == 'Missed pass'])
        r['miss_reason'] = 'out' if r['miss_reason'] == 'intercepted' else 'intercepted'
    elif kind == 'Chain ending mis-typed':
        r = pick([r for r in ps if r['event_type'] in ('Them', 'Missed pass')])
        new = rng.choice(['Stoppage', 'Out of play', 'Shot'])
        r['event_type'] = new
        r['chain_outcome'] = new
    elif kind == 'Pass row deleted':
        r = pick([r for r in ps if r['event_type'] == 'Pass'])
        ps.remove(r)
    elif kind == 'Chain end time shifted 60 s':
        r = pick([r for r in ps if r['event_type'] != 'Pass'])
        shift(r, 60)
    elif kind == 'Pass origin moved':
        r = pick([r for r in ps if r['event_type'] == 'Pass'])
        r['pitch_x'], r['pitch_y'] = str(rng.random()), str(rng.random())
    elif kind == 'Wrong player on an event':
        r = pick([r for r in ev if r['event_type'] in ('Duel', 'Interception', 'Clearance', 'Block', 'Foul', 'Offside', 'Corner', 'Shot') and r['player_name']])
        r['player_name'] = other(r['player_name'])
    elif kind == 'Wrong scorer':
        r = pick([r for r in ev if r['event_type'] == 'Goal'])
        r['player_name'] = other(r['player_name'])
    elif kind == 'Duel outcome flipped':
        r = pick([r for r in ev if r['event_type'] == 'Duel' and r['outcome'] in ('won', 'lost')])
        r['outcome'] = 'lost' if r['outcome'] == 'won' else 'won'
    elif kind == 'Shot outcome changed':
        r = pick([r for r in ev if r['event_type'] == 'Shot'])
        r['outcome'] = rng.choice([o for o in ('on_target', 'off_target', 'blocked') if o != r['outcome']])
    elif kind == 'Event time shifted 90 s':
        r = pick([r for r in ev if r['event_type'] not in ('Possession',) and r['match_minute'] != ''])
        shift(r, 90)
    elif kind == 'Event position moved':
        r = pick([r for r in ev if r['event_type'] in ('Interception', 'Duel', 'Shot', 'Foul') and r['pitch_x'] != ''])
        r['pitch_x'], r['pitch_y'] = str(rng.random()), str(rng.random())
    elif kind == 'Possession tag changed':
        r = pick([r for r in ev if r['event_type'] == 'Possession'])
        r['possession'] = rng.choice([t for t in ('Hammersmith Fc', 'Enfield Old', 'Out of play') if t != r['possession']])
    elif kind == 'Substitution: wrong player coming on':
        r = pick([r for r in ev if r['event_type'] == 'Substitution'])
        r['sub_in_name'] = other(r['sub_in_name'])
    return ev, ps


KINDS = ['Wrong passer name (passing log)', 'Pass wrongly marked missed', 'Missed pass: wrong reason', 'Chain ending mis-typed', 'Pass row deleted',
         'Chain end time shifted 60 s', 'Pass origin moved', 'Wrong player on an event', 'Wrong scorer', 'Duel outcome flipped',
         'Shot outcome changed', 'Event time shifted 90 s', 'Event position moved', 'Possession tag changed', 'Substitution: wrong player coming on']


def part_c(n=60):
    base = cc.checks(EV, PS)
    ids = [k for k in base if not k.startswith('_') and k != 'X3b']
    base_f = {k: base[k]['fail'] for k in ids}
    rng = random.Random(SEED)
    res = []
    for kind in KINDS:
        det, by_test = 0, Counter()
        for _ in range(n):
            ev2, ps2 = inject(kind, EV, PS, rng)
            try:
                R = cc.checks(ev2, ps2)
            except Exception:
                det += 1
                by_test['crash'] += 1
                continue
            hit = [k for k in ids if R[k]['fail'] > base_f[k]]
            if hit:
                det += 1
                for k in hit:
                    by_test[k] += 1
        lo, hi = cc.wilson(det, n)
        res.append({'kind': kind, 'n': n, 'detected': det, 'rate': det / n, 'ci': [lo, hi], 'by_test': dict(by_test)})
    OUT['C'] = res


# ------------------------------------------------------------------ D claims in the text
def docx_text():
    W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    from lxml import etree
    body = etree.fromstring(zipfile.ZipFile(ir.DOCX).read('word/document.xml')).find(W + 'body')
    return [''.join(t.text or '' for t in p.iter(W + 't')) for p in body.iter(W + 'p')]


def part_d():
    paras = docx_text()
    full = '\n'.join(paras)
    ev, ps, ends, passes = cc.prep(EV, PS)
    res = []

    def claim(desc, expected, found_ok):
        res.append({'claim': desc, 'expected': expected, 'ok': bool(found_ok)})
    hb1 = max(r['t'] for r in ev if r['period'] == '1st half')
    hb2s = min(r['t'] for r in ev if r['period'] == '2nd half')
    hb2e = max(r['t'] for r in ev if r['period'] == '2nd half')
    claim('1st half ran to 50:04', cc.clock(hb1), f'ran to {cc.clock(hb1)}' in full)
    claim('2nd half resumed at 50:13', cc.clock(hb2s), f'resumed at {cc.clock(hb2s)}' in full)
    claim('match ended 96:03 (window note)', cc.clock(hb2e), f'({cc.clock(hb2e)})' in full)
    w4 = 3600 - hb2s
    claim('window 50-60 length 9:47', cc.clock(w4), f'({cc.clock(w4)})' in full)
    shots = [r for r in ev if r['event_type'] in ('Shot', 'Goal')]
    claim('17 shots and goals in the event log', len(shots), f'event log has {len(shots)} shots and goals' in full)
    nshotch = sum(1 for e in ends.values() if e['event_type'] in ('Shot', 'Goal'))
    claim('13 chain-ending shots all matched', nshotch, f'All {nshotch} chain-ending shots match' in full)
    claim('4 shots did not come from a chain', len(shots) - nshotch, f'so {len(shots) - nshotch} shots did not' in full)
    nobody = sum(1 for e in ends.values() if e['event_type'] in ('Out of play', 'Stoppage'))
    claim('8 chains ended with nobody responsible', nobody, f'{nobody} chains ended out of play' in full)
    yc = [r for r in ev if r['card_color'] == 'yellow']
    claim('one yellow card (Azer 24:10)', 'Azer 24:10', 'One yellow card (Azer 24:10)' in full and len(yc) == 1 and yc[0]['player'] == 'Azer')
    claim('four substitutions', 4, 'Four substitutions' in full and sum(1 for r in ev if r['event_type'] == 'Substitution') == 4)
    cover = [r for r in ev if r['event_type'] == 'Goal']
    claim('five goals on the cover (minutes, scorers)', len(cover), all(f"{r['t'] // 60}'" in full and r['player'] in full for r in cover))
    claim('score 5-0 supplied by the user (not in the data)', '5 - 0', '5 - 0' in full)
    claim('Wiseman text left in the report', 0, 'Wiseman' not in full)
    OUT['D'] = res


# ------------------------------------------------------------------ E sampling plan
def mm(t):
    return f'{t // 60}:{t % 60:02d}'


def part_e():
    rng = random.Random(SEED)
    ev, ps, ends, passes = cc.prep(EV, PS)
    R = OUT['B']
    sheet = []
    n = [0]

    def add(stratum, half, t, what, where, source):
        n[0] += 1
        sheet.append({'id': n[0], 'stratum': stratum, 'half': half, 'time': mm(t), 'what_to_verify': what, 'where_on_pitch': where, 'source': source,
                      'video_says': '', 'correct (Y/N)': '', 'note': ''})

    def loc(x, y, half):
        try:
            ax = float(x) if half == '1st half' else 1 - float(x)
            ch = ['left', 'centre', 'right'][min(int((float(y) if half == '1st half' else 1 - float(y)) * 3), 2)]
            return f"{['own', 'middle', 'attacking'][min(int(ax * 3), 2)]} third, {ch}"
        except ValueError:
            return ''
    # census: low-count, high-stakes events
    for r in ev:
        if r['event_type'] in ('Goal', 'Shot'):
            add('Census: goals and shots', r['period'], r['t'], f"{r['event_type']} by {r['player']} ({r['outcome'] or 'goal'}; assist {nm_(r) or '-'})", loc(r['pitch_x'], r['pitch_y'], r['period']), f"event log row {r['i'] + 2}")
    for r in ev:
        if r['event_type'] == 'Substitution':
            add('Census: substitutions', r['period'], r['t'], f"{r['player']} off, {cc.nm(r['sub_in_name'])} on", '', f"event log row {r['i'] + 2}")
        if r['event_type'] == 'Save':
            add('Census: goalkeeper saves', r['period'], r['t'], f"Save, {r['outcome']}", '', f"event log row {r['i'] + 2}")
        if r['event_type'] == 'Corner':
            add('Census: corners', r['period'], r['t'], f"Corner taken by {r['player']}", '', f"event log row {r['i'] + 2}")
        if r['event_type'] in ('Foul', 'Offside'):
            add('Census: fouls, offsides, cards', r['period'], r['t'], f"{r['event_type']} by {r['player']}" + (f" ({r['card_color']} card)" if r['card_color'] else ''), loc(r['pitch_x'], r['pitch_y'], r['period']), f"event log row {r['i'] + 2}")
    # chain endings where responsibility matters
    them = [c for c, e in sorted(ends.items()) if e['event_type'] == 'Them']
    for c in rng.sample(them, 12):
        e = ends[c]
        add('Sample: ball lost (Them), 12 of 27', e['period'], e['t'], f"Chain {c}: {e['player']} received the last pass of {len(passes[c])} and lost the ball", '', f"passing log chain {c}")
    miss = [c for c, e in sorted(ends.items()) if e['event_type'] == 'Missed pass']
    for reason in ('intercepted', 'out'):
        pool = [c for c in miss if ends[c]['miss_reason'] == reason]
        k = 17 if reason == 'intercepted' else 8
        for c in rng.sample(pool, min(k, len(pool))):
            e, p = ends[c], passes[c][-1]
            add(f"Sample: missed passes ({reason})", e['period'], e['t'], f"Chain {c}: {p['player']}'s pass not completed - {reason}", loc(p['pitch_x'], p['pitch_y'], e['period']), f"passing log chain {c}")
    # completed passes stratified by half x window
    allp = [(c, p) for c, ps_ in passes.items() for p in ps_ if p['pass_completed'] == 'yes']
    strata = defaultdict(list)
    for c, p in allp:
        e = ends[c]
        w = 0 if e['period'] == '1st half' and e['t'] < 900 else 1 if e['period'] == '1st half' and e['t'] < 1800 else 2 if e['period'] == '1st half' else 3 if e['t'] < 3600 else 4 if e['t'] < 4500 else 5
        strata[w].append((c, p))
    total = sum(len(v) for v in strata.values())
    alloc = {w: max(4, round(40 * len(v) / total)) for w, v in strata.items()}
    labels = ['1-15', '16-30', '31-50+', '50-60', '61-75', '76-96+']
    for w in sorted(strata):
        for c, p in rng.sample(strata[w], alloc[w]):
            e = ends[c]
            rcv = passes[c][int(p['pass_in_chain'])]['player'] if int(p['pass_in_chain']) < len(passes[c]) else (e['player'] or '(not recorded)')
            add(f'Sample: completed passes, window {labels[w]}', e['period'], e['t'], f"Chain {c}, pass {p['pass_in_chain']}: {p['player']} to {rcv}", loc(p['pitch_x'], p['pitch_y'], e['period']), f"passing log chain {c}")
    for kind, k in (('Interception', 20), ('Duel', 20)):
        rows = [r for r in ev if r['event_type'] == kind and r['player']]
        for r in rng.sample(rows, k):
            add(f'Sample: {kind.lower()}s ({k} of {len(rows)})', r['period'], r['t'], f"{kind} by {r['player']}" + (f" ({r['duel_type']}, {r['outcome'] or 'no outcome'})" if kind == 'Duel' else ''), loc(r['pitch_x'], r['pitch_y'], r['period']), f"event log row {r['i'] + 2}")
    # out-of-play spells: the ones that drive the 51 % figure
    iv = cc.intervals(ev)
    oop = [(h, a, b) for h, tag, a, b in iv if tag == 'Out of play']
    long_ = sorted([x for x in oop if x[2] - x[1] >= 60], key=lambda x: x[1])
    for h, a, b in long_:
        add('Census: out-of-play spells of 60 s or more', h, a, f"Ball out of play for {b - a} s ({mm(a)}-{mm(b)}): was play really stopped, and why?", '', 'possession log')
    for h, a, b in rng.sample([x for x in oop if x[2] - x[1] < 60], 10):
        add('Sample: other out-of-play spells (10)', h, a, f"Ball out of play for {b - a} s ({mm(a)}-{mm(b)})", '', 'possession log')
    # priority exceptions
    for key in ('X1', 'X2', 'X4', 'X9', 'X12', 'X16', 'X17'):
        for it in R[key]['items']:
            mt = re.search(r'(\d+):(\d\d)', it)
            half = '1st half' if 'first' in it or '1st half' in it else ''
            t = int(mt.group(1)) * 60 + int(mt.group(2)) if mt else 0
            if not half:
                half = '1st half' if t < 3010 else '2nd half'
            add(f'Priority: exception from test {key}', half, t, it, '', 'audit exception')
    OUT['E'] = {'rows': len(sheet), 'by_stratum': dict(Counter(r['stratum'].split(':')[0] + ':' + r['stratum'].split(':')[1].split(',')[0].split('(')[0].strip() if ':' in r['stratum'] else r['stratum'] for r in sheet))}
    path = os.path.join(HERE, 'video_check_sheet.csv')
    with open(path, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(sheet[0]))
        w.writeheader()
        w.writerows(sheet)
    OUT['E']['sheet'] = sheet
    # acceptance-sampling table
    OUT['E']['accept'] = [{'n': nn, 'c': c, 'upper': clopper_upper(c, nn)} for nn in (20, 30, 40, 60, 100) for c in (0, 1, 2)]


def nm_(r):
    return ''


# ------------------------------------------------------------------ figures
def figures():
    B = OUT['B']
    ids = [k for k in B if k.startswith('X') and k != 'X3b']
    fig, ax = plt.subplots(figsize=(7.4, 5.2))
    y = list(range(len(ids)))[::-1]
    for yi, k in zip(y, ids):
        v = B[k]
        color = MAROON if v['pass_rate'] < 0.85 else AMBER if v['pass_rate'] < 0.97 else NAVY
        ax.barh(yi, v['pass_rate'] * 100, color=color, height=0.62)
        ax.plot([v['ci'][0] * 100, v['ci'][1] * 100], [yi, yi], color='#222222', linewidth=1.2)
        ax.text(101, yi, f"{v['n'] - v['fail']}/{v['n']}", va='center', fontsize=7.5, color='#222222')
    ax.set_yticks(y, ids, fontsize=8.5)
    ax.set_xlim(40, 112)
    ax.set_xticks([50, 60, 70, 80, 90, 100])
    ax.set_xlabel('% of checks passed (bar) with 95% confidence interval (line)', fontsize=8.5)
    ax.axvline(100, color='#CCCCCC', linewidth=0.8)
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, 'fig_crosscheck.png'), dpi=200, facecolor='white')
    plt.close(fig)
    C = OUT['C']
    fig, ax = plt.subplots(figsize=(7.4, 4.2))
    order = sorted(C, key=lambda r: r['rate'])
    for i, r in enumerate(order):
        color = MAROON if r['rate'] < 0.3 else AMBER if r['rate'] < 0.8 else NAVY
        ax.barh(i, r['rate'] * 100, color=color, height=0.62)
        ax.plot([r['ci'][0] * 100, r['ci'][1] * 100], [i, i], color='#222222', linewidth=1.2)
        ax.text(102, i, f"{r['detected']}/{r['n']}", va='center', fontsize=7.5)
    ax.set_yticks(range(len(order)), [r['kind'] for r in order], fontsize=8)
    ax.set_xlim(0, 115)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel('% of planted errors that the raw-data checks flag (95% confidence interval)', fontsize=8.5)
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, 'fig_injection.png'), dpi=200, facecolor='white')
    plt.close(fig)


if __name__ == '__main__':
    part_a()
    mutation_test()
    part_b()
    part_b2()
    part_c()
    part_d()
    part_e()
    figures()
    json.dump(OUT, open(os.path.join(HERE, 'results.json'), 'w'), indent=1, default=str)
    A, B = OUT['A'], OUT['B']
    print('A cells', A['cells'], 'mismatches', len(A['mismatches']), 'numeric cells in tables', A['numeric_cells_in_tables'])
    print('A2 planted', OUT['A2']['planted'], 'detected', OUT['A2']['detected'], '| data cells', OUT['A2']['planted_data'], OUT['A2']['detected_data'], 'candidates', OUT['A2_cells_available'])
    for m in OUT['A2']['missed']: print('   missed:', m)
    print('B2', OUT['B2'])
    for r in OUT['C']:
        print(f"C {r['kind']:40s} {r['detected']}/{r['n']}  {r['by_test']}")
    for r in OUT['D']:
        print('D', 'OK ' if r['ok'] else 'FAIL', r['claim'], r['expected'])
    print('E rows', OUT['E']['rows'], OUT['E']['by_stratum'])
