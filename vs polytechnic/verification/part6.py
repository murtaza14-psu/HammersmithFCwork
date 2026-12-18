
# %% [markdown]
# ## 15. Charts: the plotted values against the CSV
# `capture_charts.py` runs the report's chart code with `savefig` intercepted and records what each chart really plots (bar heights,
# line values, labels, the matrix behind the heat-map). Those plotted values are compared here with numbers recomputed from the CSV.
# (The PNG files themselves are not re-rendered or changed.)

# %% charts
import json, subprocess
ENGINE_DIR = MATCH.parent / 'engine'
CAP = MATCH / 'verification' / 'chart_data.json'
r_ = subprocess.run([sys.executable, '-I', str(MATCH / 'verification' / 'capture_charts.py'), str(MATCH), str(ENGINE_DIR), str(CAP)], capture_output=True, text=True)
print(r_.stdout.strip().splitlines()[-1] if r_.stdout.strip() else r_.stderr[-500:])
CH = json.load(open(CAP))
near = lambda a, b, tol=1e-6: len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))
def chk_vals(cat, item, got, exp, tol=1e-6):
    got = [float(x) for x in got]; exp = [float(x) for x in exp]
    ok = near(got, exp, tol)
    RES.append(dict(category=cat, item=item, report=got, csv=exp, ok=ok))
    if not ok: print(f'  DISCREPANCY [{cat}] {item}: chart={got}  csv={exp}')
cat = 'Charts'
poss_w = [rnd(100 * poss(lo=a, hi=b)[0] / poss(lo=a, hi=b)[1]) for a, b in WB]
shots_w = [int(len(d)) for d in SHW]
chances_w = [int(ch[ch.w == w].outcome.isin(['Shot', 'Goal']).sum()) for w in range(6)]
duels_w = [rnd(100 * ((EVW[w].event_type == 'Duel') & (EVW[w].outcome == 'won')).sum() / (EVW[w].event_type == 'Duel').sum()) for w in range(6)]
ints_w = [int((EVW[w].event_type == 'Interception').sum()) for w in range(6)]
chains_w = [int((ch.w == w).sum()) for w in range(6)]
compl_w = [rnd(100 * pe[pe.w == w].done.sum() / len(pe[pe.w == w])) for w in range(6)]
for name, exp, fmt in (('chart_possession.png', poss_w, '{}%'), ('chart_shots.png', shots_w, '{}'), ('chart_chances.png', chances_w, '{}'),
                       ('chart_duels_won.png', duels_w, '{}%'), ('chart_interceptions.png', ints_w, '{}'),
                       ('chart_chains_per_period.png', chains_w, '{}'), ('chart_completion_per_period.png', compl_w, '{}%')):
    ax = CH[name][0]
    chk_vals(cat, f'{name}: plotted value per 15-minute window', ax['lines'][0]['y'], exp)
    chk(cat, f'{name}: labels above the points', [t['s'] for t in ax['texts'] if t['s'] not in ('HT',)][:6], [fmt.format(v) for v in exp])
    chk(cat, f'{name}: x-axis window names', [t for t in ax['xticklabels'] if t][:6], WLAB)
