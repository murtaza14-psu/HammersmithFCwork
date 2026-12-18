"""Builds the Hammersmith FC match report as a Word file (opponent, date and score come from the match config).

make_report.py runs, in this order: passing_analysis.py, event_maps.py, numbered_event_maps.py, passing_pitch_maps.py,
svg_to_png.py, charts.py, build_report.py (twice: the second time with the contents page numbers measured in Word).

Page order: cover, contents, acknowledgement, then the report sections in the Wiseman report's order
(Match dynamics, Team stats, Player stats, Goalkeeper, Passing, Shots, Set pieces & match discipline).
"""
import datetime
import json
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (CFG, DERIVED, DIR_TEXT, DIRECTION, ENGINE, FLIP_HALF, FULL, GOALKEEPER, HALVES, JERSEY, JERSEY_LABEL, OPP, PASS_DIR, PERIODS, REPORT, STARTERS,  # noqa: E402
                    TEAM, TEMPLATE, VIS, clock, load_events)
from event_metrics import WINDOWS, apply_possession_manual, event_metrics  # noqa: E402
from report_lib import (LAND_W, MAROON, TEXT_W, DocxPackage, block_table, grid_table, kpi_table, note, run, spacer)  # noqa: E402

OPP_NAME = OPP
OUT_DOCX = os.path.join(REPORT, f"Hammersmith_FC_vs_{re.sub(r'[^A-Za-z0-9]+', '_', OPP_NAME).strip('_')}_Match_Report.docx")
TOC_PAGES = os.path.join(DERIVED, 'toc_pages.json')
CHARTS = os.path.join(REPORT, 'charts')


# ------------------------------------------------------------------ match facts and text that depends on the data
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
NUM_WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve']


def num_word(n):
    return NUM_WORDS[n] if 0 <= n < len(NUM_WORDS) else str(n)


class DefaultDict(dict):
    """dict that answers a default for a name it does not know (a blank name in the log, a player who never passed)."""

    def __init__(self, data, default):
        super().__init__(data)
        self.default = default

    def __missing__(self, key):
        return self.default() if callable(self.default) else self.default


DATE = datetime.date.fromisoformat(CFG['date'])
DATE_LONG = f'{DATE.day:02d}-{MONTHS[DATE.month - 1][:3]}-{DATE.year}'
DATE_SHORT = f'{DATE.day:02d}.{DATE.month:02d}.{DATE.year}'
DATE_WORDS = f'{DATE.day} {MONTHS[DATE.month - 1]} {DATE.year}'
GA1, GA2 = CFG['goals_against']['1st half'], CFG['goals_against']['2nd half']
if GA1 is None or GA2 is None:                                 # only the final total is known (match.json "goals_against_total")
    GA, GA1, GA2 = CFG['goals_against_total'], 'n/a', 'n/a'
else:
    GA = GA1 + GA2
SUBTITLE = f'Hammersmith FC vs {OPP_NAME} ({DATE_SHORT})'

EV = load_events()
E = event_metrics(EV, FLIP_HALF)
E = apply_possession_manual(E, CFG)
M = json.load(open(os.path.join(PASS_DIR, 'passing_metrics.json')))
P = pd.read_csv(os.path.join(PASS_DIR, 'passes_enriched.csv'))
C = pd.read_csv(os.path.join(PASS_DIR, 'chains_enriched.csv'))
SHOT_RES = pd.read_csv(os.path.join(PASS_DIR, 'shot_results.csv'), index_col=0, keep_default_na=False).iloc[:, 0].to_dict()
MINE = EV[EV['team_name'] == TEAM]
T, H1, H2 = E['total'], E['halves']['1st half'], E['halves']['2nd half']
PT, PH1, PH2 = M['total'], M['by_half']['1st half'], M['by_half']['2nd half']
END_T = E['half_bounds']['2nd half'][1]
GF = T['goals']


# ------------------------------------------------------------------ small helpers
def rp(x):
    """round half up (50.5 -> 51)"""
    return int(x + 0.5)


def pct(a, b):
    return f'{rp(100 * a / b)}%' if b else '-'


def dash(v):
    return '-' if v in (0, None) else str(v)


def mmss(sec):
    s_ = int(sec + 0.5)                      # whole seconds first, so 59.6 s reads 1:00 and not 0:00
    return f'{s_ // 60}:{s_ % 60:02d}'


def pair_(a, b):
    return f'{a}/{b}'


def half_word(h):
    return 'first' if h == '1st half' else 'second'


def outcome_word(o):
    return {'Them': f'ball lost to {OPP_NAME}', 'Out of play': 'out of play', 'Stoppage': 'stoppage', 'Shot': 'shot', 'Goal': 'goal',
            'Missed pass': 'missed pass'}[o]


ORDER = sorted(JERSEY, key=lambda n: (JERSEY[n], JERSEY_LABEL[n]))
JERSEY = DefaultDict(JERSEY, 99)
LABEL = DefaultDict(JERSEY_LABEL, '')
SUBS = sorted([r for r in MINE[MINE['event_type'] == 'Substitution'].itertuples()], key=lambda r: r.t)


def minutes_played():
    on = {n: [(0, None)] for n in STARTERS}
    for r in SUBS:
        iv = on.setdefault(r.player_name, [(0, None)])
        iv[-1] = (iv[-1][0], r.t)
        if r.sub_in_name:
            on.setdefault(r.sub_in_name, []).append((r.t, None))
    return DefaultDict({n: sum(((b if b is not None else END_T) - a) for a, b in iv) for n, iv in on.items()}, 0)


MINS = minutes_played()


def appearance(n):
    off = [r for r in SUBS if r.player_name == n]
    came_on = [r for r in SUBS if r.sub_in_name == n]
    if n in STARTERS:
        if off and came_on:
            return 'Started, off & on'
        return 'Started, subbed off' if off else 'Started'
    return 'Subbed on'


# ------------------------------------------------------------------ numbers per player (event log)
def player_event_stats(name):
    by = lambda f: f[f['player_name'] == name]
    goals = MINE[MINE['event_type'] == 'Goal']
    shots = MINE[MINE['event_type'].isin(['Shot', 'Goal'])]
    duels = MINE[MINE['event_type'] == 'Duel']
    cnt = lambda e: len(by(MINE[MINE['event_type'] == e]))
    s = by(shots)
    return {'goals': len(by(goals)), 'assists': int((goals['assist_name'] == name).sum()), 'shots': len(s),
            'on_target': int(((s['outcome'] == 'on_target') | (s['event_type'] == 'Goal')).sum()),
            'duels': len(by(duels)), 'duels_won': int((by(duels)['outcome'] == 'won').sum()),
            'interceptions': cnt('Interception'), 'clearances': cnt('Clearance'), 'blocks': cnt('Block'), 'fouls': cnt('Foul'),
            'offsides': cnt('Offside'), 'corners': cnt('Corner')}


PES = DefaultDict({n: player_event_stats(n) for n in ORDER}, lambda: player_event_stats(None))
EMPTY_PM = {'jersey': 0, 'label': '-', 'name': '', 'attempted': 0, 'completed': 0, 'missed': 0, 'completion_pct': None, 'missed_intercepted': 0,
            'missed_out': 0, 'halves': {h: {'attempted': 0, 'completed': 0} for h in HALVES}, 'received': 0,
            'received_by_half': {h: 0 for h in HALVES}, 'key_passes': 0, 'assists': 0, 'opp_half_completed': 0, 'opp_half_attempted': 0,
            'chains_involved': 0, 'chains_started': 0, 'top_target': '-', 'top_targets': [],
            'ended': {'total': 0, 'Missed pass': 0, 'Them': 0, 'Shot': 0, 'Goal': 0}}
PM = DefaultDict({r['name']: r for r in M['players']}, lambda: dict(EMPTY_PM))        # a player who made no pass has no passing row
assert set(PM) <= set(ORDER), sorted(set(PM) - set(ORDER))


def pct_or_dash(m):
    return f"{m['completion_pct']}%" if m['attempted'] else '-'


def clash_text():
    """Sentence about players who share a shirt number (empty when nobody does)."""
    parts = []
    for i, g in enumerate(CFG['clashes']):
        who = ', '.join(f'{n} ({LABEL[n]})' for n in g[:-1]) + f' and {g[-1]} ({LABEL[g[-1]]})'
        both = 'both' if len(g) == 2 else 'all'
        parts.append(f'{who} {both} wear shirt {JERSEY[g[0]]} in the match logs' if i == 0 else f'{who} {both} wear {JERSEY[g[0]]}')
    return (', and '.join(parts) + '; they are told apart as a / b throughout this report.') if parts else ''


def subs_note():
    n = len(SUBS)
    if not n:
        return 'No substitutions were made.'
    text = f'{num_word(n).capitalize()} substitution{"s" if n != 1 else ""}.'
    back = []
    for p in dict.fromkeys(r.player_name for r in SUBS):                    # players who came off, in order
        off = [r for r in SUBS if r.player_name == p]
        later = [r for r in SUBS if r.sub_in_name == p and r.t > off[0].t]
        if later:
            back.append(f'{p} came off for {off[0].sub_in_name} and later went back on for {later[0].player_name}')
    return text + (' ' + '; '.join(back) + '.' if back else '') + ' Substitution times are on the match clock.'


