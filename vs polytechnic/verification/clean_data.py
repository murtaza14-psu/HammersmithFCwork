"""Phase 2 - clean the Polytechnic data and write report/data_validation.txt.

Rules (from the brief)
  1. Names / jersey numbers: the event log is ground truth. Passing-log names are mapped to the closest event-log name
     (fuzzy match), then the jersey number is confirmed. Every mapping is logged.
  2. Goals: the event log only. Passing-log goal rows are not used.
  3. Shots: union of both files (same half, within 5 s). A shot found in one file only is kept and logged.
  4. A player who comes off and on again has two spells; minutes are the sum of the spells (nothing counted twice).
  5. Final score: Hammersmith's goals from the event log must equal the stated 5; the stated 3 conceded goals are in neither file.

Run from anywhere:  python verification/clean_data.py      (paths are relative to this file)
Reads  data/original/*.csv   (the files as received)     Writes  data/*.csv (cleaned), match.json, report/data_validation.txt
"""
import difflib
import glob
import json
import os
import shutil
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
MATCH = os.path.dirname(HERE)
DATA, ORIG, REPORT = (os.path.join(MATCH, p) for p in ('data', os.path.join('data', 'original'), 'report'))
os.makedirs(ORIG, exist_ok=True)
os.makedirs(REPORT, exist_ok=True)

STATED_SCORE = (5, 3)                       # Hammersmith 5 - 3 Polytechnic (brief)
SHOT_WINDOW = 5                             # seconds: same shot in both files


def find(kind):
    for d in (ORIG, DATA):
        hits = [f for f in glob.glob(os.path.join(d, '*.csv')) if ('passing' in f.lower()) == (kind == 'passing')]
        if hits:
            return hits[0]
    sys.exit(f'no {kind} file found')


# originals are kept untouched in data/original/
for f in glob.glob(os.path.join(DATA, '*.csv')):
    if not os.path.exists(os.path.join(ORIG, os.path.basename(f))):
        shutil.copy2(f, os.path.join(ORIG, os.path.basename(f)))
EV_NAME, PS_NAME = os.path.basename(find('events')), os.path.basename(find('passing'))
ev = pd.read_csv(os.path.join(ORIG, EV_NAME), dtype=str, keep_default_na=False)
ps = pd.read_csv(os.path.join(ORIG, PS_NAME), dtype=str, keep_default_na=False)
ev['tsec'] = pd.to_numeric(ev.match_minute) * 60 + pd.to_numeric(ev.match_second)
LOG = []                                    # (section, text)
log = lambda sec, txt: LOG.append((sec, txt))
clock = lambda s: f'{int(s) // 60}:{int(s) % 60:02d}'
jnum = lambda v: int(float(v)) if v not in ('', None) else None

# ---------------------------------------------------------------- 1. names and jersey numbers
ev_jersey = {}
for r in ev.itertuples():
    if r.player_name and r.jersey_number:
        ev_jersey.setdefault(r.player_name, set()).add(jnum(r.jersey_number))
canon = sorted({n for c in ('player_name', 'assist_name', 'sub_in_name') for n in ev[c] if n})
ps_jersey = {}
for r in ps.itertuples():
    if r.player_name and r.jersey_number:
        ps_jersey.setdefault(r.player_name, set()).add(jnum(r.jersey_number))
    if r.receiver_name and r.receiver_jersey:
        ps_jersey.setdefault(r.receiver_name, set()).add(jnum(r.receiver_jersey))

mapping = {}
for raw in sorted({n for c in ('player_name', 'receiver_name') for n in ps[c] if n}):
    if raw in canon:
        mapping[raw] = (raw, 1.0, 'exact')
        continue
    best = sorted(((difflib.SequenceMatcher(None, raw.casefold(), c.casefold()).ratio(), c) for c in canon), reverse=True)
    score, name = best[0]
    mapping[raw] = (name, score, 'fuzzy')
    if score - best[1][0] < 0.05:
        sys.exit(f'name {raw!r} is ambiguous between {best[0][1]} and {best[1][1]}')
