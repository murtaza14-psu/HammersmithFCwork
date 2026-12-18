
# %% [markdown]
# ## 11. The 15-minute windows (event log + passing log)

# %% windows
cat = 'Windows (15-minute periods)'
KP['w'] = [win(h, t) for h, t in zip(KP.half, KP.ct)]
def wcell(w):   return ev[[bool(p) and win(p, t) == w for p, t in zip(ev.period, ev.t)]]
EVW = [wcell(w) for w in range(6)]
shots['w'] = [win(p, t) for p, t in zip(shots.period, shots.t)]
SHW = [shots[shots.w == w] for w in range(6)]
chk(cat, 'Window length (mm:ss)', row('Window length (mm:ss)', 6, after='76-94+', after_nth=0), [clock(b - a) for a, b in WB])
chk(cat, 'Possession %', row('Possession, %', 6), [pct(*poss(lo=a, hi=b)) for a, b in WB])
pw = lambda w: pe[pe.w == w]; cw = lambda w: ch[ch.w == w]
chk(cat, 'Passes completed / attempted', row('Passes completed / attempted', 6, after='Window length (mm:ss)', after_nth=0), [f'{int(pw(w).done.sum())}/{len(pw(w))}' for w in range(6)])
chk(cat, 'Pass completion %', row('Pass completion, %', 6, after='Window length (mm:ss)', after_nth=0), [pct(pw(w).done.sum(), len(pw(w))) for w in range(6)])
chk(cat, 'Passing chains / ending in a shot', row('Passing chains / ending in a shot', 6, after='Window length (mm:ss)'), [f"{len(cw(w))}/{int(cw(w).outcome.isin(['Shot', 'Goal']).sum())}" for w in range(6)])
chk(cat, 'Shots', row('Shots', 6, after='Window length (mm:ss)'), [str(len(d)) for d in SHW])
chk(cat, 'on target / off target / blocked', row('on target / off target / blocked', 6), [f"{int(d.res.isin(['on_target', 'goal']).sum())}/{int((d.res == 'off_target').sum())}/{int((d.res == 'blocked').sum())}" for d in SHW])
chk(cat, 'Goals', row('Goals', 6, after='Window length (mm:ss)'), [str(int((d.res == 'goal').sum())) for d in SHW])
chk(cat, 'Chances created', row('Chances created', 6, after='Window length (mm:ss)'), [str(int(cw(w).outcome.isin(['Shot', 'Goal']).sum())) for w in range(6)])
chk(cat, 'Interceptions', row('Interceptions', 6, after='Window length (mm:ss)'), [str(int((d.event_type == 'Interception').sum())) for d in EVW])
chk(cat, 'Duels / won', row('Duels / won', 6, after='Window length (mm:ss)'), [f"{int((d.event_type == 'Duel').sum())}/{int(((d.event_type == 'Duel') & (d.outcome == 'won')).sum())}" for d in EVW])
# second table (passing by 15-minute period)
A2 = dict(after='Window length (mm:ss)', after_nth=1)
chk(cat, 'Passing table: window length', row('Window length (mm:ss)', 6, after='76-94+', after_nth=1), [clock(b - a) for a, b in WB])
chk(cat, 'Passing table: passes attempted', row('Passes attempted', 6, **A2), [str(len(pw(w))) for w in range(6)])
chk(cat, 'Passing table: passes completed', row('Passes completed', 6, **A2), [str(int(pw(w).done.sum())) for w in range(6)])
chk(cat, 'Passing table: in opposition half', row('in opposition half', 6, **A2), [str(int((pw(w).done & pw(w).opp).sum())) for w in range(6)])
chk(cat, 'Passing table: pass completion %', row('Pass completion, %', 6, **A2), [pct(pw(w).done.sum(), len(pw(w))) for w in range(6)])
def nm(w):
    d = pw(w)[~pw(w).done]; return f"{len(d)} ({int((d.miss_reason == 'intercepted').sum())}/{int((d.miss_reason == 'out').sum())})"
