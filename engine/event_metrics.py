"""Event-log numbers for the report (same definitions as the Wiseman notebook numbers.ipynb).

Written so it can be run on any match: events frame with team 'Hammersmith FC' and possession tags
'Hammersmith FC' / <opponent> / 'Out of play'. Windows follow the logged match clock: the 'period' column
decides the half and the minute decides the window (15:00 belongs to 15-30, 60:00 to 60-75, ...).

Validate on the Wiseman data:  python event_metrics.py <wiseman events csv> "Wiseman FC"
"""
import pandas as pd

TEAM = 'Hammersmith FC'
WINDOWS = ['W1', 'W2', 'W3', 'W4', 'W5', 'W6']          # 1st half: 0-15, 15-30, 30-HT; 2nd half: start-60, 60-75, 75-end


def window_of(period, t):
    m = t / 60
    if period == '1st half':
        return 'W1' if m < 15 else 'W2' if m < 30 else 'W3'
    return 'W4' if m < 60 else 'W5' if m < 75 else 'W6'


def half_bounds(ev):
    """start / end (s) of each half as logged: the earliest / latest logged row of the period."""
    d = ev[ev['period'] != '']
    return {p: (int(g['t'].min()), int(g['t'].max())) for p, g in d.groupby('period')}


def window_bounds(ev):
    hb = half_bounds(ev)
    a, b = hb['1st half'], hb['2nd half']
    return {'W1': (a[0], 900), 'W2': (900, 1800), 'W3': (1800, a[1]), 'W4': (b[0], 3600), 'W5': (3600, 4500), 'W6': (4500, b[1])}


def possession_intervals(ev):
    """(period, tag, start, end). A Possession event carries a tag from its time until the next Possession event;
    the last one of a half runs to the last logged row of that half (numbers.ipynb cell 0)."""
    rows = []
    for period, half in ev[ev['period'] != ''].groupby('period'):
        end_of_half = half['t'].max()
        poss = half[half['event_type'] == 'Possession'].assign(order=lambda d: -d.index).sort_values(['t', 'order'])   # file is newest-first
        start = poss['t'].tolist()
        stop = start[1:] + [end_of_half]
        rows += [(period, tag, a, b) for tag, a, b in zip(poss['possession'], start, stop)]
    return rows


def possession_pct(ev, period=None, lo=None, hi=None):
    """Report definition (checked against the Wiseman report): Hammersmith seconds as a share of the seconds in
    which either team had the ball; out-of-play time is not counted for either team."""
    mine = tot = 0.0
    for p, tag, a, b in possession_intervals(ev):
        if period and p != period:
            continue
        if lo is not None:
            a, b = max(a, lo), min(b, hi)
        if b <= a:
            continue
        if tag == 'Out of play':
            continue
        tot += b - a
        mine += (b - a) if tag == TEAM else 0
    return 100 * mine / tot if tot else None


def possession_spells(ev):
    """Possession spells (numbers.ipynb cell 18): runs of consecutive tagged events with the same tag."""
    end_of_half = ev[ev['period'] != ''].groupby('period')['t'].max()
    tagged = ev[ev['possession'] != ''].copy()
    tagged['order'] = -tagged.index
    rows = []
    for period, g in tagged.groupby('period'):
        g = g.sort_values(['t', 'order'])
        state = None
        for t, tag in zip(g['t'], g['possession']):
            if tag != state:
                if state is not None:
                    rows.append((period, state, start, t))
                state, start = tag, t
        rows.append((period, state, start, end_of_half[period]))
    s = pd.DataFrame(rows, columns=['period', 'team', 'start', 'end'])
    s['seconds'] = s['end'] - s['start']
    return s


def apply_possession_manual(E, cfg):
    """Possession that was not tagged for the whole match (match.json "possession_manual"): the analyst's match total and
    half / 15-minute values replace the tag-based ones; possession time, spell length and out-of-play time cannot be worked out."""
    pm = cfg.get('possession_manual')
    if pm:
        E['window_possession'] = {w: float(pm['windows'][w]) for w in WINDOWS}
        E['possession'] = {'total': float(pm['total']), '1st half': float(pm['halves']['1st half']), '2nd half': float(pm['halves']['2nd half'])}
        E['possession_time'] = None
    return E