def card_note(cards):
    yel, red = cards[cards['card_color'] == 'yellow'], cards[cards['card_color'] == 'red']
    if not len(yel) and not len(red):
        return 'No yellow or red cards'
    seg = lambda df, colour: (f'{num_word(len(df))} {colour} card{"s" if len(df) != 1 else ""} ('
                              + ', '.join(f"{r.player_name} {clock(r.t)}" for r in df.itertuples()) + ')') if len(df) else f'no {colour} cards'
    text = '; '.join([seg(yel, 'yellow'), seg(red, 'red')]) + '.'
    return text[0].upper() + text[1:]


def opp_half_interceptions(period):
    q = MINE[(MINE['event_type'] == 'Interception') & (MINE['period'] == period)]
    px = pd.to_numeric(q['pitch_x'], errors='coerce')
    ax = px if period != FLIP_HALF else 1 - px
    return int((ax >= 0.5).sum())


# ------------------------------------------------------------------ cover
def cover_page():
    goals = MINE[MINE['event_type'] == 'Goal'].sort_values('t')

    def goal_line(t, minute_colour, who, extra):
        return (f'<w:p><w:pPr><w:spacing w:after="60"/><w:ind w:left="2160"/></w:pPr>'
                f'<w:r><w:rPr><w:b/><w:bCs/><w:color w:val="{minute_colour}"/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr><w:t xml:space="preserve">{t // 60}\'  </w:t></w:r>'
                f'<w:r><w:rPr><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr><w:t>{who}</w:t></w:r>'
                f'<w:r><w:rPr><w:color w:val="6B6B6B"/></w:rPr><w:t xml:space="preserve">{extra}</w:t></w:r></w:p>')
    assert len(goals) == GF
    lines = [(r.t, goal_line(r.t, '8C1D40', r.player_name, f'   (assist: {r.assist_name})' if r.assist_name else ''))
             for r in goals.itertuples()]
    for g in (CFG.get('opposition_goals') or []):                  # goals conceded, entered in match.json (not in the logs)
        t = g['minute'] * 60 + g['second']
        lines.append((t, goal_line(t, '1F4E79', f"{OPP_NAME} #{g['shirt']}" if g.get('shirt') else OPP_NAME, '   (goal against)')))
    scorers = ''.join(x for _, x in sorted(lines, key=lambda i: i[0]))
    empties = '<w:p><w:pPr><w:spacing w:after="1500"/></w:pPr></w:p>' + '<w:p/>' * 22
    return (
        '<w:p><w:pPr><w:spacing w:after="1600"/></w:pPr></w:p>'
        '<w:p><w:pPr><w:spacing w:after="900"/><w:jc w:val="center"/><w:rPr><w:color w:val="333333"/><w:sz w:val="52"/><w:szCs w:val="52"/></w:rPr></w:pPr>'
        '<w:r><w:rPr><w:color w:val="333333"/><w:sz w:val="52"/><w:szCs w:val="52"/></w:rPr><w:t>M A T C H   R E P O R T</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:spacing w:after="900"/><w:jc w:val="center"/><w:rPr><w:rFonts w:ascii="Arial Black" w:hAnsi="Arial Black"/><w:sz w:val="72"/><w:szCs w:val="72"/></w:rPr></w:pPr>'
        '<w:r><w:rPr><w:rFonts w:ascii="Arial Black" w:hAnsi="Arial Black"/><w:color w:val="333333"/><w:sz w:val="72"/><w:szCs w:val="72"/></w:rPr><w:t>' + f'{GF} - {GA}' + '</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:spacing w:after="260"/><w:jc w:val="center"/><w:rPr><w:color w:val="444444"/><w:sz w:val="40"/><w:szCs w:val="40"/></w:rPr></w:pPr>'
        '<w:r><w:rPr><w:b/><w:bCs/><w:color w:val="8C1D40"/><w:sz w:val="40"/><w:szCs w:val="40"/></w:rPr><w:t>Hammersmith FC</w:t></w:r>'
        '<w:r><w:rPr><w:color w:val="6B6B6B"/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr><w:t xml:space="preserve">   vs   </w:t></w:r>'
        f'<w:r><w:rPr><w:color w:val="444444"/><w:sz w:val="40"/><w:szCs w:val="40"/></w:rPr><w:t>{OPP_NAME}</w:t></w:r></w:p>'
        f'<w:p><w:pPr><w:spacing w:after="260"/><w:jc w:val="center"/></w:pPr><w:r><w:t>Dated: {DATE_LONG}</w:t></w:r></w:p>'
        + scorers + empties
        + '<w:p><w:r><w:rPr><w:color w:val="A6A6A6" w:themeColor="background1" w:themeShade="A6"/></w:rPr>'
          f'<w:t>*Statistical analysis of Hammersmith F.C. in their recent outing against {OPP_NAME}.</w:t></w:r></w:p>')


# ------------------------------------------------------------------ section 1: match dynamics
def window_len(w):
    lo, hi = E['window_bounds'][w]
    return mmss(hi - lo)


def match_dynamics(pk):
    S = [pk.section_mark('Match dynamics'), pk.heading('By half')]
    D = [T, H1, H2]
    PD = [PT, PH1, PH2]
    poss = [E['possession']['total'], E['possession']['1st half'], E['possession']['2nd half']]
    S.append(block_table('Overview', ['Total', '1st half', '2nd half'], [
        ('Goals', [str(d['goals']) for d in D]),
        ('Ball possession, %', [f'{rp(x)}%' for x in poss]),
        ('Passes completed / attempted', [pair_(p['completed'], p['attempted']) for p in PD]),
        ('Pass completion, %', [f"{p['completion_pct']}%" for p in PD]),
        ('Passing chains / ending in a shot', [pair_(p['chains'], p['chains_to_shot']) for p in PD]),
        ('Shots / on target / off target / blocked', [f"{d['shots']}/{d['on_target']}/{d['off_target']}/{d['blocked']}" for d in D]),
        ('Chances created / converted', [pair_(p['chains_to_shot'], d['goals']) for p, d in zip(PD, D)]),
        ('Interceptions', [str(d['interceptions']) for d in D]),
        ('Duels / won', [pair_(d['duels'], d['duels_won']) for d in D]),
        ('Duels won %', [pct(d['duels_won'], d['duels']) for d in D]),
    ]))
    S.append(pk.heading('By 15-minute period'))
    W = E['windows']
    BP = M['by_period']
    row = lambda label, f: [label] + [f(k, w) for k, w in zip(PERIODS, WINDOWS)]
    S.append(grid_table([''] + PERIODS, [
        row('Window length (mm:ss)', lambda k, w: window_len(w)),
        row('Possession, %', lambda k, w: f"{rp(E['window_possession'][w])}%"),
        row('Passes completed / attempted', lambda k, w: pair_(BP[k]['completed'], BP[k]['attempted'])),
        row('Pass completion, %', lambda k, w: f"{BP[k]['completion_pct']}%"),
        row('Passing chains / ending in a shot', lambda k, w: pair_(BP[k]['chains'], BP[k]['chains_to_shot'])),
        row('Shots', lambda k, w: str(W[w]['shots'])),
        row('   on target / off target / blocked', lambda k, w: f"{W[w]['on_target']}/{W[w]['off_target']}/{W[w]['blocked']}"),
        row('Goals', lambda k, w: str(W[w]['goals'])),
        row('Chances created', lambda k, w: str(BP[k]['chains_to_shot'])),
        row('Interceptions', lambda k, w: str(W[w]['interceptions'])),
        row('Duels / won', lambda k, w: pair_(W[w]['duels'], W[w]['duels_won'])),
    ], [2706] + [1250] * 6, ['left'] + ['center'] * 6))
    for key in ('shots', 'goals', 'interceptions', 'duels'):
        assert sum(W[w][key] for w in WINDOWS) == T[key]
    ht, st = E['half_bounds']['1st half'][1], E['half_bounds']['2nd half'][0]
    w4 = E['window_bounds']['W4']
    S.append(note(f'Windows follow the match clock as logged: the 1st half ran to {clock(ht)} and the 2nd half {"resumed" if st >= ht else "started"} at {clock(st)}'
                  + (' (the clock is not reset at half-time)' if st >= ht else '')
                  + f'. {PERIODS[2]} therefore includes first-half stoppage time, '
                  + (f'{PERIODS[3]} is a shorter window ({window_len("W4")}) and ' if w4[1] - w4[0] < 14 * 60 else '')
                  + f'{PERIODS[5]} runs to the end of the match ({clock(END_T)}). See the window length row.', before=60, after=20))
    S.append(note('Each pass counts in the period in which its chain ended.', before=0, after=100))
    S.append(pk.chart_grid([
        [{'title': 'Ball possession, %', 'img': f'{CHARTS}/chart_possession.png'}, {'title': 'Shots', 'img': f'{CHARTS}/chart_shots.png'}],
        [{'title': 'Chances created', 'img': f'{CHARTS}/chart_chances.png'}, {'title': 'Duels won, %', 'img': f'{CHARTS}/chart_duels_won.png'}],
        [{'title': 'Interceptions', 'img': f'{CHARTS}/chart_interceptions.png'},
         {'title': 'Passes completed / not completed', 'img': f'{CHARTS}/chart_passes_per_period.png'}]]))
    S.append(pk.heading('Shot accumulation'))
    S.append(note('Running total of shots and shots on target' + (f'; white circles mark the {num_word(GF)} goals.' if GF > 1 else
                                                                  '; the white circle marks the goal.' if GF == 1 else '.'), before=0, keep_next=True))
    S.append(pk.image_full(f'{CHARTS}/chart_shot_accumulation.png', 7.0, descr='Shot accumulation'))
    return ''.join(S)



