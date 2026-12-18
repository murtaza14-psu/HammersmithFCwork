
# %% [markdown]
# ## 9. Passing log: build passes and chains straight from the CSV

# %% passing data
pe = ps[ps.event_type == 'Pass'].copy()
en = ps[ps.event_type != 'Pass'].copy()
for d in (pe, en):
    d['half'] = d.period; d['cn'] = d.chain_number.astype(int)
en['t'] = en.match_minute.astype(int) * 60 + en.match_second.astype(int)
en['n_att'] = en.chain_length.astype(int)
pe['pin'] = pe.pass_in_chain.astype(int); pe['jer'] = pe.jersey_number.astype(int); pe['done'] = pe.pass_completed == 'yes'
ch = en.rename(columns={'event_type': 'outcome', 'pl': 'end_pl'})[['half', 'cn', 'outcome', 't', 'n_att', 'end_pl', 'miss_reason', 'px', 'py']].reset_index(drop=True)
pe = pe.drop(columns=['miss_reason']).merge(ch[['half', 'cn', 'outcome', 't', 'miss_reason']].rename(columns={'t': 'ct'}), on=['half', 'cn'], how='left')
pe = pe.sort_values(['half', 'cn', 'pin']).reset_index(drop=True)
assert pe.outcome.notna().all(), 'a pass without a chain end row'
g = pe.groupby(['half', 'cn'])
# integrity: pass numbering, receivers, completion flags
chain_info = g.agg(n=('pin', 'size'), done=('done', 'sum'), last_done=('done', 'last')).reset_index()
ch = ch.merge(chain_info, on=['half', 'cn'])
assert (ch.n_att == ch.n).all(), 'chain_length differs from the number of pass rows'
assert (ch.done == ch.n_att - (ch.outcome == 'Missed pass')).all(), 'completed passes per chain inconsistent with the end row'
pe['is_last'] = pe.pin == pe.groupby(['half', 'cn']).pin.transform('max')
assert (pe[~pe.is_last].done).all(), 'a non-final pass is marked not completed'
nxt = pe.groupby(['half', 'cn']).pl.shift(-1)
assert (pe.receiver_name[~pe.is_last].map(sh) == nxt[~pe.is_last]).all(), 'receiver is not the next passer'
endp = ch.set_index(['half', 'cn'])
pe['receiver'] = nxt
last_ok = pe.is_last & pe.done
pe.loc[last_ok, 'receiver'] = [endp.at[(h, c), 'end_pl'] if endp.at[(h, c), 'outcome'] in ('Shot', 'Goal', 'Them') else None
                               for h, c in zip(pe.half[last_ok], pe.cn[last_ok])]
pe['ax'] = [attack_x(h, x) for h, x in zip(pe.half, pe.px)]
pe['ay'] = [attack_y(h, y) for h, y in zip(pe.half, pe.py)]
pe['third'] = pe.ax.map(third); pe['chan'] = pe.ay.map(channel); pe['opp'] = pe.ax >= .5
ch['completed'] = ch.done
# who ended each chain
first = pe[pe.pin == 1].set_index(['half', 'cn']); lastp = pe[pe.is_last].set_index(['half', 'cn'])
ch['starter'] = [first.at[(h, c), 'pl'] for h, c in zip(ch.half, ch.cn)]
ch['last_pl'] = [lastp.at[(h, c), 'pl'] for h, c in zip(ch.half, ch.cn)]
ch['ender'] = [lp if o == 'Missed pass' else (e if o in ('Shot', 'Goal', 'Them') else '') for lp, o, e in zip(ch.last_pl, ch.outcome, ch.end_pl)]
ch['start_ax'] = [attack_x(h, first.at[(h, c), 'px']) for h, c in zip(ch.half, ch.cn)]
# key passes: last completed pass of a chain that ended in a shot / goal
KP = pe[pe.is_last & pe.done & pe.outcome.isin(['Shot', 'Goal'])].copy()
# windows (a pass belongs to the window in which its chain ended)
WLAB = ['1-15', '16-30', '31-45+', '45-60', '61-75', '76-94+']
def win(period, t):
    m = t / 60
    return 0 if period == H1 and m < 15 else 1 if period == H1 and m < 30 else 2 if period == H1 else 3 if m < 60 else 4 if m < 75 else 5
pe['w'] = [win(h, t) for h, t in zip(pe.half, pe.ct)]; ch['w'] = [win(h, t) for h, t in zip(ch.half, ch.t)]
a0, a1 = int(ev[ev.period == H1].t.min()), int(ev[ev.period == H1].t.max()); b0, b1 = int(ev[ev.period == H2].t.min()), int(ev.t.max())
WB = [(a0, 900), (900, 1800), (1800, a1), (b0, 3600), (3600, 4500), (4500, b1)]
print(len(pe), 'passes,', len(ch), 'chains; integrity checks passed (chain_length = pass rows, only the last pass can be missed, receiver = next passer)')

