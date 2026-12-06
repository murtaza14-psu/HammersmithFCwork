"""Passing analysis for one match (opponent and date come from data/derived/match_config.json).

Reads the passing log and the event log and writes, into passing/:
  passing_metrics.json, passes_enriched.csv, chains_enriched.csv, shot_results.csv
with every number used in the report's passing content.

HOW THE PASSING LOG IS READ  (checked against the file by the asserts below)
  * Every 'Pass' row is one pass ATTEMPT by Hammersmith, with the place it was played from. pass_completed is
    yes / no. A pass that was not completed is always the LAST pass of its chain, and each chain holds at most one.
  * Each chain has one end row (event_type = chain_outcome):
      Missed pass  - the chain ended on a pass that was not completed. The end row carries miss_reason
                     (intercepted / out) and, for most, where the pass ended. The passer is responsible.
      Shot / Goal  - the receiver of the last completed pass shot / scored. The end row names that player and
                     holds the shot location. The last completed pass is the key pass (an assist for a goal).
      Them         - the receiver of the last completed pass lost the ball to the opposition. The end row names him.
      Out of play / Stoppage - the last completed pass was followed by a stoppage; nobody is responsible.
  * chain_length counts every pass attempt in the chain, including the missed one. In this report a chain's
    LENGTH is its number of COMPLETED passes (an unbroken run), so a chain that ended on a missed pass has
    chain_length - 1 completed passes; a chain that is only a missed pass has length 0.
  * The receiver of a completed pass is the next passer in the chain; for the last completed pass of a
    Shot / Goal / Them chain it is the player named on the end row.
  * Passes carry no time of their own, so each pass takes its chain's end time (used for the 15-minute windows).

COORDINATES  pitch_x / pitch_y are fractions of pitch.svg, kept as tagged. Normally Hammersmith attack left -> right in the 1st half and
right -> left in the 2nd (match.json 'first_half_direction' says if it was the other way round). For zones the half attacking right -> left is turned round (x -> 1 - x, y -> 1 - y) so attack_x always means
distance towards the opposition goal and attack_y = 0 is Hammersmith's left touchline.
"""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (FLIP_HALF, HALVES, round_half_up, PASS_DIR, PERIODS, DataError, clock, jersey_label, load_events, load_passing)  # noqa: E402
from event_metrics import window_of  # noqa: E402

PERIOD_OF_WINDOW = dict(zip(['W1', 'W2', 'W3', 'W4', 'W5', 'W6'], PERIODS))
OUTCOMES = ['Shot', 'Goal', 'Them', 'Missed pass', 'Out of play', 'Stoppage']
THIRDS = ['Own third', 'Middle third', 'Attacking third']
CHANNELS = ['Left', 'Centre', 'Right']
os.makedirs(PASS_DIR, exist_ok=True)


def third_of(ax):
    return 'Own third' if ax < 1 / 3 else 'Middle third' if ax < 2 / 3 else 'Attacking third'


def channel_of(ay):
    return 'Left' if ay < 1 / 3 else 'Centre' if ay < 2 / 3 else 'Right'


def pct(a, b):
    return round_half_up(100 * a / b) if b else None


