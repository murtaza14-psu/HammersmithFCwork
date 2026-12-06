"""Passing analysis for Hammersmith FC vs Wiseman FC (17.10.2026).

Reads the two passing logs (1st half / 2nd half) and the match event log, and writes
passing/passing_metrics.json with every number used in the report's passing content.

HOW THE PASSING LOGS ARE READ
The logs record completed passes only: every Pass row is a pass that reached a team-mate.
Each chain is one uninterrupted run of completed Hammersmith passes. The chain has one end
row (event_type Them / Shot / Goal / Out of play / Stoppage) that carries the match time
and, for shots and goals, the shot location; it says what the player who received the last
pass did next (shot, lost the ball to Wiseman, played it out of play, or play stopped).
Pass rows carry the passer, where the pass was played from (pitch_x, pitch_y) and the
receiver. The receiver is recorded for every pass except the last one in a chain:
  * last pass of a chain ending in a Shot or Goal -> the receiver is the shooter. It is the
    key pass; 34 of the 37 match a shot in the event log within 4 s with this passer as the
    assist, which is how the shooter is identified.
  * last pass of any other chain -> the receiver is not recorded.
Passes carry no time of their own, so each pass takes its chain's end time (used only
for the 15-minute periods).

COORDINATES
pitch_x / pitch_y are fractions of pitch.svg (5001 x 3258), as recorded: Hammersmith
attack left -> right (towards x = 1) in the 1st half and right -> left in the 2nd half.
For zones the 2nd half is turned round (x -> 1 - x, y -> 1 - y) so attack_x always means
distance towards the opposition goal and attack_y = 0 is Hammersmith's left touchline.
Thirds use the same split as the interception zones in the report: attack_x < 1/3 own
third, < 2/3 middle third, otherwise attacking third.
"""
import json
import os

import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # match folder (parent of scripts/)
OUT = os.path.join(HERE, 'passing')
os.makedirs(OUT, exist_ok=True)

FILES = {'1st half': 'Hammersmith_FC_vs_Wiseman_FC_2026-10-17_passing.csv',
         '2nd half': 'Hammersmith_Smith_FC_2nd_Half_vs_Wiseman_2026-10-17_passing.csv'}
HALVES = ['1st half', '2nd half']
PERIODS = ['1-15', '16-30', '31-45+', '46-60', '61-75', '76-90+']
OUTCOMES = ['Shot', 'Goal', 'Them', 'Out of play', 'Stoppage']
THIRDS = ['Own third', 'Middle third', 'Attacking third']


def period_of(half, minute):
    """Same bins as the report's 15-minute table (31-45+ and 76-90+ include stoppage time)."""
    if half == '1st half':
        return '1-15' if minute < 15 else '16-30' if minute < 30 else '31-45+'
    return '46-60' if minute < 60 else '61-75' if minute < 75 else '76-90+'


def third_of(ax):
    return 'Own third' if ax < 1 / 3 else 'Middle third' if ax < 2 / 3 else 'Attacking third'


def channel_of(ay):
    return 'Left' if ay < 1 / 3 else 'Centre' if ay < 2 / 3 else 'Right'


def clock(sec):
    return f'{int(sec) // 60}:{int(sec) % 60:02d}'


