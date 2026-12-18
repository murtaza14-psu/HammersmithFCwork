
# %% [markdown]
# ## 3. Set pieces and discipline (corners, offsides, fouls, cards)

# %% set pieces
cat = 'Corners / offsides / fouls / cards'
cnt = lambda et, per=None: int(((ev.event_type == et) & ((ev.period == per) if per else True)).sum())
for label, et in (('Corners', 'Corner'), ('Offsides', 'Offside'), ('Fouls committed', 'Foul')):
    chk(cat, label, row(label, 3, after='General'), [str(cnt(et)), str(cnt(et, H1)), str(cnt(et, H2))])
def yc(per=None):
    m = (ev.period == per) if per else np.ones(len(ev), bool)
    return f"{int(((ev.card_color == 'yellow') & m).sum())}/{int(((ev.card_color == 'red') & m).sum())}"
chk(cat, 'Yellow / red cards', row('Yellow / red cards', 3), [yc(), yc(H1), yc(H2)])
cor = ev[ev.event_type == 'Corner']
anchor = at('Corners taken')
for name, g in sorted(cor.groupby('pl'), key=lambda kv: (-len(kv[1]), JERSEY[kv[0]])):
    i = at(name, anchor)
    chk(cat, f'Corners taken: {name}', TXT[i + 1:i + 4], [str(len(g)), dash((g.period == H1).sum()), dash((g.period == H2).sum())])
i = at('Total', anchor)
chk(cat, 'Corners total row', TXT[i + 1:i + 4], [str(len(cor)), str((cor.period == H1).sum()), str((cor.period == H2).sum())])
fo = ev[ev.event_type.isin(['Foul', 'Offside'])].sort_values(['period', 't', 'pl']).reset_index(drop=True)
j = at('Half', at('Event'))
for r in fo.itertuples():
    what = 'Offside' if r.event_type == 'Offside' else 'Foul committed' + (' (yellow card)' if r.card_color == 'yellow' else '')
    chk(cat, f'Foul/offside list {clock(r.t)} {r.pl}', TXT[j + 1:j + 6], [str(JERSEY[r.pl]), r.pl, what, clock(r.t), r.period[:3]])
    j += 5
cards = ev[ev.card_color != ''].sort_values('t', ascending=False)
chk(cat, 'cards sentence', [l for l in TXT if l.startswith('No yellow or red cards')][0] if len(cards) == 0 else 'cards logged', 'No yellow or red cards')

# %% [markdown]
# ## 4. Interceptions (zones follow the attacking direction)

# %% interceptions
cat = 'Interceptions'
ints = ev[ev.event_type == 'Interception'].copy()
ints['ax'] = [attack_x(p, x) for p, x in zip(ints.period, ints.px)]
ints['zone'] = ints.ax.map(lambda a: 'Low' if a < 1/3 else 'Mid' if a < 2/3 else 'High')
n3 = lambda d: [str(len(d)), str((d.period == H1).sum()), str((d.period == H2).sum())]
chk(cat, 'Interceptions (defence table)', row('Interceptions', 3, after='Defence'), n3(ints))
chk(cat, 'Interceptions (overview)', row('Interceptions', 3, after='Overview'), n3(ints))
zz = lambda per: '/'.join(str(int(((ints.period == per) & (ints.zone == k)).sum())) for k in ('Low', 'Mid', 'High'))
chk(cat, 'Interceptions low / medium / high (1st, 2nd half)', row('Interceptions (low / medium / high)', 2), [zz(H1), zz(H2)])
chk(cat, 'Interceptions in opponent half', row('Interceptions in opponent half', 2), [str(((ints.period == H1) & (ints.ax >= .5)).sum()), str(((ints.period == H2) & (ints.ax >= .5)).sum())])
print(ints.groupby(['period', 'zone']).size().unstack(fill_value=0))

# %% [markdown]
# ## 5. Duels

# %% duels
cat = 'Duels'
du = ev[ev.event_type == 'Duel']
dd = lambda d: f"{len(d)}/{int((d.outcome == 'won').sum())}"
chk(cat, 'Duels / won', row('Duels / won', 3, after='Duels'), [dd(du), dd(du[du.period == H1]), dd(du[du.period == H2])])
wp = lambda d: pct((d.outcome == 'won').sum(), len(d))
chk(cat, 'Duels won % (overview)', row('Duels won %', 3), [wp(du), wp(du[du.period == H1]), wp(du[du.period == H2])])
for label, typ in (('Aerial duels / won', 'aerial'), ('Ground duels / won', 'grounded')):
    d = du[du.duel_type == typ]
    chk(cat, label, row(label, 3), [dd(d), dd(d[d.period == H1]), dd(d[d.period == H2])])

# %% [markdown]
# ## 6. Defence and goalkeeper (clearances, blocks, saves)

# %% defence
cat = 'Clearances / blocks / saves'
f3 = lambda et: [str(cnt(et)), str(cnt(et, H1)), str(cnt(et, H2))]
chk(cat, 'Clearances', row('Clearances', 3, after='Defence'), f3('Clearance'))
chk(cat, 'Blocks', row('Blocks', 3, after='Defence'), f3('Block'))
chk(cat, 'Goalkeeper saves (defence table)', row('Goalkeeper saves', 3), f3('Save'))
sv = ev[ev.event_type == 'Save']
hd = lambda d: f"{int((d.outcome == 'held').sum())}/{int((d.outcome == 'deflected').sum())}"
chk(cat, 'Held / deflected', row('Held / deflected', 3), [hd(sv), hd(sv[sv.period == H1]), hd(sv[sv.period == H2])])
chk(cat, 'Saves (GK table)', row('Saves', 3, after='Stats'), f3('Save'))
for label, o in (('Held', 'held'), ('Deflected', 'deflected')):
    s_ = sv[sv.outcome == o]
    chk(cat, f'{label} (GK table)', row(label, 3, after='Stats'), [str(len(s_)), str((s_.period == H1).sum()), str((s_.period == H2).sum())])