def goal_type_rows(D):
    """'Goals from open play' counts only goals tagged open_play in the event log; other types (penalty, free kick ...) get their own row."""
    rows = []
    gl = MINE[MINE['event_type'] == 'Goal']
    types = ['open_play'] + sorted(t for t in gl['goal_type'].unique() if t not in ('open_play', ''))
    label = {'open_play': 'Goals from open play', 'penalty': 'Goals from penalties', 'free_kick': 'Goals from free kicks'}
    for typ in types:
        counts = [int((gl['goal_type'] == typ).sum()), int(((gl['goal_type'] == typ) & (gl['period'] == '1st half')).sum()),
                  int(((gl['goal_type'] == typ) & (gl['period'] == '2nd half')).sum())]
        rows.append((label.get(typ, 'Goals from ' + typ.replace('_', ' ')), [str(v) for v in counts]))
    assert sum(int(r[1][0]) for r in rows) == len(gl) or any(t == '' for t in gl['goal_type']), 'a goal without a goal_type'
    return rows

# ------------------------------------------------------------------ section 2: team stats
def team_stats(pk):
    S = [pk.section_mark('Team stats')]
    D = [T, H1, H2]
    PD = [PT, PH1, PH2]
    cols = ['Total', '1st half', '2nd half']
    S.append(block_table('General', cols, [
        ('Goals', [str(d['goals']) for d in D]),
        ('Shots / on target (incl. goals)', [f"{d['shots']}/{d['on_target']}  {pct(d['on_target'], d['shots'])}" for d in D]),
        ('Saved / wide / blocked', [f"{d['saved']}/{d['off_target']}/{d['blocked']}" for d in D]),
        ('Shot conversion (goals ÷ shots)', [pct(d['goals'], d['shots']) for d in D]),
        ('Corners', [str(d['corners']) for d in D]),
        ('Offsides', [str(d['offsides']) for d in D]),
        ('Fouls committed', [str(d['fouls']) for d in D]),
        ('Yellow / red cards', [f"{d['yellow']}/{d['red']}" for d in D]),
    ]))
    S.append(spacer(120))
    no_chain = sum(1 for r in MINE[MINE['event_type'].isin(['Shot', 'Goal'])].itertuples()) - PT['chains_to_shot']
    S.append(block_table('Chance creation', cols, [
        ('Key passes (last pass before a shot)', [str(p['key_passes']) for p in PD]),
        ('Assists', [str(p['assists']) for p in PD]),
        *goal_type_rows(D),
        ('Shots not from a passing chain', [str(d['shots'] - p['chains_to_shot']) for d, p in zip(D, PD)]),
    ]))
    S.append(spacer(120))
    S.append(block_table('Defence', cols, [
        ('Interceptions', [str(d['interceptions']) for d in D]),
        ('Clearances', [str(d['clearances']) for d in D]),
        ('Blocks', [str(d['blocks']) for d in D]),
        ('Goalkeeper saves', [str(d['saves']) for d in D]),
        ('Held / deflected', [pair_(d['held'], d['deflected']) for d in D], True),
    ]))
    S.append(spacer(120))
    S.append(block_table('Transitions', ['', '1st half', '2nd half'], [
        ('Interceptions (low / medium / high)', ['', *[f"{d['int_zone']['Low']}/{d['int_zone']['Mid']}/{d['int_zone']['High']}" for d in (H1, H2)]]),
        ('Interceptions in opponent half', ['', str(opp_half_interceptions('1st half')), str(opp_half_interceptions('2nd half'))]),
    ]))
    S.append(spacer(160))
    S.append(pk.image_full(f'{VIS}/interceptions_1st_half_numbered.png', 7.0,
                           caption='Interception locations in first half (attacking @@1ST@@). Numbers follow time order; the key gives player and time.'))
    S.append(pk.image_full(f'{VIS}/interceptions_2nd_half_numbered.png', 7.0,
                           caption='Interception locations in second half (attacking @@2ND@@). Where two points nearly coincide one number can '
                                   'partly cover another; the key lists every interception.'))
    S.append(block_table('Duels', cols, [
        ('Duels / won', [pair_(d['duels'], d['duels_won']) for d in D]),
        ('Aerial duels / won', [pair_(d['aerial'], d['aerial_won']) for d in D]),
        ('Ground duels / won', [pair_(d['ground'], d['ground_won']) for d in D]),
    ]))
    S.append(note('Low / medium / high = own third / middle third / attacking third of the pitch, measured along its length in '
                  "Hammersmith's attacking direction."
                  + (' The interception logged without a position is not in the low / medium / high counts or on the map.'
                     if ((MINE['event_type'] == 'Interception') & (MINE['player_name'] == '')).any() else ''), before=60, after=120))
    S.append(pk.image_full(f'{VIS}/duels_1st_half_numbered.png', 7.0,
                           caption='Duels type, outcome, locations in first half (attacking @@1ST@@). Triangle = aerial, circle = ground; blue = won, '
                                   'red = lost. Numbers follow time order; the key gives player, time, type and outcome.'))
    S.append(pk.image_full(f'{VIS}/duels_2nd_half_numbered.png', 7.0,
                           caption='Duels type, outcome, locations in second half (attacking @@2ND@@).'))
    pt = E['possession_time'] or {'seconds': None, 'avg': None, 'out_of_play': None}
    PM_MANUAL = bool(CFG.get('possession_manual'))
    nm = lambda v: 'n/a' if v is None else mmss(v)
    S.append(block_table('Possession', ['Hammersmith FC'], [
        ('Ball possession, %', [f"{rp(E['possession']['total'])}%"]),
        ('1st half', [f"{rp(E['possession']['1st half'])}%"], True),
        ('2nd half', [f"{rp(E['possession']['2nd half'])}%"], True),
        *([] if PM_MANUAL else [('Possession time (mm:ss)', [nm(pt['seconds'])]),
        ('Average possession duration', [nm(pt['avg'])]),
        ('Out-of-play time', [nm(pt['out_of_play'])])]),
    ], widths=(4506, 3000)))
    S.append(note('Possession over the whole match is the figure tracked by the analyst; the half and 15-minute values are estimates that average to it.'
                  if PM_MANUAL else
                  'Possession = Hammersmith time with the ball as a share of the time either team had it (out-of-play time is not '
                  "counted for either team). Out-of-play time includes stoppages such as injuries and substitutions.", before=60, after=0))
    return ''.join(S)


# ------------------------------------------------------------------ section 3: player stats (landscape)
def scale(widths, total=LAND_W):
    f = total / sum(widths)
    w = [int(x * f) for x in widths]
    w[-1] += total - sum(w)
    return w


