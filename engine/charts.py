"""Charts for the match report (maroon / navy, dashed half-time line). Axis ranges grow when a match has bigger numbers.

Run passing_analysis.py first.  Every number drawn is taken from the metrics (passing_metrics.json and
event_metrics.event_metrics) and asserted against the other source where the two overlap.
Output PNGs go to charts/ ... here: report/charts/.
"""
import json
import math
import os
import sys

import matplotlib
import matplotlib.ticker
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import FLIP_HALF, round_half_up, HALVES, HERE, PASS_DIR, PERIODS, TEAM, load_events  # noqa: E402
from event_metrics import WINDOWS, apply_possession_manual, event_metrics  # noqa: E402

OUT = os.path.join(HERE, 'report', 'charts')
os.makedirs(OUT, exist_ok=True)
M = json.load(open(os.path.join(PASS_DIR, 'passing_metrics.json')))
P = pd.read_csv(os.path.join(PASS_DIR, 'passes_enriched.csv'))
C = pd.read_csv(os.path.join(PASS_DIR, 'chains_enriched.csv'))
EV = load_events()
E = event_metrics(EV, FLIP_HALF)
from common import CFG  # noqa: E402
E = apply_possession_manual(E, CFG)
MAROON, NAVY, GREY, LIGHT, AMBER = '#8C1D40', '#1F4E79', '#B8B8B8', '#DDDDDD', '#D49A1A'
INK, MUTED = '#222222', '#555555'
HT_MIN = E['half_bounds']['1st half'][1] / 60

plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#BBBBBB', 'axes.linewidth': 1.0,
                     'xtick.color': MUTED, 'ytick.color': MUTED, 'xtick.labelsize': 9, 'ytick.labelsize': 9,
                     'axes.labelcolor': INK, 'legend.frameon': False})
SMALL = (3.265, 2.085)


def fit(default, top, factor=1.25, step=1):
    """The usual axis limit, raised when the data would not fit under it."""
    return max(default, math.ceil(top * factor / step) * step)


def style(ax, grid=True):
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    if grid:
        ax.yaxis.grid(True, color='#F0F0F0', linewidth=1.0)
        ax.set_axisbelow(True)
    ax.tick_params(length=4, color='#BBBBBB')


def ht_line(ax):
    ax.axvline(2.5, color='#CCCCCC', linestyle='--', linewidth=1.3)


def save(fig, name, dpi=200):
    path = os.path.join(OUT, name)
    fig.savefig(path, dpi=dpi, facecolor='white')
    plt.close(fig)
    return path


def line_by_period(values, color, name, fmt='{}', ylim=(0, 10), ref=None):
    """Per-window line chart: thick line, dots, value above each point, dashed half-time line."""
    fig, ax = plt.subplots(figsize=SMALL)
    x = np.arange(len(PERIODS))
    ax.plot(x, values, color=color, linewidth=2.6, marker='o', markersize=5, zorder=3)
    lo, hi = ylim
    for xi, v in zip(x, values):
        ax.text(xi, v + (hi - lo) * 0.045, fmt.format(v), color=color, ha='center', va='bottom', fontsize=8.5)
    if ref is not None:
        ax.axhline(ref, color='#CCCCCC', linestyle=':', linewidth=1.2, zorder=1)
    ax.set_xticks(x, PERIODS)
    ax.tick_params(labelsize=8)
    ax.set_ylim(lo, hi)
    ax.set_xlim(-0.3, len(PERIODS) - 0.7)
    ht_line(ax)
    style(ax)
    fig.tight_layout(pad=0.4)
    return save(fig, name)