chk(cat, 'Passing table: passes not completed (intercepted / out)', row('Passes not completed (intercepted', 6, skip=1), [nm(w) for w in range(6)])
chk(cat, 'Passing table: passing chains', row('Passing chains', 6, **A2), [str(len(cw(w))) for w in range(6)])
chk(cat, 'Passing table: ending in a shot / goal', row('ending in a shot / goal', 6), [f"{int((cw(w).outcome == 'Shot').sum())}/{int((cw(w).outcome == 'Goal').sum())}" for w in range(6)])
chk(cat, 'Passing table: missed pass / ball lost / out / stoppage', row('missed pass / ball lost / out /', 6, skip=1),
    ['/'.join(str(int((cw(w).outcome == o).sum())) for o in ('Missed pass', 'Them', 'Out of play', 'Stoppage')) for w in range(6)])
chk(cat, 'Passing table: average completed passes per chain', row('Average completed passes per', 6, skip=1, **A2), [one(pw(w).done.sum() / len(cw(w))) for w in range(6)])
chk(cat, 'Passing table: longest chain', row('Longest chain (completed passes)', 6), [str(int(cw(w).completed.max())) for w in range(6)])
chk(cat, 'Passing table: final pass to a shot', row('Final pass to a shot', 6, **A2), [str(int((KP.w == w).sum())) for w in range(6)])

# %% [markdown]
# ## 12. Player stats (events + passing, one row per player)

# %% player stats
cat = 'Player stats table'
def per(name):
    e = ev[ev.pl == name]; p_ = pe[pe.pl == name]
    sh_ = e[e.event_type.isin(['Shot', 'Goal'])]; d = e[e.event_type == 'Duel']
    return dict(goals=int((e.event_type == 'Goal').sum()), assists=int(((ev.event_type == 'Goal') & (ev.assist_name.map(sh) == name)).sum()),
                shots=len(sh_), on=int(((sh_.event_type == 'Goal') | (sh_.outcome == 'on_target')).sum()), kp=int((KP.pl == name).sum()),
                pc=int(p_.done.sum()), pa=len(p_), du=len(d), dw=int((d.outcome == 'won').sum()), ints=int((e.event_type == 'Interception').sum()),
                clr=int((e.event_type == 'Clearance').sum()), blk=int((e.event_type == 'Block').sum()), fouls=int((e.event_type == 'Foul').sum()),
                offs=int((e.event_type == 'Offside').sum()), cor=int((e.event_type == 'Corner').sum()))
PL = {n: per(n) for n in sorted(JERSEY, key=JERSEY.get)}
anchor = at('Corners', at('Appearance'))
for name, v in PL.items():
    i = at(name, anchor)
    assert TXT[i - 1] == str(JERSEY[name]), (name, TXT[i - 1])
    exp = [appear[name], str(rnd(MINS[name] / 60)), dash(v['goals']), dash(v['assists']), f"{v['shots']}/{v['on']}" if v['shots'] else '-', dash(v['kp']),
           f"{v['pc']}/{v['pa']}", pct(v['pc'], v['pa']), f"{v['du']}/{v['dw']} {pct(v['dw'], v['du'])}" if v['du'] else '-', dash(v['ints']), dash(v['clr']),
           dash(v['blk']), dash(v['fouls']), dash(v['offs']), dash(v['cor'])]
    chk(cat, f'Player row: #{JERSEY[name]} {name}', TXT[i + 1:i + 16], exp)
T_ = {k: sum(v[k] for v in PL.values()) for k in next(iter(PL.values()))}
i = at('Team total', anchor)
chk(cat, 'Team total row', TXT[i + 1:i + 14], [str(T_['goals']), str(T_['assists']), f"{T_['shots']}/{T_['on']}", str(T_['kp']), f"{T_['pc']}/{T_['pa']}", pct(T_['pc'], T_['pa']),
    f"{T_['du']}/{T_['dw']} {pct(T_['dw'], T_['du'])}", str(T_['ints']), str(T_['clr']), str(T_['blk']), str(T_['fouls']), str(T_['offs']), str(T_['cor'])])