def player_stats(pk):
    S = [pk.section_mark('Player stats')]
    headers = ['#', 'Player', 'Appearance', 'Mins', 'Goals', 'Assists', 'Shots / on target', 'Chances created', 'Passes completed / attempted',
               'Pass %', 'Duels / won', 'Interceptions', 'Clearances', 'Blocks', 'Fouls', 'Offsides', 'Corners']
    widths = scale([600, 1050, 1650, 650, 650, 750, 1000, 950, 1250, 700, 1100, 1250, 1100, 700, 650, 900, 850])
    rows = []
    for n in ORDER:
        s, m = PES[n], PM[n]
        rows.append([LABEL[n], n, appearance(n), str(rp(MINS[n] / 60)), dash(s['goals']), dash(s['assists']),
                     f"{s['shots']}/{s['on_target']}" if s['shots'] else '-', dash(m['key_passes']),
                     pair_(m['completed'], m['attempted']), pct_or_dash(m),
                     f"{s['duels']}/{s['duels_won']}  {pct(s['duels_won'], s['duels'])}" if s['duels'] else '-',
                     dash(s['interceptions']), dash(s['clearances']), dash(s['blocks']), dash(s['fouls']), dash(s['offsides']),
                     dash(s['corners'])])
    tot = lambda k: sum(PES[n][k] for n in ORDER)
    UNREC = int(((MINE['event_type'] == 'Interception') & (MINE['player_name'] == '')).sum())      # interceptions logged without a player
    total = ['', 'Team total', '', '', str(tot('goals')), str(tot('assists')), f"{tot('shots')}/{tot('on_target')}", str(PT['key_passes']),
             pair_(PT['completed'], PT['attempted']), f"{PT['completion_pct']}%",
             f"{tot('duels')}/{tot('duels_won')}  {pct(tot('duels_won'), tot('duels'))}", str(tot('interceptions') + UNREC), str(tot('clearances')),
             str(tot('blocks')), str(tot('fouls')), str(tot('offsides')), str(tot('corners'))]
    assert tot('goals') == T['goals'] and tot('shots') == T['shots'] and tot('duels') == T['duels'] and tot('interceptions') + UNREC == T['interceptions']
    assert tot('clearances') == T['clearances'] and tot('blocks') == T['blocks'] and tot('fouls') == T['fouls'] and tot('corners') == T['corners']
    assert tot('offsides') == T['offsides'] and sum(PM[n]['key_passes'] for n in ORDER) == PT['key_passes']
    S.append(grid_table(headers, rows, widths, ['center', 'left', 'left'] + ['center'] * 14, total=total))
    S.append(note('Shots include goals, and "on target" includes goals. Chances created = key passes: the last completed pass before a '
                  'shot, from the passing log. Mins = minutes on the pitch on the match clock (0:00 to ' + clock(END_T) + '). '
                  + clash_text() + (f' The team total of interceptions includes {UNREC} whose player was not recorded.' if UNREC else ''), before=80, after=100))
    S.append(pk.heading('Substitutions'))
    rows = []
    for i, r in enumerate(SUBS, 1):
        rows.append([str(i), clock(r.t), r.period[:3], f'{LABEL[r.player_name]}  {r.player_name}', f'{LABEL[r.sub_in_name]}  {r.sub_in_name}',
                     FULL.get(r.player_name, r.player_name), FULL.get(r.sub_in_name, r.sub_in_name)])
    S.append(grid_table(['#', 'Time', 'Half', 'Off', 'On', 'Off (full name)', 'On (full name)'], rows,
                        scale([500, 900, 700, 2200, 2200, 2800, 2800]), ['center', 'center', 'center', 'left', 'left', 'left', 'left']))
    S.append(note(subs_note(), before=60, after=0))

    # passing by player
    S.append(pk.heading('Passing by player', page_break_before=True))
    headers = ['#', 'Player', 'Passes attempted', 'Passes completed', 'Not completed', 'Completion %', 'Intercepted / out',
               '1st half (comp. / att.)', '2nd half (comp. / att.)', 'Final pass to a shot', 'Assists', 'Completed in opposition half',
               'Chains involved / started', 'Chains ended', 'Main target']
    widths = scale([600, 1100, 900, 950, 900, 1050, 1000, 1150, 1150, 950, 700, 1100, 1100, 800, 1400])
    rows = []
    for n in ORDER:
        m = PM[n]
        h1, h2 = m['halves']['1st half'], m['halves']['2nd half']
        rows.append([LABEL[n], n, str(m['attempted']), str(m['completed']), dash(m['missed']), pct_or_dash(m),
                     f"{m['missed_intercepted']}/{m['missed_out']}" if m['missed'] else '-',
                     pair_(h1['completed'], h1['attempted']) if h1['attempted'] else '-',
                     pair_(h2['completed'], h2['attempted']) if h2['attempted'] else '-',
                     dash(m['key_passes']), dash(m['assists']), dash(m['opp_half_completed']),
                     f"{m['chains_involved']}/{m['chains_started']}", dash(m['ended']['total']), m['top_target']])
    tot_started = sum(PM[n]['chains_started'] for n in ORDER)
    total = ['', 'Team total', str(PT['attempted']), str(PT['completed']), str(PT['missed']), f"{PT['completion_pct']}%",
             f"{PT['missed_intercepted']}/{PT['missed_out']}", pair_(PH1['completed'], PH1['attempted']), pair_(PH2['completed'], PH2['attempted']),
             str(PT['key_passes']), str(PT['assists']), str(PT['opp_half_completed']), f"{PT['chains']}/{tot_started}",
             str(sum(PM[n]['ended']['total'] for n in ORDER)), '']
    assert sum(PM[n]['attempted'] for n in ORDER) == PT['attempted'] and tot_started == PT['chains']
    assert sum(PM[n]['completed'] for n in ORDER) == PT['completed']
    S.append(grid_table(headers, rows, widths, ['center', 'left'] + ['center'] * 12 + ['left'], total=total))
    S.append(note('Every pass attempt in the passing log. Not completed = the pass did not reach a team-mate (intercepted, or it went out of play). '
                  'Final pass to a shot = the last completed pass of a chain that ended in a shot or goal. Chains involved / started = '
                  'chains in which the player made a pass / made the first pass. Chains ended = chains the player was responsible for ending '
                  f'(a missed pass, a ball lost after receiving, a shot or a goal); {M["chains_without_ender"]} chain{"s" if M["chains_without_ender"] != 1 else ""} ended in a stoppage or out of play with nobody '
                  'responsible. Main target = team-mate who received the most of the player\'s completed passes.', before=80, after=0))
    return ''.join(S)


# ------------------------------------------------------------------ section 4: goalkeeper
def goalkeeper(pk):
    S = [pk.section_mark('Goalkeeper'), pk.heading('Goalkeeper saves')]
    cols = ['Total', '1st half', '2nd half']
    S.append(block_table('Stats', cols, [
        ('Saves', [str(d['saves']) for d in (T, H1, H2)]),
        ('Held', [str(d['held']) for d in (T, H1, H2)]),
        ('Deflected', [str(d['deflected']) for d in (T, H1, H2)]),
        ('Goals conceded', [str(GA), str(GA1), str(GA2)]),
    ]))
    S.append(spacer(120))
    saves = MINE[MINE['event_type'] == 'Save'].sort_values('t')
    rows = [[str(i), clock(r.t), r.period[:3], r.outcome.capitalize() if r.outcome else 'Not recorded'] for i, r in enumerate(saves.itertuples(), 1)]
    S.append(grid_table(['#', 'Time', 'Half', 'Save type'], rows, [700, 3000, 3000, 3506]))
    S.append(note(f"Goals conceded: {'none' if GA == 0 else GA} (final score {GF}-{GA}; opposition goals are not part of the event log"
                  + ('' if GA == 0 else ', so the goals conceded were entered by the analyst') + ').'
                  + ''.join(f" {OPP_NAME}'s goal came at {g['minute']}:{g['second']:02d} ({g['period']})" + (f" from their #{g['shirt']}." if g.get('shirt') else '.')
                            for g in (CFG.get('opposition_goals') or [])), before=60, after=120))
    if not GOALKEEPER:
        return ''.join(S)
    S.append(pk.heading('Distribution'))
    gk = PM[GOALKEEPER]
    q = P[P['player_name'] == GOALKEEPER]
    cols_ = [q, q[q['half'] == '1st half'], q[q['half'] == '2nd half']]

    def col(f):
        done = f[f['completed']]
        tg = done[done['receiver'].notna()]['receiver'].value_counts()
        return [pair_(len(done), len(f)), pct(len(done), len(f)),
                str(int((C[C['half'].isin(f['half'].unique())]['starter'] == GOALKEEPER).sum())) if len(f) else '0',
                ', '.join(f'{k} {v}' for k, v in tg.head(3).items()) or '-']
    vals = [col(f) for f in cols_]
    assert len(q) == gk['attempted']
    S.append(block_table(f'{GOALKEEPER} (#{LABEL[GOALKEEPER]})', cols, [(lab, [v[i] for v in vals]) for i, lab in
                                              enumerate(['Passes completed / attempted', 'Pass completion, %', 'Passing chains started', 'Main targets (completed passes)'])]))
    S.append(note("From the passing log; the goalkeeper's passes (red dots = not completed) are also shown on the player pass maps in the Passing section.",
                  before=60, after=0))
    return ''.join(S)


def same_player_text():
    """Chains where the player who made the last pass is also named as the one who ended it (as logged)."""
    c = C[C['outcome'].isin(['Shot', 'Goal', 'Them']) & (C['ender'] == C['last_player'])].sort_values('t')
    if not len(c):
        return ''
    how = {'Shot': 'a shot', 'Goal': 'a goal', 'Them': 'the ball lost'}
    items = '; '.join(f"{r.ender} at {clock(r.t)}, {how[r.outcome]}" for r in c.itertuples())
    if len(c) == 1:
        return f'In one chain the same player made the last pass and is named as the one who ended it ({items}); it is counted as logged.'
    return (f'In {num_word(len(c))} chains the same player made the last pass and is named as the one who ended it ({items}); '
            'they are counted as logged.')