chk(cat, 'Goals conceded (GK table; total from stated score, split by half not supplied)', row('Goals conceded', 3, after='Stats'), [str(GA), 'n/a', 'n/a'])
j = at('Save type')
for n, r in enumerate(sv.sort_values('t').itertuples(), 1):
    chk(cat, f'Save list #{n} {clock(r.t)}', TXT[j + 1:j + 5], [str(n), clock(r.t), r.period[:3], r.outcome.capitalize()]); j += 4

# %% [markdown]
# ## 7. Substitutions, appearances and minutes

# %% subs
cat = 'Substitutions & minutes'
sb = ev[ev.event_type == 'Substitution'].sort_values('t', kind='stable')      # two subs in the same second keep file order
END = int(ev.t.max())                                        # last logged row of the event log = end of the match
j = at('On (full name)')
for n, r in enumerate(sb.itertuples(), 1):
    on = sh(r.sub_in_name)
    chk(cat, f'Substitution #{n} {clock(r.t)}', TXT[j + 1:j + 8],
        [str(n), clock(r.t), r.period[:3], f'{JERSEY[r.pl]} {r.pl}', f'{JERSEY[on]} {on}', r.player_name, r.sub_in_name]); j += 7
spans, appear = {}, {}
for p in sorted(JERSEY, key=JERSEY.get):
    ons = [r for r in sb.itertuples() if sh(r.sub_in_name) == p]; offs = [r for r in sb.itertuples() if sh(r.player_name) == p]
    started = (not ons) or bool(offs and offs[0].t < ons[0].t)
    cur, on_t = (0 if started else None), []
    for r in sb.itertuples():
        if sh(r.player_name) == p and cur is not None: on_t.append((cur, r.t)); cur = None
        if sh(r.sub_in_name) == p: cur = r.t
    if cur is not None: on_t.append((cur, END))
    spans[p] = on_t
    appear[p] = ('Started' if started else 'Subbed on') + (', off & on' if started and offs and ons else ', subbed off' if started and offs else '')
MINS = {p: sum(b - a for a, b in v) for p, v in spans.items()}
print(pd.DataFrame({'appearance': appear, 'minutes': {p: rnd(m / 60) for p, m in MINS.items()}}))

# %% [markdown]
# ## 8. Possession

# %% possession
cat = 'Possession'
ME, OPPTAG = 'Hammersmith Fc', 'Polytechnic'
assert ((ev.possession != '') == (ev.event_type == 'Possession')).all()
IV = []
for per in (H1, H2):
    h = ev[ev.period == per]; end = h.t.max()
    p = h[h.event_type == 'Possession'].assign(o=lambda d: -d._row).sort_values(['t', 'o'])   # the file is newest-first
    st = p.t.tolist(); en = st[1:] + [end]
    IV += [(per, tag, a, b) for tag, a, b in zip(p.possession, st, en)]
def poss(per=None, lo=None, hi=None):
    me = tot = 0
    for p, tag, a, b in IV:
        if per and p != per: continue
        if lo is not None: a, b = max(a, lo), min(b, hi)
        if b <= a or tag == 'Out of play': continue
        tot += b - a; me += (b - a) if tag == ME else 0
    return me, tot
P_ = lambda x: pct(*x)
chk(cat, 'Ball possession %, total / 1st / 2nd (overview)', row('Ball possession, %', 3, after='Overview'), [P_(poss()), P_(poss(H1)), P_(poss(H2))])
i = at('Possession time (mm:ss)')
chk(cat, 'Ball possession %, total / 1st / 2nd (possession table)', [TXT[i - 5], TXT[i - 3], TXT[i - 1]], [P_(poss()), P_(poss(H1)), P_(poss(H2))])
sp = []
for per in (H1, H2):
    g = ev[(ev.period == per) & (ev.possession != '')].assign(o=lambda d: -d._row).sort_values(['t', 'o']); end = ev[ev.period == per].t.max()
    state = None
    for t_, tag in zip(g.t, g.possession):
        if tag != state:
            if state is not None: sp.append((per, state, start, t_))
            state, start = tag, t_
    sp.append((per, state, start, end))
sp = pd.DataFrame(sp, columns=['per', 'tag', 'a', 'b']); sp['s'] = sp.b - sp.a
mine_sp = sp[sp.tag == ME]
chk(cat, 'Possession time (mm:ss)', row('Possession time (mm:ss)', 1), [clock(round(mine_sp.s.sum()))])
chk(cat, 'Average possession duration', row('Average possession duration', 1), [clock(round(mine_sp.s.sum() / len(mine_sp)))])
chk(cat, 'Out-of-play time', row('Out-of-play time', 1), [clock(round(sp[sp.tag == 'Out of play'].s.sum()))])
print('Hammersmith possession seconds / seconds in play: total %s  1st %s  2nd %s' % (poss(), poss(H1), poss(H2)))