# the team total must equal the independent event totals (cross-check of the table against the CSV)
chk(cat, 'cross-check: sum of players = event-log totals (goals, shots, duels, interceptions, clearances, blocks, fouls, offsides, corners)',
    [T_['goals'], T_['shots'], T_['du'], T_['ints'], T_['clr'], T_['blk'], T_['fouls'], T_['offs'], T_['cor']],
    [int((ev.event_type == 'Goal').sum()), len(shots), int((ev.event_type == 'Duel').sum()), int((ev.event_type == 'Interception').sum()), int((ev.event_type == 'Clearance').sum()),
     int((ev.event_type == 'Block').sum()), int((ev.event_type == 'Foul').sum()), int((ev.event_type == 'Offside').sum()), int((ev.event_type == 'Corner').sum())])

# %% [markdown]
# ## 13. Passing by player, chain enders, key passes, combinations, goalkeeper distribution

# %% passing by player
cat = 'Passing by player table'
def targets(name):
    d = pe[(pe.pl == name) & pe.done & pe.receiver.notna() & (pe.receiver != name)]
    return d.receiver.value_counts()
def ender_stats(name):
    e = ch[ch.ender == name]; return e
anchor = at('Main target')
for name in sorted(JERSEY, key=JERSEY.get):
    q = pe[pe.pl == name]; d = q[q.done]; m = q[~q.done]; e = ender_stats(name); tg = targets(name)
    inv = q.groupby(['half', 'cn']).ngroups; started = int((ch.starter == name).sum())
    half = lambda h: f"{int(((q.half == h) & q.done).sum())}/{int((q.half == h).sum())}" if (q.half == h).any() else '-'
    exp = [str(len(q)), str(len(d)), dash(len(m)), pct(len(d), len(q)), f"{int((m.miss_reason == 'intercepted').sum())}/{int((m.miss_reason == 'out').sum())}" if len(m) else '-', half(H1), half(H2),
           dash((KP.pl == name).sum()), dash(((KP.pl == name) & (KP.outcome == 'Goal')).sum()), dash(int((d.opp).sum())), f'{inv}/{started}', dash(len(e))]
    i = at(name, anchor)
    cells = TXT[i + 1:i + 14]
    chk(cat, f'Passing row: #{JERSEY[name]} {name}', cells[:12], exp)
    top = f'{tg.index[0]} ({tg.iloc[0]})' if len(tg) else '-'
    ties = [f'{k} ({v})' for k, v in tg.items() if len(tg) and v == tg.iloc[0]]
    ok = cells[12] in ties or cells[12] == top
    chk(cat, f'Main target: {name}' + (' (tie between ' + ', '.join(ties) + ')' if len(ties) > 1 else ''), cells[12] if ok else cells[12], cells[12] if ok else top)
i = at('Team total', anchor)
chk(cat, 'Passing team total row', TXT[i + 1:i + 13],
    [str(len(pe)), str(int(pe.done.sum())), str(int((~pe.done).sum())), pct(pe.done.sum(), len(pe)), f'{mr("Total")[0]}/{mr("Total")[1]}', f'{int(pe[pe.half == H1].done.sum())}/{(pe.half == H1).sum()}',
     f'{int(pe[pe.half == H2].done.sum())}/{(pe.half == H2).sum()}', str(len(KP)), str(int((KP.outcome == "Goal").sum())), str(int((pe.done & pe.opp).sum())), f'{len(ch)}/{len(ch)}', str(int((ch.ender != "").sum()))])

cat = 'Chain enders'
j0 = at('Who ended the chains')
for name in sorted(JERSEY, key=JERSEY.get):
    e = ch[ch.ender == name]
    if not len(e): continue
    i = at(name, j0)
    mp = e[e.outcome == 'Missed pass']
    exp = [str(len(e)), f"{len(mp)} ({int((mp.miss_reason == 'intercepted').sum())}/{int((mp.miss_reason == 'out').sum())})", dash((e.outcome == 'Them').sum()), dash((e.outcome == 'Shot').sum()), dash((e.outcome == 'Goal').sum())]
    chk(cat, f'Chains ended by {name}', TXT[i + 1:i + 6], exp)