def load():
    rows = []
    for half, name in FILES.items():
        raw = pd.read_csv(os.path.join(HERE, 'data', name))
        assert (raw['period'] == half).all()
        raw['half'] = half
        rows.append(raw)
    raw = pd.concat(rows, ignore_index=True)

    ends = raw[raw['event_type'] != 'Pass'].copy()
    ends['t'] = (ends['match_minute'] * 60 + ends['match_second']).astype(int)
    chains = ends.rename(columns={'event_type': 'outcome', 'pitch_x': 'shot_x', 'pitch_y': 'shot_y'})
    chains = chains[['half', 'chain_number', 't', 'match_minute', 'outcome', 'chain_length', 'shot_x', 'shot_y']]
    assert (chains['outcome'] == ends['chain_outcome']).all()
    assert not chains.duplicated(['half', 'chain_number']).any()

    passes = raw[raw['event_type'] == 'Pass'].drop(columns=['match_minute', 'match_second'])
    passes = passes.merge(chains, on=['half', 'chain_number'], suffixes=('', '_c'))
    passes = passes.sort_values(['half', 'chain_number', 'pass_in_chain']).reset_index(drop=True)
    passes['jersey_number'] = passes['jersey_number'].astype(int)
    passes['pass_in_chain'] = passes['pass_in_chain'].astype(int)

    # integrity: every chain has passes 1..n, and each receiver is the next passer
    for (h, c), g in passes.groupby(['half', 'chain_number']):
        assert list(g['pass_in_chain']) == list(range(1, len(g) + 1)) and len(g) == g['chain_length'].iloc[0]
        assert list(g['receiver_name'].iloc[:-1]) == list(g['player_name'].iloc[1:])
        assert pd.isna(g['receiver_name'].iloc[-1])
    assert len(chains) == passes.groupby(['half', 'chain_number']).ngroups
    return passes, chains


def match_shooters(passes, chains):
    """Shooter of each shot/goal-ending chain, from the event log: same half, within 5 s,
    and the event log's assist is the chain's last passer."""
    ev = pd.read_csv(os.path.join(HERE, 'data', 'Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv'), keep_default_na=False)
    ev = ev[ev['event_type'].isin(['Shot', 'Goal'])].copy()
    ev['t'] = ev['match_minute'].astype(int) * 60 + ev['match_second'].astype(int)
    ev['assist_name'] = ev['assist_name'].str.strip()
    last = passes.groupby(['half', 'chain_number']).tail(1).set_index(['half', 'chain_number'])
    shooter, shot_result, used = {}, {}, set()
    for c in chains[chains['outcome'].isin(['Shot', 'Goal'])].itertuples():
        passer = last.loc[(c.half, c.chain_number), 'player_name']
        cand = ev[(ev['period'] == c.half) & ((ev['t'] - c.t).abs() <= 5) & (ev['assist_name'] == passer)
                  & ~ev.index.isin(used)]
        if len(cand):
            m = cand.loc[(cand['t'] - c.t).abs().idxmin()]
            used.add(m.name)
            shooter[(c.half, c.chain_number)] = m['player_name']
            shot_result[(c.half, c.chain_number)] = 'goal' if m['event_type'] == 'Goal' else m['outcome']
    return shooter, shot_result, len(ev)


def enrich(passes, chains, shooter):
    p = passes
    p['is_last'] = p['pass_in_chain'] == p['chain_length']
    p['key_pass'] = p['is_last'] & p['outcome'].isin(['Shot', 'Goal'])
    p['assist'] = p['is_last'] & (p['outcome'] == 'Goal')
    # receiver of a key pass = the shooter from the event log (when matched)
    p['receiver_full'] = p['receiver_name']
    for (h, c), s in shooter.items():
        p.loc[(p['half'] == h) & (p['chain_number'] == c) & p['is_last'], 'receiver_full'] = s
    p['period15'] = [period_of(h, m) for h, m in zip(p['half'], p['match_minute'])]
    second = p['half'] == '2nd half'
    p['attack_x'] = p['pitch_x'].where(~second, 1 - p['pitch_x'])
    p['attack_y'] = p['pitch_y'].where(~second, 1 - p['pitch_y'])
    p['third'] = p['attack_x'].map(third_of)
    p['channel'] = p['attack_y'].map(channel_of)
    p['opp_half'] = p['attack_x'] >= 0.5
    # a key pass ends where the shot was taken (shot location in the passing log)
    p['end_x'] = p['shot_x'].where(p['key_pass'])
    p['end_y'] = p['shot_y'].where(p['key_pass'])

    c = chains
    c['period15'] = [period_of(h, m) for h, m in zip(c['half'], c['match_minute'])]
    first = p[p['pass_in_chain'] == 1].set_index(['half', 'chain_number'])
    lastp = p[p['is_last']].set_index(['half', 'chain_number'])
    c['starter'] = [first.loc[(h, n), 'player_name'] for h, n in zip(c['half'], c['chain_number'])]
    c['start_x'] = [first.loc[(h, n), 'pitch_x'] for h, n in zip(c['half'], c['chain_number'])]
    c['start_y'] = [first.loc[(h, n), 'pitch_y'] for h, n in zip(c['half'], c['chain_number'])]
    c['start_attack_x'] = c['start_x'].where(c['half'] == '1st half', 1 - c['start_x'])
    c['last_player'] = [lastp.loc[(h, n), 'player_name'] for h, n in zip(c['half'], c['chain_number'])]
    c['sequence'] = [' > '.join(str(j) for j in p[(p['half'] == h) & (p['chain_number'] == n)]['jersey_number'])
                     for h, n in zip(c['half'], c['chain_number'])]
    c['to_shot'] = c['outcome'].isin(['Shot', 'Goal'])
    return p, c


