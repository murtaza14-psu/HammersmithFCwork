"""Charts for the passing content, styled like the report's existing charts (Ball possession, Shots, Shot accumulation).

Run passing_analysis.py first. Every chart reads passing/passing_metrics.json or the enriched CSVs, and the numbers
drawn on each chart are asserted against the metrics file.
"""
import json
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # match folder (parent of scripts/)
OUT = os.path.join(HERE, 'passing')
M = json.load(open(os.path.join(OUT, 'passing_metrics.json')))
P = pd.read_csv(os.path.join(OUT, 'passes_enriched.csv'))
C = pd.read_csv(os.path.join(OUT, 'chains_enriched.csv'))
PERIODS = ['1-15', '16-30', '31-45+', '46-60', '61-75', '76-90+']
MAROON, NAVY, GREY, LIGHT = '#8C1D40', '#1F4E79', '#B8B8B8', '#DDDDDD'
INK, MUTED = '#222222', '#555555'

plt.rcParams.update({'font.family': 'DejaVu Sans', 'axes.edgecolor': '#BBBBBB', 'axes.linewidth': 1.0,
                     'xtick.color': MUTED, 'ytick.color': MUTED, 'xtick.labelsize': 9, 'ytick.labelsize': 9,
                     'axes.labelcolor': INK, 'legend.frameon': False})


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


def line_by_period(values, color, name, fmt='{}', ylim=None):
    """Same form as the report's per-period line charts: thick line, dots, value above each point, dashed HT line."""
    fig, ax = plt.subplots(figsize=(3.265, 2.085))
    x = np.arange(len(PERIODS))
    ax.plot(x, values, color=color, linewidth=2.6, marker='o', markersize=5, zorder=3)
    lo, hi = ylim
    for xi, v in zip(x, values):
        ax.text(xi, v + (hi - lo) * 0.045, fmt.format(v), color=color, ha='center', va='bottom', fontsize=8.5)
    ax.set_xticks(x, PERIODS)
    ax.tick_params(labelsize=8)
    ax.set_ylim(lo, hi)
    ax.set_xlim(-0.3, len(PERIODS) - 0.7)
    ht_line(ax)
    style(ax)
    fig.tight_layout(pad=0.4)
    return save(fig, name)


def per_period_charts():
    bp = M['by_period']
    done = [bp[k]['passes'] for k in PERIODS]
    chains = [bp[k]['chains'] for k in PERIODS]
    assert sum(done) == M['total']['passes'] and sum(chains) == M['total']['chains']
    out = [line_by_period(done, MAROON, 'chart_passes_completed_per_period.png', ylim=(0, 125)),
           line_by_period(chains, NAVY, 'chart_chains_per_period.png', ylim=(0, 32))]

    # completed passes per period, split by where they were played (own half / opposition half), stacked bars
    opp = [bp[k]['opp_half_passes'] for k in PERIODS]
    own = [bp[k]['own_half_passes'] for k in PERIODS]
    assert [a + b for a, b in zip(own, opp)] == done
    fig, ax = plt.subplots(figsize=(3.265, 2.085))
    x = np.arange(len(PERIODS))
    ax.bar(x, own, width=0.62, color=NAVY, edgecolor='white', linewidth=1.5, label='Own half', zorder=3)
    ax.bar(x, opp, bottom=own, width=0.62, color=MAROON, edgecolor='white', linewidth=1.5, label='Opposition half', zorder=3)
    for xi, a, b in zip(x, own, opp):
        ax.text(xi, a / 2, str(a), color='white', ha='center', va='center', fontsize=7.5)
        ax.text(xi, a + b / 2, str(b), color='white', ha='center', va='center', fontsize=7.5)
        ax.text(xi, a + b + 2, str(a + b), color=INK, ha='center', va='bottom', fontsize=8)
    ax.set_xticks(x, PERIODS)
    ax.tick_params(labelsize=8)
    ax.set_ylim(0, 120)
    ht_line(ax)
    style(ax)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), fontsize=7.5, ncol=2, handlelength=1.0, borderaxespad=0.1)
    fig.tight_layout(pad=0.4)
    out.append(save(fig, 'chart_passes_per_period.png'))
    return out


