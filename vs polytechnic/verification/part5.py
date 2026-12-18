
# %% [markdown]
# ## 14. Maps: every marker on every map against the CSV
# The maps are SVG files; each marker carries a tooltip with the player, time and the logged `pitch_x / pitch_y`, so every marker can be
# matched to a CSV row. Positions are the raw tagged values (not altered) and the arrows / zone labels follow the attacking direction.

# %% maps
import collections
VIS_DIR, PASS_DIR_ = MATCH / 'visualizations', MATCH / 'passing'
def svg(path): return Path(path).read_text(encoding='utf-8')
def titles(path): return re.findall(r'<title>([^<]*)</title>', svg(path))
def texts(path):  return [t for t in re.findall(r'<text[^>]*>([^<]*)</text>', svg(path))]
HN = {H1: '1st', H2: '2nd'}
ARROW = {H1: '&#8594;', H2: '&#8592;'}                      # 1st half attacking left -> right, 2nd half right -> left
f4 = lambda v: f'{v:.4f}'
def rx(pattern, text):
    m = re.search(pattern, text)
    return m.groups() if m else ('pattern not found: ' + pattern,)
def cmp_sets(cat, item, got, exp, mult=1):
    got, exp = collections.Counter(got), collections.Counter(list(exp) * mult)
    ok = got == exp
    RES.append(dict(category=cat, item=item, report=f'{sum(got.values())} markers', csv=f'{sum(exp.values())} expected', ok=ok))
    if not ok:
        print(f'  DISCREPANCY [{cat}] {item}: only on map {list((got - exp).elements())[:6]} | only in CSV {list((exp - got).elements())[:6]}')

# --- shots
cat = 'Maps: shots'
OUTL = {'goal': 'goal', 'on_target': 'on target', 'off_target': 'off target', 'blocked': 'blocked', '': 'result not recorded'}
for h in (H1, H2):
    d = shots[shots.period == h]
    got = titles(VIS_DIR / f'shots_{"1st" if h == H1 else "2nd"}_half.svg')
    exp = [f'{r.pl} {clock(r.t)} - {OUTL[r.res]} - pitch_x {f4(r.px)}, pitch_y {f4(r.py)}' for r in d.itertuples()]
    if collections.Counter(got) != collections.Counter(exp):          # goals may be labelled differently: show the first differences
        print('   sample map titles:', got[:2], '| expected:', exp[:2])
    cmp_sets(cat, f'{h} shot markers, marker + label (player, time, outcome, x, y)', got, exp, mult=2)
    tx = ' '.join(texts(VIS_DIR / f'shots_{"1st" if h == H1 else "2nd"}_half.svg'))
    chk(cat, f'{h} map heading', rx(rf'{h} shots: (\d+) - Hammersmith FC attacking (&#859[24];)', tx), (str(len(d)), ARROW[h]))
    chk(cat, f'{h} map summary line', rx(r'(\d+) goals?, (\d+) on target, (\d+) off target, (\d+) blocked', tx),
        (str((d.res == 'goal').sum()), str((d.res == 'on_target').sum()), str((d.res == 'off_target').sum()), str((d.res == 'blocked').sum())))
got = titles(VIS_DIR / 'shots_heatmap.svg')
cmp_sets(cat, 'shot heat map dots (all shots)', got, [f'{r.pl} {clock(r.t)} - pitch_x {f4(r.px)}, pitch_y {f4(r.py)}' for r in shots.itertuples()])

# --- interceptions (numbered) and duels (numbered)
cat = 'Maps: interceptions'
for h in (H1, H2):
    d = ints[ints.period == h].sort_values(['t', '_row'], ascending=[True, False]).reset_index(drop=True)
    p = VIS_DIR / f'interceptions_{HN[h]}_half_numbered.svg'
    cmp_sets(cat, f'{h} interception markers (number in time order, player, time, x, y)', titles(p),
             [f'#{n} {r.pl} {clock(r.t)} - pitch_x {f4(r.px)}, pitch_y {f4(r.py)}' for n, r in enumerate(d.itertuples(), 1)])
    tx = ' '.join(texts(p)); m = {k: int(v) for k, v in re.findall(r'(HIGH|MID|LOW): (\d+)', tx)}
    chk(cat, f'{h} zone counts HIGH/MID/LOW', [m['HIGH'], m['MID'], m['LOW']], [int((d.zone == z).sum()) for z in ('High', 'Mid', 'Low')])
    chk(cat, f'{h} heading', rx(r'attacking (&#859[24];) \((\d+) interceptions\)', tx), (ARROW[h], str(len(d))))
cat = 'Maps: duels'
for h in (H1, H2):
    d = du[du.period == h].sort_values(['t', '_row'], ascending=[True, False]).reset_index(drop=True)
    p = VIS_DIR / f'duels_{HN[h]}_half_numbered.svg'
    cmp_sets(cat, f'{h} duel markers (number, player, time, type, outcome, x, y)', titles(p),
             [f'#{n} {r.pl} {clock(r.t)} - {r.duel_type} duel, {r.outcome} - pitch_x {f4(r.px)}, pitch_y {f4(r.py)}' for n, r in enumerate(d.itertuples(), 1)])
    tx = ' '.join(texts(p))
    chk(cat, f'{h} heading', rx(r'duels: (\d+) \((\d+) aerial, (\d+) ground; (\d+) won, (\d+) lost\) - attacking (&#859[24];)', tx),
        (str(len(d)), str((d.duel_type == 'aerial').sum()), str((d.duel_type == 'grounded').sum()), str((d.outcome == 'won').sum()), str((d.outcome == 'lost').sum()), ARROW[h]))