# ------------------------------------------------------------------ section 5: passing
def passing(pk, media_dir):
    S = [pk.section_mark('Passing'), pk.heading('Passing overview')]
    D = [PT, PH1, PH2]
    S.append(kpi_table([('Passes attempted', str(PT['attempted']), None, None), ('Passes completed', str(PT['completed']), None, None),
                        ('Completion', f"{PT['completion_pct']}%", None, MAROON), ('Passing chains', str(PT['chains']), None, None),
                        ('Longest chain', str(PT['longest_chain']), None, None), ('Chains to a shot', str(PT['chains_to_shot']), None, None)]))
    S.append(spacer(160))
    th = lambda d, k: '/'.join(str(d['thirds'][z][k]) for z in d['thirds'])
    S.append(block_table('Passing', ['Total', '1st half', '2nd half'], [
        ('Passes attempted', [str(d['attempted']) for d in D]),
        ('Passes completed', [str(d['completed']) for d in D]),
        ('Passes not completed', [str(d['missed']) for d in D]),
        ('Pass completion, %', [f"{d['completion_pct']}%" for d in D]),
        ('Intercepted / went out', [pair_(d['missed_intercepted'], d['missed_out']) for d in D], True),
        ('Completed in own half', [str(d['own_half_completed']) for d in D], True),
        ('Completed in opposition half', [str(d['opp_half_completed']) for d in D], True),
        ('Completed / attempted from own third', [pair_(d['thirds']['Own third']['completed'], d['thirds']['Own third']['attempted']) for d in D]),
        ('Completed / attempted from middle third', [pair_(d['thirds']['Middle third']['completed'], d['thirds']['Middle third']['attempted']) for d in D]),
        ('Completed / attempted from attacking third', [pair_(d['thirds']['Attacking third']['completed'], d['thirds']['Attacking third']['attempted']) for d in D]),
        ('Final pass to a shot / assists', [pair_(d['key_passes'], d['assists']) for d in D]),
    ]))
    for d in D:
        assert d['own_half_completed'] + d['opp_half_completed'] == d['completed']
        assert sum(d['thirds'][z]['attempted'] for z in d['thirds']) == d['attempted']
    S.append(spacer(160))
    bo = lambda d, o: d['chains_by_outcome'][o]
    S.append(block_table('Passing chains', ['Total', '1st half', '2nd half'], [
        ('Passing chains', [str(d['chains']) for d in D]),
        ('Ended in a shot / goal', [pair_(bo(d, 'Shot'), bo(d, 'Goal')) for d in D], True),
        ('Ended on a missed pass (intercepted / out)', [f"{bo(d, 'Missed pass')} ({d['missed_intercepted']}/{d['missed_out']})" for d in D], True),
        (f'Ended with {OPP_NAME} winning the ball (Them)', [str(bo(d, 'Them')) for d in D], True),
        ('Ended out of play / stoppage', [pair_(bo(d, 'Out of play'), bo(d, 'Stoppage')) for d in D], True),
        ('Average completed passes per chain', [str(d['avg_completed_per_chain']) for d in D]),
        ('Average completed passes in chains ending in a shot', [str(d['avg_completed_to_shot']) for d in D]),
        ('Chains of 3+ / 5+ / 10+ completed passes', [f"{d['chains_3plus']}/{d['chains_5plus']}/{d['chains_10plus']}" for d in D]),
        ('Longest chain, completed passes (time it ended)', [f"{d['longest_chain']} ({d['longest_chain_time']})" for d in D]),
        ('Chains lost on the first pass (missed straight away)', [str(d['first_pass_missed']) for d in D]),
    ]))
    S.append(note('Every pass in the passing log is an attempt: it was either completed (it reached a team-mate) or not. A chain is an unbroken '
                  'run of completed Hammersmith passes. It ends with: a missed pass (intercepted, or out of play), a player losing the ball '
                  'after receiving it (Them), a shot or goal, the ball going out of play, or a stoppage. A chain\'s length is its number of '
                  'completed passes. Halves and thirds are measured in Hammersmith\'s attacking direction (thirds as for interceptions).', before=80))
    m = M['shot_chain_matching']
    unmatched = m.get('chain_shots_not_in_event_log', [])
    ev_only = m['event_shots_without_chain']
    S.append(note((f"All {m['matched_to_event_log']} chain-ending shots match a shot or goal in the event log (same player, within 5 seconds). "
                   if not unmatched else
                   f"{m['matched_to_event_log']} of the {m['shot_chains']} chain-ending shots match a shot or goal in the event log (same player, "
                   f"within 20 seconds); {'; '.join(unmatched)} could not be matched. ")
                  + f"The event log has {m['event_log_shots']} shots and goals, so {len(ev_only)} shots did not come from a passing chain"
                  + (f" ({'; '.join(ev_only)})" if ev_only else '')
                  + ". 'Final pass to a shot' (key passes) is counted from the passing log.", before=0, after=120))
    S.append(pk.image_pair([{'img': f'{CHARTS}/chart_completion_per_period.png', 'title': 'Pass completion per period', 'width': 3.35},
                            {'img': f'{CHARTS}/chart_passes_per_period.png', 'title': 'Passes completed / not completed per period', 'width': 3.35}],
                           outline=False))

    # by 15-minute period
    bp = M['by_period']
    S.append(pk.heading('Passing by 15-minute period', page_break_before=True))
    prow = lambda label, f: [label] + [f(bp[k]) for k in PERIODS]
    S.append(grid_table([''] + PERIODS, [
        ['Window length (mm:ss)'] + [window_len(w) for w in WINDOWS],
        prow('Passes attempted', lambda d: str(d['attempted'])),
        prow('Passes completed', lambda d: str(d['completed'])),
        prow('   in opposition half', lambda d: str(d['opp_half_completed'])),
        prow('Pass completion, %', lambda d: f"{d['completion_pct']}%"),
        prow('Passes not completed (intercepted / out)', lambda d: f"{d['missed']} ({d['missed_intercepted']}/{d['missed_out']})"),
        prow('Passing chains', lambda d: str(d['chains'])),
        prow('   ending in a shot / goal', lambda d: pair_(d['chains_by_outcome']['Shot'], d['chains_by_outcome']['Goal'])),
        prow('   missed pass / ball lost / out / stoppage', lambda d: f"{d['chains_by_outcome']['Missed pass']}/{d['chains_by_outcome']['Them']}"
                                                                      f"/{d['chains_by_outcome']['Out of play']}/{d['chains_by_outcome']['Stoppage']}"),
        prow('Average completed passes per chain', lambda d: str(d['avg_completed_per_chain'])),
        prow('Longest chain (completed passes)', lambda d: str(d['longest_chain'])),
        prow('Final pass to a shot', lambda d: str(d['key_passes'])),
    ], [2706] + [1250] * 6, ['left'] + ['center'] * 6))
    assert sum(bp[k]['attempted'] for k in PERIODS) == PT['attempted'] and sum(bp[k]['chains'] for k in PERIODS) == PT['chains']
    w4 = E['window_bounds']['W4']
    S.append(note(f'Passes carry no time of their own, so each pass counts in the period in which its chain ended ({PERIODS[2]} includes first-half '
                  f'stoppage time and {PERIODS[5]} runs to the end of the match'
                  + (f'; {PERIODS[3]} is the shorter window after the restart' if w4[1] - w4[0] < 14 * 60 else '') + ').', before=60, after=120))
    S.append(pk.image_pair([{'img': f'{CHARTS}/chart_chains_per_period.png', 'title': 'Passing chains per period', 'width': 3.35},
                            {'img': f'{CHARTS}/chart_missed_reasons_per_period.png', 'title': 'Passes not completed, by reason', 'width': 3.35}],
                           outline=False))
    S.append(pk.heading('Passing chains through the match'))
    S.append(note('Every chain at the time it ended: stem height = completed passes in the chain, colour = how it ended; white circles mark '
                  'the goals that came from a chain.', before=0, keep_next=True))
    S.append(pk.image_full(f'{CHARTS}/chart_chain_timeline.png', 7.0, descr='Passing chains through the match'))
    S.append(pk.heading('Chain length and outcome'))
    S.append(pk.image_full(f'{CHARTS}/chart_chain_length_outcomes.png', 7.0, descr='Chains by completed passes and outcome'))

    S.append(pk.heading('Chains by length', page_break_before=True))
    B = M['length_buckets']
    S.append(grid_table(['Completed passes in chain', 'Chains', '1st half', '2nd half', 'Shot', 'Goal', 'Ball lost (Them)', 'Missed pass',
                         'Out of play', 'Stoppage'],
                        [[b['bucket'], str(b['chains']), str(b['1st half']), str(b['2nd half']), dash(b['Shot']), dash(b['Goal']), dash(b['Them']),
                          dash(b['Missed pass']), dash(b['Out of play']), dash(b['Stoppage'])] for b in B],
                        [1500, 900, 900, 900, 800, 800, 1150, 1100, 1100, 1056],
                        total=['Total', str(PT['chains']), str(PH1['chains']), str(PH2['chains']), str(PT['chains_by_outcome']['Shot']),
                               str(PT['chains_by_outcome']['Goal']), str(PT['chains_by_outcome']['Them']), str(PT['chains_by_outcome']['Missed pass']),
                               str(PT['chains_by_outcome']['Out of play']), str(PT['chains_by_outcome']['Stoppage'])]))
    S.append(note('0 = the chain was a single pass that was not completed.', before=40, after=80))
    S.append(pk.heading('Longest passing chains'))
    rows = []
    for i, r in enumerate(M['longest_chains'], 1):
        who = f" by {r['ender']}" if r['outcome'] == 'Missed pass' else ''
        rows.append([str(i), r['time'], r['half'][:3], str(r['passes']), r['sequence'].replace(' > ', ' › '),
                     (outcome_word(r['outcome'])[0].upper() + outcome_word(r['outcome'])[1:]) + who])
    S.append(grid_table(['#', 'Ended', 'Half', 'Completed passes', 'Sequence (shirt numbers in passing order)', 'Outcome'], rows,
                        [500, 800, 700, 1000, 5006, 2200], ['center', 'center', 'center', 'center', 'left', 'center']))
    S.append(note('When a chain ended on a missed pass, the last number in the sequence is the player whose pass was not completed.', before=40, after=80))

    def seq(half, chain):
        q = P[(P['half'] == half) & (P['chain_number'] == chain)].sort_values('pass_in_chain')
        return ', '.join(f'{n} {p}' for n, p in zip(q['pass_in_chain'], q['player_name']))
    lc = {h: C[C['half'] == h].sort_values(['completed_passes', 't'], ascending=[False, True]).iloc[0] for h in HALVES}
    S.append(pk.heading('Longest chains, pass by pass'))
    S.append(pk.image_pair([{'img': f'{PASS_DIR}/longest_chain_{h[:3]}.png',
                             'caption': f"Longest chain in {half_word(h)} half: {int(lc[h]['completed_passes'])} completed passes ending {clock(lc[h]['t'])}, "
                                        f"{outcome_word(lc[h]['outcome'])}. Order: {seq(h, int(lc[h]['chain_number']))}."} for h in HALVES]))
    ls = {}
    for h in HALVES:
        cc = C[(C['half'] == h) & C['to_shot']]
        cc = cc[[f"{h}|{int(n)}" in SHOT_RES for n in cc['chain_number']]]          # the same chains as the maps (shot also in the event log)
        if len(cc):
            ls[h] = cc.sort_values(['completed_passes', 't'], ascending=[False, True]).iloc[0]
    S.append(pk.heading('Longest moves ending in a shot', page_break_before=True))
    items = []
    for h in ls:
        r = ls[h]
        res = SHOT_RES.get(f"{h}|{int(r['chain_number'])}")
        items.append({'img': f'{PASS_DIR}/longest_shot_move_{h[:3]}.png',
                      'caption': f"Longest move ending in a shot in {half_word(h)} half: {int(r['completed_passes'])} completed passes, shot by "
                                 f"{r['end_player']} at {clock(r['t'])} ({str(res).replace('_', ' ')})."})
    S.append(pk.image_pair(items))
    S.append(pk.heading('Where chains started'))
    S.append(pk.image_pair([
        {'img': f'{PASS_DIR}/chain_starts_1st.png', 'caption': 'First pass of every chain in first half (attacking @@1ST@@), coloured by how '
                                                               'the chain ended. Number = shirt of the first passer.'},
        {'img': f'{PASS_DIR}/chain_starts_2nd.png', 'caption': 'The same for the second half (attacking @@2ND@@).'}]))
    cs = M['chain_starts']
    rows = []
    for z in ['Own third', 'Middle third', 'Attacking third']:
        a, b = cs['1st half'][z], cs['2nd half'][z]
        rows.append([z, f"{a['chains'] + b['chains']}/{a['to_shot'] + b['to_shot']}", f"{a['chains']}/{a['to_shot']}", f"{b['chains']}/{b['to_shot']}"])
    S.append(grid_table(['Chains started in / ending in a shot', 'Total', '1st half', '2nd half'], rows, [4506, 1900, 1900, 1900], ['left'] + ['center'] * 3))

    # who ended the chains
    S.append(pk.heading('Who ended the chains', page_break_before=True))
    en = M['enders']
    rows = [[e['label'], e['name'], str(e['total']), f"{e['Missed pass']} ({e['intercepted']}/{e['out']})" if e['Missed pass'] else '-', dash(e['Them']),
             dash(e['Shot']), dash(e['Goal'])] for e in en]
    tot = lambda k: sum(e[k] for e in en)
    total = ['', 'All players', str(tot('total')), f"{tot('Missed pass')} ({tot('intercepted')}/{tot('out')})", str(tot('Them')), str(tot('Shot')), str(tot('Goal'))]
    assert tot('total') + M['chains_without_ender'] == PT['chains']
    S.append(pk.image_pair([{'img': f'{CHARTS}/chart_chain_enders.png', 'title': 'Chains ended, by player', 'width': 3.35},
                            {'img': f'{CHARTS}/chart_completion_by_third.png', 'title': 'Pass completion by third (where the pass was played from)', 'width': 3.35}],
                           outline=False))
    S.append(grid_table(['#', 'Player', 'Chains ended', 'Missed pass (intercepted / out)', 'Ball lost (Them)', 'Shot', 'Goal'], rows,
                        [600, 2300, 1400, 2400, 1400, 1000, 1106], ['center', 'left'] + ['center'] * 5, total=total))
    S.append(note(f"The player responsible for ending a chain: the passer whose pass was not completed; the player who received the last pass and "
                  f"lost the ball (Them), shot or scored. {M['chains_without_ender']} chains ended out of play or in a stoppage with nobody responsible. "
                  + same_player_text(), before=60, after=80))
    S.append(pk.heading('Passes not completed'))
    S.append(pk.image_pair([
        {'img': f'{PASS_DIR}/missed_passes_1st.png', 'caption': f"Passes not completed in first half (attacking @@1ST@@): {PH1['missed']} "
                                                                f"({PH1['missed_intercepted']} intercepted, {PH1['missed_out']} out). Dot = where the pass was played from; "
                                                                f"cross = where it ended, when logged."},
        {'img': f'{PASS_DIR}/missed_passes_2nd.png', 'caption': f"The same for the second half (attacking @@2ND@@): {PH2['missed']} "
                                                                f"({PH2['missed_intercepted']} intercepted, {PH2['missed_out']} out)."}]))

    S.append(pk.heading('Pass network'))
    S.append(pk.image_pair([
        {'img': f'{PASS_DIR}/pass_network_1st.png', 'caption': "Pass network in first half (attacking @@1ST@@): each circle is a player's average passing "
                                                               "position, sized by completed passes made; lines join pairs with 2 or more completed passes between them."},
        {'img': f'{PASS_DIR}/pass_network_2nd.png', 'caption': 'Pass network in second half (attacking @@2ND@@): same reading as the first half.'}]))
    S.append(pk.heading('Passing zones'))
    S.append(pk.image_pair([
        {'img': f'{PASS_DIR}/pass_zones_1st.png', 'caption': 'Completed passes played from each zone in first half (attacking @@1ST@@); darker card = more passes.'},
        {'img': f'{PASS_DIR}/pass_zones_2nd.png', 'caption': 'Completed passes played from each zone in second half (attacking @@2ND@@).'}]))
    S.append(pk.heading('Pass completion by zone'))
    S.append(pk.image_pair([
        {'img': f'{PASS_DIR}/pass_accuracy_zones_1st.png', 'caption': 'Share of passes played from each zone that were completed, first half (attacking @@1ST@@); '
                                                                       'darker card = more of the zone\'s passes missed.'},
        {'img': f'{PASS_DIR}/pass_accuracy_zones_2nd.png', 'caption': 'The same for the second half (attacking @@2ND@@).'}]))

    S.append(pk.heading('Where passes were played'))
    S.append(pk.image_pair([
        {'img': f'{PASS_DIR}/pass_heatmap_1st.png', 'caption': 'Pass heat map in first half (attacking @@1ST@@). A darker shade implies more passes played from the '
                                                                'area; each dot is one completed pass.'},
        {'img': f'{PASS_DIR}/pass_heatmap_2nd.png', 'caption': 'Pass heat map in second half (attacking @@2ND@@).'}]))
    S.append(pk.heading('Key passes'))
    S.append(pk.image_pair([
        {'img': f'{PASS_DIR}/key_passes_1st.png', 'caption': 'Key passes in first half (attacking @@1ST@@): the last completed pass before each shot, joined to where '
                                                              'the shot was taken. Numbers match the key pass list.'},
        {'img': f'{PASS_DIR}/key_passes_2nd.png', 'caption': 'Key passes in second half (attacking @@2ND@@).'}]))
    S.append(pk.heading('Key pass list', page_break_before=True))
    kp = P[P['key_pass']].sort_values(['half', 't']).reset_index(drop=True)
    rows, hl = [], []
    res_word = {'goal': 'Goal', 'on_target': 'On target', 'off_target': 'Off target', 'blocked': 'Blocked', '': 'Not recorded'}
    for i, r in enumerate(kp.itertuples()):
        res = res_word.get(SHOT_RES.get(f'{r.half}|{r.chain_number}'), 'Not in shot log')
        cl = int(C[(C['half'] == r.half) & (C['chain_number'] == r.chain_number)]['completed_passes'].iloc[0])
        rows.append([str(i + 1), clock(r.t), r.half[:3], f'{r.jlabel}  {r.player_name}', r.receiver if isinstance(r.receiver, str) else '-', res, str(cl)])
        if res == 'Goal':
            hl.append(i)
    assert len(kp) == PT['key_passes']
    S.append(grid_table(['#', 'Time', 'Half', 'Passer', 'Shooter', 'Shot outcome', 'Completed passes in chain'], rows,
                        [600, 1000, 900, 2300, 2300, 1806, 1300], ['center', 'center', 'center', 'left', 'left', 'center', 'center'], highlight=set(hl)))
    S.append(note('Time = when the chain ended in the passing log. The shooter is named on the chain\'s end row; the outcome is from the event log. '
                  'Goals are highlighted.', before=60, after=80))

    S.append(pk.heading('Player passing', page_break_before=True))
    S.append(pk.image_pair([{'img': f'{CHARTS}/chart_player_passes.png', 'title': 'Passes attempted by player', 'width': 3.35},
                            {'img': f'{CHARTS}/chart_pass_matrix.png', 'title': 'Who passed to whom', 'width': 3.35}], outline=False))
    S.append(note('Left: passes attempted per player, completed (navy) and not completed (maroon), with the completion rate. Right: completed passes '
                  'from each player (rows) to each team-mate (columns, shirt numbers), counting the next passer in the chain and the player named on the '
                  'end row of a shot, goal or ball-lost chain.', before=40, after=80))
    S.append(pk.heading('Most frequent passing combinations'))
    min_pairs = 7
    while min_pairs > 3 and sum(1 for c in M['combinations'] if c['total'] >= min_pairs) < 2:
        min_pairs -= 1
    combos = [c for c in M['combinations'] if c['total'] >= min_pairs]
    rows = [[str(i), c['from'], c['to'], str(c['total']), dash(c['1st half']), dash(c['2nd half'])] for i, c in enumerate(combos, 1)]
    S.append(grid_table(['#', 'From', 'To', 'Completed passes', '1st half', '2nd half'], rows, [700, 3000, 3000, 1200, 1150, 1156],
                        ['center', 'left', 'left', 'center', 'center', 'center']))
    S.append(note(f'All pairs with {min_pairs} or more completed passes from one player to the other.', before=60, after=0))
    S.append(pk.heading('Player pass maps', page_break_before=True))
    S.append(note('Every pass each player attempted, both halves together and shown attacking left to right (the @@FLIPNAME@@ half is turned round). Blue dot = '
                  'completed pass, red dot = pass not completed, placed where it was played from.', before=0, keep_next=True))
    S.append(pk.image_full(f'{PASS_DIR}/player_pass_maps.png', 6.75, descr='Player pass maps'))
    return ''.join(S)