# passes per window: own half / opposition half / not completed
ax = CH['chart_passes_per_period.png'][0]; B = ax['bars']
own_ = [int((pw(w).done & ~pw(w).opp).sum()) for w in range(6)]; opp_ = [int((pw(w).done & pw(w).opp).sum()) for w in range(6)]; mis_ = [int((~pw(w).done).sum()) for w in range(6)]
chk_vals(cat, 'chart_passes_per_period: completed in own half', [b['h'] for b in B[0:6]], own_)
chk_vals(cat, 'chart_passes_per_period: completed in opposition half', [b['h'] for b in B[6:12]], opp_)
chk_vals(cat, 'chart_passes_per_period: not completed', [b['h'] for b in B[12:18]], mis_)
tot_lbl = sorted(int(t['s']) for t in ax['texts'] if t['s'].isdigit() and int(t['s']) in [len(pw(w)) for w in range(6)])
chk(cat, 'chart_passes_per_period: bar totals (passes attempted) appear as labels', sorted(set(len(pw(w)) for w in range(6))) == sorted(set(tot_lbl)), True)
# why passes were not completed
ax = CH['chart_missed_reasons_per_period.png'][0]; B = ax['bars']
chk_vals(cat, 'chart_missed_reasons: intercepted', [b['h'] for b in B[0:6]], [int(((pe.w == w) & ~pe.done & (pe.miss_reason == 'intercepted')).sum()) for w in range(6)])
chk_vals(cat, 'chart_missed_reasons: went out', [b['h'] for b in B[6:12]], [int(((pe.w == w) & ~pe.done & (pe.miss_reason == 'out')).sum()) for w in range(6)])
# shot accumulation
ax = CH['chart_shot_accumulation.png'][0]
ss = shots.sort_values('t'); mins = (ss.t / 60).tolist(); on_ = ss.res.isin(['on_target', 'goal']).cumsum().tolist()
chk_vals(cat, 'chart_shot_accumulation: all shots (x = minute of each shot, then match end)', ax['lines'][0]['x'], [0] + mins + [END / 60])
chk_vals(cat, 'chart_shot_accumulation: all shots (running total)', ax['lines'][0]['y'], [0] + list(range(1, len(ss) + 1)) + [len(ss)])
chk_vals(cat, 'chart_shot_accumulation: shots on target (running total)', ax['lines'][1]['y'], [0] + on_ + [on_[-1]])
gl = ss[ss.res == 'goal']
chk_vals(cat, 'chart_shot_accumulation: goal markers (minute)', [o[0] for o in ax['collections'][0]['offsets']], (gl.t / 60).tolist())
chk_vals(cat, 'chart_shot_accumulation: goal markers (running total of shots at the goal)', [o[1] for o in ax['collections'][0]['offsets']],
         [int((ss.t <= t_).sum()) for t_ in gl.t])
# chain timeline
ax = CH['chart_chain_timeline.png'][0]
groups = [('Missed pass', ch.outcome == 'Missed pass'), ('Ball lost', ch.outcome == 'Them'), ('Out / stoppage', ch.outcome.isin(['Out of play', 'Stoppage'])),
          ('Shot', ch.outcome == 'Shot'), ('Goal', ch.outcome == 'Goal')]
pcs = [c for c in ax['collections'] if c['type'] == 'PathCollection']
for (gname, mask), pcol in zip(groups, pcs):
    exp = sorted((round(r.t / 60, 6), max(r.completed, 0.35)) for r in ch[mask].itertuples())
    got = sorted((round(o[0], 6), round(o[1], 6)) for o in pcol['offsets'])
    chk(cat, f'chart_chain_timeline: {gname} chains (minute the chain ended, completed passes)', [list(map(float, g)) for g in got], [list(map(float, e)) for e in exp])
# chain length / outcome
ax = CH['chart_chain_length_outcomes.png'][0]; B = ax['bars']
layers = [('Shot/goal', lambda s: int(s.outcome.isin(['Shot', 'Goal']).sum())), ('Ball lost', lambda s: int((s.outcome == 'Them').sum())),
          ('Missed pass', lambda s: int((s.outcome == 'Missed pass').sum())), ('Out/stoppage', lambda s: int(s.outcome.isin(['Out of play', 'Stoppage']).sum()))]
for k, (lname, f) in enumerate(layers):
    chk_vals(cat, f'chart_chain_length_outcomes: {lname} per length bucket', [b['h'] for b in B[k * 7:(k + 1) * 7]], [f(ch[(ch.completed >= lo) & (ch.completed <= hi)]) for _, lo, hi in BUCK])
chk(cat, 'chart_chain_length_outcomes: "N chains / M to a shot" labels', [t['s'] for t in ax['texts'] if 'chains' in t['s']],
    [f"{len(s_)} chains\n{int(s_.outcome.isin(['Shot', 'Goal']).sum())} to a shot" for s_ in (ch[(ch.completed >= lo) & (ch.completed <= hi)] for _, lo, hi in BUCK)])