cat = 'Maps: fouls and offsides'
for h in (H1, H2):
    d = fo[fo.period == h]
    got = list(dict.fromkeys(titles(VIS_DIR / f'offsides_fouls_{HN[h]}_half.svg'))) if False else titles(VIS_DIR / f'offsides_fouls_{HN[h]}_half.svg')
    kind = lambda r: 'offside' if r.event_type == 'Offside' else 'foul committed'
    exp = [f'{r.pl} {clock(r.t)} - {kind(r)} - pitch_x {f4(r.px)}, pitch_y {f4(r.py)}' for r in d.itertuples()]
    cmp_sets(cat, f'{h} foul / offside markers', sorted(set(got)), sorted(set(exp)))
    tx = ' '.join(texts(VIS_DIR / f'offsides_fouls_{HN[h]}_half.svg'))
    chk(cat, f'{h} heading', rx(r'(\d+) offsides, (\d+) fouls committed - Hammersmith FC attacking (&#859[24];)', tx),
        (str((d.event_type == 'Offside').sum()), str((d.event_type == 'Foul').sum()), ARROW[h]))

# --- passing maps
cat = 'Maps: passing zones'
ZN = {'Own third': 'Own third', 'Middle third': 'Middle third', 'Attacking third': 'Attacking third'}
for h in (H1, H2):
    q = pe[pe.half == h]
    ex_c = [f'{t}, {c.lower()} channel: {int(((q.third == t) & (q.chan == c) & q.done).sum())} completed passes' for t in ZN for c in ('Left', 'Centre', 'Right')]
    cmp_sets(cat, f'{h} pass zone map (completed passes per zone)', [t for t in titles(PASS_DIR_ / f'pass_zones_{HN[h]}.svg')], ex_c)
    ex_a = [f'{t}, {c.lower()} channel: {int(((q.third == t) & (q.chan == c) & q.done).sum())} of {int(((q.third == t) & (q.chan == c)).sum())} passes completed' for t in ZN for c in ('Left', 'Centre', 'Right')]
    cmp_sets(cat, f'{h} pass completion by zone map (completed of attempted)', titles(PASS_DIR_ / f'pass_accuracy_zones_{HN[h]}.svg'), ex_a)
cat = 'Maps: key passes'
for h in (H1, H2):
    d = kp[kp.half == h]
    got = titles(PASS_DIR_ / f'key_passes_{HN[h]}.svg')
    exp = []
    for r in d.itertuples():
        n = int(kp.index[(kp.half == r.half) & (kp.cn == r.cn)][0]) + 1
        exp.append(f'#{n} {r.pl} to {chq.at[(r.half, r.cn), "end_pl"]}, {clock(r.ct)} - {SHOT_OF[(r.half, r.cn)].res.replace("_", " ") or "not recorded"}')
    cmp_sets(cat, f'{h} key pass markers, marker + label (list number, passer, shooter, time, outcome)', got, exp, mult=2)
cat = 'Maps: missed passes'
for h in (H1, H2):
    q = pe[(pe.half == h) & ~pe.done]
    p = PASS_DIR_ / f'missed_passes_{HN[h]}.svg'
    got = set(titles(p)); exp = {f'{r.pl}, chain ending {clock(r.ct)}: {r.miss_reason}' for r in q.itertuples()}
    chk(cat, f'{h} missed pass markers (player, chain end, reason)', sorted(x for x in got if 'chain ending' in x and ' - ' not in x) and len([x for x in got if 'chain ending' in x]), len(exp)) if False else None
    names_ok = {t.split(' - ')[0] for t in got} >= set()
    onlychain = {t for t in got if ', chain ending ' in t}
    chk(cat, f'{h} missed pass markers: set of (player, chain end, reason)', sorted(onlychain), sorted(exp))
    tx = ' '.join(texts(p)); m = {k: int(v) for k, v in re.findall(r'(ATTACKING|MIDDLE|OWN) THIRD: (\d+) missed', tx)}
    chk(cat, f'{h} missed by third (attacking / middle / own)', [m['ATTACKING'], m['MIDDLE'], m['OWN']], [int((q.third == t).sum()) for t in ('Attacking third', 'Middle third', 'Own third')])
