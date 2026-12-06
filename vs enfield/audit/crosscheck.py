"""Audit part 2: do the two logs agree with each other, and is the data physically / logically possible?

Every test is a pure function of the two raw logs (lists of csv rows), so the same tests can be re-run on deliberately
damaged copies (injection_test.py) to measure what they can and cannot detect.
checks(ev, ps) -> {test_id: {'name', 'n', 'fail', 'items': [...]}}
"""
import math
from collections import Counter, defaultdict

SHORT = {'Aaron McGuigan': 'Aaron', 'Ruaridh Kay': 'Ruaridh', 'Kofi Gay': 'Kofi G', 'James Tullet': 'James', 'Charlie Joyce': 'Charlie',
         'Stavros Akriviadis': 'Stavros', 'Nick Wharton': 'Nick', 'Charles Frimpong': 'Charles', 'Azer Sedrak': 'Azer',
         'Oscar Kofi': 'Oscar K', 'Isiah Fraser': 'Isiah', 'Tom McGivern': 'Tom', 'Oscar Quaye': 'Oscar Q'}
PITCH_M = (105.0, 68.0)             # assumed pitch size in metres for distance plausibility (not given in the data)
HAM = 'Hammersmith Fc'


def nm(s):
    s = (s or '').strip()
    return SHORT.get(s, s)


def clock(t):
    return f'{int(t) // 60}:{int(t) % 60:02d}'


def prep(ev, ps):
    ev = [dict(r) for r in ev]
    ps = [dict(r) for r in ps]
    for i, r in enumerate(ev):
        r['i'] = i
        r['t'] = int(r['match_minute']) * 60 + int(r['match_second']) if r['match_minute'] != '' else None
        r['player'] = nm(r['player_name'])
    ends, passes = {}, defaultdict(list)
    for r in ps:
        r['player'] = nm(r['player_name'])
        r['receiver'] = nm(r['receiver_name'])
        c = int(r['chain_number'])
        if r['event_type'] == 'Pass':
            passes[c].append(r)
        else:
            r['t'] = int(r['match_minute']) * 60 + int(r['match_second'])
            ends[c] = r
    for c in passes:
        passes[c].sort(key=lambda r: int(r['pass_in_chain']))
    return ev, ps, ends, passes


def intervals(ev):
    out = []
    for half in ('1st half', '2nd half'):
        rows = [r for r in ev if r['period'] == half]
        last = max(r['t'] for r in rows)
        pos = sorted([r for r in rows if r['event_type'] == 'Possession'], key=lambda r: (r['t'], -r['i']))
        for k, r in enumerate(pos):
            out.append((half, r['possession'], r['t'], pos[k + 1]['t'] if k + 1 < len(pos) else last))
    return out


def states(iv, half, t0, t1):
    return {tag for h, tag, a, b in iv if h == half and a < t1 and b > t0}


def pxy(r, half=None):
    try:
        x, y = float(r['pitch_x']), float(r['pitch_y'])
    except (ValueError, KeyError):
        return None
    return (x, y)


def attack_x(x, half):
    return x if half == '1st half' else 1 - x


def metres(a, b):
    return math.hypot((a[0] - b[0]) * PITCH_M[0], (a[1] - b[1]) * PITCH_M[1])