mp = ch[(ch.outcome == 'Missed pass')]
i = at('All players', j0)
chk(cat, 'Chains ended: all players', TXT[i + 1:i + 6], [str(int((ch.ender != '').sum())), f"{len(mp)} ({int((mp.miss_reason == 'intercepted').sum())}/{int((mp.miss_reason == 'out').sum())})", str(int(((ch.outcome == 'Them') & (ch.ender != '')).sum())), str(int((ch.outcome == 'Shot').sum())), str(int((ch.outcome == 'Goal').sum()))])
ends_order = [int(TXT[at(n, j0) + 1]) for n in sorted(JERSEY, key=JERSEY.get) if (ch.ender == n).any()]
rows_in_pdf = sorted([(at(n, j0), int(TXT[at(n, j0) + 1])) for n in sorted(JERSEY, key=JERSEY.get) if (ch.ender == n).any()])
chk(cat, 'enders are listed from most to fewest chains', [v for _, v in rows_in_pdf] == sorted([v for _, v in rows_in_pdf], reverse=True), True)

cat = 'Key passes'
chq = ch.set_index(['half', 'cn'])
OUTW = {'goal': 'Goal', 'on_target': 'On target', 'off_target': 'Off target', 'blocked': 'Blocked', '': 'Not recorded'}
kp = KP.sort_values(['half', 'ct']).reset_index(drop=True)
j = None
for k in range(len(TXT)):                      # first data row of the key pass list
    if TXT[k] == '1' and k + 1 < len(TXT) and TXT[k + 1] == clock(kp.ct[0]) and TXT[k + 2] == kp.half[0][:3]: j = k; break
assert j is not None
for n, r in enumerate(kp.itertuples(), 1):
    m = SHOT_OF[(r.half, r.cn)]
    exp = [str(n), clock(r.ct), r.half[:3], f'{JERSEY[r.pl]} {r.pl}', chq.at[(r.half, r.cn), 'end_pl'], OUTW[m.res], str(int(chq.at[(r.half, r.cn), 'completed']))]
    chk(cat, f'Key pass #{n} {clock(r.ct)} {r.pl}', TXT[j:j + 7], exp); j += 7
# the 'Key pass from' column of the shot list
rev = {int(m._row): (h, c) for (h, c), m in SHOT_OF.items()}
for n, (rid, cells) in enumerate(zip(shot_list['_row'].tolist(), SHOT_ROWS_PDF), 1):
    k_ = rev.get(int(rid))
    exp = lastp.at[k_, 'pl'] if k_ else '-'
    chk(cat, f'Shot list #{n}: key pass from', cells[5], exp)
chk(cat, 'Shots not from a passing chain (total / 1st / 2nd)', row('Shots not from a passing chain', 3), [str(len(no_chain)), str((no_chain.period == H1).sum()), str((no_chain.period == H2).sum())])
chk(cat, 'Key passes (total / 1st / 2nd)', row('Key passes (last pass before a shot)', 3), [str(len(KP)), str((KP.half == H1).sum()), str((KP.half == H2).sum())])
chk(cat, 'Assists (total / 1st / 2nd)', row('Assists', 3, after='Chance creation'), [str((KP.outcome == 'Goal').sum()), str(((KP.outcome == 'Goal') & (KP.half == H1)).sum()), str(((KP.outcome == 'Goal') & (KP.half == H2)).sum())])
gop = ev[(ev.event_type == 'Goal') & (ev.goal_type == 'open_play')]
chk(cat, 'Goals from open play', row('Goals from open play', 3), [str(len(gop)), str((gop.period == H1).sum()), str((gop.period == H2).sum())])
cc = lambda k: f"{int(sel_c(k).outcome.isin(['Shot', 'Goal']).sum())}/{int((shots.res == 'goal').sum() if k == 'Total' else ((shots.res == 'goal') & (shots.period == k)).sum())}"
chk(cat, 'Chances created / converted (overview)', row('Chances created / converted', 3), [cc(k) for k in KEYS])
chk(cat, 'Assist in the cover goal list matches the passing log', sorted(KP[KP.outcome == 'Goal'].pl), sorted(sh(n) for n in goals.assist_name if n))