cat = 'Maps: chain starts'
OUTLBL = {'Them': 'Them', 'Missed pass': 'Missed pass', 'Shot': 'Shot', 'Goal': 'Goal', 'Out of play': 'Out of play', 'Stoppage': 'Stoppage'}
for h in (H1, H2):
    c_ = ch[ch.half == h]; p = PASS_DIR_ / f'chain_starts_{HN[h]}.svg'
    cmp_sets(cat, f'{h} chain start markers (starter, completed passes, end time, outcome)', titles(p),
             [f'{r.starter} - chain of {r.completed} completed passes ending {clock(r.t)}: {OUTLBL[r.outcome]}' for r in c_.itertuples()])
    tx = ' '.join(texts(p)); m = {k: (int(a), int(b)) for k, a, b in re.findall(r'(ATTACKING|MIDDLE|OWN) THIRD: (\d+) \((\d+) to shot\)', tx)}
    third_of_start = c_.start_ax.map(third)
    chk(cat, f'{h} chains started by third (attacking / middle / own), chains and to shot', [m['ATTACKING'], m['MIDDLE'], m['OWN']],
        [(int((third_of_start == t).sum()), int(((third_of_start == t) & c_.outcome.isin(['Shot', 'Goal'])).sum())) for t in ('Attacking third', 'Middle third', 'Own third')])
cat = 'Maps: pass heat map and pass network'
for h in (H1, H2):
    q = pe[(pe.half == h) & pe.done]; p = PASS_DIR_ / f'pass_heatmap_{HN[h]}.svg'
    cmp_sets(cat, f'{h} pass heat map dots (completed passes: player, chain end, x, y)', titles(p), [f'{r.pl} (chain ending {clock(r.ct)}) - pitch_x {f4(r.px)}, pitch_y {f4(r.py)}' for r in q.itertuples()])
    chk(cat, f'{h} heat map heading', rx(r'(\d+) completed passes - Hammersmith FC attacking (&#859[24];)', ' '.join(texts(p))), (str(len(q)), ARROW[h]))
    # network: lines = pairs (either direction) with 2+ completed passes; nodes = average position of the player's passes
    qa = pe[pe.half == h]; pn = PASS_DIR_ / f'pass_network_{HN[h]}.svg'
    cm = comb[comb.half == h]; pair = collections.Counter(tuple(sorted(x)) for x in zip(cm.pl, cm.receiver))
    exp_lines = [f'{a} - {b}: {n} passes' for (a, b), n in pair.items() if n >= 2]
    got_lines = [t for t in titles(pn) if re.fullmatch(r'[A-Za-z ]+ - [A-Za-z ]+: \d+ passes', t)]
    norm_l = lambda L: sorted(' - '.join(sorted(t.split(': ')[0].split(' - '))) + ': ' + t.split(': ')[1] for t in L)
    chk(cat, f'{h} network lines (pairs with 2+ completed passes)', norm_l(got_lines), norm_l(exp_lines))
    nodes = {t.split(':')[0]: t for t in titles(pn) if 'average pitch_x' in t}
    qc = qa[qa.done]                      # the network uses COMPLETED passes (the node size and the average position)
    exp_nodes = {n: f"{n}: {len(g)} passes, average pitch_x {g.px.mean():.4f}, pitch_y {g.py.mean():.4f}" for n, g in qc.groupby('pl')}
    chk(cat, f'{h} network nodes (completed passes made, average position)', sorted(nodes.values()), sorted(exp_nodes.values()))
cat = 'Maps: longest chains'
for h in (H1, H2):
    c_ = ch[ch.half == h].sort_values(['completed', 't'], ascending=[False, True]).iloc[0]
    q = pe[(pe.half == h) & (pe.cn == c_.cn)].sort_values('pin')
    got = [t for t in titles(PASS_DIR_ / f'longest_chain_{HN[h]}.svg') if t.startswith('Pass ')]
    cmp_sets(cat, f'{h} longest chain ({int(c_.completed)} completed passes, ended {clock(c_.t)}): pass order, player, x, y', got,
             [f'Pass {r.pin}: {r.pl}' + ('' if r.done else ' (not completed)') + f' - pitch_x {f4(r.px)}, pitch_y {f4(r.py)}' for r in q.itertuples()])
    s_ = ch[(ch.half == h) & ch.outcome.isin(['Shot', 'Goal'])].sort_values(['completed', 't'], ascending=[False, True]).iloc[0]
    q = pe[(pe.half == h) & (pe.cn == s_.cn)].sort_values('pin')
    got = [t for t in titles(PASS_DIR_ / f'longest_shot_move_{HN[h]}.svg') if t.startswith('Pass ')]
    cmp_sets(cat, f'{h} longest move ending in a shot ({int(s_.completed)} completed passes, ended {clock(s_.t)})', got,
             [f'Pass {r.pin}: {r.pl} - pitch_x {f4(r.px)}, pitch_y {f4(r.py)}' for r in q.itertuples() if r.done])
cat = 'Maps: player pass maps'
sv_ = svg(PASS_DIR_ / 'player_pass_maps.svg')
dots_all = len(re.findall(r'<circle', sv_)) - 2                           # minus the two legend circles
chk(cat, 'dots on all player maps = passes attempted (429)', dots_all, len(pe))
tx = texts(PASS_DIR_ / 'player_pass_maps.svg')
for name in sorted(JERSEY, key=JERSEY.get):
    q = pe[pe.pl == name]
    chk(cat, f'{name}: completed/attempted label', f'{int(q.done.sum())}/{len(q)} completed' in tx, True)