# ------------------------------------------------------------------ section 6: shots
def shots(pk):
    S = [pk.section_mark('Shots')]
    S.append(kpi_table([('Total', str(T['shots']), None, None), ('On target', str(T['on_target']), pct(T['on_target'], T['shots']), None),
                        ('Saved', str(T['saved']), pct(T['saved'], T['shots']), None), ('Wide', str(T['off_target']), pct(T['off_target'], T['shots']), None),
                        ('Blocked', str(T['blocked']), pct(T['blocked'], T['shots']), None), ('Goals', str(T['goals']), None, MAROON)]))
    S.append(spacer(120))
    S.append(pk.image_pair([
        {'img': f'{VIS}/shots_1st_half.png', 'caption': 'Labelled shots, positions and outcomes by FC Hammersmith in first half (attacking @@1ST@@)'},
        {'img': f'{VIS}/shots_2nd_half.png', 'caption': 'Labelled shots, positions and outcomes by FC Hammersmith in second half (attacking @@2ND@@)'}]))
    S.append(pk.image_full(f'{VIS}/shots_heatmap.png', 6.2, outline=True,
                           caption='Shot heat map: overall density of attempts by FC Hammersmith across both halves. A darker shade implies high regional density. '
                                   f"(Shots taken in the first half are shown on the {'right' if DIRECTION['1st half'] == 'right' else 'left'} side of the pitch.)"))
    S.append(pk.heading('Shots by player', page_break_before=True))
    sh = MINE[MINE['event_type'].isin(['Shot', 'Goal'])]
    rows = []
    for n in sorted(sh['player_name'].unique(), key=lambda n: (-PES[n]['shots'], JERSEY[n])):
        s = PES[n]
        rows.append([LABEL[n], n, str(s['shots']), str(s['on_target']), dash(s['goals']), pct(s['on_target'], s['shots'])])
    S.append(grid_table(['#', 'Player', 'Shots', 'On target', 'Goals', 'On target, %'], rows, [700, 3200, 1600, 1600, 1500, 1606],
                        ['center', 'left'] + ['center'] * 4))
    S.append(pk.heading('Shot list'))
    sh = sh.sort_values('t').reset_index(drop=True)
    ch = C[C['to_shot']]
    rows, hl = [], []
    word = DefaultDict({'on_target': 'On target (saved)', 'off_target': 'Wide / off target', 'blocked': 'Blocked'}, 'Not recorded')
    for i, r in enumerate(sh.itertuples()):
        m = ch[(ch['half'] == r.period) & (ch['end_player'] == r.player_name) & ((ch['t'] - r.t).abs() <= 5)]
        by = m['last_player'].iloc[0] if len(m) else ''
        goal = r.event_type == 'Goal'
        rows.append([str(i + 1), clock(r.t), r.period[:3], r.player_name, 'Goal' if goal else word[r.outcome], by or '-'])
        if goal:
            hl.append(i)
    S.append(grid_table(['#', 'Time', 'Half', 'Player', 'Outcome', 'Key pass from'], rows, [600, 1100, 900, 2700, 2706, 2200],
                        ['center', 'center', 'center', 'left', 'center', 'left'], highlight=set(hl)))
    S.append(note("Key pass from = the last completed pass of the chain that ended in the shot (passing log); '-' = the shot did not come from a "
                  "passing chain. Goals are highlighted.", before=60, after=0))
    return ''.join(S)