def pct(a, b):
    return round(100 * a / b) if b else None


def team_block(p, c):
    n = len(p)
    longest = c.sort_values(['chain_length', 't'], ascending=[False, True]).iloc[0] if len(c) else None
    return {
        'passes': n,
        'chains': len(c),
        'chains_by_outcome': {o: int((c['outcome'] == o).sum()) for o in OUTCOMES},
        'chains_to_shot': int(c['to_shot'].sum()), 'chains_to_shot_pct': pct(int(c['to_shot'].sum()), len(c)),
        'avg_chain_length': round(n / len(c), 1) if len(c) else None,
        'avg_chain_length_to_shot': round(c[c['to_shot']]['chain_length'].mean(), 1) if c['to_shot'].any() else None,
        'longest_chain': int(longest['chain_length']) if longest is not None else None,
        'longest_chain_time': clock(longest['t']) if longest is not None else None,
        'chains_3plus': int((c['chain_length'] >= 3).sum()),
        'chains_5plus': int((c['chain_length'] >= 5).sum()),
        'chains_10plus': int((c['chain_length'] >= 10).sum()),
        'key_passes': int(p['key_pass'].sum()), 'assists': int(p['assist'].sum()),
        'opp_half_passes': int(p['opp_half'].sum()), 'own_half_passes': int((~p['opp_half']).sum()),
        'thirds': {t: int((p['third'] == t).sum()) for t in THIRDS},
    }