def load():
    raw = load_passing()
    raw['half'] = raw['period']
    cn = pd.to_numeric(raw['chain_number'], errors='coerce')
    if cn.isna().any():
        raise DataError('Passing log: chain_number is empty or not a number in file rows ' + ', '.join(str(i + 2) for i in raw.index[cn.isna()][:12]))
    raw['chain_number'] = raw['chain_number'].astype(int)
    ends = raw[raw['event_type'] != 'Pass'].copy()
    if (pd.to_numeric(ends['match_minute'], errors='coerce').isna() | pd.to_numeric(ends['match_second'], errors='coerce').isna()).any():
        raise DataError('Passing log: a chain end row (Shot / Goal / Them / Missed pass / Out of play / Stoppage) has no time.')
    ends['t'] = ends['match_minute'].astype(int) * 60 + ends['match_second'].astype(int)
    for c in ('pitch_x', 'pitch_y'):
        ends[c] = pd.to_numeric(ends[c], errors='coerce')
    chains = ends.rename(columns={'event_type': 'outcome', 'pitch_x': 'shot_x', 'pitch_y': 'shot_y', 'player_name': 'end_player',
                                  'chain_length': 'attempts'})
    chains = chains[['half', 'chain_number', 't', 'outcome', 'attempts', 'shot_x', 'shot_y', 'end_player', 'miss_reason']]
    chains['miss_reason'] = chains['miss_reason'].replace('', pd.NA)
    chains['end_player'] = chains['end_player'].replace('', pd.NA)
    if not len(chains):
        raise DataError('Passing log: no chain end rows found.')
    dup = chains[chains.duplicated(['half', 'chain_number'], keep=False)]
    if len(dup):
        raise DataError('Passing log: a chain number is used twice in the same half: ' +
                        ', '.join(sorted({f'{h} chain {c}' for h, c in zip(dup['half'], dup['chain_number'])})[:10]))
    differ = [f'{h} chain {c}' for h, c, a, b in zip(chains['half'], chains['chain_number'], chains['outcome'], ends['chain_outcome'].values) if a != b]
    if differ:
        raise DataError("Passing log: a chain's end row type differs from its chain_outcome: " + ', '.join(differ[:10]))
    chains['attempts'] = pd.to_numeric(chains['attempts'], errors='coerce')
    if chains['attempts'].isna().any():
        raise DataError('Passing log: chain_length is empty on the end row of some chains.')
    chains['match_minute'] = chains['t'] // 60

    p = raw[raw['event_type'] == 'Pass'].drop(columns=['match_minute', 'match_second', 'miss_reason', 'chain_outcome']).copy()
    n_pass = len(p)
    p = p.merge(chains[['half', 'chain_number', 't', 'match_minute', 'outcome', 'miss_reason']], on=['half', 'chain_number'])
    if len(p) != n_pass:
        raise DataError(f'Passing log: {n_pass - len(p)} Pass row(s) belong to a chain that has no end row (Shot / Goal / Them / '
                        'Missed pass / Out of play / Stoppage) in the same half.')
    try:
        p['pass_in_chain'] = p['pass_in_chain'].astype(int)
        p['jersey_number'] = p['jersey_number'].astype(int)
        p['pitch_x'] = p['pitch_x'].astype(float)
        p['pitch_y'] = p['pitch_y'].astype(float)
    except ValueError as e:
        raise DataError(f'Passing log: a Pass row has an empty or non-numeric pass_in_chain / jersey_number / pitch_x / pitch_y ({e}).')
    p['completed'] = p['pass_completed'] == 'yes'
    if not set(p['pass_completed']) <= {'yes', 'no'}:
        raise DataError("Passing log: pass_completed must be 'yes' or 'no' on every Pass row.")
    p['jlabel'] = [jersey_label(n, j) for n, j in zip(p['player_name'], p['jersey_number'])]
    # the file lists each chain's last pass first; put chains in time order with passes 1..n
    p = p.sort_values(['half', 'chain_number', 'pass_in_chain']).reset_index(drop=True)

    # ---- integrity of the structure described above (every problem is listed, then the report stops)
    problems = []
    for (h, c), g in p.groupby(['half', 'chain_number']):
        n = int(chains[(chains['half'] == h) & (chains['chain_number'] == c)]['attempts'].iloc[0])
        where = f'{h} chain {c} (ends {clock(g["t"].iloc[0])})'
        if list(g['pass_in_chain']) != list(range(1, n + 1)):
            problems.append(f'{where}: the end row says {n} passes but the Pass rows are numbered {list(g["pass_in_chain"])}')
            continue
        if list(g['receiver_name'].iloc[:-1]) != list(g['player_name'].iloc[1:]):
            problems.append(f'{where}: a pass names a receiver who is not the next passer')
        if g['receiver_name'].iloc[-1] != '':
            problems.append(f'{where}: the last pass of a chain should have no receiver name')
        if not g['completed'].iloc[:-1].all():
            problems.append(f'{where}: a pass that is not completed is followed by more passes (only the last pass can be missed)')
        out = g['outcome'].iloc[0]
        if (not g['completed'].iloc[-1]) != (out == 'Missed pass'):
            problems.append(f'{where}: the chain ends as "{out}" but its last pass is {"not " if not g["completed"].iloc[-1] else ""}completed')
    for h, c in sorted(set(zip(chains['half'], chains['chain_number'])) - set(zip(p['half'], p['chain_number']))):
        problems.append(f'{h} chain {c}: has an end row but no Pass rows')
    if problems:
        raise DataError(f'Passing log: {len(problems)} chain(s) are not in the expected structure:\n  - ' + '\n  - '.join(problems[:20])
                        + ('\n  - ...' if len(problems) > 20 else ''))
    return p, chains