# ------------------------------------------------------------------ section 7: set pieces and discipline
def set_pieces(pk):
    cor = MINE[MINE['event_type'] == 'Corner']
    S = [pk.section_mark('Set pieces & match discipline'), pk.heading(f'Corners  ·  {len(cor)}')]
    rows = []
    for n in sorted(cor['player_name'].unique(), key=lambda n: (-PES[n]['corners'], JERSEY[n])):
        q = cor[cor['player_name'] == n]
        rows.append([LABEL[n], n, str(len(q)), dash(int((q['period'] == '1st half').sum())), dash(int((q['period'] == '2nd half').sum()))])
    S.append(grid_table(['#', 'Player', 'Corners taken', '1st half', '2nd half'], rows, [700, 3200, 2200, 2000, 2106],
                        ['center', 'left'] + ['center'] * 3,
                        total=['', 'Total', str(len(cor)), str(int((cor['period'] == '1st half').sum())), str(int((cor['period'] == '2nd half').sum()))]))
    fo = MINE[MINE['event_type'].isin(['Foul', 'Offside'])].sort_values('t')
    nf, no = int((fo['event_type'] == 'Foul').sum()), int((fo['event_type'] == 'Offside').sum())
    S.append(pk.heading(f'Fouls committed: {nf}   Offsides  ·  {no}'))
    S.append(pk.image_pair([
        {'img': f'{VIS}/offsides_fouls_1st_half.png', 'caption': 'Labelled fouls and offsides by FC Hammersmith in first half (attacking @@1ST@@)'},
        {'img': f'{VIS}/offsides_fouls_2nd_half.png', 'caption': 'Labelled fouls and offsides by FC Hammersmith in second half (attacking @@2ND@@)'}]))
    rows = []
    for r in fo.itertuples():
        ev = 'Offside' if r.event_type == 'Offside' else 'Foul committed' + (f' ({r.card_color} card)' if r.card_color else '')
        rows.append([LABEL[r.player_name], r.player_name, ev, clock(r.t), r.period[:3]])
    S.append(grid_table(['#', 'Player', 'Event', 'Time', 'Half'], rows, [700, 3000, 3200, 1600, 1706], ['center', 'left', 'left', 'center', 'center']))
    cards = MINE[MINE['card_color'] != '']
    S.append(note(card_note(cards), before=60, after=0))
    return ''.join(S)