def main():
    passes, chains = load()
    shooter, shot_result, n_event_shots = match_shooters(passes, chains)
    p, c = enrich(passes, chains, shooter)

    M = {}
    M['total'] = team_block(p, c)
    M['by_half'] = {h: team_block(p[p['half'] == h], c[c['half'] == h]) for h in HALVES}
    M['by_period'] = {k: team_block(p[p['period15'] == k], c[c['period15'] == k]) for k in PERIODS}
    M['shot_chain_matching'] = {
        'shot_chains': int(c['to_shot'].sum()), 'matched_to_event_log': len(shooter),
        'unmatched': [f"{r.half} {clock(r.t)}" for r in c[c['to_shot']].itertuples() if (r.half, r.chain_number) not in shooter],
        'event_log_shots': n_event_shots,
    }

    # chain length buckets vs outcome
    buckets = [('1', 1, 1), ('2', 2, 2), ('3-4', 3, 4), ('5-6', 5, 6), ('7-9', 7, 9), ('10+', 10, 99)]
    M['length_buckets'] = []
    for lab, lo, hi in buckets:
        s = c[(c['chain_length'] >= lo) & (c['chain_length'] <= hi)]
        M['length_buckets'].append({'bucket': lab, 'chains': len(s),
                                    **{o: int((s['outcome'] == o).sum()) for o in OUTCOMES},
                                    'to_shot': int(s['to_shot'].sum()), 'to_shot_pct': pct(int(s['to_shot'].sum()), len(s)),
                                    '1st half': int((s['half'] == '1st half').sum()), '2nd half': int((s['half'] == '2nd half').sum())})

    # longest chains
    top = c.sort_values(['chain_length', 't'], ascending=[False, True]).head(8)
    M['longest_chains'] = [{'half': r.half, 'chain': int(r.chain_number), 'time': clock(r.t), 'passes': int(r.chain_length),
                            'outcome': r.outcome, 'sequence': r.sequence} for r in top.itertuples()]

    # players
    roster = p.groupby('jersey_number')['player_name'].agg(lambda s: s.iloc[0])
    players = []
    for j, name in roster.sort_index().items():
        q = p[p['jersey_number'] == j]
        got = (p['receiver_full'] == name) & (p['player_name'] != name)     # a player's pass to himself is not 'received'
        targets = q[q['receiver_full'].notna() & (q['receiver_full'] != name)]['receiver_full'].value_counts()
        players.append({
            'jersey': int(j), 'name': name, 'passes': len(q),
            'halves': {h: int((q['half'] == h).sum()) for h in HALVES},
            'received': int(got.sum()), 'received_by_half': {h: int((got & (p['half'] == h)).sum()) for h in HALVES},
            'key_passes': int(q['key_pass'].sum()), 'assists': int(q['assist'].sum()),
            'opp_half_passes': int(q['opp_half'].sum()),
            'chains_involved': int(q.groupby(['half', 'chain_number']).ngroups),
            'chains_started': int((c['starter'] == name).sum()),
            'top_target': f"{targets.index[0]} ({targets.iloc[0]})" if len(targets) else '-',
        })
    M['players'] = players

    # passer -> receiver combinations (recorded receivers plus identified shooters of key passes; self-pass excluded)
    pairs = p[p['receiver_full'].notna() & (p['receiver_full'] != p['player_name'])]
    comb = pairs.groupby(['player_name', 'receiver_full', 'half']).size().unstack(fill_value=0)
    comb['total'] = comb.sum(axis=1)
    comb = comb.sort_values('total', ascending=False)
    M['combinations'] = [{'from': a, 'to': b, 'total': int(r['total']), '1st half': int(r.get('1st half', 0)),
                          '2nd half': int(r.get('2nd half', 0))} for (a, b), r in comb.iterrows()]
    M['receivers_known'] = int(len(pairs))
    M['self_passes'] = [{'half': r.half, 'chain': int(r.chain_number), 'time': clock(r.t), 'player': r.player_name}
                        for r in p[p['player_name'] == p['receiver_name']].itertuples()]

    # zones (3 thirds x 3 channels, attacking direction)
    M['zones'] = {h: {f'{t}|{ch}': int(((p['half'] == h) & (p['third'] == t) & (p['channel'] == ch)).sum())
                      for t in THIRDS for ch in ['Left', 'Centre', 'Right']} for h in HALVES}

    # chain starts by third and what followed
    M['chain_starts'] = {}
    for h in HALVES:
        s = c[c['half'] == h]
        M['chain_starts'][h] = {t: {'chains': int((s['start_attack_x'].map(third_of) == t).sum()),
                                    'to_shot': int(((s['start_attack_x'].map(third_of) == t) & s['to_shot']).sum())}
                                for t in THIRDS}

    with open(os.path.join(OUT, 'passing_metrics.json'), 'w') as f:
        json.dump(M, f, indent=1)
    p.to_csv(os.path.join(OUT, 'passes_enriched.csv'), index=False)
    c.to_csv(os.path.join(OUT, 'chains_enriched.csv'), index=False)
    pd.Series({f'{h}|{n}': v for (h, n), v in shot_result.items()}).to_csv(os.path.join(OUT, 'shot_results.csv'))
    return M, p, c


if __name__ == '__main__':
    M, p, c = main()
    t = M['total']
    print(f"Completed passes {t['passes']}, chains {t['chains']}, to shot {t['chains_to_shot']}, known receivers {M['receivers_known']}")