def chain_timeline():
    """Every chain as a stem at the match time it ended; height = passes in the chain; colour = how it ended.
    Same canvas as the report's Shot accumulation chart."""
    fig, ax = plt.subplots(figsize=(8.285, 2.73))
    c = C.copy()
    c['minute'] = c['t'] / 60
    groups = [('Won by Wiseman', c['outcome'] == 'Them', NAVY, 'o'),
              ('Out of play / stoppage', c['outcome'].isin(['Out of play', 'Stoppage']), GREY, 'o'),
              ('Shot', c['outcome'] == 'Shot', MAROON, 'o'),
              ('Goal', c['outcome'] == 'Goal', MAROON, 'o')]
    assert sum(int(m.sum()) for _, m, _, _ in groups) == len(c) == M['total']['chains']
    for label, mask, color, mk in groups:
        s = c[mask]
        ax.vlines(s['minute'], 0, s['chain_length'], color=color, linewidth=1.6, alpha=0.9, zorder=2)
        if label == 'Goal':
            ax.scatter(s['minute'], s['chain_length'], s=60, facecolor='white', edgecolor=MAROON, linewidth=2.2, zorder=4,
                       label=label)
        else:
            ax.scatter(s['minute'], s['chain_length'], s=18, color=color, zorder=3, label=label)
    for _, r in c.sort_values('chain_length', ascending=False).head(3).iterrows():
        ax.text(r['minute'], r['chain_length'] + 0.6, f"{int(r['chain_length'])}", ha='center', va='bottom', fontsize=8, color=INK)
    ax.axvline(45.5, color='#BBBBBB', linestyle='--', linewidth=1.2)
    ax.text(45.8, 21.2, 'HT', color='#888888', fontsize=8, va='top')
    ax.set_xlim(0, 90)
    ax.set_xticks(range(0, 91, 5))
    ax.set_ylim(0, 22)
    ax.set_ylabel('Passes in chain', fontsize=8.5)
    ax.set_xlabel('Match minute (time the chain ended)', fontsize=8.5)
    style(ax)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), fontsize=8, ncol=4, handletextpad=0.3, columnspacing=1.4,
              borderaxespad=0.1)
    fig.tight_layout(pad=0.4)
    return save(fig, 'chart_chain_timeline.png')


def chain_length_outcomes():
    """Chains grouped by number of passes, stacked by how they ended; '% to shot' above each bar."""
    B = M['length_buckets']
    fig, ax = plt.subplots(figsize=(8.285, 2.5))
    x = np.arange(len(B))
    layers = [('Shot / goal', [b['Shot'] + b['Goal'] for b in B], MAROON),
              ('Won by Wiseman', [b['Them'] for b in B], NAVY),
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
    ax.set_xlabel('Passes in chain', fontsize=8.5)
    ax.set_ylim(0, 50)
    style(ax)
    ax.legend(loc='lower left', bbox_to_anchor=(0, 1.0), fontsize=8, ncol=3, handlelength=1.0, borderaxespad=0.1)
    ax.set_ylabel('Chains', fontsize=8.5)
    fig.tight_layout(pad=0.4)
    return save(fig, 'chart_chain_length_outcomes.png')


def player_bars():
    """Completed passes per player, 1st half + 2nd half stacked; label = total completed passes."""
    pl = sorted(M['players'], key=lambda r: (r['passes'], -r['jersey']))
    fig, ax = plt.subplots(figsize=(3.265, 3.3))
    y = np.arange(len(pl))
    h1 = [r['halves']['1st half'] for r in pl]
    h2 = [r['halves']['2nd half'] for r in pl]
    ax.barh(y, h1, color=MAROON, height=0.66, edgecolor='white', linewidth=1.2, label='1st half', zorder=3)
    ax.barh(y, h2, left=h1, color=NAVY, height=0.66, edgecolor='white', linewidth=1.2, label='2nd half', zorder=3)
    for yi, r in zip(y, pl):
        assert r['passes'] == r['halves']['1st half'] + r['halves']['2nd half']
        ax.text(r['passes'] + 1.5, yi, str(r['passes']), va='center', fontsize=7.5, color=INK)
    ax.set_yticks(y, [f"{r['jersey']}  {r['name']}" for r in pl], fontsize=8)
    ax.set_xlim(0, 100)
    ax.xaxis.grid(True, color='#F0F0F0')
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    ax.legend(loc='lower right', fontsize=7.5, handlelength=1.0)
    fig.tight_layout(pad=0.4)
    return save(fig, 'chart_player_completed.png')


def pass_matrix():
    """Who passed to whom: rows = passer, columns = receiver (recorded receivers plus identified shooters of key passes;
    a player's pass to himself is left out). One hue, light -> dark with the count; every non-zero cell is labelled."""
    roster = P.groupby('jersey_number')['player_name'].first().sort_index()
    names = list(roster.values)
    q = P[P['receiver_full'].notna() & (P['receiver_full'] != P['player_name'])]
    mat = pd.crosstab(q['player_name'], q['receiver_full']).reindex(index=names, columns=names, fill_value=0)
    assert int(mat.values.sum()) == sum(c['total'] for c in M['combinations'])
    fig, ax = plt.subplots(figsize=(3.4, 3.3))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list('m', ['#FFFFFF', '#F3DCE4', MAROON])
    ax.imshow(mat.values, cmap=cmap, vmin=0, vmax=mat.values.max(), aspect='auto')
    for i in range(len(names)):
        for j in range(len(names)):
            v = int(mat.values[i, j])
            if v:
                ax.text(j, i, str(v), ha='center', va='center', fontsize=6.5,
                        color='white' if v > mat.values.max() * 0.55 else INK)
    labels = [f'{j} {n}' for j, n in roster.items()]
    ax.set_xticks(range(len(names)), [str(j) for j in roster.index], fontsize=7)
    ax.set_yticks(range(len(names)), labels, fontsize=7)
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
    for p in per_period_charts() + [chain_timeline(), chain_length_outcomes(), player_bars(), pass_matrix()]:
        print(p)