def match_shots(chains, ev):
    """Shot / goal chains matched to the event log (same player, same half, within 5 s) for the shot result."""
    es = ev[ev['event_type'].isin(['Shot', 'Goal'])].copy()
    used, result, unmatched = set(), {}, []
    for c in chains[chains['outcome'].isin(['Shot', 'Goal'])].itertuples():
        free = es[(es['period'] == c.half) & (es['player_name'] == c.end_player) & ~es.index.isin(used)]
        cand = free[(free['t'] - c.t).abs() <= 5]
        if not len(cand):                                  # a looser match: same player and half, within 20 s
            cand = free[(free['t'] - c.t).abs() <= 20]
        if not len(cand):
            unmatched.append(f'{c.half} {clock(c.t)} {c.end_player}')
            continue
        m = cand.iloc[(cand['t'] - c.t).abs().argsort().iloc[0]]
        used.add(m.name)
        result[(c.half, c.chain_number)] = 'goal' if m['event_type'] == 'Goal' else m['outcome']
    no_chain = es[~es.index.isin(used)]
    return result, no_chain, unmatched


def enrich(p, chains):
    # receivers of completed passes
    p['receiver'] = p['receiver_name'].replace('', pd.NA)
    last_idx = p.groupby(['half', 'chain_number']).tail(1).index
    endp = chains.set_index(['half', 'chain_number'])['end_player']
    for i in last_idx:
        if p.at[i, 'completed']:
            p.at[i, 'receiver'] = endp.get((p.at[i, 'half'], p.at[i, 'chain_number']))
    p['receiver_full'] = p['receiver']                      # name kept for the shared map code
    p['is_last'] = False
    p.loc[last_idx, 'is_last'] = True
    p['last_completed'] = p['completed'] & (p['is_last'] | ~p['completed'].shift(-1, fill_value=False))   # last completed of a chain
    p['key_pass'] = p['last_completed'] & p['outcome'].isin(['Shot', 'Goal'])
    p['assist'] = p['last_completed'] & (p['outcome'] == 'Goal')
    p['period15'] = [PERIOD_OF_WINDOW[window_of(h, t)] for h, t in zip(p['half'], p['t'])]
    second = p['half'] == FLIP_HALF          # the half attacked right -> left on pitch.svg is turned round
    p['attack_x'] = p['pitch_x'].where(~second, 1 - p['pitch_x'])
    p['attack_y'] = p['pitch_y'].where(~second, 1 - p['pitch_y'])
    p['third'] = p['attack_x'].map(third_of)
    p['channel'] = p['attack_y'].map(channel_of)
    p['opp_half'] = p['attack_x'] >= 0.5
    # where each pass ended: the next pass's start; the shot location for a key pass; the end row's spot for a missed pass
    nxt_x = p.groupby(['half', 'chain_number'])['pitch_x'].shift(-1)
    nxt_y = p.groupby(['half', 'chain_number'])['pitch_y'].shift(-1)
    cx = chains.set_index(['half', 'chain_number'])
    ex = [cx.at[(h, c), 'shot_x'] for h, c in zip(p['half'], p['chain_number'])]
    ey = [cx.at[(h, c), 'shot_y'] for h, c in zip(p['half'], p['chain_number'])]
    p['end_x'] = nxt_x
    p['end_y'] = nxt_y
    tail_known = p['is_last'] & (p['key_pass'] | ~p['completed'])
    p.loc[tail_known, 'end_x'] = pd.Series(ex, index=p.index)[tail_known]
    p.loc[tail_known, 'end_y'] = pd.Series(ey, index=p.index)[tail_known]

    c = chains.copy()
    c['period15'] = [PERIOD_OF_WINDOW[window_of(h, t)] for h, t in zip(c['half'], c['t'])]
    c['completed_passes'] = c['attempts'] - (c['outcome'] == 'Missed pass').astype(int)
    first = p[p['pass_in_chain'] == 1].set_index(['half', 'chain_number'])
    lastp = p[p['is_last']].set_index(['half', 'chain_number'])
    key = list(zip(c['half'], c['chain_number']))
    c['starter'] = [first.at[k, 'player_name'] for k in key]
    c['start_x'] = [first.at[k, 'pitch_x'] for k in key]
    c['start_y'] = [first.at[k, 'pitch_y'] for k in key]
    c['start_attack_x'] = c['start_x'].where(c['half'] != FLIP_HALF, 1 - c['start_x'])
    c['last_player'] = [lastp.at[k, 'player_name'] for k in key]
    # the player responsible for ending the chain
    c['ender'] = [lp if o == 'Missed pass' else ep if isinstance(ep, str) else '' for lp, o, ep in zip(c['last_player'], c['outcome'], c['end_player'])]
    c['sequence'] = [' > '.join(p[(p['half'] == h) & (p['chain_number'] == n)]['jlabel']) for h, n in key]
    c['to_shot'] = c['outcome'].isin(['Shot', 'Goal'])
    c['shot_ender_x'] = c['shot_x']
    return p, c


