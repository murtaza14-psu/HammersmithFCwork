"""Audit part 1: re-derive the report's tables from the raw CSVs with a SEPARATE implementation (plain csv module,
no code shared with the report pipeline) and compare every number with the delivered .docx, cell by cell.

Result of run(): list of dicts {table, row, col, expected, found, ok}.
"""
import csv
import os
import re
import zipfile
from collections import Counter, defaultdict

from lxml import etree

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EV_FILE = os.path.join(BASE, 'data', 'Hammersmith_Fc_vs_Enfield_Old_2026-10-31.csv')
PS_FILE = os.path.join(BASE, 'data', 'Hammersmith_Fc_vs_Enfield_2026-10-31_passing.csv')
DOCX = os.path.join(BASE, 'report', 'Hammersmith_FC_vs_Enfield_Old_Match_Report.docx')
SHORT = {'Aaron McGuigan': 'Aaron', 'Ruaridh Kay': 'Ruaridh', 'Kofi Gay': 'Kofi G', 'James Tullet': 'James', 'Charlie Joyce': 'Charlie',
         'Stavros Akriviadis': 'Stavros', 'Nick Wharton': 'Nick', 'Charles Frimpong': 'Charles', 'Azer Sedrak': 'Azer',
         'Oscar Kofi': 'Oscar K', 'Isiah Fraser': 'Isiah', 'Tom McGivern': 'Tom', 'Oscar Quaye': 'Oscar Q'}
CLASH = {'Charles': '12a', 'Tom': '12b', 'Oscar K': '14a', 'Oscar Q': '14b'}
H = ['1st half', '2nd half']


def rd(path):
    return list(csv.DictReader(open(path, newline='', encoding='utf-8')))


def nm(s):
    s = (s or '').strip()
    return SHORT.get(s, s)


def tsec(r):
    return int(r['match_minute']) * 60 + int(r['match_second']) if r['match_minute'] != '' else None


def rhu(x):
    return int(x + 0.5)


def pc(a, b):
    return rhu(100 * a / b) if b else None


def mmss(s):
    return f'{int(s) // 60}:{int(round(s) % 60):02d}'


# ------------------------------------------------------------------ the data, re-read independently
EV = rd(EV_FILE)
PS = rd(PS_FILE)
for i, r in enumerate(EV):
    r['i'] = i
    r['t'] = tsec(r)
    r['player'] = nm(r['player_name'])
    r['assist'] = nm(r['assist_name'])
    r['sub_in'] = nm(r['sub_in_name'])
MINE = [r for r in EV]                      # the event log only contains Hammersmith rows
JERSEY = {}
for r in MINE:
    if r['player'] and r['event_type'] != 'Substitution':
        JERSEY.setdefault(r['player'], int(r['jersey_number']))
LABEL = {n: CLASH.get(n, str(j)) for n, j in JERSEY.items()}

END = {}                                    # chain -> end row
PASSES = defaultdict(list)
for r in PS:
    c = int(r['chain_number'])
    if r['event_type'] == 'Pass':
        r['player'] = nm(r['player_name'])
        r['receiver'] = nm(r['receiver_name'])
        PASSES[c].append(r)
    else:
        r['t'] = tsec(r)
        r['player'] = nm(r['player_name'])
        END[c] = r
for c in PASSES:
    PASSES[c].sort(key=lambda r: int(r['pass_in_chain']))
HALF_OF = {c: END[c]['period'] for c in END}
T_OF = {c: END[c]['t'] for c in END}


def window_of(period, t):
    m = t / 60
    if period == '1st half':
        return 0 if m < 15 else 1 if m < 30 else 2
    return 3 if m < 60 else 4 if m < 75 else 5


# ---- possession (spell-free definition: time between consecutive Possession rows)
def poss_intervals():
    out = []
    for half in H:
        rows = [r for r in EV if r['period'] == half]
        last = max(r['t'] for r in rows)
        pos = sorted([r for r in rows if r['event_type'] == 'Possession'], key=lambda r: (r['t'], -r['i']))
        for k, r in enumerate(pos):
            end = pos[k + 1]['t'] if k + 1 < len(pos) else last
            out.append((half, r['possession'], r['t'], end))
    return out


POSS = poss_intervals()
HB = {h: (min(r['t'] for r in EV if r['period'] == h), max(r['t'] for r in EV if r['period'] == h)) for h in H}
WB = [(HB['1st half'][0], 900), (900, 1800), (1800, HB['1st half'][1]), (HB['2nd half'][0], 3600), (3600, 4500), (4500, HB['2nd half'][1])]


def poss_pct(half=None, lo=None, hi=None):
    mine = tot = 0
    for h, tag, a, b in POSS:
        if half and h != half:
            continue
        if lo is not None:
            a, b = max(a, lo), min(b, hi)
        if b <= a or tag == 'Out of play':
            continue
        tot += b - a
        if tag == 'Hammersmith Fc':
            mine += b - a
    return 100 * mine / tot


# ---- event aggregates
def ev_filter(kind, half=None, win=None):
    out = []
    for r in MINE:
        if r['event_type'] != kind or r['period'] == '':
            continue
        if half and r['period'] != half:
            continue
        if win is not None and window_of(r['period'], r['t']) != win:
            continue
        out.append(r)
    return out


def shots(half=None, win=None):
    return ev_filter('Shot', half, win) + ev_filter('Goal', half, win)


def on_target(r):
    return r['event_type'] == 'Goal' or r['outcome'] == 'on_target'


def chains(half=None, win=None):
    return [c for c in END if (not half or HALF_OF[c] == half) and (win is None or window_of(HALF_OF[c], T_OF[c]) == win)]


def attempts(half=None, win=None):
    return [p for c in chains(half, win) for p in PASSES[c]]


def completed(ps):
    return [p for p in ps if p['pass_completed'] == 'yes']


def n_completed_in_chain(c):
    return len(completed(PASSES[c]))


def pitch_ax(r, period):
    x = float(r['pitch_x'])
    return x if period == '1st half' else 1 - x


def third(ax):
    return 0 if ax < 1 / 3 else 1 if ax < 2 / 3 else 2


# ------------------------------------------------------------------ docx tables
def docx_tables():
    W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    body = etree.fromstring(zipfile.ZipFile(DOCX).read('word/document.xml')).find(W + 'body')
    tabs = []
    for e in body:
        if e.tag == W + 'tbl' and not list(e.iter(W + 'drawing')):
            tabs.append([[''.join(t.text or '' for t in c.iter(W + 't')).strip() for c in r.findall(W + 'tc')] for r in e.findall(W + 'tr')])
    return tabs


def find(tabs, first, ncols=None, has_row=None, nth=0):
    hits = [t for t in tabs if t and t[0] and t[0][0] == first and (ncols is None or len(t[0]) == ncols)
            and (has_row is None or any(r and r[0] == has_row for r in t))]
    return hits[nth]


def findh(tabs, prefix):
    hits = [t for t in tabs if t and t[0][:len(prefix)] == prefix]
    assert len(hits) == 1, (prefix, len(hits))
    return hits[0]