# match each chain-ending shot to a shot / goal in the event log (same player, same half, within 5 s, one-to-one)
used, SHOT_OF = set(), {}
for c in ch[ch.outcome.isin(['Shot', 'Goal'])].sort_values('t').itertuples():
    cand = shots[(shots.period == c.half) & (shots.pl == c.end_pl) & ~shots._row.isin(used) & ((shots.t - c.t).abs() <= 5)]
    if len(cand):
        m = cand.iloc[(cand.t - c.t).abs().argmin()]; used.add(m._row); SHOT_OF[(c.half, c.cn)] = m
no_chain = shots[~shots._row.isin(used)]
print('chain-ending shots matched to the event log:', len(SHOT_OF), 'of', int(ch.outcome.isin(['Shot', 'Goal']).sum()), '| event shots without a passing chain:', len(no_chain))

# %% [markdown]
# ## 10. Passing overview, halves and chains

# %% passing overview
cat = 'Passing: overview'
KEYS = ['Total', H1, H2]
sel_p = lambda k: pe if k == 'Total' else pe[pe.half == k]
sel_c = lambda k: ch if k == 'Total' else ch[ch.half == k]
att = lambda k: len(sel_p(k)); cmp_ = lambda k: int(sel_p(k).done.sum())
i = at('Chains to a shot')
chk(cat, 'Overview strip (attempted, completed, %, chains, longest, chains to shot)', TXT[i + 1:i + 7],
    [str(att('Total')), str(cmp_('Total')), pct(cmp_('Total'), att('Total')), str(len(ch)), str(int(ch.completed.max())), str(int(ch.outcome.isin(['Shot', 'Goal']).sum()))])
chk(cat, 'Passes completed / attempted (overview)', row('Passes completed / attempted', 3, after='Overview'), [f'{cmp_(k)}/{att(k)}' for k in KEYS])
chk(cat, 'Pass completion % (overview)', row('Pass completion, %', 3, after='Overview'), [pct(cmp_(k), att(k)) for k in KEYS])
chk(cat, 'Chains / ending in a shot (overview)', row('Passing chains / ending in a shot', 3), [f"{len(sel_c(k))}/{int(sel_c(k).outcome.isin(['Shot', 'Goal']).sum())}" for k in KEYS])
j0 = at('Final pass to a shot / assists')                    # last row of the passing table (used as an anchor below)
tbl = at('Passes attempted', at('Chains to a shot'))
chk(cat, 'Passes attempted', TXT[tbl + 1:tbl + 4], [str(att(k)) for k in KEYS])
chk(cat, 'Passes completed', row('Passes completed', 3, after='Chains to a shot', exact=True), [str(cmp_(k)) for k in KEYS])
chk(cat, 'Passes not completed', row('Passes not completed', 3, after='Chains to a shot'), [str(att(k) - cmp_(k)) for k in KEYS])
chk(cat, 'Pass completion % (table)', row('Pass completion, %', 3, after='Chains to a shot'), [pct(cmp_(k), att(k)) for k in KEYS])
mr = lambda k: (int((sel_p(k).miss_reason == 'intercepted')[~sel_p(k).done].sum()), int((sel_p(k).miss_reason == 'out')[~sel_p(k).done].sum()))
chk(cat, 'Intercepted / went out', row('Intercepted / went out', 3), [f'{mr(k)[0]}/{mr(k)[1]}' for k in KEYS])
chk(cat, 'Completed in own half', row('Completed in own half', 3), [str(int((sel_p(k).done & ~sel_p(k).opp).sum())) for k in KEYS])
chk(cat, 'Completed in opposition half', row('Completed in opposition half', 3, after='Chains to a shot'), [str(int((sel_p(k).done & sel_p(k).opp).sum())) for k in KEYS])
for lab, th in (('own', 'Own third'), ('middle', 'Middle third'), ('attacking', 'Attacking third')):
    chk(cat, f'Completed / attempted from {lab} third', row(f'Completed / attempted from {lab} third', 3),
        [f"{int((sel_p(k).done & (sel_p(k).third == th)).sum())}/{int((sel_p(k).third == th).sum())}" for k in KEYS])
nkp = lambda k: int(len(KP) if k == 'Total' else (KP.half == k).sum()); nas = lambda k: int(((KP.outcome == 'Goal') & ((KP.half == k) if k != 'Total' else True)).sum())
chk(cat, 'Final pass to a shot / assists', row('Final pass to a shot / assists', 3), [f'{nkp(k)}/{nas(k)}' for k in KEYS])