def event_charts():
    w = E['windows']
    poss = [round_half_up(E['window_possession'][k]) for k in WINDOWS]
    shots = [w[k]['shots'] for k in WINDOWS]
    ints = [w[k]['interceptions'] for k in WINDOWS]
    duels_pct = [round_half_up(100 * w[k]['duels_won'] / w[k]['duels']) if w[k]['duels'] else 0 for k in WINDOWS]
    chances = [M['by_period'][k]['chains_to_shot'] for k in PERIODS]
    assert sum(shots) == E['total']['shots'] and sum(ints) == E['total']['interceptions']
    assert sum(chances) == M['total']['chains_to_shot']
    p_lo = 20 if min(poss) >= 25 else max(0, min(poss) // 10 * 10 - 10)
    p_hi = 80 if max(poss) <= 75 else min(110, max(poss) // 10 * 10 + 20)
    d_lo = 20 if min(duels_pct) >= 25 else 0
    return [line_by_period(poss, MAROON, 'chart_possession.png', '{}%', (p_lo, p_hi)),
            line_by_period(shots, MAROON, 'chart_shots.png', '{}', (0, fit(9, max(shots), 1.3))),
            line_by_period(chances, NAVY, 'chart_chances.png', '{}', (0, fit(11, max(chances)))),
            line_by_period(duels_pct, NAVY, 'chart_duels_won.png', '{}%', (d_lo, 120), ref=50),
            line_by_period(ints, NAVY, 'chart_interceptions.png', '{}', (0, fit(19, max(ints))))]


def shot_accumulation():
    s = EV[(EV['team_name'] == TEAM) & EV['event_type'].isin(['Shot', 'Goal'])].sort_values('t').copy()
    s['on'] = (s['outcome'] == 'on_target') | (s['event_type'] == 'Goal')
    s['min'] = s['t'] / 60
    end = E['half_bounds']['2nd half'][1] / 60
    fig, ax = plt.subplots(figsize=(8.285, 2.73))
    xs = [0] + list(s['min']) + [end]
    ax.step(xs, [0] + list(range(1, len(s) + 1)) + [len(s)], where='post', color=MAROON, linewidth=2.2, label='All shots', zorder=3)
    on = s['on'].cumsum()
    ax.step(xs, [0] + list(on) + [int(on.iloc[-1])], where='post', color=NAVY, linewidth=2.2, label='Shots on target', zorder=3)
    goals = s[s['event_type'] == 'Goal']
    gy = [int(np.searchsorted(s['min'].values, m, side='right')) for m in goals['min']]
    ax.scatter(goals['min'], gy, s=70, facecolor='white', edgecolor=MAROON, linewidth=2.2, zorder=5)
    top = fit(18, len(s) + 1, 1.0, 2)
    ax.axvline(HT_MIN, color='#BBBBBB', linestyle='--', linewidth=1.2)
    ax.text(HT_MIN + 0.4, top - 0.6, 'HT', color='#888888', fontsize=8, va='top')
    ax.set_xlim(0, end + 1)
    ax.set_xticks(range(0, int(end) + 2, 5))
    ax.set_ylim(0, top)
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(2 if top <= 20 else 5))
    ax.set_xlabel('Match minute', fontsize=8.5)
    style(ax)
    ax.legend(loc='upper left', fontsize=8, handlelength=1.6)
    fig.tight_layout(pad=0.4)
    assert len(s) == E['total']['shots'] and len(goals) == E['total']['goals']
    return save(fig, 'chart_shot_accumulation.png')


def passing_per_period():
    bp = M['by_period']
    done = [bp[k]['completed'] for k in PERIODS]
    att = [bp[k]['attempted'] for k in PERIODS]
    chains = [bp[k]['chains'] for k in PERIODS]
    assert sum(done) == M['total']['completed'] and sum(att) == M['total']['attempted'] and sum(chains) == M['total']['chains']
    out = [line_by_period(chains, NAVY, 'chart_chains_per_period.png', '{}', (0, fit(32, max(chains))))]
    pctv = [bp[k]['completion_pct'] for k in PERIODS]
    out.append(line_by_period(pctv, MAROON, 'chart_completion_per_period.png', '{}%',
                              (50 if min(pctv) >= 55 else max(0, min(pctv) // 10 * 10 - 10), 105)))

    # attempted passes per window split into completed (own / opposition half) and not completed
    own = [bp[k]['own_half_completed'] for k in PERIODS]
    opp = [bp[k]['opp_half_completed'] for k in PERIODS]
    miss = [bp[k]['missed'] for k in PERIODS]
    assert [a + b for a, b in zip(own, opp)] == done
    fig, ax = plt.subplots(figsize=SMALL)
    x = np.arange(len(PERIODS))
    ax.bar(x, own, width=0.62, color=NAVY, edgecolor='white', linewidth=1.5, label='Own half', zorder=3)
    ax.bar(x, opp, bottom=own, width=0.62, color=MAROON, edgecolor='white', linewidth=1.5, label='Opposition half', zorder=3)
    ax.bar(x, miss, bottom=[a + b for a, b in zip(own, opp)], width=0.62, color=AMBER, edgecolor='white', linewidth=1.5,
           label='Not completed', zorder=3)
    for xi, a, b, m in zip(x, own, opp, miss):
        for y0, v in ((0, a), (a, b), (a + b, m)):
            if v >= 5:
                ax.text(xi, y0 + v / 2, str(v), color='white', ha='center', va='center', fontsize=7.5)
        ax.text(xi, a + b + m + 2, str(a + b + m), color=INK, ha='center', va='bottom', fontsize=8)
    ax.set_xticks(x, PERIODS)
    ax.tick_params(labelsize=7.2)
    ax.set_ylim(0, fit(95, max(a + b + m for a, b, m in zip(own, opp, miss)), 1.12))
    ht_line(ax)
    style(ax)
    ax.legend(loc='lower left', bbox_to_anchor=(-0.02, 1.0), fontsize=6.4, ncol=3, handlelength=0.9, columnspacing=0.7,
              handletextpad=0.4, borderaxespad=0.1)
    fig.tight_layout(pad=0.4)
    out.append(save(fig, 'chart_passes_per_period.png'))

    # why passes were not completed, per window
    ic = [bp[k]['missed_intercepted'] for k in PERIODS]
    ou = [bp[k]['missed_out'] for k in PERIODS]
    assert [a + b for a, b in zip(ic, ou)] == miss
    fig, ax = plt.subplots(figsize=SMALL)
    ax.bar(x, ic, width=0.62, color=MAROON, edgecolor='white', linewidth=1.5, label='Intercepted', zorder=3)
    ax.bar(x, ou, bottom=ic, width=0.62, color=GREY, edgecolor='white', linewidth=1.5, label='Went out', zorder=3)
    for xi, a, b in zip(x, ic, ou):
        if a >= 3:
            ax.text(xi, a / 2, str(a), color='white', ha='center', va='center', fontsize=7.5)
        if b >= 2:
            ax.text(xi, a + b / 2, str(b), color=INK, ha='center', va='center', fontsize=7.5)
        ax.text(xi, a + b + 0.4, str(a + b), color=INK, ha='center', va='bottom', fontsize=8)
    ax.set_xticks(x, PERIODS)
    ax.tick_params(labelsize=7.2)
    ax.set_ylim(0, fit(16, max(a + b for a, b in zip(ic, ou)) + 2, 1.0))
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(5))
    ht_line(ax)
    style(ax)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), fontsize=7.5, ncol=2, handlelength=1.0, borderaxespad=0.1)
    fig.tight_layout(pad=0.4)
    out.append(save(fig, 'chart_missed_reasons_per_period.png'))
    return out


def chain_timeline():
    """Every chain as a stem at the match time it ended; height = completed passes; colour = how it ended."""
    fig, ax = plt.subplots(figsize=(8.285, 2.73))
    c = C.copy()
    c['minute'] = c['t'] / 60
    groups = [('Missed pass', c['outcome'] == 'Missed pass', AMBER),
              ('Ball lost (Them)', c['outcome'] == 'Them', NAVY),
              ('Out of play / stoppage', c['outcome'].isin(['Out of play', 'Stoppage']), GREY),
              ('Shot', c['outcome'] == 'Shot', MAROON), ('Goal', c['outcome'] == 'Goal', MAROON)]
    assert sum(int(m.sum()) for _, m, _ in groups) == len(c) == M['total']['chains']
    for label, mask, color in groups:
        s = c[mask]
        h = s['completed_passes'].clip(lower=0.35)             # a chain of 0 completed passes is drawn as a short stub
        ax.vlines(s['minute'], 0, h, color=color, linewidth=1.6, alpha=0.9, zorder=2)
        if label == 'Goal':
            ax.scatter(s['minute'], h, s=60, facecolor='white', edgecolor=MAROON, linewidth=2.2, zorder=4, label=label)
        else:
            ax.scatter(s['minute'], h, s=18, color=color, zorder=3, label=label)
    for _, r in c.sort_values('completed_passes', ascending=False).head(3).iterrows():
        ax.text(r['minute'], r['completed_passes'] + 0.6, f"{int(r['completed_passes'])}", ha='center', va='bottom', fontsize=8, color=INK)
    top = fit(18, int(c['completed_passes'].max()) + 3, 1.0)
    ax.axvline(HT_MIN, color='#BBBBBB', linestyle='--', linewidth=1.2)
    ax.text(HT_MIN + 0.4, top - 1.0, 'HT', color='#888888', fontsize=8, va='top')
    ax.set_xlim(0, E['half_bounds']['2nd half'][1] / 60 + 1)
    ax.set_xticks(range(0, int(E['half_bounds']['2nd half'][1] / 60) + 1, 5))
    ax.set_ylim(0, top)
    ax.set_ylabel('Completed passes in chain', fontsize=8.5)
    ax.set_xlabel('Match minute (time the chain ended)', fontsize=8.5)
    style(ax)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), fontsize=8, ncol=5, handletextpad=0.3, columnspacing=1.2, borderaxespad=0.1)
    fig.tight_layout(pad=0.4)
    return save(fig, 'chart_chain_timeline.png')