for raw, (name, score, how) in mapping.items():
    pj = ps_jersey.get(raw, set())
    ej = ev_jersey.get(name)
    if ej is None:
        status = f'jersey {sorted(pj)} only in the passing file (event log has this player only as a substitute-in, with no shirt number)'
    elif pj <= ej:
        status = f'jersey {sorted(ej)} confirmed'
    else:
        sys.exit(f'jersey mismatch for {raw}: passing {pj} vs events {ej}')
    log('names', f'{raw!r} -> {name!r}  ({how}, similarity {score:.2f}; {status})' if how == 'fuzzy'
        else f'{raw!r} exact match; {status}')
for c in ('player_name', 'receiver_name'):
    ps[c] = ps[c].map(lambda n: mapping[n][0] if n else n)
jersey = {n: sorted(j)[0] for n, j in ev_jersey.items()}
for n in canon:
    if n not in jersey:
        j = {x for raw, (m, _, _) in mapping.items() if m == n for x in ps_jersey.get(raw, set())}
        if not j:
            sys.exit(f'no jersey number for {n}')
        jersey[n] = sorted(j)[0]
        log('flag', f'{n}: shirt {jersey[n]} comes from the passing file (not in the event log player columns)')

# ---------------------------------------------------------------- 2. goals (event log only)
goals = ev[ev.event_type == 'Goal'].sort_values('tsec')
GF = len(goals)
for r in ps[ps.event_type == 'Goal'].itertuples():
    log('goals', f'passing-log goal row ignored (event log is ground truth): {r.period} {r.match_minute}:{int(float(r.match_second)):02d} '
                 f'{r.player_name} (chain {r.chain_number})')

# ---------------------------------------------------------------- 3. shots: union of both files
ps['tsec'] = pd.to_numeric(ps.match_minute, errors='coerce') * 60 + pd.to_numeric(ps.match_second, errors='coerce')
ev_shots = ev[ev.event_type.isin(['Shot', 'Goal'])].copy()
ps_shots = ps[ps.event_type.isin(['Shot', 'Goal'])].copy()
used, added = set(), []
for r in ev_shots.sort_values('tsec').itertuples():
    cand = [(abs(p.tsec - r.tsec), i) for i, p in ps_shots.iterrows() if i not in used and p.period == r.period and p.player_name == r.player_name
            and abs(p.tsec - r.tsec) <= SHOT_WINDOW and (p.event_type == r.event_type or r.event_type == 'Shot' or p.event_type == 'Shot')]
    if cand:
        d, i = min(cand)
        used.add(i)
        log('shots', f'in both files: {r.event_type} {r.period[:3]} {clock(r.tsec)} {r.player_name} (passing log {clock(ps_shots.loc[i, "tsec"])}, '
                     f'{int(d)} s apart)')
    else:
        log('shots', f'EVENT LOG ONLY (kept): {r.event_type} {r.period[:3]} {clock(r.tsec)} {r.player_name}'
                     f'{" - " + r.outcome if r.outcome else ""} - no passing chain ends in this shot')
for i, p in ps_shots.iterrows():
    if i in used:
        continue
    if p.event_type == 'Goal':
        continue                                     # goals come from the event log only (rule 2)
    new = {c: '' for c in ev.columns}
    new.update(match_minute=str(int(p.match_minute)), match_second=str(int(p.match_second)), period=p.period,
               event_type='Shot', team_name=ev.team_name.iloc[0], player_name=p.player_name, jersey_number=str(jersey[p.player_name]),
               pitch_x=p.pitch_x, pitch_y=p.pitch_y, outcome='', tsec=p.tsec)
    added.append(new)
    log('shots', f'PASSING LOG ONLY (added to the event log, outcome not recorded): Shot {p.period[:3]} {clock(p.tsec)} {p.player_name} '
                 f'at x={float(p.pitch_x):.3f}, y={float(p.pitch_y):.3f} (chain {p.chain_number})')
    log('flag', f'Shot {clock(p.tsec)} {p.player_name} is only in the passing file; its result (on target / off target / blocked) is not '
                f'recorded anywhere, so it is left blank and shown as "Not recorded" in the report tables (and "Result not recorded" on the shot map), not estimated.')
ev_clean = pd.concat([ev, pd.DataFrame(added)], ignore_index=True) if added else ev.copy()
ev_clean = ev_clean.sort_values('tsec', ascending=False, kind='stable') if added else ev_clean            # file is newest-first
ev_clean.drop(columns='tsec').to_csv(os.path.join(DATA, EV_NAME), index=False)
ps.drop(columns='tsec').to_csv(os.path.join(DATA, PS_NAME), index=False)