cat = 'Passing: chains'
oc = lambda k, o: int((sel_c(k).outcome == o).sum())
chk(cat, 'Passing chains', row('Passing chains', 3, after='Final pass to a shot / assists', nth=1), [str(len(sel_c(k))) for k in KEYS])
chk(cat, 'Ended in a shot / goal', row('Ended in a shot / goal', 3), [f"{oc(k, 'Shot')}/{oc(k, 'Goal')}" for k in KEYS])
chk(cat, 'Ended on a missed pass (intercepted / out)', row('Ended on a missed pass (intercepted / out)', 3), [f'{oc(k, "Missed pass")} ({mr(k)[0]}/{mr(k)[1]})' for k in KEYS])
chk(cat, 'Ended with Polytechnic winning the ball (Them)', row('Ended with Polytechnic winning the ball (Them)', 3), [str(oc(k, 'Them')) for k in KEYS])
chk(cat, 'Ended out of play / stoppage', row('Ended out of play / stoppage', 3), [f"{oc(k, 'Out of play')}/{oc(k, 'Stoppage')}" for k in KEYS])
one = lambda x: f'{rnd(x * 10) / 10:.1f}'
chk(cat, 'Average completed passes per chain', row('Average completed passes per chain', 3, after='Ended out of play / stoppage'), [one(cmp_(k) / len(sel_c(k))) for k in KEYS])
ts = lambda k: sel_c(k)[sel_c(k).outcome.isin(['Shot', 'Goal'])]
chk(cat, 'Average completed passes in chains ending in a shot', row('Average completed passes in chains ending in a shot', 3), [one(ts(k).completed.mean()) for k in KEYS])
bk = lambda k, n: int((sel_c(k).completed >= n).sum())
chk(cat, 'Chains of 3+ / 5+ / 10+ completed passes', row('Chains of 3+ / 5+ / 10+ completed passes', 3), [f'{bk(k, 3)}/{bk(k, 5)}/{bk(k, 10)}' for k in KEYS])
def lng(k):
    s = sel_c(k).sort_values(['completed', 't'], ascending=[False, True]).iloc[0]; return f'{int(s.completed)} ({clock(s.t)})'
chk(cat, 'Longest chain (completed passes, time it ended)', row('Longest chain, completed passes (time it ended)', 3), [lng(k) for k in KEYS])
chk(cat, 'Chains lost on the first pass', row('Chains lost on the first pass (missed straight away)', 3), [str(int(((sel_c(k).outcome == 'Missed pass') & (sel_c(k).completed == 0)).sum())) for k in KEYS])

# chains by length
cat = 'Passing: chain length table'
BUCK = [('0', 0, 0), ('1', 1, 1), ('2', 2, 2), ('3-4', 3, 4), ('5-6', 5, 6), ('7-9', 7, 9), ('10+', 10, 999)]
j = at('Stoppage', at('Chains by length'))
OUTS = ['Shot', 'Goal', 'Them', 'Missed pass', 'Out of play', 'Stoppage']
for lab, lo, hi in BUCK + [('Total', 0, 999)]:
    s = ch[(ch.completed >= lo) & (ch.completed <= hi)]
    exp = [lab, str(len(s)), dash((s.half == H1).sum()), dash((s.half == H2).sum())] + [dash((s.outcome == o).sum()) for o in OUTS]
    chk(cat, f'Chains with {lab} completed passes', TXT[j + 1:j + 11], exp); j += 10

# longest chains
cat = 'Passing: longest chains'
top = ch.sort_values(['completed', 't'], ascending=[False, True]).head(8)
j = at('Outcome', at('Sequence (shirt numbers in passing order)'))
for n, c in enumerate(top.itertuples(), 1):
    seq = ' › '.join(str(x) for x in pe[(pe.half == c.half) & (pe.cn == c.cn)].jer)
    outc = {'Missed pass': f'Missed pass by {c.ender}', 'Them': 'Ball lost to Polytechnic', 'Shot': 'Shot', 'Goal': 'Goal', 'Stoppage': 'Stoppage', 'Out of play': 'Out of play'}[c.outcome]
    chk(cat, f'Longest chain #{n} ended {clock(c.t)}', TXT[j + 1:j + 7], [str(n), clock(c.t), c.half[:3], str(c.completed), seq, outc]); j += 6

# chain starts by third
cat = 'Passing: where chains started'
for lab, th in (('Own third', 'Own third'), ('Middle third', 'Middle third'), ('Attacking third', 'Attacking third')):
    f = lambda k: f"{int((sel_c(k).start_ax.map(third) == th).sum())}/{int(((sel_c(k).start_ax.map(third) == th) & sel_c(k).outcome.isin(['Shot', 'Goal'])).sum())}"
    chk(cat, f'Chains started in {lab} / ending in a shot', row(lab, 3, after='Chains started in / ending in a shot'), [f(k) for k in KEYS])