# ------------------------------------------------------------------ front matter
SECTION_NAMES = ['Match dynamics', 'Team stats', 'Player stats', 'Goalkeeper', 'Passing', 'Shots', 'Set pieces & match discipline']


def toc_page(entries, pages):
    paras = ['<w:p><w:pPr><w:spacing w:before="160" w:after="240"/></w:pPr>'
             + run('Contents', sz=40, color='222222') + '</w:p>']
    for i, (lvl, text, bm) in enumerate(entries):
        pg = pages[i] if i < len(pages) else 1
        if lvl == 0:
            ppr = ('<w:pPr><w:keepNext/><w:pBdr><w:bottom w:val="single" w:sz="4" w:space="2" w:color="D9D9D9"/></w:pBdr>'
                   f'<w:tabs><w:tab w:val="right" w:pos="{TEXT_W}"/></w:tabs><w:spacing w:before="280" w:after="80"/></w:pPr>')
            r = lambda t, b=True: run(t, sz=22, color='8C1D40', bold=b)
        else:
            ppr = (f'<w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="{TEXT_W}"/></w:tabs>'
                   '<w:spacing w:before="0" w:after="30"/><w:ind w:left="300"/></w:pPr>')
            r = lambda t, b=False: run(t, sz=18, color='333333')
        paras.append(
            f'<w:p>{ppr}<w:hyperlink w:anchor="{bm}" w:history="1">{r(text.upper() if lvl == 0 else text)}'
            f'<w:r><w:tab/></w:r>'
            f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGEREF {bm} \\h </w:instrText></w:r>'
            f'<w:r><w:fldChar w:fldCharType="separate"/></w:r>{r(str(pg), lvl == 0)}<w:r><w:fldChar w:fldCharType="end"/></w:r></w:hyperlink></w:p>')
    return ''.join(paras)


def join_and(items):
    items = list(items)
    return items[0] if len(items) == 1 else ', '.join(items[:-1]) + ' and ' + items[-1]


def clash_paragraph():
    """Players who share a shirt number are told apart as a / b in the report; say so (empty when nobody does)."""
    groups = CFG['clashes']
    if not groups:
        return ''
    who = join_and(f'{num_word(len(g))} players wearing number {JERSEY[g[0]]}' for g in groups)
    letters = join_and(f'\u201c{"abcd"[i]}\u201d' for i in range(max(len(g) for g in groups)))
    names = '; '.join(join_and(f'{FULL.get(n, n)} {LABEL[n]}' for n in g) for g in groups)
    return (f'There were {who} in the match logs. To make them easy to tell apart they are labelled {letters} respectively ({names}).')


def subs_paragraph():
    """A player who came off and later went back on (empty when nobody did)."""
    who = lambda n: f'{FULL.get(n, n)} (#{LABEL[n]})'
    sentences = []
    for p in dict.fromkeys(r.player_name for r in SUBS):
        off = [r for r in SUBS if r.player_name == p]
        later = [r for r in SUBS if r.sub_in_name == p and r.t > off[0].t]
        if later:
            if not sentences:
                sentences.append(f'{who(p)} was first substituted off for {who(off[0].sub_in_name)} but came back on in place of '
                                 f'{who(later[0].player_name)}.')
            else:
                sentences.append(f'Similarly, {who(p)} was substituted off for {who(off[0].sub_in_name)} but came back on for '
                                 f'{who(later[0].player_name)} later in the match.')
    return ' '.join(sentences)


def clock_paragraph():
    ht, st = E['half_bounds']['1st half'][1], E['half_bounds']['2nd half'][0]
    if st >= ht:
        return (f'The first half ran to {clock(ht)} and the second half resumed at {clock(st)} without the clock being reset, so the '
                'second-half windows start a little later than in a standard 45-minute split.')
    return f'All times are on the match clock as logged (first half to {clock(ht)}, second half from {clock(st)}).'


def acknowledgement_page():
    """The page text comes from acknowledgement.txt next to make_report.py (edit it once for every report); {score}, {opponent},
    {date}, {clash_paragraph}, {subs_paragraph}, {clock_paragraph} and {notes} are filled in from the match."""
    root_file = os.path.join(os.path.dirname(ENGINE), 'acknowledgement.txt')
    path = root_file if os.path.exists(root_file) else os.path.join(ENGINE, 'acknowledgement_default.txt')
    template = open(path, encoding='utf-8').read()
    notes = CFG.get('notes') or []
    values = {'score': f'{GF}-{GA}', 'result': 'win over' if GF > GA else 'draw with' if GF == GA else 'defeat by',
              'opponent': OPP_NAME, 'date': DATE_WORDS, 'clash_paragraph': clash_paragraph(), 'subs_paragraph': subs_paragraph(),
              'clock_paragraph': clock_paragraph(), 'notes': '\n\n'.join(notes if isinstance(notes, list) else [notes])}
    text = re.sub(r'\{(\w+)\}', lambda m: str(values.get(m.group(1), m.group(0))), template)
    blocks = [b.strip() for b in re.split(r'\n\s*\n', text.replace('\r\n', '\n')) if b.strip()]
    custom = CFG.get('acknowledgement')
    if custom:
        blocks = ([blocks[0]] if blocks and blocks[0].startswith('# ') else ['# Acknowledgement']) + (custom if isinstance(custom, list) else [custom])
    title = 'Acknowledgement'
    if blocks and blocks[0].startswith('# '):
        title, blocks = blocks[0][2:].strip(), blocks[1:]

    def body(t, after=160):
        return f'<w:p><w:pPr><w:spacing w:before="0" w:after="{after}" w:line="300" w:lineRule="auto"/></w:pPr>{run(t, sz=21, color="333333")}</w:p>'
    P_ = ['<w:p><w:pPr><w:spacing w:before="160" w:after="240"/></w:pPr>' + run(title, sz=40, color='222222') + '</w:p>']
    P_ += [body(t.replace('\n', ' '), after=360 if i == len(blocks) - 1 else 160) for i, t in enumerate(blocks)]
    return ''.join(P_)


# ------------------------------------------------------------------ assembly
def sect_xml(hdr_rid, ftr_rid, landscape=False):
    pg = '<w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>' if landscape else '<w:pgSz w:w="11906" w:h="16838"/>'
    h = f'<w:headerReference w:type="default" r:id="{hdr_rid}"/>' if hdr_rid else ''
    return (f'<w:p><w:pPr><w:spacing w:before="0" w:after="0"/><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr><w:sectPr>{h}'
            f'<w:footerReference w:type="default" r:id="{ftr_rid}"/>{pg}'
            f'<w:pgMar w:top="1050" w:right="850" w:bottom="750" w:left="850" w:header="420" w:footer="360" w:gutter="0"/>'
            f'<w:cols w:space="720"/><w:docGrid w:linePitch="360"/></w:sectPr></w:pPr></w:p>')


def build():
    import re
    import zipfile
    pk = DocxPackage(TEMPLATE)
    with zipfile.ZipFile(TEMPLATE) as z:
        hdr_tpl = z.read('word/header1.xml').decode('utf-8')
        ftr_tpl = z.read('word/footer1.xml').decode('utf-8')
    ftr = pk.add_footer(ftr_tpl)
    hdr = {name: pk.add_header(hdr_tpl, name.upper(), SUBTITLE) for name in ['Contents', 'Acknowledgement'] + SECTION_NAMES}

    contents = {'Match dynamics': match_dynamics(pk), 'Team stats': team_stats(pk), 'Player stats': player_stats(pk),
                'Goalkeeper': goalkeeper(pk), 'Passing': passing(pk, None), 'Shots': shots(pk), 'Set pieces & match discipline': set_pieces(pk)}
    entries = list(pk.toc)
    pages = json.load(open(TOC_PAGES)) if os.path.exists(TOC_PAGES) else []
    json.dump(entries, open(os.path.join(DERIVED, 'toc_entries.json'), 'w'))
    body = cover_page() + sect_xml(None, ftr)
    body += toc_page(entries, pages) + sect_xml(hdr['Contents'], ftr)
    body += acknowledgement_page() + sect_xml(hdr['Acknowledgement'], ftr)
    for name in SECTION_NAMES:
        body += contents[name] + sect_xml(hdr[name], ftr, landscape=(name == 'Player stats'))
    # the last section's properties belong at the end of the body
    last = sect_xml(hdr[SECTION_NAMES[-1]], ftr)
    assert body.endswith(last)
    body = body[:-len(last)]
    sp = re.search(r'<w:sectPr>.*</w:sectPr>', last).group(0)
    body += sp
    body = (body.replace('@@1ST@@', DIR_TEXT['1st half']).replace('@@2ND@@', DIR_TEXT['2nd half'])          # attacking directions from match.json
            .replace('@@FLIPNAME@@', 'second' if FLIP_HALF == '2nd half' else 'first'))
    path = pk.save(body, OUT_DOCX, f'Hammersmith FC vs {OPP_NAME} – Match report')
    print('written', path, 'entries', len(entries))
    return path


if __name__ == '__main__':
    build()