def team_block(p, c):
    done = p[p['completed']]
    n, d = len(p), len(done)
    mr = c[c['outcome'] == 'Missed pass']['miss_reason']
    longest = c.sort_values(['completed_passes', 't'], ascending=[False, True]).iloc[0] if len(c) else None
    s = c[c['completed_passes'] > 0]
    return {
        'attempted': n, 'completed': d, 'missed': n - d, 'completion_pct': pct(d, n),
        'missed_intercepted': int((mr == 'intercepted').sum()), 'missed_out': int((mr == 'out').sum()),
        'chains': len(c), 'chains_by_outcome': {o: int((c['outcome'] == o).sum()) for o in OUTCOMES},
        'chains_to_shot': int(c['to_shot'].sum()),
        'avg_completed_per_chain': round_half_up(d / len(c), 1) if len(c) else None,
        'avg_completed_to_shot': round_half_up(c[c['to_shot']]['completed_passes'].mean(), 1) if c['to_shot'].any() else None,
        'longest_chain': int(longest['completed_passes']) if longest is not None else None,
        'longest_chain_time': clock(longest['t']) if longest is not None else None,
        'chains_3plus': int((c['completed_passes'] >= 3).sum()), 'chains_5plus': int((c['completed_passes'] >= 5).sum()),
        'chains_10plus': int((c['completed_passes'] >= 10).sum()),
        'key_passes': int(p['key_pass'].sum()), 'assists': int(p['assist'].sum()),
        'opp_half_completed': int(done['opp_half'].sum()), 'own_half_completed': int((~done['opp_half']).sum()),
        'opp_half_attempted': int(p['opp_half'].sum()), 'opp_half_missed': int((p['opp_half'] & ~p['completed']).sum()),
        'thirds': {t: {'attempted': int((p['third'] == t).sum()), 'completed': int(((p['third'] == t) & p['completed']).sum()),
                       'missed': int(((p['third'] == t) & ~p['completed']).sum())} for t in THIRDS},
        'chains_ended_by_missed': int((c['outcome'] == 'Missed pass').sum()),
        'first_pass_missed': int(((c['outcome'] == 'Missed pass') & (c['completed_passes'] == 0)).sum()),
        'completed_chains_without_miss': int((c['outcome'] != 'Missed pass').sum()),
        'chains_with_3plus_completed': int((s['completed_passes'] >= 3).sum()),
    }