def nums(s):
    return [float(x) for x in re.findall(r'\d+(?:\.\d+)?', s.replace('-', ' ') if re.fullmatch(r'\s*-\s*', s) else s)] if s.strip() not in ('-', '') else [0.0]


class Checker:
    def __init__(self):
        self.rows = []

    def cmp(self, table, row, col, expected, found_text):
        exp = [float(x) for x in (expected if isinstance(expected, (list, tuple)) else [expected])]
        got = nums(found_text)
        ok = exp == got or (exp == [0.0] and found_text.strip() in ('-', '0', ''))
        self.rows.append({'table': table, 'row': row, 'col': col, 'expected': exp, 'found': found_text, 'ok': ok})

    def cmp_text(self, table, row, col, expected, found_text):
        self.rows.append({'table': table, 'row': row, 'col': col, 'expected': expected, 'found': found_text, 'ok': expected == found_text.strip()})


def rowmap(t, start=1):
    return {r[0].strip(): r for r in t[start:] if r}


def run():
    ck = Checker()
    tabs = docx_tables()
    halves = [None, '1st half', '2nd half']
    cols3 = ['Total', '1st half', '2nd half']

    def block(name, t, spec):
        rm = rowmap(t)
        for label, fn in spec:
            r = rm[label]
            for j, h in enumerate(halves):
                ck.cmp(name, label, cols3[j], fn(h), r[1 + j])

    sh = lambda h: shots(h)
    ontgt = lambda h: sum(1 for r in shots(h) if on_target(r))
    chain_shot = lambda h: sum(1 for c in chains(h) if END[c]['event_type'] in ('Shot', 'Goal'))
    pas = lambda h: attempts(h)
    # ---- 1. Overview
    t = find(tabs, 'Overview')
    block('Overview (by half)', t, [
        ('Goals', lambda h: len(ev_filter('Goal', h))),
        ('Ball possession, %', lambda h: rhu(poss_pct(h))),
        ('Passes completed / attempted', lambda h: [len(completed(pas(h))), len(pas(h))]),
        ('Pass completion, %', lambda h: pc(len(completed(pas(h))), len(pas(h)))),
        ('Passing chains / ending in a shot', lambda h: [len(chains(h)), chain_shot(h)]),
        ('Shots / on target / off target / blocked', lambda h: [len(sh(h)), ontgt(h), sum(1 for r in sh(h) if r['outcome'] == 'off_target'),
                                                                 sum(1 for r in sh(h) if r['outcome'] == 'blocked')]),
        ('Chances created / converted', lambda h: [chain_shot(h), len(ev_filter('Goal', h))]),
        ('Interceptions', lambda h: len(ev_filter('Interception', h))),
        ('Duels / won', lambda h: [len(ev_filter('Duel', h)), sum(1 for r in ev_filter('Duel', h) if r['outcome'] == 'won')]),
        ('Duels won %', lambda h: pc(sum(1 for r in ev_filter('Duel', h) if r['outcome'] == 'won'), len(ev_filter('Duel', h)))),
    ])
    # ---- 2. by 15-minute window
    t = find(tabs, '', 7, has_row='Possession, %')
    rm = rowmap(t)
    wl = lambda w: WB[w][1] - WB[w][0]
    for w in range(6):
        col = f'W{w + 1}'
        j = 1 + w
        ps_ = attempts(win=w)
        ck.cmp_text('By 15-minute period', 'Window length', col, mmss(wl(w)), rm['Window length (mm:ss)'][j])
        ck.cmp('By 15-minute period', 'Possession, %', col, rhu(poss_pct(lo=WB[w][0], hi=WB[w][1])), rm['Possession, %'][j])
        ck.cmp('By 15-minute period', 'Passes completed / attempted', col, [len(completed(ps_)), len(ps_)], rm['Passes completed / attempted'][j])
        ck.cmp('By 15-minute period', 'Pass completion, %', col, pc(len(completed(ps_)), len(ps_)), rm['Pass completion, %'][j])
        cs = chains(win=w)
        ck.cmp('By 15-minute period', 'Passing chains / ending in a shot', col, [len(cs), sum(1 for c in cs if END[c]['event_type'] in ('Shot', 'Goal'))],
               rm['Passing chains / ending in a shot'][j])
        s_ = shots(win=w)
        ck.cmp('By 15-minute period', 'Shots', col, len(s_), rm['Shots'][j])
        ck.cmp('By 15-minute period', 'on target / off target / blocked', col,
               [sum(1 for r in s_ if on_target(r)), sum(1 for r in s_ if r['outcome'] == 'off_target'), sum(1 for r in s_ if r['outcome'] == 'blocked')],
               rm['on target / off target / blocked'][j])
        ck.cmp('By 15-minute period', 'Goals', col, len([r for r in s_ if r['event_type'] == 'Goal']), rm['Goals'][j])
        ck.cmp('By 15-minute period', 'Chances created', col, sum(1 for c in cs if END[c]['event_type'] in ('Shot', 'Goal')), rm['Chances created'][j])
        ck.cmp('By 15-minute period', 'Interceptions', col, len(ev_filter('Interception', win=w)), rm['Interceptions'][j])
        d = ev_filter('Duel', win=w)
        ck.cmp('By 15-minute period', 'Duels / won', col, [len(d), sum(1 for r in d if r['outcome'] == 'won')], rm['Duels / won'][j])
    # ---- 4-8 team stats
    t = find(tabs, 'General')
    block('General', t, [
        ('Goals', lambda h: len(ev_filter('Goal', h))),
        ('Shots / on target (incl. goals)', lambda h: [len(sh(h)), ontgt(h), pc(ontgt(h), len(sh(h)))]),
        ('Saved / wide / blocked', lambda h: [ontgt(h) - len(ev_filter('Goal', h)), sum(1 for r in sh(h) if r['outcome'] == 'off_target'),
                                              sum(1 for r in sh(h) if r['outcome'] == 'blocked')]),
        ('Shot conversion (goals ÷ shots)', lambda h: pc(len(ev_filter('Goal', h)), len(sh(h)))),
        ('Corners', lambda h: len(ev_filter('Corner', h))), ('Offsides', lambda h: len(ev_filter('Offside', h))),
        ('Fouls committed', lambda h: len(ev_filter('Foul', h))),
        ('Yellow / red cards', lambda h: [sum(1 for r in MINE if r['card_color'] == 'yellow' and (h is None or r['period'] == h)),
                                          sum(1 for r in MINE if r['card_color'] == 'red' and (h is None or r['period'] == h))]),
    ])
    t = find(tabs, 'Chance creation')
    block('Chance creation', t, [
        ('Key passes (last pass before a shot)', lambda h: chain_shot(h)),
        ('Assists', lambda h: sum(1 for c in chains(h) if END[c]['event_type'] == 'Goal')),
        ('Goals from open play', lambda h: sum(1 for r in ev_filter('Goal', h) if r['goal_type'] == 'open_play')),
        ('Shots not from a passing chain', lambda h: len(sh(h)) - chain_shot(h)),
    ])
    t = find(tabs, 'Defence')
    block('Defence', t, [
        ('Interceptions', lambda h: len(ev_filter('Interception', h))), ('Clearances', lambda h: len(ev_filter('Clearance', h))),
        ('Blocks', lambda h: len(ev_filter('Block', h))), ('Goalkeeper saves', lambda h: len(ev_filter('Save', h))),
        ('Held / deflected', lambda h: [sum(1 for r in ev_filter('Save', h) if r['outcome'] == 'held'),
                                        sum(1 for r in ev_filter('Save', h) if r['outcome'] == 'deflected')]),
    ])
    t = find(tabs, 'Transitions')
    rm = rowmap(t)
    for j, h in ((2, '1st half'), (3, '2nd half')):
        ints = ev_filter('Interception', h)
        z = [sum(1 for r in ints if third(pitch_ax(r, h)) == k) for k in range(3)]
        ck.cmp('Transitions', 'Interceptions (low / medium / high)', h, z, rm['Interceptions (low / medium / high)'][j])
        ck.cmp('Transitions', 'Interceptions in opponent half', h, sum(1 for r in ints if pitch_ax(r, h) >= 0.5), rm['Interceptions in opponent half'][j])
    t = find(tabs, 'Duels')
    block('Duels', t, [
        ('Duels / won', lambda h: [len(ev_filter('Duel', h)), sum(1 for r in ev_filter('Duel', h) if r['outcome'] == 'won')]),
        ('Aerial duels / won', lambda h: [sum(1 for r in ev_filter('Duel', h) if r['duel_type'] == 'aerial'),
                                          sum(1 for r in ev_filter('Duel', h) if r['duel_type'] == 'aerial' and r['outcome'] == 'won')]),
        ('Ground duels / won', lambda h: [sum(1 for r in ev_filter('Duel', h) if r['duel_type'] == 'grounded'),
                                          sum(1 for r in ev_filter('Duel', h) if r['duel_type'] == 'grounded' and r['outcome'] == 'won')]),
    ])
    t = find(tabs, 'Possession', 2)
    rm = rowmap(t)
    spells = []
    # possession time = sum of Hammersmith run lengths (consecutive Possession rows with the same tag count as one spell)
    for half in H:
        rows = sorted([r for r in EV if r['period'] == half and r['possession'] != ''], key=lambda r: (r['t'], -r['i']))
        last = max(r['t'] for r in EV if r['period'] == half)
        state = None
        for r in rows:
            if r['possession'] != state:
                if state is not None:
                    spells.append((state, start, r['t']))
                state, start = r['possession'], r['t']
        spells.append((state, start, last))
    ham = [b - a for s, a, b in spells if s == 'Hammersmith Fc']
    oop = sum(b - a for s, a, b in spells if s == 'Out of play')
    ck.cmp('Possession', 'Ball possession, %', 'Total', rhu(poss_pct()), rm['Ball possession, %'][1])
    ck.cmp('Possession', '1st half', 'value', rhu(poss_pct('1st half')), rm['1st half'][1])
    ck.cmp('Possession', '2nd half', 'value', rhu(poss_pct('2nd half')), rm['2nd half'][1])
    ck.cmp_text('Possession', 'Possession time (mm:ss)', 'value', mmss(sum(ham)), rm['Possession time (mm:ss)'][1])
    ck.cmp_text('Possession', 'Average possession duration', 'value', mmss(sum(ham) / len(ham)), rm['Average possession duration'][1])
    ck.cmp_text('Possession', 'Out-of-play time', 'value', mmss(oop), rm['Out-of-play time'][1])

    # ---- substitutions and minutes played
    subs = sorted([r for r in EV if r['event_type'] == 'Substitution'], key=lambda r: r['t'])
    starters = {r['player'] for r in EV if r['period'] == '1st half' and r['player'] and r['event_type'] != 'Substitution'}
    end_t = HB['2nd half'][1]
    on = {n: [[0, None]] for n in starters}
    for s in subs:
        on[s['player']][-1][1] = s['t']
        on.setdefault(s['sub_in'], []).append([s['t'], None])
    mins = {n: sum((b if b is not None else end_t) - a for a, b in iv) for n, iv in on.items()}
    t = findh(tabs, ['#', 'Time', 'Half', 'Off', 'On'])
    for i, s in enumerate(subs, 1):
        row = t[i]
        ck.cmp_text('Substitutions', f'sub {i}', 'time', f"{s['t'] // 60}:{s['t'] % 60:02d}", row[1])
        ck.cmp_text('Substitutions', f'sub {i}', 'off', f"{LABEL[s['player']]}  {s['player']}", row[3])
        ck.cmp_text('Substitutions', f'sub {i}', 'on', f"{LABEL[s['sub_in']]}  {s['sub_in']}", row[4])

    # ---- player stats table
    order = sorted(JERSEY, key=lambda n: (JERSEY[n], LABEL[n]))
    t = findh(tabs, ['#', 'Player', 'Appearance'])
    rm = {r[0] + '|' + r[1]: r for r in t[1:]}
    goals_all = ev_filter('Goal')
    shots_all = shots()
    key_by = Counter(PASSES[c][-1]['player'] for c in END if END[c]['event_type'] in ('Shot', 'Goal'))
    for n in order:
        r = rm[LABEL[n] + '|' + n]
        pl = lambda k: [x for x in ev_filter(k) if x['player'] == n]
        s_ = [x for x in shots_all if x['player'] == n]
        d_ = pl('Duel')
        pa = [p for c in PASSES for p in PASSES[c] if p['player'] == n]
        pcmp = [p for p in pa if p['pass_completed'] == 'yes']
        tab = 'Player stats'
        ck.cmp(tab, n, 'Mins', rhu(mins[n] / 60), r[3])
        ck.cmp(tab, n, 'Goals', len([x for x in goals_all if x['player'] == n]), r[4])
        ck.cmp(tab, n, 'Assists', len([x for x in goals_all if x['assist'] == n]), r[5])
        ck.cmp(tab, n, 'Shots / on target', [len(s_), sum(1 for x in s_ if on_target(x))] if s_ else 0, r[6])
        ck.cmp(tab, n, 'Chances created', key_by.get(n, 0), r[7])
        ck.cmp(tab, n, 'Passes comp/att', [len(pcmp), len(pa)], r[8])
        ck.cmp(tab, n, 'Pass %', pc(len(pcmp), len(pa)), r[9])
        w_ = sum(1 for x in d_ if x['outcome'] == 'won')
        ck.cmp(tab, n, 'Duels / won', [len(d_), w_, pc(w_, len(d_))] if d_ else 0, r[10])
        ck.cmp(tab, n, 'Interceptions', len(pl('Interception')), r[11])
        ck.cmp(tab, n, 'Clearances', len(pl('Clearance')), r[12])
        ck.cmp(tab, n, 'Blocks', len(pl('Block')), r[13])
        ck.cmp(tab, n, 'Fouls', len(pl('Foul')), r[14])
        ck.cmp(tab, n, 'Offsides', len(pl('Offside')), r[15])
        ck.cmp(tab, n, 'Corners', len(pl('Corner')), r[16])
    tot = rm['|Team total']
    ck.cmp('Player stats', 'Team total', 'Goals', len(goals_all), tot[4])
    ck.cmp('Player stats', 'Team total', 'Shots / on target', [len(shots_all), sum(1 for x in shots_all if on_target(x))], tot[6])
    ck.cmp('Player stats', 'Team total', 'Passes comp/att', [len(completed(attempts())), len(attempts())], tot[8])
    ck.cmp('Player stats', 'Team total', 'Interceptions', len(ev_filter('Interception')), tot[11])

    # ---- passing by player
    t = findh(tabs, ['#', 'Player', 'Passes attempted'])
    rm = {r[0] + '|' + r[1]: r for r in t[1:]}
    ender = Counter()
    for c in END:
        o = END[c]['event_type']
        who = PASSES[c][-1]['player'] if o == 'Missed pass' else END[c]['player'] if o in ('Shot', 'Goal', 'Them') else None
        if who:
            ender[who] += 1
    receivers = defaultdict(Counter)
    for c, ps_ in PASSES.items():
        for k, p in enumerate(ps_):
            if p['pass_completed'] != 'yes':
                continue
            rcv = ps_[k + 1]['player'] if k + 1 < len(ps_) else (END[c]['player'] if END[c]['event_type'] in ('Shot', 'Goal', 'Them') else None)
            if rcv and rcv != p['player']:
                receivers[p['player']][rcv] += 1
    for n in order:
        r = rm[LABEL[n] + '|' + n]
        mine = [(c, p) for c in PASSES for p in PASSES[c] if p['player'] == n]
        att = len(mine)
        done = sum(1 for c, p in mine if p['pass_completed'] == 'yes')
        tab = 'Passing by player'
        ck.cmp(tab, n, 'Attempted', att, r[2])
        ck.cmp(tab, n, 'Completed', done, r[3])
        ck.cmp(tab, n, 'Not completed', att - done, r[4])
        ck.cmp(tab, n, 'Completion %', pc(done, att), r[5])
        mr = lambda reason: sum(1 for c, p in mine if p['pass_completed'] == 'no' and END[c]['miss_reason'] == reason)
        ck.cmp(tab, n, 'Intercepted / out', [mr('intercepted'), mr('out')] if att - done else 0, r[6])
        for j, h in ((7, '1st half'), (8, '2nd half')):
            a = [p for c, p in mine if HALF_OF[c] == h]
            ck.cmp(tab, n, f'{h} comp/att', [sum(1 for p in a if p['pass_completed'] == 'yes'), len(a)] if a else 0, r[j])
        kp = sum(1 for c, p in mine if END[c]['event_type'] in ('Shot', 'Goal') and p is PASSES[c][-1])
        ck.cmp(tab, n, 'Final pass to a shot', kp, r[9])
        ck.cmp(tab, n, 'Assists', sum(1 for c, p in mine if END[c]['event_type'] == 'Goal' and p is PASSES[c][-1]), r[10])
        opp = sum(1 for c, p in mine if p['pass_completed'] == 'yes' and pitch_ax(p, HALF_OF[c]) >= 0.5)
        ck.cmp(tab, n, 'Completed in opposition half', opp, r[11])
        inv = len({c for c, p in mine})
        started = sum(1 for c in END if PASSES[c][0]['player'] == n)
        ck.cmp(tab, n, 'Chains involved / started', [inv, started], r[12])
        ck.cmp(tab, n, 'Chains ended', ender.get(n, 0), r[13])
        top = receivers[n].most_common()
        topn = top[0][1] if top else None
        found = re.findall(r'\((\d+)\)', r[14])
        okname = bool(top) and any(r[14].startswith(k) for k, v in top if v == topn)
        ck.rows.append({'table': tab, 'row': n, 'col': 'Main target', 'expected': f'{top[0][0]} ({topn})' if top else '-', 'found': r[14],
                        'ok': okname and found == [str(topn)] if top else r[14] == '-'})

    # ---- goalkeeper
    t = findh(tabs, ['#', 'Time', 'Half', 'Save type'])
    saves = sorted(ev_filter('Save'), key=lambda r: r['t'])
    for i, s in enumerate(saves, 1):
        ck.cmp_text('Goalkeeper saves', f'save {i}', 'time', f"{s['t'] // 60}:{s['t'] % 60:02d}", t[i][1])
        ck.cmp_text('Goalkeeper saves', f'save {i}', 'type', s['outcome'].capitalize(), t[i][3])
    # ---- passing overview blocks
    t = find(tabs, 'Passing', 4)
    rm = rowmap(t)
    thirds_ = lambda h, k: [sum(1 for p in attempts(h) if third(pitch_ax(p, HALF_OF[int(p['chain_number'])])) == k and (only is None or p['pass_completed'] == only))
                            for only in (None,)]
    block('Passing', t, [
        ('Passes attempted', lambda h: len(attempts(h))), ('Passes completed', lambda h: len(completed(attempts(h)))),
        ('Passes not completed', lambda h: len(attempts(h)) - len(completed(attempts(h)))),
        ('Pass completion, %', lambda h: pc(len(completed(attempts(h))), len(attempts(h)))),
        ('Intercepted / went out', lambda h: [sum(1 for c in chains(h) if END[c]['miss_reason'] == 'intercepted'), sum(1 for c in chains(h) if END[c]['miss_reason'] == 'out')]),
        ('Completed in own half', lambda h: sum(1 for p in completed(attempts(h)) if pitch_ax(p, HALF_OF[int(p['chain_number'])]) < 0.5)),
        ('Completed in opposition half', lambda h: sum(1 for p in completed(attempts(h)) if pitch_ax(p, HALF_OF[int(p['chain_number'])]) >= 0.5)),
        ('Completed / attempted from own third', lambda h: [sum(1 for p in completed(attempts(h)) if third(pitch_ax(p, HALF_OF[int(p['chain_number'])])) == 0),
                                                          sum(1 for p in attempts(h) if third(pitch_ax(p, HALF_OF[int(p['chain_number'])])) == 0)]),
        ('Completed / attempted from middle third', lambda h: [sum(1 for p in completed(attempts(h)) if third(pitch_ax(p, HALF_OF[int(p['chain_number'])])) == 1),
                                                             sum(1 for p in attempts(h) if third(pitch_ax(p, HALF_OF[int(p['chain_number'])])) == 1)]),
        ('Completed / attempted from attacking third', lambda h: [sum(1 for p in completed(attempts(h)) if third(pitch_ax(p, HALF_OF[int(p['chain_number'])])) == 2),
                                                                sum(1 for p in attempts(h) if third(pitch_ax(p, HALF_OF[int(p['chain_number'])])) == 2)]),
        ('Final pass to a shot / assists', lambda h: [chain_shot(h), sum(1 for c in chains(h) if END[c]['event_type'] == 'Goal')]),
    ])
    t = find(tabs, 'Passing chains', 4)
    oc = lambda h, o: sum(1 for c in chains(h) if END[c]['event_type'] == o)
    cmpl = lambda c: n_completed_in_chain(c)
    block('Passing chains', t, [
        ('Passing chains', lambda h: len(chains(h))),
        ('Ended in a shot / goal', lambda h: [oc(h, 'Shot'), oc(h, 'Goal')]),
        ('Ended with Enfield Old winning the ball (Them)', lambda h: oc(h, 'Them')),
        ('Ended out of play / stoppage', lambda h: [oc(h, 'Out of play'), oc(h, 'Stoppage')]),
        ('Average completed passes per chain', lambda h: round(sum(cmpl(c) for c in chains(h)) / len(chains(h)) + 1e-9, 1)),
        ('Chains of 3+ / 5+ / 10+ completed passes', lambda h: [sum(1 for c in chains(h) if cmpl(c) >= k) for k in (3, 5, 10)]),
        ('Chains lost on the first pass (missed straight away)', lambda h: sum(1 for c in chains(h) if END[c]['event_type'] == 'Missed pass' and cmpl(c) == 0)),
    ])
    # ---- chains by length
    t = find(tabs, 'Completed passes in chain')
    buckets = [('0', 0, 0), ('1', 1, 1), ('2', 2, 2), ('3-4', 3, 4), ('5-6', 5, 6), ('7-9', 7, 9), ('10+', 10, 99)]
    for row, (lab, lo, hi) in zip(t[1:8], buckets):
        cs = [c for c in END if lo <= cmpl(c) <= hi]
        exp = [len(cs), sum(1 for c in cs if HALF_OF[c] == '1st half'), sum(1 for c in cs if HALF_OF[c] == '2nd half')] + \
              [sum(1 for c in cs if END[c]['event_type'] == o) for o in ('Shot', 'Goal', 'Them', 'Missed pass', 'Out of play', 'Stoppage')]
        for j, e in enumerate(exp):
            ck.cmp('Chains by length', lab, t[0][1 + j], e, row[1 + j])
    # ---- longest chains
    t = findh(tabs, ['#', 'Ended', 'Half', 'Completed passes'])
    top = sorted(END, key=lambda c: (-cmpl(c), T_OF[c] if True else 0))[:8]
    for i, c in enumerate(top, 1):
        row = t[i]
        ck.cmp_text('Longest chains', f'#{i}', 'ended', f"{T_OF[c] // 60}:{T_OF[c] % 60:02d}", row[1])
        ck.cmp('Longest chains', f'#{i}', 'completed passes', cmpl(c), row[3])
        seq = ' › '.join(CLASH.get(p['player'], p['jersey_number']) for p in PASSES[c])
        ck.cmp_text('Longest chains', f'#{i}', 'sequence', seq, row[4])
    # ---- who ended chains
    t = findh(tabs, ['#', 'Player', 'Chains ended'])
    rm = {r[1]: r for r in t[1:]}
    for n in order:
        if ender.get(n) is None:
            continue
        mp = sum(1 for c in END if END[c]['event_type'] == 'Missed pass' and PASSES[c][-1]['player'] == n)
        other = lambda o: sum(1 for c in END if END[c]['event_type'] == o and END[c]['player'] == n)
        r = rm[n]
        ck.cmp('Who ended the chains', n, 'Chains ended', ender[n], r[2])
        ck.cmp('Who ended the chains', n, 'Missed pass', mp, r[3].split('(')[0])
        ck.cmp('Who ended the chains', n, 'Them', other('Them'), r[4])
        ck.cmp('Who ended the chains', n, 'Shot', other('Shot'), r[5])
        ck.cmp('Who ended the chains', n, 'Goal', other('Goal'), r[6])
    # ---- key pass list
    t = findh(tabs, ['#', 'Time', 'Half', 'Passer', 'Shooter'])
    kp = sorted([c for c in END if END[c]['event_type'] in ('Shot', 'Goal')], key=lambda c: (c > 0 and HALF_OF[c], T_OF[c]))
    kp = sorted(kp, key=lambda c: (HALF_OF[c] != '1st half', T_OF[c]))
    for i, c in enumerate(kp, 1):
        row = t[i]
        ck.cmp_text('Key pass list', f'#{i}', 'time', f"{T_OF[c] // 60}:{T_OF[c] % 60:02d}", row[1])
        ck.cmp_text('Key pass list', f'#{i}', 'passer', f"{CLASH.get(PASSES[c][-1]['player'], PASSES[c][-1]['jersey_number'])}  {PASSES[c][-1]['player']}", row[3])
        ck.cmp_text('Key pass list', f'#{i}', 'shooter', END[c]['player'], row[4])
    # ---- shots: KPI, by player, list
    t = find(tabs, 'Total', 6)
    s_all = shots()
    ck.cmp('Shots KPI', 'Total', 'Total', len(s_all), t[1][0])
    ck.cmp('Shots KPI', 'Total', 'On target', [sum(1 for r in s_all if on_target(r)), pc(sum(1 for r in s_all if on_target(r)), len(s_all))], t[1][1])
    ck.cmp('Shots KPI', 'Total', 'Wide', [sum(1 for r in s_all if r['outcome'] == 'off_target'), pc(sum(1 for r in s_all if r['outcome'] == 'off_target'), len(s_all))], t[1][3])
    ck.cmp('Shots KPI', 'Total', 'Blocked', [sum(1 for r in s_all if r['outcome'] == 'blocked'), pc(sum(1 for r in s_all if r['outcome'] == 'blocked'), len(s_all))], t[1][4])
    ck.cmp('Shots KPI', 'Total', 'Goals', len(ev_filter('Goal')), t[1][5])
    t = findh(tabs, ['#', 'Player', 'Shots', 'On target'])
    rm = {r[1]: r for r in t[1:] if r[1]}
    for n in {r['player'] for r in s_all}:
        q = [r for r in s_all if r['player'] == n]
        r = rm[n]
        ck.cmp('Shots by player', n, 'Shots', len(q), r[2])
        ck.cmp('Shots by player', n, 'On target', sum(1 for x in q if on_target(x)), r[3])
        ck.cmp('Shots by player', n, 'Goals', sum(1 for x in q if x['event_type'] == 'Goal'), r[4])
    t = findh(tabs, ['#', 'Time', 'Half', 'Player', 'Outcome'])
    s_sorted = sorted(s_all, key=lambda r: r['t'])
    for i, r in enumerate(s_sorted, 1):
        row = t[i]
        ck.cmp_text('Shot list', f'#{i}', 'time', f"{r['t'] // 60}:{r['t'] % 60:02d}", row[1])
        ck.cmp_text('Shot list', f'#{i}', 'player', r['player'], row[3])
        word = 'Goal' if r['event_type'] == 'Goal' else {'on_target': 'On target (saved)', 'off_target': 'Wide / off target', 'blocked': 'Blocked'}[r['outcome']]
        ck.cmp_text('Shot list', f'#{i}', 'outcome', word, row[4])
    # ---- goalkeeper stats, Aaron distribution, passing KPI strip
    t = findh(tabs, ['Stats', 'Total', '1st half', '2nd half'])
    block('Goalkeeper stats', t, [
        ('Saves', lambda h: len(ev_filter('Save', h))),
        ('Held', lambda h: sum(1 for r in ev_filter('Save', h) if r['outcome'] == 'held')),
        ('Deflected', lambda h: sum(1 for r in ev_filter('Save', h) if r['outcome'] == 'deflected')),
    ])
    t = findh(tabs, ['Aaron (#1)', 'Total', '1st half', '2nd half'])
    rm = rowmap(t)
    for j, h in enumerate(halves):
        mine = [(c, p) for c in PASSES for p in PASSES[c] if p['player'] == 'Aaron' and (h is None or HALF_OF[c] == h)]
        done = sum(1 for c, p in mine if p['pass_completed'] == 'yes')
        ck.cmp('Aaron distribution', 'Passes completed / attempted', cols3[j], [done, len(mine)], rm['Passes completed / attempted'][1 + j])
        ck.cmp('Aaron distribution', 'Pass completion, %', cols3[j], pc(done, len(mine)), rm['Pass completion, %'][1 + j])
        ck.cmp('Aaron distribution', 'Passing chains started', cols3[j], sum(1 for c in END if PASSES[c][0]['player'] == 'Aaron' and (h is None or HALF_OF[c] == h)),
               rm['Passing chains started'][1 + j])
        tg = Counter()
        for c, p in mine:
            if p['pass_completed'] == 'yes':
                k = PASSES[c].index(p)
                rcv = PASSES[c][k + 1]['player'] if k + 1 < len(PASSES[c]) else (END[c]['player'] if END[c]['event_type'] in ('Shot', 'Goal', 'Them') else None)
                if rcv and rcv != 'Aaron':
                    tg[rcv] += 1
        top3 = sorted(tg.values(), reverse=True)[:3]
        got = [int(x) for x in re.findall(r'(\d+)(?:,|$)', rm['Main targets (completed passes)'][1 + j])]
        ck.rows.append({'table': 'Aaron distribution', 'row': 'Main targets (counts)', 'col': cols3[j], 'expected': top3,
                        'found': rm['Main targets (completed passes)'][1 + j], 'ok': got == top3})
    t = findh(tabs, ['Passes attempted', 'Passes completed', 'Completion', 'Passing chains', 'Longest chain', 'Chains to a shot'])
    allp = attempts()
    ck.cmp('Passing KPI strip', 'strip', 'attempted', len(allp), t[1][0])
    ck.cmp('Passing KPI strip', 'strip', 'completed', len(completed(allp)), t[1][1])
    ck.cmp('Passing KPI strip', 'strip', 'completion %', pc(len(completed(allp)), len(allp)), t[1][2])
    ck.cmp('Passing KPI strip', 'strip', 'chains', len(END), t[1][3])
    ck.cmp('Passing KPI strip', 'strip', 'longest chain', max(n_completed_in_chain(c) for c in END), t[1][4])
    ck.cmp('Passing KPI strip', 'strip', 'chains to a shot', sum(1 for c in END if END[c]['event_type'] in ('Shot', 'Goal')), t[1][5])
    # ---- passing by 15-minute period
    t = find(tabs, '', 7, has_row='Passes attempted')
    rm = rowmap(t)
    for w in range(6):
        j = 1 + w
        col = f'W{w + 1}'
        ps_ = attempts(win=w)
        cs = chains(win=w)
        done = completed(ps_)
        tabn = 'Passing by 15-minute period'
        ck.cmp_text(tabn, 'Window length', col, mmss(WB[w][1] - WB[w][0]), rm['Window length (mm:ss)'][j])
        ck.cmp(tabn, 'Passes attempted', col, len(ps_), rm['Passes attempted'][j])
        ck.cmp(tabn, 'Passes completed', col, len(done), rm['Passes completed'][j])
        ck.cmp(tabn, 'in opposition half', col, sum(1 for p in done if pitch_ax(p, HALF_OF[int(p['chain_number'])]) >= 0.5), rm['in opposition half'][j])
        ck.cmp(tabn, 'Pass completion, %', col, pc(len(done), len(ps_)), rm['Pass completion, %'][j])
        ck.cmp(tabn, 'Passes not completed (intercepted / out)', col, [len(ps_) - len(done), sum(1 for c in cs if END[c]['miss_reason'] == 'intercepted'),
                                                                        sum(1 for c in cs if END[c]['miss_reason'] == 'out')], rm['Passes not completed (intercepted / out)'][j])
        ck.cmp(tabn, 'Passing chains', col, len(cs), rm['Passing chains'][j])
        oc_ = lambda o: sum(1 for c in cs if END[c]['event_type'] == o)
        ck.cmp(tabn, 'ending in a shot / goal', col, [oc_('Shot'), oc_('Goal')], rm['ending in a shot / goal'][j])
        ck.cmp(tabn, 'missed / lost / out / stoppage', col, [oc_('Missed pass'), oc_('Them'), oc_('Out of play'), oc_('Stoppage')],
               rm['missed pass / ball lost / out / stoppage'][j])
        ck.cmp(tabn, 'Average completed passes per chain', col, round(sum(n_completed_in_chain(c) for c in cs) / len(cs) + 1e-9, 1),
               rm['Average completed passes per chain'][j])
        ck.cmp(tabn, 'Longest chain', col, max(n_completed_in_chain(c) for c in cs), rm['Longest chain (completed passes)'][j])
        ck.cmp(tabn, 'Final pass to a shot', col, sum(1 for c in cs if END[c]['event_type'] in ('Shot', 'Goal')), rm['Final pass to a shot'][j])
    # ---- chains started by third
    t = findh(tabs, ['Chains started in / ending in a shot', 'Total', '1st half', '2nd half'])
    rm = rowmap(t)
    for k, lab in enumerate(['Own third', 'Middle third', 'Attacking third']):
        for j, h in enumerate(halves):
            cs = [c for c in END if (h is None or HALF_OF[c] == h) and third(pitch_ax(PASSES[c][0], HALF_OF[c])) == k]
            ck.cmp('Chains started', lab, cols3[j], [len(cs), sum(1 for c in cs if END[c]['event_type'] in ('Shot', 'Goal'))], rm[lab][1 + j])
    # ---- passing combinations
    t = findh(tabs, ['#', 'From', 'To', 'Completed passes'])
    pair_n = Counter()
    pair_h = defaultdict(Counter)
    for c, ps_ in PASSES.items():
        for k, p in enumerate(ps_):
            if p['pass_completed'] != 'yes':
                continue
            rcv = ps_[k + 1]['player'] if k + 1 < len(ps_) else (END[c]['player'] if END[c]['event_type'] in ('Shot', 'Goal', 'Them') else None)
            if rcv and rcv != p['player']:
                pair_n[(p['player'], rcv)] += 1
                pair_h[(p['player'], rcv)][HALF_OF[c]] += 1
    big = sorted([(k, v) for k, v in pair_n.items() if v >= 7], key=lambda kv: -kv[1])
    assert len(t) - 1 == len(big), (len(t), len(big))
    for i, ((a_, b_), v) in enumerate(big, 1):
        row = t[i]
        ck.cmp('Combinations', f'{a_} to {b_}', 'total', v, row[3])
        ck.cmp('Combinations', f'{a_} to {b_}', '1st half', pair_h[(a_, b_)]['1st half'], row[4])
        ck.cmp('Combinations', f'{a_} to {b_}', '2nd half', pair_h[(a_, b_)]['2nd half'], row[5])
        ck.cmp_text('Combinations', f'{a_} to {b_}', 'players', f'{a_}|{b_}', f'{row[1]}|{row[2]}')
    # ---- corners and fouls
    t = findh(tabs, ['#', 'Player', 'Corners taken'])
    cor = ev_filter('Corner')
    for row in t[1:-1]:
        n = row[1]
        q = [r for r in cor if r['player'] == n]
        ck.cmp('Corners', n, 'taken', len(q), row[2])
        ck.cmp('Corners', n, '1st half', sum(1 for r in q if r['period'] == '1st half'), row[3])
    ck.cmp('Corners', 'Total', 'taken', len(cor), t[-1][2])
    t = findh(tabs, ['#', 'Player', 'Event', 'Time', 'Half'])
    fo = sorted([r for r in MINE if r['event_type'] in ('Foul', 'Offside')], key=lambda r: r['t'])
    assert len(t) - 1 == len(fo), (len(t), len(fo))
    for i, r in enumerate(fo, 1):
        row = t[i]
        ck.cmp_text('Fouls and offsides', f'#{i}', 'time', f"{r['t'] // 60}:{r['t'] % 60:02d}", row[3])
        ck.cmp_text('Fouls and offsides', f'#{i}', 'player', r['player'], row[1])
    extra_checks(ck, tabs, subs, order, mins, ender, receivers)
    return ck.rows