# passes per player
ax = CH['chart_player_passes.png'][0]; B = ax['bars']
order = sorted(JERSEY, key=lambda n: (int((pe.pl == n).sum()), -JERSEY[n]))
chk_vals(cat, 'chart_player_passes: completed per player', [b['w'] for b in B[:len(order)]], [int(pe[pe.pl == n].done.sum()) for n in order])
chk_vals(cat, 'chart_player_passes: not completed per player', [b['w'] for b in B[len(order):2 * len(order)]], [int((~pe[pe.pl == n].done).sum()) for n in order])
chk(cat, 'chart_player_passes: labels (completed/attempted, %)', [t['s'] for t in ax['texts']], [f"{int(pe[pe.pl == n].done.sum())}/{(pe.pl == n).sum()}  {pct(pe[pe.pl == n].done.sum(), (pe.pl == n).sum())}" for n in order])
chk(cat, 'chart_player_passes: player names (shirt, name)', [t for t in ax['yticklabels'] if t], [f'{JERSEY[n]} {n}' for n in order])
# chain enders
ax = CH['chart_chain_enders.png'][0]; B = ax['bars']
en_names = sorted([n for n in JERSEY if (ch.ender == n).any()], key=lambda n: (int((ch.ender == n).sum()), n))
chk_vals(cat, 'chart_chain_enders: missed pass', [b['w'] for b in B[:len(en_names)]], [int(((ch.ender == n) & (ch.outcome == 'Missed pass')).sum()) for n in en_names])
chk_vals(cat, 'chart_chain_enders: ball lost', [b['w'] for b in B[len(en_names):2 * len(en_names)]], [int(((ch.ender == n) & (ch.outcome == 'Them')).sum()) for n in en_names])
chk_vals(cat, 'chart_chain_enders: shot / goal', [b['w'] for b in B[2 * len(en_names):3 * len(en_names)]], [int(((ch.ender == n) & ch.outcome.isin(['Shot', 'Goal'])).sum()) for n in en_names])
chk(cat, 'chart_chain_enders: names', [t for t in ax['yticklabels'] if t], [f'{JERSEY[n]} {n}' for n in en_names])
# completion by third
ax = CH['chart_completion_by_third.png'][0]; B = ax['bars']
for k, h in enumerate((H1, H2)):
    q = pe[pe.half == h]
    chk_vals(cat, f'chart_completion_by_third: {h} completion % (own / middle / attacking third)', [b['h'] for b in B[k * 3:(k + 1) * 3]],
             [rnd(100 * q[q.third == t].done.sum() / (q.third == t).sum()) for t in ('Own third', 'Middle third', 'Attacking third')])
    chk(cat, f'chart_completion_by_third: {h} labels', [t['s'] for t in ax['texts']][k * 3:(k + 1) * 3],
        [f"{rnd(100 * q[q.third == t].done.sum() / (q.third == t).sum())}%\n{int(q[q.third == t].done.sum())}/{int((q.third == t).sum())}" for t in ('Own third', 'Middle third', 'Attacking third')])
# who passed to whom
ax = CH['chart_pass_matrix.png'][0]
names = sorted(JERSEY, key=JERSEY.get)
mat = pd.crosstab(comb.pl, comb.receiver).reindex(index=names, columns=names, fill_value=0).values
chk_vals(cat, 'chart_pass_matrix: completed passes passer -> receiver (player x player cells)', np.array(ax['images'][0]).ravel(), mat.ravel())
chk(cat, 'chart_pass_matrix: players (shirt order)', [t for t in ax['xticklabels'] if t], [str(JERSEY[n]) for n in names])

# %% [markdown]
# ## 16. Contents page

# %% contents
cat = 'Contents page'
entries = []
for pg, l in LINES:
    if pg == 2:
        m = re.fullmatch(r'(.+?)\s*\.{3,}\s*(\d+)', l)
        if m: entries.append((m.group(1).strip(), int(m.group(2))))
print(len(entries), 'contents entries read from page 2')
for title, page in entries:
    t_ = re.sub(r'\s+', ' ', title)
    on = [pg for pg, l in LINES if pg > 2 and (l == t_ or l.upper() == t_.upper() or l.startswith(t_ + ' ')) and len(l) < len(t_) + 12]
    chk(cat, f'"{t_}" is on page {page}', page in on, True)