def event_metrics(ev, flip_half='2nd half'):
    mine = ev[ev['team_name'] == TEAM]
    out = {'halves': {}, 'windows': {}}
    shots = mine[mine['event_type'].isin(['Shot', 'Goal'])].copy()
    shots.loc[shots['event_type'] == 'Goal', 'outcome'] = 'on_target'          # a goal is a shot on target
    duels = mine[mine['event_type'] == 'Duel']
    ints = mine[mine['event_type'] == 'Interception'].copy()
    saves = mine[mine['event_type'] == 'Save']
    px = pd.to_numeric(ints['pitch_x'], errors='coerce')
    ints['attack_x'] = px.where(ints['period'] != flip_half, 1 - px)
    ints['zone'] = pd.cut(ints['attack_x'], [-0.001, 1 / 3, 2 / 3, 1.001], right=False, labels=['Low', 'Mid', 'High'])

    def block(sel):
        s, d, i, c, sv = sel(shots), sel(duels), sel(ints), sel(mine), sel(saves)
        g = lambda e: int((c['event_type'] == e).sum())
        return {
            'goals': int((s['event_type'] == 'Goal').sum()),
            'shots': len(s), 'on_target': int((s['outcome'] == 'on_target').sum()),
            'saved': int(((s['outcome'] == 'on_target') & (s['event_type'] != 'Goal')).sum()),
            'off_target': int((s['outcome'] == 'off_target').sum()), 'blocked': int((s['outcome'] == 'blocked').sum()),
            'interceptions': len(i), 'int_zone': {z: int((i['zone'] == z).sum()) for z in ['Low', 'Mid', 'High']},
            'duels': len(d), 'duels_won': int((d['outcome'] == 'won').sum()), 'duels_lost': int((d['outcome'] == 'lost').sum()),
            'aerial': int((d['duel_type'] == 'aerial').sum()),
            'aerial_won': int(((d['duel_type'] == 'aerial') & (d['outcome'] == 'won')).sum()),
            'ground': int((d['duel_type'] == 'grounded').sum()),
            'ground_won': int(((d['duel_type'] == 'grounded') & (d['outcome'] == 'won')).sum()),
            'corners': g('Corner'), 'offsides': g('Offside'), 'fouls': g('Foul'), 'clearances': g('Clearance'),
            'blocks': g('Block'),
            'yellow': int((c['card_color'] == 'yellow').sum()), 'red': int((c['card_color'] == 'red').sum()),
            'saves': len(sv), 'held': int((sv['outcome'] == 'held').sum()), 'deflected': int((sv['outcome'] == 'deflected').sum()),
        }

    out['total'] = block(lambda f: f)
    for h in ('1st half', '2nd half'):
        out['halves'][h] = block(lambda f, h=h: f[f['period'] == h])
    for w in WINDOWS:
        out['windows'][w] = block(lambda f, w=w: f[[bool(p) and window_of(p, t) == w for p, t in zip(f['period'], f['t'])]])
    out['possession'] = {'total': possession_pct(ev), '1st half': possession_pct(ev, '1st half'),
                         '2nd half': possession_pct(ev, '2nd half')}
    wb = window_bounds(ev)
    out['window_possession'] = {w: possession_pct(ev, lo=wb[w][0], hi=wb[w][1]) for w in WINDOWS}
    out['window_bounds'] = wb
    sp = possession_spells(ev)
    mine_sp = sp[sp['team'] == TEAM]
    out['possession_time'] = {'seconds': float(mine_sp['seconds'].sum()), 'spells': int(len(mine_sp)),
                              'avg': float(mine_sp['seconds'].sum() / len(mine_sp)) if len(mine_sp) else 0.0,
                              'out_of_play': float(sp[sp['team'] == 'Out of play']['seconds'].sum()),
                              **{h: float(mine_sp[mine_sp['period'] == h]['seconds'].sum()) for h in ('1st half', '2nd half')}}
    out['half_bounds'] = half_bounds(ev)
    return out


if __name__ == '__main__':
    import sys
    ev = pd.read_csv(sys.argv[1], keep_default_na=False)
    ev['t'] = (pd.to_numeric(ev['match_minute'], errors='coerce').fillna(0).astype(int) * 60
               + pd.to_numeric(ev['match_second'], errors='coerce').fillna(0).astype(int))
    m = event_metrics(ev)
    print('possession', {k: round(v, 1) for k, v in m['possession'].items()})
    print('windows', {k: round(v) for k, v in m['window_possession'].items()})
    t = m['total']
    print({k: t[k] for k in ('goals', 'shots', 'on_target', 'off_target', 'blocked', 'interceptions', 'duels', 'duels_won',
                              'corners', 'offsides', 'fouls', 'clearances', 'saves')})
    print('windows shots', [m['windows'][w]['shots'] for w in WINDOWS], 'ints', [m['windows'][w]['interceptions'] for w in WINDOWS],
          'duels/won', [(m['windows'][w]['duels'], m['windows'][w]['duels_won']) for w in WINDOWS])
    print('int zones', t['int_zone'], 'poss time', round(m['possession_time']['seconds']), 'avg',
          round(m['possession_time']['avg'], 1), 'ooP', round(m['possession_time']['out_of_play']))