# ---------------------------------------------------------------- 3b. other gaps found in the raw files
for r in ev[ev.event_type.isin(['Foul', 'Offside', 'Shot', 'Goal', 'Duel', 'Interception']) & (ev.pitch_x == '')].itertuples():
    log('flag', f'{r.event_type} by {r.player_name} at {r.period[:3]} {clock(r.tsec)} (event-log file row {r.Index + 2}) has no pitch_x / pitch_y. It is counted in '
                f'every table but cannot be drawn on the {r.event_type.lower()} map; no position is estimated.')
for r in ps[(ps.event_type == 'Them') & (ps.player_name == '')].itertuples():
    log('flag', f'Passing log chain {r.chain_number} ({r.period[:3]} {r.match_minute} min) ends with the ball lost to the opposition but names no player, so it '
                f'is counted among the chains "with nobody responsible" in the report.')
for g in goals.itertuples():                                      # assist in the event log vs last completed pass in the passing chain
    gp = ps_shots[(ps_shots.event_type == 'Goal') & (ps_shots.period == g.period) & (ps_shots.player_name == g.player_name) & ((ps_shots.tsec - g.tsec).abs() <= SHOT_WINDOW)]
    for p in gp.itertuples():
        ch = ps[(ps.chain_number == p.chain_number) & (ps.period == p.period) & (ps.event_type == 'Pass')]
        last = ch.sort_values('pass_in_chain', key=lambda v: pd.to_numeric(v)).iloc[-1]
        # the passer who set up the shooter is the player whose pass reached him: the receiver of the highest-numbered completed pass
        passer = last.player_name
        if (g.assist_name or '') != passer:
            log('flag', f'Goal {g.period[:3]} {clock(g.tsec)} {g.player_name}: event log assist = {g.assist_name or "none"}, passing log last completed pass '
                        f'(chain {p.chain_number}) = {passer}. Goals come from the event log; the report Assists / key-pass rows come from the passing log, so '
                        f'its Assists total ({int(((ps_shots.event_type == "Goal")).sum())}) is higher than the {int((ev.assist_name != "").sum())} assists named on the cover.')
    if not len(gp):
        log('flag', f'Goal {g.period[:3]} {clock(g.tsec)} {g.player_name} has no goal chain in the passing log, so it has no key pass / assist in the passing analysis.')

# ---------------------------------------------------------------- 4. substitutions and spells
subs = ev[ev.event_type == 'Substitution'].sort_values('tsec')
first_role = {}
for r in subs.itertuples():
    first_role.setdefault(r.player_name, 'off')
    first_role.setdefault(r.sub_in_name, 'on')
starters = sorted(n for n in canon if first_role.get(n) != 'on')
spells = {n: [[0, None]] for n in starters}
timeline = []
for r in subs.itertuples():
    off, on = r.player_name, r.sub_in_name
    spells[off][-1][1] = r.tsec
    spells.setdefault(on, []).append([r.tsec, None])
    timeline.append(f'{r.period[:3]} {clock(r.tsec)}  OFF #{jersey[off]} {off}   ON #{jersey[on]} {on}')
END_T = int(ev.tsec[ev.period == '2nd half'].max())
minutes = {n: sum((b if b is not None else END_T) - a for a, b in sp) for n, sp in spells.items()}
for n, sp in spells.items():
    if len(sp) > 1:
        log('subs', f'#{jersey[n]} {n}: {len(sp)} spells ' + ' + '.join(f'{clock(a)}-{clock(b if b is not None else END_T)}' for a, b in sp)
            + f' = {clock(minutes[n])} on the pitch (counted once)')
j11 = next(n for n in canon if jersey[n] == 11)
off11 = subs[subs.player_name == j11].tsec.iloc[0]
on11 = subs[subs.sub_in_name == j11].tsec.iloc[0]
after45 = sorted(int(t) for t in ev[(ev.player_name == j11) & (ev.tsec > 45 * 60) & (ev.tsec < off11)].tsec)
log('flag', f"Brief says jersey 11 comes off at 45'. The event log (ground truth) has #11 {j11} off at {clock(off11)} and back on at {clock(on11)}. "
            f"The event log is used (the user confirmed this). He has event rows after 45' while still on: " + ', '.join(clock(t) for t in after45) + '.')