def chain_length_outcomes():
    """Chains grouped by number of completed passes, stacked by how they ended; '... to a shot' above each bar."""
    B = M['length_buckets']
    fig, ax = plt.subplots(figsize=(8.285, 2.5))
    x = np.arange(len(B))
    layers = [('Shot / goal', [b['Shot'] + b['Goal'] for b in B], MAROON),
              ('Ball lost (Them)', [b['Them'] for b in B], NAVY),
              ('Missed pass', [b['Missed pass'] for b in B], AMBER),
              ('Out / stoppage', [b['Out of play'] + b['Stoppage'] for b in B], GREY)]
    bottom = np.zeros(len(B))
    for label, vals, color in layers:
        ax.bar(x, vals, bottom=bottom, width=0.55, color=color, edgecolor='white', linewidth=1.5, label=label, zorder=3)
        for xi, v, b0 in zip(x, vals, bottom):
            if v >= 4:
                ax.text(xi, b0 + v / 2, str(v), ha='center', va='center', color='white', fontsize=7.5)
        bottom += np.array(vals)
    assert list(bottom.astype(int)) == [b['chains'] for b in B]
    for xi, b in zip(x, B):
        ax.text(xi, b['chains'] + 0.8, f"{b['chains']} chains\n{b['to_shot']} to a shot", ha='center', va='bottom',
                fontsize=7.5, color=INK, linespacing=1.1)
    ax.set_xticks(x, [b['bucket'] for b in B])
    ax.set_xlabel('Completed passes in chain', fontsize=8.5)
    ax.set_ylim(0, fit(36, max(b['chains'] for b in B)))
    style(ax)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), fontsize=8, ncol=4, handlelength=1.0, borderaxespad=0.1)
    ax.set_ylabel('Chains', fontsize=8.5)
    fig.tight_layout(pad=0.4)
    return save(fig, 'chart_chain_length_outcomes.png')