def extra_checks(ck, tabs, subs, order, mins, ender, receivers):
    """Columns that the first pass did not cover: half columns, list numbering, totals rows, outcome words, appearance text."""
    ab = lambda p: p[:3]
    cols3 = ['Total', '1st half', '2nd half']
    # numbering of list tables
    for name, prefix in (('Substitutions', ['#', 'Time', 'Half', 'Off', 'On']), ('Goalkeeper saves', ['#', 'Time', 'Half', 'Save type']),
                         ('Longest chains', ['#', 'Ended', 'Half', 'Completed passes']), ('Key pass list', ['#', 'Time', 'Half', 'Passer', 'Shooter']),
                         ('Shot list', ['#', 'Time', 'Half', 'Player', 'Outcome']), ('Combinations', ['#', 'From', 'To', 'Completed passes'])):
        t = findh(tabs, prefix)
        for i, row in enumerate(t[1:], 1):
            ck.cmp_text(name, f'row {i}', '# (row number)', str(i), row[0])
    # substitutions / saves half
    t = findh(tabs, ['#', 'Time', 'Half', 'Off', 'On'])
    for i, sr in enumerate(subs, 1):
        ck.cmp_text('Substitutions', f'sub {i}', 'half', ab(sr['period']), t[i][2])
        ck.cmp_text('Substitutions', f'sub {i}', 'off (full name)', next(k for k, v in SHORT.items() if v == sr['player']), t[i][5])
        ck.cmp_text('Substitutions', f'sub {i}', 'on (full name)', next(k for k, v in SHORT.items() if v == sr['sub_in']), t[i][6])
    t = findh(tabs, ['#', 'Time', 'Half', 'Save type'])
    for i, sv in enumerate(sorted(ev_filter('Save'), key=lambda r: r['t']), 1):
        ck.cmp_text('Goalkeeper saves', f'save {i}', 'half', ab(sv['period']), t[i][2])
    # longest chains: half and outcome wording
    t = findh(tabs, ['#', 'Ended', 'Half', 'Completed passes'])
    top = sorted(END, key=lambda c: (-n_completed_in_chain(c), T_OF[c]))[:8]
    for i, c in enumerate(top, 1):
        o = END[c]['event_type']
        word = 'Missed pass by ' + PASSES[c][-1]['player'] if o == 'Missed pass' else 'Ball lost to Enfield Old' if o == 'Them' else o
        ck.cmp_text('Longest chains', f'#{i}', 'half', ab(HALF_OF[c]), t[i][2])
        ck.cmp_text('Longest chains', f'#{i}', 'outcome', word, t[i][5])
    # key pass list: half, completed passes in chain, shot outcome
    t = findh(tabs, ['#', 'Time', 'Half', 'Passer', 'Shooter'])
    kp = sorted([c for c in END if END[c]['event_type'] in ('Shot', 'Goal')], key=lambda c: (HALF_OF[c] != '1st half', T_OF[c]))
    shots_ = shots()
    word = {'on_target': 'On target', 'off_target': 'Off target', 'blocked': 'Blocked'}
    for i, c in enumerate(kp, 1):
        e = END[c]
        m = [r for r in shots_ if r['period'] == e['period'] and r['player'] == e['player'] and abs(r['t'] - e['t']) <= 5]
        res = 'Goal' if m[0]['event_type'] == 'Goal' else word[m[0]['outcome']]
        ck.cmp_text('Key pass list', f'#{i}', 'half', ab(HALF_OF[c]), t[i][2])
        ck.cmp('Key pass list', f'#{i}', 'completed passes in chain', n_completed_in_chain(c), t[i][6])
        ck.cmp_text('Key pass list', f'#{i}', 'shot outcome', res, t[i][5])
    # shot list half and 'key pass from'
    t = findh(tabs, ['#', 'Time', 'Half', 'Player', 'Outcome'])
    for i, r in enumerate(sorted(shots_, key=lambda r: r['t']), 1):
        ck.cmp_text('Shot list', f'#{i}', 'half', ab(r['period']), t[i][2])
        by = [PASSES[c][-1]['player'] for c in END if END[c]['event_type'] in ('Shot', 'Goal') and HALF_OF[c] == r['period']
              and END[c]['player'] == r['player'] and abs(T_OF[c] - r['t']) <= 5]
        ck.cmp_text('Shot list', f'#{i}', 'key pass from', by[0] if by else '-', t[i][5])
    # fouls and offsides: half and event wording
    t = findh(tabs, ['#', 'Player', 'Event', 'Time', 'Half'])
    for i, r in enumerate(sorted([r for r in MINE if r['event_type'] in ('Foul', 'Offside')], key=lambda r: r['t']), 1):
        ev = 'Offside' if r['event_type'] == 'Offside' else 'Foul committed' + (f" ({r['card_color']} card)" if r['card_color'] else '')
        ck.cmp_text('Fouls and offsides', f'#{i}', 'half', ab(r['period']), t[i][4])
        ck.cmp_text('Fouls and offsides', f'#{i}', 'event', ev, t[i][2])
    # corners second half column
    t = findh(tabs, ['#', 'Player', 'Corners taken'])
    cor = ev_filter('Corner')
    for row in t[1:-1]:
        q = [r for r in cor if r['player'] == row[1]]
        ck.cmp('Corners', row[1], '2nd half', sum(1 for r in q if r['period'] == '2nd half'), row[4])
    ck.cmp('Corners', 'Total', '1st half', sum(1 for r in cor if r['period'] == '1st half'), t[-1][3])
    ck.cmp('Corners', 'Total', '2nd half', sum(1 for r in cor if r['period'] == '2nd half'), t[-1][4])
    # who ended the chains: intercepted / out inside the brackets, and the totals row
    t = findh(tabs, ['#', 'Player', 'Chains ended'])
    rm = {r[1]: r for r in t[1:]}
    for n in order:
        if n not in ender:
            continue
        ints_ = sum(1 for c in END if END[c]['event_type'] == 'Missed pass' and PASSES[c][-1]['player'] == n and END[c]['miss_reason'] == 'intercepted')
        out_ = sum(1 for c in END if END[c]['event_type'] == 'Missed pass' and PASSES[c][-1]['player'] == n and END[c]['miss_reason'] == 'out')
        got = re.findall(r'\((\d+)/(\d+)\)', rm[n][3])
        ck.rows.append({'table': 'Who ended the chains', 'row': n, 'col': 'intercepted / out', 'expected': [ints_, out_], 'found': rm[n][3],
                        'ok': (got == [(str(ints_), str(out_))]) if ints_ + out_ else rm[n][3] == '-'})
    tot = rm['All players']
    ck.cmp('Who ended the chains', 'All players', 'Chains ended', sum(ender.values()), tot[2])
    ck.cmp('Who ended the chains', 'All players', 'Missed pass', sum(1 for c in END if END[c]['event_type'] == 'Missed pass'), tot[3].split('(')[0])
    ck.cmp('Who ended the chains', 'All players', 'Them', sum(1 for c in END if END[c]['event_type'] == 'Them'), tot[4])
    # passing by player: team total row
    t = findh(tabs, ['#', 'Player', 'Passes attempted'])
    tot = next(r for r in t if r[1] == 'Team total')
    allp = attempts()
    ck.cmp('Passing by player', 'Team total', 'Attempted', len(allp), tot[2])
    ck.cmp('Passing by player', 'Team total', 'Completed', len(completed(allp)), tot[3])
    ck.cmp('Passing by player', 'Team total', 'Not completed', len(allp) - len(completed(allp)), tot[4])
    ck.cmp('Passing by player', 'Team total', 'Completion %', pc(len(completed(allp)), len(allp)), tot[5])
    ck.cmp('Passing by player', 'Team total', 'Intercepted / out', [sum(1 for c in END if END[c]['miss_reason'] == 'intercepted'), sum(1 for c in END if END[c]['miss_reason'] == 'out')], tot[6])
    for j, h in ((7, '1st half'), (8, '2nd half')):
        a = attempts(h)
        ck.cmp('Passing by player', 'Team total', f'{h} comp/att', [len(completed(a)), len(a)], tot[j])
    ck.cmp('Passing by player', 'Team total', 'Chains involved', len(END), tot[12].split('/')[0])
    ck.cmp('Passing by player', 'Team total', 'Chains ended', sum(ender.values()), tot[13])
    # shots by player: percentage column
    t = findh(tabs, ['#', 'Player', 'Shots', 'On target'])
    for row in t[1:]:
        if row[1]:
            q = [r for r in shots_ if r['player'] == row[1]]
            ck.cmp('Shots by player', row[1], 'On target %', pc(sum(1 for r in q if on_target(r)), len(q)), row[5])
    # chains block: longest chain row with the time
    t = findh(tabs, ['Passing chains', 'Total', '1st half', '2nd half'])
    rm = rowmap(t)
    for j, h in enumerate([None, '1st half', '2nd half']):
        cs = chains(h)
        best = sorted(cs, key=lambda c: (-n_completed_in_chain(c), T_OF[c]))[0]
        ck.cmp_text('Passing chains', 'Longest chain (time)', cols3[j], f"{n_completed_in_chain(best)} ({T_OF[best] // 60}:{T_OF[best] % 60:02d})", rm['Longest chain, completed passes (time it ended)'][1 + j])
        ck.cmp('Passing chains', 'Average completed passes in chains ending in a shot', cols3[j],
               round(statistics_mean([n_completed_in_chain(c) for c in cs if END[c]['event_type'] in ('Shot', 'Goal')]) + 1e-9, 1),
               rm['Average completed passes in chains ending in a shot'][1 + j])
        ck.cmp('Passing chains', 'Ended on a missed pass (intercepted / out)', cols3[j],
               [sum(1 for c in cs if END[c]['event_type'] == 'Missed pass'), sum(1 for c in cs if END[c]['miss_reason'] == 'intercepted'), sum(1 for c in cs if END[c]['miss_reason'] == 'out')],
               rm['Ended on a missed pass (intercepted / out)'][1 + j])
    # chains by length: labels and totals row
    t = findh(tabs, ['Completed passes in chain', 'Chains'])
    for row, lab in zip(t[1:8], ['0', '1', '2', '3-4', '5-6', '7-9', '10+']):
        ck.cmp_text('Chains by length', lab, 'bucket label', lab, row[0])
    tr_ = t[8]
    ck.cmp('Chains by length', 'Total', 'chains', len(END), tr_[1])
    ck.cmp('Chains by length', 'Total', 'Shot', sum(1 for c in END if END[c]['event_type'] == 'Shot'), tr_[4])
    ck.cmp('Chains by length', 'Total', 'Missed pass', sum(1 for c in END if END[c]['event_type'] == 'Missed pass'), tr_[7])
    # player table: appearance wording
    t = findh(tabs, ['#', 'Player', 'Appearance'])
    starters = {r['player'] for r in EV if r['period'] == '1st half' and r['player'] and r['event_type'] != 'Substitution'}
    for row in t[1:-1]:
        n = row[1]
        off = any(sr['player'] == n for sr in subs)
        came = any(sr['sub_in'] == n for sr in subs)
        word = ('Started, off & on' if off and came else 'Started, subbed off' if off else 'Started') if n in starters else 'Subbed on'
        ck.cmp_text('Player stats', n, 'Appearance', word, row[2])
        ck.cmp_text('Player stats', n, '# (shirt label)', LABEL[n], row[0])
    for name, prefix in (('Shots by player', ['#', 'Player', 'Shots', 'On target']), ('Corners', ['#', 'Player', 'Corners taken']),
                         ('Fouls and offsides', ['#', 'Player', 'Event', 'Time', 'Half']), ('Who ended the chains', ['#', 'Player', 'Chains ended']),
                         ('Passing by player', ['#', 'Player', 'Passes attempted'])):
        for row in findh(tabs, prefix)[1:]:
            if row[1] in LABEL:
                ck.cmp_text(name, row[1], '# (shirt label)', LABEL[row[1]], row[0])


def statistics_mean(xs):
    return sum(xs) / len(xs)


if __name__ == '__main__':
    rows = run()
    bad = [r for r in rows if not r['ok']]
    print('cells checked', len(rows), 'mismatches', len(bad))
    for r in bad:
        print(r)