def main():
    ev = load_events()
    p, chains = load()
    shot_result, no_chain, unmatched = match_shots(chains, ev)
    p, c = enrich(p, chains)

    M = {}
    M['total'] = team_block(p, c)
    M['by_half'] = {h: team_block(p[p['half'] == h], c[c['half'] == h]) for h in HALVES}
    M['by_period'] = {k: team_block(p[p['period15'] == k], c[c['period15'] == k]) for k in PERIODS}
    M['shot_chain_matching'] = {'shot_chains': int(c['to_shot'].sum()), 'matched_to_event_log': len(shot_result),
                                'chain_shots_not_in_event_log': unmatched,
                                'event_log_shots': int(ev['event_type'].isin(['Shot', 'Goal']).sum()),
                                'event_shots_without_chain': [f"{r.period} {clock(r.t)} {r.player_name} ({r.outcome or r.event_type})"
                                                              for r in no_chain.itertuples()]}

    # chain length (completed passes) vs outcome
    buckets = [('0', 0, 0), ('1', 1, 1), ('2', 2, 2), ('3-4', 3, 4), ('5-6', 5, 6), ('7-9', 7, 9), ('10+', 10, 99)]
    M['length_buckets'] = []
    for lab, lo, hi in buckets:
        s = c[(c['completed_passes'] >= lo) & (c['completed_passes'] <= hi)]
        M['length_buckets'].append({'bucket': lab, 'chains': len(s), **{o: int((s['outcome'] == o).sum()) for o in OUTCOMES},
                                    'to_shot': int(s['to_shot'].sum()),
                                    '1st half': int((s['half'] == '1st half').sum()), '2nd half': int((s['half'] == '2nd half').sum())})

    top = c.sort_values(['completed_passes', 't'], ascending=[False, True]).head(8)
    M['longest_chains'] = [{'half': r.half, 'chain': int(r.chain_number), 'time': clock(r.t), 'passes': int(r.completed_passes),
                            'outcome': r.outcome, 'sequence': r.sequence, 'ender': r.ender} for r in top.itertuples()]

    # players
    roster = p.groupby('player_name')['jersey_number'].first()
    players = []
    for name, j in sorted(roster.items(), key=lambda kv: (kv[1], jersey_label(kv[0], kv[1]))):
        q = p[p['player_name'] == name]
        done = q[q['completed']]
        got = p[(p['receiver'] == name) & (p['player_name'] != name) & p['completed']]
        tg = done[done['receiver'].notna() & (done['receiver'] != name)]['receiver'].value_counts()
        mine_end = c[c['ender'] == name]
        miss_q = q[~q['completed']]
        players.append({
            'jersey': int(j), 'label': jersey_label(name, j), 'name': name,
            'attempted': len(q), 'completed': len(done), 'missed': len(miss_q), 'completion_pct': pct(len(done), len(q)),
            'missed_intercepted': int((miss_q['miss_reason'] == 'intercepted').sum()), 'missed_out': int((miss_q['miss_reason'] == 'out').sum()),
            'halves': {h: {'attempted': int((q['half'] == h).sum()), 'completed': int(((q['half'] == h) & q['completed']).sum())} for h in HALVES},
            'received': len(got), 'received_by_half': {h: int((got['half'] == h).sum()) for h in HALVES},
            'key_passes': int(q['key_pass'].sum()), 'assists': int(q['assist'].sum()),
            'opp_half_completed': int(done['opp_half'].sum()), 'opp_half_attempted': int(q['opp_half'].sum()),
            'chains_involved': int(q.groupby(['half', 'chain_number']).ngroups),
            'chains_started': int((c['starter'] == name).sum()),
            'top_target': f"{tg.index[0]} ({tg.iloc[0]})" if len(tg) else '-',
            'top_targets': [f'{k} {v}' for k, v in tg.head(3).items()],
            'ended': {'total': len(mine_end), **{o: int((mine_end['outcome'] == o).sum()) for o in ['Missed pass', 'Them', 'Shot', 'Goal']}},
        })
    M['players'] = players

    comb = p[p['completed'] & p['receiver'].notna() & (p['receiver'] != p['player_name'])]
    cg = comb.groupby(['player_name', 'receiver', 'half']).size().unstack(fill_value=0)
    cg['total'] = cg.sum(axis=1)
    cg = cg.sort_values('total', ascending=False)
    M['combinations'] = [{'from': a, 'to': b, 'total': int(r['total']), '1st half': int(r.get('1st half', 0)),
                          '2nd half': int(r.get('2nd half', 0))} for (a, b), r in cg.iterrows()]
    M['receivers_known'] = int(len(comb))
    M['self_passes'] = [{'half': r.half, 'chain': int(r.chain_number), 'time': clock(r.t), 'player': r.player_name, 'outcome': r.outcome}
                        for r in p[p['completed'] & (p['player_name'] == p['receiver'])].itertuples()]

    # zones (3 thirds x 3 channels, attacking direction): completed / attempted / missed from each zone
    M['zones'] = {h: {f'{t}|{ch}': int(((p['half'] == h) & (p['third'] == t) & (p['channel'] == ch) & p['completed']).sum())
                      for t in THIRDS for ch in CHANNELS} for h in HALVES}
    M['zones_attempted'] = {h: {f'{t}|{ch}': int(((p['half'] == h) & (p['third'] == t) & (p['channel'] == ch)).sum())
                                for t in THIRDS for ch in CHANNELS} for h in HALVES}
    M['chain_starts'] = {}
    for h in HALVES:
        s = c[c['half'] == h]
        M['chain_starts'][h] = {t: {'chains': int((s['start_attack_x'].map(third_of) == t).sum()),
                                    'to_shot': int(((s['start_attack_x'].map(third_of) == t) & s['to_shot']).sum())} for t in THIRDS}

    # who ended the chains
    ender_table = []
    for name in roster.index:
        e = c[c['ender'] == name]
        if len(e):
            ender_table.append({'name': name, 'label': jersey_label(name, roster[name]), 'total': len(e),
                                'Missed pass': int((e['outcome'] == 'Missed pass').sum()), 'Them': int((e['outcome'] == 'Them').sum()),
                                'Shot': int((e['outcome'] == 'Shot').sum()), 'Goal': int((e['outcome'] == 'Goal').sum()),
                                'intercepted': int((e['miss_reason'] == 'intercepted').sum()), 'out': int((e['miss_reason'] == 'out').sum())})
    M['enders'] = sorted(ender_table, key=lambda r: -r['total'])
    M['chains_without_ender'] = int((c['ender'] == '').sum())
    M['chain_outcome_by_ender_half'] = {h: {o: int(((c['half'] == h) & (c['outcome'] == o)).sum()) for o in OUTCOMES} for h in HALVES}
    # where chains were lost (missed passes with a known end point, and Them chains have no location)
    M['missed_end_known'] = int(p[~p['completed']]['end_x'].notna().sum())

    with open(os.path.join(PASS_DIR, 'passing_metrics.json'), 'w') as f:
        json.dump(M, f, indent=1)
    p.to_csv(os.path.join(PASS_DIR, 'passes_enriched.csv'), index=False)
    c.to_csv(os.path.join(PASS_DIR, 'chains_enriched.csv'), index=False)
    pd.Series({f'{h}|{n}': v for (h, n), v in shot_result.items()}).to_csv(os.path.join(PASS_DIR, 'shot_results.csv'))
    return M, p, c


if __name__ == '__main__':
    M, p, c = main()
    t = M['total']
    print(f"attempted {t['attempted']}, completed {t['completed']} ({t['completion_pct']}%), missed {t['missed']}, chains {t['chains']}, "
          f"to shot {t['chains_to_shot']}, receivers known {M['receivers_known']}")
    print('by half', {h: (M['by_half'][h]['attempted'], M['by_half'][h]['completed'], M['by_half'][h]['completion_pct']) for h in HALVES})
    print('by period', {k: (v['attempted'], v['completed'], v['completion_pct'], v['chains']) for k, v in M['by_period'].items()})
    print('buckets', [(b['bucket'], b['chains']) for b in M['length_buckets']])
    print('longest', [(l['passes'], l['half'], l['time'], l['outcome']) for l in M['longest_chains'][:4]])
    print('enders', [(e['name'], e['total']) for e in M['enders'][:6]], 'no ender', M['chains_without_ender'])
    print('self passes', M['self_passes']); print('unmatched event shots', M['shot_chain_matching'])