def player_bars():
    """Attempted passes per player: completed (navy) + not completed (maroon); label = completed / attempted and %."""
    pl = sorted(M['players'], key=lambda r: (r['attempted'], -r['jersey']))
    fig, ax = plt.subplots(figsize=(3.265, 3.3))
    y = np.arange(len(pl))
    comp = [r['completed'] for r in pl]
    miss = [r['missed'] for r in pl]
    ax.barh(y, comp, color=NAVY, height=0.66, edgecolor='white', linewidth=1.2, label='Completed', zorder=3)
    ax.barh(y, miss, left=comp, color=MAROON, height=0.66, edgecolor='white', linewidth=1.2, label='Not completed', zorder=3)
    for yi, r in zip(y, pl):
        assert r['attempted'] == r['completed'] + r['missed']
        ax.text(r['attempted'] + 0.8, yi, f"{r['completed']}/{r['attempted']}  {r['completion_pct']}%", va='center', fontsize=6.8, color=INK)
    ax.set_yticks(y, [f"{r['label']}  {r['name']}" for r in pl], fontsize=8)
    ax.set_xlim(0, max(56, max(r['attempted'] for r in pl) * 1.45))
    ax.xaxis.grid(True, color='#F0F0F0')
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.legend(loc='lower right', fontsize=7.5, handlelength=1.0)
    fig.tight_layout(pad=0.4)
    return save(fig, 'chart_player_passes.png')