def checks(ev_rows, ps_rows):
    ev, ps, ends, passes = prep(ev_rows, ps_rows)
    iv = intervals(ev)
    R = {}

    def reg(tid, name, n, items):
        R[tid] = {'name': name, 'n': n, 'fail': len(items), 'items': items}

    # ---- X0 structure of the passing log
    bad = []
    for c, ps_ in passes.items():
        e = ends[c]
        if len(ps_) != int(e['chain_length']):
            bad.append(f'chain {c}: {len(ps_)} pass rows vs chain_length {e["chain_length"]}')
        if [int(p['pass_in_chain']) for p in ps_] != list(range(1, len(ps_) + 1)):
            bad.append(f'chain {c}: pass_in_chain not 1..n')
        if [p['receiver'] for p in ps_[:-1]] != [p['player'] for p in ps_[1:]]:
            bad.append(f'chain {c}: a receiver is not the next passer')
        if any(p['pass_completed'] != 'yes' for p in ps_[:-1]):
            bad.append(f'chain {c}: an incomplete pass is not last')
        if (ps_[-1]['pass_completed'] == 'no') != (e['event_type'] == 'Missed pass'):
            bad.append(f'chain {c}: last-pass result disagrees with chain outcome {e["event_type"]}')
        if e['event_type'] == 'Missed pass' and e['miss_reason'] not in ('intercepted', 'out'):
            bad.append(f'chain {c}: missed pass without a reason')
        if e['event_type'] in ('Shot', 'Goal', 'Them') and not e['player']:
            bad.append(f'chain {c}: {e["event_type"]} chain without a named player')
    reg('X0', 'Passing-log structure (receiver = next passer, one missed pass per chain, last pass only, ...)', len(passes), bad)

    # ---- X1 / X2 possession log vs chain endings
    x1, x2 = [], []
    loss_n = 0
    for c, e in sorted(ends.items()):
        ham_before = HAM in states(iv, e['period'], e['t'] - 8, e['t'])
        if not ham_before:
            x1.append(f"chain {c} ({clock(e['t'])}, {e['event_type']}): possession log shows no Hammersmith possession in the 8 s before the chain end")
        kind = e['event_type']
        if kind in ('Them', 'Missed pass', 'Out of play', 'Stoppage'):
            loss_n += 1
            if not any(s != HAM for s in states(iv, e['period'], e['t'], e['t'] + 10)):
                x2.append(f"chain {c} ({clock(e['t'])}, {kind}{'/' + e['miss_reason'] if e['miss_reason'] else ''}): possession log still shows Hammersmith for 10 s after the chain end")
    reg('X1', 'Chain end falls while the possession log has Hammersmith in possession (previous 8 s)', len(ends), x1)
    reg('X2', 'After a chain ended in a loss / out / stoppage, the possession log leaves Hammersmith within 10 s', loss_n, x2)

    # ---- X3 shot chains vs event log
    es = [r for r in ev if r['event_type'] in ('Shot', 'Goal')]
    x3, used = [], set()
    n3 = 0
    for c, e in sorted(ends.items()):
        if e['event_type'] in ('Shot', 'Goal'):
            n3 += 1
            m = [r for r in es if r['period'] == e['period'] and r['player'] == e['player'] and abs(r['t'] - e['t']) <= 5 and r['i'] not in used]
            if len(m) != 1:
                x3.append(f"chain {c} ({clock(e['t'])}): {len(m)} matching shots in the event log")
            else:
                used.add(m[0]['i'])
                if (m[0]['event_type'] == 'Goal') != (e['event_type'] == 'Goal'):
                    x3.append(f"chain {c} ({clock(e['t'])}): goal / shot type differs between the logs")
    reg('X3', 'Shot / goal chain ends match an event-log shot or goal (same player, within 5 s, same type)', n3, x3)
    # ---- X18 assist attribution: the last completed pass of a Goal chain is by the event log's assist
    x18, n18 = [], 0
    for c, e in sorted(ends.items()):
        if e['event_type'] == 'Goal':
            m = [r for r in es if r['event_type'] == 'Goal' and r['period'] == e['period'] and r['player'] == e['player'] and abs(r['t'] - e['t']) <= 5]
            if m:
                n18 += 1
                if nm(m[0]['assist_name']) != passes[c][-1]['player']:
                    x18.append(f"chain {c} ({clock(e['t'])}): passing log last passer {passes[c][-1]['player']} vs event-log assist {nm(m[0]['assist_name']) or '(none)'}")
    reg('X18', 'Goal assists agree between the logs (last passer of the goal chain = event-log assist)', n18, x18)
    unmatched = [f"{r['period']} {clock(r['t'])} {r['player']} ({r['outcome'] or r['event_type']})" for r in es if r['i'] not in used]
    R['X3b'] = {'name': 'Event-log shots with no passing chain (informational)', 'n': len(es), 'fail': len(unmatched), 'items': unmatched}

    # ---- X4 interceptions -> Hammersmith in possession
    x4 = []
    ints = [r for r in ev if r['event_type'] == 'Interception']
    for r in ints:
        if HAM not in states(iv, r['period'], r['t'], r['t'] + 10):
            x4.append(f"{r['period']} {clock(r['t'])} {r['player']}: possession log never shows Hammersmith in the 10 s after the interception")
    reg('X4', 'After a Hammersmith interception the possession log shows Hammersmith with the ball (within 10 s)', len(ints), x4)

    # ---- X5 substitutions during stoppages
    x5 = []
    subs = [r for r in ev if r['event_type'] == 'Substitution']
    for r in subs:
        if 'Out of play' not in states(iv, r['period'], r['t'] - 10, r['t'] + 10):
            x5.append(f"{clock(r['t'])} {r['player']} off: no out-of-play spell within 10 s")
    reg('X5', 'Substitutions fall inside out-of-play spells (+/-10 s)', len(subs), x5)

    # ---- X6 set pieces and discipline versus ball state
    x6 = []
    corners = [r for r in ev if r['event_type'] == 'Corner']
    for r in corners:
        if 'Out of play' not in states(iv, r['period'], r['t'] - 20, r['t'] + 3):
            x6.append(f"corner {clock(r['t'])} {r['player']}: no out-of-play spell in the preceding 20 s")
    fouls = [r for r in ev if r['event_type'] in ('Foul', 'Offside')]
    for r in fouls:
        if not any(s != HAM for s in states(iv, r['period'], r['t'], r['t'] + 12)):
            x6.append(f"{r['event_type'].lower()} {clock(r['t'])} {r['player']}: ball still Hammersmith's for 12 s after")
    reg('X6', 'Corners follow an out-of-play spell; fouls / offsides by Hammersmith hand the ball over', len(corners) + len(fouls), x6)

    # ---- X7 players on the pitch
    starters = {r['player'] for r in ev if r['period'] == '1st half' and r['player'] and r['event_type'] != 'Substitution'}
    sub_list = sorted([r for r in subs], key=lambda r: r['t'])

    def on_pitch(t):
        s = set(starters)
        for r in sub_list:
            if r['t'] <= t:
                s.discard(nm(r['player_name']))
                s.add(nm(r['sub_in_name']))
        return s
    x7, n7 = [], 0
    for r in ev:
        if r['player'] and r['event_type'] not in ('Substitution',):
            n7 += 1
            if r['player'] not in on_pitch(r['t']):
                x7.append(f"event {clock(r['t'])} {r['event_type']} by {r['player']} who is not on the pitch")
    for c, ps_ in passes.items():
        t = ends[c]['t']
        for p in ps_:
            n7 += 1
            if p['player'] not in on_pitch(t) and p['player'] not in on_pitch(t - 25):
                x7.append(f"chain {c} ({clock(t)}): pass by {p['player']} who is not on the pitch")
    reg('X7', 'Events and passes are by players who are on the pitch (given the substitutions)', n7, x7)

    # ---- X8 coordinates
    x8, n8 = [], 0
    for r in ev:
        xy = pxy(r)
        if xy is None:
            continue
        n8 += 1
        if not (0 <= xy[0] <= 1 and 0 <= xy[1] <= 1):
            x8.append(f"event {clock(r['t'])} {r['event_type']}: coordinates outside the pitch {xy}")
    for c, ps_ in passes.items():
        for p in ps_:
            n8 += 1
            xy = pxy(p)
            if xy is None or not (0 <= xy[0] <= 1 and 0 <= xy[1] <= 1):
                x8.append(f"chain {c}: pass with missing / outside coordinates")
    reg('X8', 'All coordinates are inside the pitch', n8, x8)

    # ---- X9 shot plausibility (shot taken from own half is unusual, goals from far out)
    x9 = []
    for r in es:
        xy = pxy(r)
        ax = attack_x(xy[0], r['period'])
        if ax < 0.55:
            x9.append(f"{r['period']} {clock(r['t'])} {r['player']} ({r['outcome'] or r['event_type']}): shot recorded {round((1 - ax) * PITCH_M[0])} m from goal (attack_x {ax:.2f})")
    reg('X9', 'Shots recorded from the defending half or the centre circle (unusual; verify on video)', len(es), x9)

    # ---- X10 goalkeeper passes
    x10 = []
    gk = [p for c, ps_ in passes.items() for p in ps_ if p['player'] == 'Aaron']
    for p in gk:
        c = int(p['chain_number'])
        ax = attack_x(float(p['pitch_x']), ends[c]['period'])
        if ax > 0.45:
            x10.append(f"chain {c} ({clock(ends[c]['t'])}): goalkeeper pass recorded at attack_x {ax:.2f}")
    reg('X10', "Goalkeeper's passes start in his own half", len(gk), x10)

    # ---- X11 pass-to-pass distances inside a chain
    x11, n11 = [], 0
    for c, ps_ in passes.items():
        for a, b in zip(ps_[:-1], ps_[1:]):
            d = metres(pxy(a), pxy(b))
            n11 += 1
            if d > 55:
                x11.append(f"chain {c} ({clock(ends[c]['t'])}): pass {a['pass_in_chain']} -> {b['pass_in_chain']} ({a['player']} to {b['player']}) travels about {d:.0f} m")
    reg('X11', 'Consecutive completed passes are less than 55 m apart (assumed 105 x 68 m pitch)', n11, x11)

    # ---- X12 missed-pass end points versus reason
    x12, n12 = [], 0
    for c, e in ends.items():
        if e['event_type'] == 'Missed pass' and e['pitch_x'] != '':
            n12 += 1
            x, y = float(e['pitch_x']), float(e['pitch_y'])
            edge = min(y, 1 - y, x, 1 - x)
            if e['miss_reason'] == 'out' and edge > 0.12:
                x12.append(f"chain {c} ({clock(e['t'])}): 'out' but the end point is {edge * 68:.0f}+ m inside the pitch")
            if e['miss_reason'] == 'intercepted' and edge < 0.01:
                x12.append(f"chain {c} ({clock(e['t'])}): 'intercepted' but the end point is on the boundary")
    reg('X12', "Missed-pass end points agree with the reason ('out' near the boundary)", n12, x12)

    # ---- X13 chain numbers in time order
    x13 = []
    last = {}
    for c in sorted(ends):
        e = ends[c]
        key = e['period']
        if key in last and e['t'] < last[key][1]:
            x13.append(f"chain {c} ({clock(e['t'])}) ends before chain {last[key][0]} ({clock(last[key][1])})")
        last[key] = (c, e['t'])
    if ends and any(ends[c]['period'] == '1st half' for c in ends):
        first_second = min(c for c in ends if ends[c]['period'] == '2nd half')
        if any(ends[c]['period'] == '1st half' for c in ends if c > first_second):
            x13.append('a 1st-half chain is numbered after a 2nd-half chain')
    reg('X13', 'Chain numbers run in time order', len(ends), x13)

    # ---- X14 duplicate rows and same-second location conflicts
    x14 = []
    seen = defaultdict(list)
    for r in ev:
        if r['event_type'] != 'Possession':
            seen[(r['period'], r['t'], r['event_type'], r['player'])].append(r)
    for k, rows in seen.items():
        if len(rows) > 1:
            x14.append(f"{k[0]} {clock(k[1])}: {len(rows)} '{k[2]}' rows for {k[3] or '(no player)'}")
    byt = defaultdict(list)
    for r in ev:
        if r['event_type'] in ('Duel', 'Interception', 'Clearance', 'Block', 'Shot', 'Goal') and r['player']:
            byt[(r['period'], r['player'])].append(r)
    for k, rows in byt.items():
        rows.sort(key=lambda r: r['t'])
        for a, b in zip(rows[:-1], rows[1:]):
            dt = b['t'] - a['t']
            if dt <= 5 and metres(pxy(a), pxy(b)) > 5 + 8 * dt:
                x14.append(f"{k[0]} {k[1]}: {a['event_type']} at {clock(a['t'])} and {b['event_type']} at {clock(b['t'])} are {metres(pxy(a), pxy(b)):.0f} m apart ({dt} s)")
    reg('X14', 'No duplicated rows, and one player is not in two places at once (>8 m/s)', len(ev), x14)

    # ---- X15 event-log time order
    x15 = []
    ts = [(r['i'], r['t']) for r in ev if r['t'] is not None]
    for (i, a), (j, b) in zip(ts[:-1], ts[1:]):
        if b > a:
            x15.append(f'rows {i + 2} and {j + 2} of the file are out of order ({clock(a)} then {clock(b)}; the file is newest-first)')
    reg('X15', 'Event-log rows are in newest-first order', len(ts) - 1, x15)

    # ---- X16 coverage: Hammersmith possession spells with no chain
    sp = []
    for half in ('1st half', '2nd half'):
        tagged = sorted([r for r in ev if r['period'] == half and r['possession'] != ''], key=lambda r: (r['t'], -r['i']))
        end_of_half = max(r['t'] for r in ev if r['period'] == half)
        state = None
        for r in tagged:
            if r['possession'] != state:
                if state is not None:
                    sp.append((half, state, start, r['t']))
                state, start = r['possession'], r['t']
        sp.append((half, state, start, end_of_half))
    ham_sp = [s for s in sp if s[1] == HAM and s[3] - s[2] >= 10]
    x16 = []
    for half, _, a, b in ham_sp:
        if not any(e['period'] == half and a - 3 <= e['t'] <= b + 8 for e in ends.values()):
            x16.append(f"{half} {clock(a)}-{clock(b)} ({b - a} s): Hammersmith possession of 10 s or more with no chain in the passing log")
    reg('X16', 'Hammersmith possession spells of 10 s or more contain a passing chain (coverage of the passing log)', len(ham_sp), x16)

    # ---- X17 possession losses without a chain
    x17 = []
    changes = []
    prev = {}
    for r in sorted([r for r in ev if r['event_type'] == 'Possession'], key=lambda r: (r['period'], r['t'], -r['i'])):
        if prev.get(r['period']) == HAM and r['possession'] == 'Enfield Old':
            changes.append(r)
        prev[r['period']] = r['possession']
    for r in changes:
        if not any(e['period'] == r['period'] and abs(e['t'] - r['t']) <= 12 and e['event_type'] in ('Them', 'Missed pass') for e in ends.values()):
            x17.append(f"{r['period']} {clock(r['t'])}: possession passed to Enfield Old with no 'Them' / 'Missed pass' chain within 12 s")
    reg('X17', "Possession passing from Hammersmith to Enfield Old is explained by a 'Them' / 'Missed pass' chain (+/-12 s)", len(changes), x17)

    # descriptive
    oop = sum(b - a for h, tag, a, b in iv if tag == 'Out of play')
    tot = sum(b - a for h, tag, a, b in iv)
    R['_oop'] = {'oop': oop, 'total': tot}
    return R


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - r) / d, (c + r) / d)