# ---------------------------------------------------------------- 5. score
conceded = STATED_SCORE[1]
log('score', f'Hammersmith goals counted from the event log: {GF}. Stated final score: {STATED_SCORE[0]}-{STATED_SCORE[1]}. '
             + ('MATCH.' if GF == STATED_SCORE[0] else 'MISMATCH - STOP.'))
if GF != STATED_SCORE[0]:
    sys.exit(f'GOAL TALLY MISMATCH: event log has {GF} Hammersmith goals, the stated score says {STATED_SCORE[0]}. Not overriding.')
log('flag', f"Polytechnic's {conceded} goals are in neither file. The total ({conceded}) is taken from the stated score; how many fell in each "
            f"half was not supplied, so the per-half split is left as 'n/a' (not estimated).")

meta = {'opponent': 'Polytechnic', 'date': '2026-11-28', 'goals_against_total': conceded,
        'goalkeeper': next(n for n in canon if jersey[n] == 1)}
json.dump(meta, open(os.path.join(MATCH, 'match.json'), 'w', encoding='utf-8'), indent=2)

# ---------------------------------------------------------------- data_validation.txt
shots_all = ev_clean[ev_clean.event_type.isin(['Shot', 'Goal'])]
out = ['DATA VALIDATION - Hammersmith FC vs Polytechnic (2026-11-28)', '=' * 62, '',
       f'Event log  : {EV_NAME} ({len(ev)} rows as received, {len(ev_clean)} after cleaning)',
       f'Passing log: {PS_NAME} ({len(ps)} rows)', '']
out += ['FINAL PLAYER ROSTER (names and shirt numbers from the event log)', '-' * 62,
        f'{"#":>3}  {"Player":<18}{"Role":<18}{"Mins":>6}{"Goals":>7}{"Assists":>9}{"Shots":>7}{"On tgt":>8}']
for n in sorted(canon, key=lambda n: jersey[n]):
    g = int(((ev.event_type == 'Goal') & (ev.player_name == n)).sum())
    a = int(((ev.event_type == 'Goal') & (ev.assist_name == n)).sum())
    s = shots_all[shots_all.player_name == n]
    ot = int(((s.event_type == 'Goal') | (s.outcome == 'on_target')).sum())
    role = ('Started' if n in starters else 'Subbed on') + (', off & on' if len(spells[n]) > 1 and n in starters else '')
    out.append(f'{jersey[n]:>3}  {n:<18}{role:<18}{clock(minutes[n]):>6}{g:>7}{a:>9}{len(s):>7}{ot:>8}')
out += ['', f'Totals: goals {GF}, assists {int((ev.assist_name != "").sum())}, shots incl. goals {len(shots_all)} '
            f'(event log {int(ev.event_type.isin(["Shot", "Goal"]).sum())} + {len(added)} from the passing file)',
        'Minutes are on the match clock from 0:00 to the last logged event ' + clock(END_T) + '.', '']
out += ['GOALS (event log)', '-' * 62] + [f'{r.period[:3]} {clock(r.tsec):>6}  #{jersey[r.player_name]} {r.player_name}'
                                         + (f'  (assist: {r.assist_name})' if r.assist_name else '') for r in goals.itertuples()]
out += ['', 'SUBSTITUTION TIMELINE', '-' * 62] + timeline + ['']
titles = {'names': 'NAME MAPPINGS (passing file -> event file)', 'goals': 'GOALS', 'shots': 'SHOTS - UNION OF BOTH FILES',
          'subs': 'SPELLS (players who came off and on)', 'score': 'FINAL SCORE CHECK'}
for key, title in titles.items():
    out += [title, '-' * 62] + [f'  {t}' for s_, t in LOG if s_ == key] + ['']
out += ['DISCREPANCIES AND HOW THEY WERE RESOLVED', '-' * 62] + [f'  {i}. {t}' for i, (s_, t) in enumerate((x for x in LOG if x[0] == 'flag'), 1)]
out += ['', 'Other differences noted', '-' * 62,
        '  - Event log timestamps of shots/goals differ from the passing log by 0-3 s; the event log time is used.',
        '  - Event log has a Goal (Charlie Joyce 15:56) and a Shot (Ruaridh Kay 15:56, on target) in the same second; both are kept.',
        '  - Passing log has 4 goal rows against 5 in the event log; the event log is used.']
open(os.path.join(REPORT, 'data_validation.txt'), 'w', encoding='utf-8').write('\n'.join(out) + '\n')
print('\n'.join(out))