def ender_bars():
    """Who ended the chains: stacked by how (missed pass / ball lost / shot or goal)."""
    en = sorted(M['enders'], key=lambda r: (r['total'], r['name']))
    fig, ax = plt.subplots(figsize=(3.265, 3.3))
    y = np.arange(len(en))
    left = np.zeros(len(en))
    for label, key, color in (('Missed pass', 'Missed pass', AMBER), ('Ball lost', 'Them', NAVY), ('Shot / goal', None, MAROON)):
        vals = np.array([r['Shot'] + r['Goal'] if key is None else r[key] for r in en])
        ax.barh(y, vals, left=left, color=color, height=0.66, edgecolor='white', linewidth=1.2, label=label, zorder=3)
        for yi, v, l0 in zip(y, vals, left):
            if v >= 2:
                ax.text(l0 + v / 2, yi, str(v), color='white', ha='center', va='center', fontsize=7)
        left += vals
    for yi, r in zip(y, en):
        assert r['total'] == r['Missed pass'] + r['Them'] + r['Shot'] + r['Goal']
        ax.text(r['total'] + 0.4, yi, str(r['total']), va='center', fontsize=7.5, color=INK)
    ax.set_yticks(y, [f"{r['label']}  {r['name']}" for r in en], fontsize=8)
    ax.set_xlim(0, max(21, max(r['total'] for r in en) + 3))
    ax.xaxis.grid(True, color='#F0F0F0')
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.legend(loc='lower right', fontsize=7.2, handlelength=1.0)
    fig.tight_layout(pad=0.4)
    return save(fig, 'chart_chain_enders.png')


def completion_by_third():
    """Completion % of passes attempted from each third, per half (attacking direction)."""
    fig, ax = plt.subplots(figsize=SMALL)
    thirds = ['Own third', 'Middle third', 'Attacking third']
    x = np.arange(3)
    for k, (h, color) in enumerate(zip(HALVES, (MAROON, NAVY))):
        vals = [M['by_half'][h]['thirds'][t] for t in thirds]
        pctv = [round_half_up(100 * v['completed'] / v['attempted']) for v in vals]
        ax.bar(x + (k - 0.5) * 0.38, pctv, width=0.36, color=color, edgecolor='white', linewidth=1.2, label=h, zorder=3)
        for xi, pc, v in zip(x + (k - 0.5) * 0.38, pctv, vals):
            ax.text(xi, pc + 1.5, f"{pc}%\n{v['completed']}/{v['attempted']}", ha='center', va='bottom', fontsize=6.5, color=INK, linespacing=1.05)
    ax.set_xticks(x, ['Own third', 'Middle third', 'Attacking third'])
    ax.tick_params(labelsize=7.5)
    ax.set_ylim(0, 125)
    ax.set_yticks([0, 25, 50, 75, 100])
    style(ax)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), fontsize=7.5, ncol=2, handlelength=1.0, borderaxespad=0.1)
    fig.tight_layout(pad=0.4)
    return save(fig, 'chart_completion_by_third.png')


def pass_matrix():
    """Who passed to whom (completed passes): rows = passer, columns = receiver; one hue, every non-zero cell labelled."""
    order = sorted(M['players'], key=lambda r: (r['jersey'], r['label']))
    names = [r['name'] for r in order]
    q = P[P['completed'] & P['receiver'].notna() & (P['receiver'] != P['player_name'])]
    mat = pd.crosstab(q['player_name'], q['receiver']).reindex(index=names, columns=names, fill_value=0)
    assert int(mat.values.sum()) == sum(c['total'] for c in M['combinations'])
    fig, ax = plt.subplots(figsize=(3.4, 3.3))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list('m', ['#FFFFFF', '#F3DCE4', MAROON])
    ax.imshow(mat.values, cmap=cmap, vmin=0, vmax=mat.values.max(), aspect='auto')
    for i in range(len(names)):
        for j in range(len(names)):
            v = int(mat.values[i, j])
            if v:
                ax.text(j, i, str(v), ha='center', va='center', fontsize=6.5, color='white' if v > mat.values.max() * 0.55 else INK)
    ax.set_xticks(range(len(names)), [r['label'] for r in order], fontsize=6.5)
    ax.set_yticks(range(len(names)), [f"{r['label']} {r['name']}" for r in order], fontsize=7)
    ax.set_xlabel('Receiver (shirt no.)', fontsize=7.5)
    ax.set_ylabel('Passer', fontsize=7.5)
    ax.xaxis.set_label_position('top')
    ax.xaxis.tick_top()
    ax.set_xticks(np.arange(-0.5, len(names)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(names)), minor=True)
    ax.grid(which='minor', color='#E6E6E6', linewidth=0.6)
    ax.tick_params(which='minor', length=0)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout(pad=0.3)
    return save(fig, 'chart_pass_matrix.png')


if __name__ == '__main__':
    made = event_charts() + [shot_accumulation()] + passing_per_period()
    made += [chain_timeline(), chain_length_outcomes(), player_bars(), ender_bars(), completion_by_third(), pass_matrix()]
    print('\n'.join(made))