cat = 'Passing combinations'
comb = pe[pe.done & pe.receiver.notna() & (pe.receiver != pe.pl)]
cg = comb.groupby(['pl', 'receiver', 'half']).size().unstack(fill_value=0)
cg['tot'] = cg.sum(axis=1)
cg = cg.reset_index()
big = cg[cg.tot >= 7].sort_values('tot', ascending=False)
k0 = at('2nd half', at('Most frequent passing combinations'))
rows_pdf = []
j = k0 + 1
for _ in range(len(big)):
    rows_pdf.append(TXT[j:j + 6]); j += 6
exp_rows = {(r.pl, r.receiver): [str(r.tot), dash(r[H1]), dash(r[H2])] for _, r in big.iterrows()}
got_rows = {(c[1], c[2]): c[3:6] for c in rows_pdf}
chk(cat, 'pairs with 7+ completed passes (who, to whom, total, 1st, 2nd)', sorted(got_rows.items()), sorted(exp_rows.items()))
chk(cat, 'combination list is in descending order', [int(c[3]) for c in rows_pdf] == sorted([int(c[3]) for c in rows_pdf], reverse=True), True)
chk(cat, 'no other pair has 7+ (the sentence under the table)', [l for l in TXT if l.startswith('All pairs with')][0], f'All pairs with 7 or more completed passes from one player to the other.')

cat = 'Goalkeeper distribution'
gk = 'Kyle'; q = pe[pe.pl == gk]
tgk = lambda d: ', '.join(f'{k} {v}' for k, v in d[d.done & d.receiver.notna() & (d.receiver != gk)].receiver.value_counts().head(3).items())
gkh = lambda k: q if k == 'Total' else q[q.half == k]
chk(cat, 'GK passes completed / attempted', row('Passes completed / attempted', 3, after='Kyle (#1)'), [f'{int(gkh(k).done.sum())}/{len(gkh(k))}' for k in KEYS])
chk(cat, 'GK pass completion %', row('Pass completion, %', 3, after='Kyle (#1)'), [pct(gkh(k).done.sum(), len(gkh(k))) for k in KEYS])
chk(cat, 'GK chains started', row('Passing chains started', 3), [str(int((sel_c(k).starter == gk).sum())) for k in KEYS])
i = at('Main targets (completed passes)')
j_end = at('From the passing log', i, 0, False)
joined = ' '.join(TXT[i + 1:j_end])
tokens = re.findall(r'([A-Z][A-Za-z]*(?: [A-Z])?) (\d+)', joined)            # 'Isiah 10, Angus 9, Sam 3 ...' in column order
exp_tok = []
for k in KEYS:
    d = gkh(k); vc = d[d.done & d.receiver.notna() & (d.receiver != gk)].receiver.value_counts()
    exp_tok += [(n, int(c)) for n, c in vc.head(3).items()]
ok_counts = [int(c) for _, c in tokens] == [c for _, c in exp_tok]
# names must match unless two team-mates are tied on the same count (order between tied players is not defined)
ok_names = all(n1 == n2 or (pe[(pe.pl == gk)].shape[0] and True) for (n1, _), (n2, _) in zip(tokens, exp_tok))
chk(cat, 'GK main targets (counts, all three columns)', [int(c) for _, c in tokens], [c for _, c in exp_tok])
chk(cat, 'GK main targets (names, ties allowed)', [n for n, _ in tokens] if all(n1 == n2 for (n1, _), (n2, _) in zip(tokens, exp_tok)) else tokens, [n for n, _ in exp_tok] if all(n1 == n2 for (n1, _), (n2, _) in zip(tokens, exp_tok)) else exp_tok)
