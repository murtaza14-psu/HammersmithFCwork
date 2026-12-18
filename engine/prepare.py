"""Step 0 of the match report: find the two files, tidy the folder, clean the names, check the data and work out
everything that differs from match to match (opponent, date, short names, shirt labels, starters, goalkeeper).

Input   a match folder holding two CSV files, in any names:
          * the event log    (has the columns event_type + possession, no chain_number)
          * the passing log  (has the column chain_number)
Output  data/original/  the two files exactly as received
        data/           the two files (these are the ones used; edit them here if you need to correct something)
        data/derived/   events_clean.csv, passing_clean.csv, match_config.json
        match.json      the few facts the logs cannot tell us (you can edit it and run again)
        report/data_check.txt   what was found and fixed
"""
import csv
import datetime
import difflib
import glob
import json
import os
import re
import shutil
import sys
from collections import Counter

import pandas as pd

ENGINE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ENGINE)
from event_metrics import half_bounds  # noqa: E402

TEAM = 'Hammersmith FC'
ROSTER_FILE = os.path.join(ENGINE, 'roster.json')
SUBFOLDERS = ['data/original', 'data/derived', 'passing', 'visualizations', 'report/charts']
EVENT_COLS = ['match_minute', 'match_second', 'period', 'event_type', 'team_name', 'player_name', 'jersey_number', 'assist_name',
              'sub_in_name', 'outcome', 'duel_type', 'card_color', 'pitch_x', 'pitch_y', 'possession']
PASS_COLS = ['match_minute', 'match_second', 'period', 'event_type', 'team_name', 'player_name', 'jersey_number', 'pitch_x',
             'pitch_y', 'chain_number', 'pass_in_chain', 'chain_length', 'chain_outcome', 'pass_completed', 'miss_reason',
             'receiver_name']
MAP_EVENTS = ['Shot', 'Goal', 'Duel', 'Interception', 'Foul', 'Offside']            # events drawn on the pitch
PLAYER_EVENTS = ['Shot', 'Goal', 'Duel', 'Interception', 'Foul', 'Offside', 'Corner', 'Clearance', 'Block']


class DataError(Exception):
    """The input cannot be used as it is; the message says what to fix."""


class Log:
    def __init__(self):
        self.errors, self.warnings, self.notes, self.fixes = [], [], [], []

    def error(self, msg):
        self.errors.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)

    def note(self, msg):
        self.notes.append(msg)


def limited(items, n=12):
    items = list(items)
    return items[:n] + ([f'... and {len(items) - n} more'] if len(items) > n else [])


# ------------------------------------------------------------------ files
def header_of(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        return [h.strip() for h in next(csv.reader(f), [])]


def classify(path):
    cols = header_of(path)
    if 'chain_number' in cols:
        return 'passing'
    if 'event_type' in cols and 'possession' in cols:
        return 'events'
    return None


def organise(match, log):
    """Create the standard subfolders, move CSVs dropped in the folder into data/ (keeping the originals) and
    return the paths of the event log and the passing log."""
    for sub in SUBFOLDERS:
        os.makedirs(os.path.join(match, *sub.split('/')), exist_ok=True)
    data = os.path.join(match, 'data')
    orig = os.path.join(data, 'original')
    pitch = os.path.join(data, 'pitch.svg')
    if not os.path.exists(pitch):
        shutil.copy2(os.path.join(ENGINE, 'assets', 'pitch.svg'), pitch)

    fresh = {}
    for path in sorted(glob.glob(os.path.join(match, '*.csv'))):
        kind = classify(path)
        if kind is None:
            log.warn(f'Ignored {os.path.basename(path)}: it is neither an event log nor a passing log.')
            continue
        if kind in fresh:
            raise DataError(f'Two {kind} files were dropped in the folder ({os.path.basename(fresh[kind])} and '
                            f'{os.path.basename(path)}). Keep only one.')
        fresh[kind] = path
    for kind, path in fresh.items():
        name = os.path.basename(path)
        shutil.copy2(path, os.path.join(orig, name))
        for old in glob.glob(os.path.join(data, '*.csv')):          # a previous file of the same kind is replaced
            if classify(old) == kind and os.path.basename(old) != name:
                stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
                shutil.move(old, os.path.join(orig, f'replaced_{stamp}_{os.path.basename(old)}'))
                log.note(f'Replaced the earlier {kind} file {os.path.basename(old)} (kept in data/original/).')
        shutil.move(path, os.path.join(data, name))
        log.note(f'Moved {name} into data/ (the untouched original is in data/original/).')

    found = {'events': [], 'passing': []}
    for path in sorted(glob.glob(os.path.join(data, '*.csv'))):
        kind = classify(path)
        if kind:
            found[kind].append(path)
    for kind, label in (('events', 'event log'), ('passing', 'passing log')):
        if not found[kind]:
            raise DataError(f'No {label} found. Put the {label} CSV file into the match folder and run again.')
        if len(found[kind]) > 1:
            raise DataError(f'More than one {label} in data/: ' + ', '.join(os.path.basename(p) for p in found[kind]) +
                            '. Keep only one.')
    return found['events'][0], found['passing'][0]


def read(path):
    df = pd.read_csv(path, keep_default_na=False, dtype=str, encoding='utf-8-sig')
    df.columns = [c.strip() for c in df.columns]
    return df.apply(lambda col: col.str.strip())


# ------------------------------------------------------------------ names
def norm(s):
    return re.sub(r'\s+', ' ', str(s)).strip()


def toks(s):
    return [t for t in re.split(r'[\s\-]+', s.casefold()) if t]


def ratio(a, b):
    return difflib.SequenceMatcher(None, a.casefold(), b.casefold()).ratio()


class Resolver:
    """Maps the names as typed in the logs onto one full name per player.
    A name that is a spelling slip of a known player (Charless Frimpong) or only part of one (Quaye, Tom) is
    mapped onto that player; a part that could be two players (Oscar) is reported as an error."""

    def __init__(self, canon, log):
        self.canon = list(canon)
        self.log = log
        self.cache = {}

    def resolve(self, raw):
        n = norm(raw)
        if not n:
            return ''
        if n not in self.cache:
            self.cache[n] = self._resolve(n)
        return self.cache[n]

    def _resolve(self, n):
        if n in self.canon:
            return n
        folded = {c.casefold(): c for c in self.canon}
        if n.casefold() in folded:
            return folded[n.casefold()]
        if len(toks(n)) >= 2:
            close = sorted(((ratio(n, c), c) for c in self.canon), reverse=True)
            close = [(r, c) for r, c in close if r >= 0.9]
            if close and (len(close) == 1 or close[0][0] - close[1][0] >= 0.05):
                return close[0][1]
        cands = []
        for c in self.canon:
            ct = toks(c)
            if len(ct) >= 2 and all(any(t == x or ratio(t, x) >= 0.85 for x in ct) for t in toks(n)):
                cands.append(c)
        if len(cands) == 1:
            return cands[0]
        if len(cands) > 1:
            self.log.error(f"The name '{n}' could be {' or '.join(cands)}. Write the full name in the log file.")
            return n
        self.canon.append(n)
        return n


def short_names(players, roster, user_short, log):
    shorts = {}
    taken = set(v for k, v in roster.items() if k not in players)
    for full in sorted(players):
        if full in user_short:
            shorts[full] = user_short[full]
        elif full in roster:
            shorts[full] = roster[full]
    taken |= set(shorts.values())
    new = {}
    for full in sorted(players):
        if full in shorts:
            continue
        parts = full.split()
        first, last = parts[0], parts[-1] if len(parts) > 1 else ''
        options = [first] + ([f'{first} {last[0]}', f'{first} {last}'] if last else [])
        pick = next((o for o in options if o not in taken), options[-1])
        shorts[full] = new[full] = pick
        taken.add(pick)
    dup = [s for s, k in Counter(shorts.values()).items() if k > 1]
    for s in dup:
        log.error(f"Two players share the short name '{s}': " + ', '.join(f for f, v in shorts.items() if v == s) +
                  '. Give one of them another short name in match.json ("short_names").')
    return shorts, new


# ------------------------------------------------------------------ match facts
def date_from(paths):
    for p in paths:
        base = os.path.basename(p)
        m = re.search(r'(\d{4})[-_.](\d{2})[-_.](\d{2})', base)
        if m:
            try:
                return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                pass
        m = re.search(r'(\d{2})[-_.](\d{2})[-_.](\d{4})', base)
        if m:
            try:
                return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            except ValueError:
                pass
    return None


def ask(question, default):
    if not sys.stdin or not sys.stdin.isatty():
        return default
    try:
        answer = input(f'{question} [{default}]: ').strip()
    except EOFError:
        return default
    return answer or default


def ask_int(question, default=0):
    while True:
        a = ask(question, str(default))
        try:
            return max(0, int(a))
        except ValueError:
            print('  please type a whole number')


def load_json(path, what):
    if not os.path.exists(path):
        return {}
    try:
        return json.load(open(path, encoding='utf-8'))
    except ValueError as e:
        raise DataError(f'{what} is not valid JSON ({e}). Fix it, or delete the file to start again.')


# ------------------------------------------------------------------ main
def run(match, conceded=None, date_arg=None):
    match = os.path.abspath(match)
    log = Log()
    ev_path, ps_path = organise(match, log)
    ev, ps = read(ev_path), read(ps_path)
    for df, cols, label in ((ev, EVENT_COLS, 'event log'), (ps, PASS_COLS, 'passing log')):
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise DataError(f'The {label} is missing the column(s): {", ".join(missing)}.')
    user = load_json(os.path.join(match, 'match.json'), 'match.json')
    roster = load_json(ROSTER_FILE, 'engine/roster.json')

    # ---- team: whatever the logs call Hammersmith is written 'Hammersmith FC'
    team_raw = Counter(v for v in ev['team_name'] if v).most_common(1)
    team_raw = team_raw[0][0] if team_raw else TEAM
    if 'hammersmith' not in team_raw.casefold():
        log.warn(f"The team in the event log is '{team_raw}', not Hammersmith; it is treated as Hammersmith FC.")
    team_vals = {team_raw} | {v for v in ps['team_name'] if v}
    ev['team_name'] = ev['team_name'].map(lambda v: TEAM if v in team_vals else v)
    ps['team_name'] = ps['team_name'].map(lambda v: TEAM if v in team_vals else v)
    ev['possession'] = ev['possession'].map(lambda v: TEAM if v in team_vals else v)

    # ---- opponent, from the possession tags (what the analyst typed) unless match.json says otherwise
    tags = Counter(v for v in ev['possession'] if v and v not in (TEAM, 'Out of play'))
    opponent = user.get('opponent') or (tags.most_common(1)[0][0] if tags else None)
    if not opponent:
        base = os.path.basename(match)
        opponent = re.sub(r'^\s*vs\.?\s*', '', base, flags=re.I).strip() or base
        log.warn(f"The opponent could not be read from the possession tags; using the folder name '{opponent}'.")
    if len(tags) > 1:
        log.warn('The possession tags name more than one opponent: ' + ', '.join(f'{k} ({v})' for k, v in tags.most_common())
                 + f". Using '{opponent}'.")
    ev['possession'] = ev['possession'].map(lambda v: opponent if v in tags else v)

    # ---- names
    ev_names = Counter(n for col in ('player_name', 'assist_name', 'sub_in_name') for n in ev[col].map(norm) if n)
    ps_names = Counter(n for col in ('player_name', 'receiver_name') for n in ps[col].map(norm) if n)
    res = Resolver(roster.keys(), log)
    for name, _ in ev_names.most_common():
        res.resolve(name)
    for name, _ in ps_names.most_common():
        res.resolve(name)
    for df, cols, label in ((ev, ('player_name', 'assist_name', 'sub_in_name'), 'event log'),
                            (ps, ('player_name', 'receiver_name'), 'passing log')):
        counts = Counter()
        for col in cols:
            fixed = df[col].map(res.resolve)
            counts.update((a, b) for a, b in zip(df[col], fixed) if a != b and a)
            df[col] = fixed
        for (a, b), k in counts.most_common():
            log.fixes.append(f"{label}: '{a}' -> '{b}' ({k}x)")
    players = sorted({n for df, cols in ((ev, ('player_name', 'assist_name', 'sub_in_name')), (ps, ('player_name', 'receiver_name')))
                      for col in cols for n in df[col] if n})
    for n in players:
        if n not in roster and n in ps_names and n not in ev_names:
            log.warn(f"'{n}' appears only in the passing log (not in the event log); check the spelling.")

    # ---- structure checks that stop the report
    for df, label in ((ev, 'event log'), (ps, 'passing log')):
        bad = sorted(set(df['period']) - {'1st half', '2nd half', ''})
        if bad:
            log.error(f"The {label} has period value(s) {bad}; only '1st half' and '2nd half' are supported.")
    t_min = pd.to_numeric(ev['match_minute'], errors='coerce')
    t_sec = pd.to_numeric(ev['match_second'], errors='coerce')
    bad_rows = [i + 2 for i in ev.index[t_min.isna() | t_sec.isna()]]
    if bad_rows:
        log.error('Event log rows without a valid minute / second (file rows): ' + ', '.join(map(str, bad_rows[:15])))
    blank = ev['event_type'].isin(['Interception', 'Duel', 'Shot']) & (ev['player_name'].astype(str).str.strip() == '')         & (pd.to_numeric(ev['pitch_x'], errors='coerce').isna())
    if blank.any():          # no player and no position: counted in the totals, but cannot be attributed to a player or drawn; nothing is guessed
        log.warn('event log: ' + ', '.join(f"file row {i + 2} ({ev.at[i, 'event_type']} at {ev.at[i, 'match_minute']}:{int(ev.at[i, 'match_second']):02d})"
                                         for i in ev.index[blank]) + ' has no player and no pitch position: it is counted in the team totals but is '
                 'not drawn on the maps (listed in the key as not recorded) and belongs to no player.')
    for df, label, kinds in ((ev, 'event log', MAP_EVENTS), (ps, 'passing log', ['Pass'])):
        sel = df[df['event_type'].isin(kinds) & ~(blank if df is ev else False)]
        for col in ('pitch_x', 'pitch_y'):
            v = pd.to_numeric(sel[col], errors='coerce')
            bad = [i + 2 for i in sel.index[v.isna() | (v < 0) | (v > 1)]]
            if bad and df is ev and set(sel.loc[[b - 2 for b in bad], 'event_type']) <= {'Foul', 'Offside'} and v.loc[[b - 2 for b in bad]].isna().all():
                log.warn(f'{label}: {col} is empty for a Foul/Offside in file rows ' + ', '.join(map(str, bad[:15]))
                         + '; it is counted in the tables but cannot be drawn on the map (no position was logged, none is estimated).')
                continue
            if bad:
                log.error(f'{label}: {col} is empty or outside 0-1 in file rows ' + ', '.join(map(str, bad[:15])))
    if not (ev['event_type'] == 'Possession').any():
        log.error("The event log has no 'Possession' rows, so possession cannot be worked out.")
    if not set(ps['pass_completed']) - {''} <= {'yes', 'no'}:
        log.error("The passing log's pass_completed column must say yes or no.")
    if log.errors:
        raise DataError('\n'.join(log.errors))

    ev['tsec'] = t_min.astype(int) * 60 + t_sec.astype(int)
    hb = half_bounds(ev.rename(columns={'tsec': 't'}))
    if '1st half' not in hb or '2nd half' not in hb:
        raise DataError('The event log needs rows in both the 1st half and the 2nd half.')
    (_, ht_end), (st, end) = hb['1st half'], hb['2nd half']
    if ht_end <= 30 * 60 or end <= 75 * 60:
        raise DataError(f'The report windows (0-15, 15-30, 30-half-time, second half to 60, 60-75, 75-end) need a match of about '
                        f'90 minutes. In this log the 1st half ends at {ht_end // 60}:{ht_end % 60:02d} and the 2nd half at '
                        f'{end // 60}:{end % 60:02d}.')
    periods = ['1-15', '16-30', f'31-{ht_end // 60}+', f'{st // 60}-60', '61-75', f'76-{end // 60}+']

    # ---- shirt numbers, substitutions, starters
    jersey_votes = {}
    for df in (ev, ps):
        for n, j in zip(df['player_name'], df['jersey_number']):
            if n and re.fullmatch(r'\d+(\.0+)?', j or ''):
                jersey_votes.setdefault(n, Counter())[int(float(j))] += 1
    jersey = {}
    for n in players:
        votes = jersey_votes.get(n)
        if votes:
            jersey[n] = votes.most_common(1)[0][0]
            if len(votes) > 1:
                log.warn(f'{n} is logged with more than one shirt number ({dict(votes)}); using {jersey[n]}.')
        else:
            jersey[n] = 0
            log.warn(f'{n} has no shirt number in either log.')
    for fix in (user.get('passing_corrections') or []):      # analyst decision: the passing log names the wrong shooter; the event log is right
        m = (ps['event_type'].isin(['Shot', 'Goal'])) & (ps['period'] == fix['period']) & (pd.to_numeric(ps['match_minute'], errors='coerce') == fix['minute'])             & (pd.to_numeric(ps['match_second'], errors='coerce') == fix['second'])
        if m.sum() != 1:
            raise DataError(f"match.json passing_corrections: no single shot row at {fix['period']} {fix['minute']}:{fix['second']:02d} in the passing log.")
        log.note(f"passing log: the shooter at {fix['period']} {fix['minute']}:{fix['second']:02d} changed from {ps.loc[m, 'player_name'].iloc[0]} to {fix['player']} "
                 'on the analyst instruction (the event log has this shot by that player).')
        ps.loc[m, 'player_name'] = fix['player']
    ps['jersey_number'] = [str(jersey[n]) if n else j for n, j in zip(ps['player_name'], ps['jersey_number'])]

    subs = ev[ev['event_type'] == 'Substitution'].copy()
    subs = subs.iloc[sorted(range(len(subs)), key=lambda i: subs['tsec'].iloc[i])]     # stable: file order within a second
    first_role, first_on = {}, {}
    for r in subs.itertuples():
        first_role.setdefault(r.player_name, 'off')
        if r.sub_in_name:
            first_role.setdefault(r.sub_in_name, 'on')
            first_on.setdefault(r.sub_in_name, r.tsec)
    starters = [p for p in players if first_role.get(p) != 'on']
    if len(starters) != 11:
        log.warn(f'{len(starters)} starters were found ({", ".join(starters)}); a team starts with 11. If this is wrong, '
                 'a name is misspelt or a substitution is missing in the log (or list the starters in match.json).')
    if user.get('starters'):
        starters = [res.resolve(n) for n in user['starters']]

    # substitution consistency: events by a player who is not on the pitch
    on = {p: [[0, None]] for p in starters}
    for r in subs.itertuples():
        t = r.tsec
        off, new = r.player_name, r.sub_in_name
        if off not in on or on[off][-1][1] is not None:
            log.warn(f'Substitution at {t // 60}:{t % 60:02d}: {off} comes off but was not on the pitch.')
        else:
            on[off][-1][1] = t
        if new:
            if new in on and on[new][-1][1] is None:
                log.warn(f'Substitution at {t // 60}:{t % 60:02d}: {new} comes on but is already on the pitch.')
            else:
                on.setdefault(new, []).append([t, None])
    odd = []
    tol = 20
    for r in ev[ev['event_type'].isin(PLAYER_EVENTS) & (ev['player_name'] != '')].itertuples():
        t = r.tsec
        spans = on.get(r.player_name, [])
        if not any(a - tol <= t and (b is None or t <= b + tol) for a, b in spans):
            odd.append(f'{r.event_type} by {r.player_name} at {t // 60}:{t % 60:02d}')
    if odd:
        log.warn('Events by a player who is not on the pitch at that time (a wrong name, or a wrong substitution time?): '
                 + '; '.join(limited(odd, 8)))

    # shirt labels: a shared number is told apart as 12a / 12b (earlier on the pitch first)
    sub_time = {p: (first_on.get(p, 0) if first_role.get(p) == 'on' else 0) for p in players}      # starters count as time 0
    by_num = {}
    for n in players:
        by_num.setdefault(jersey[n], []).append(n)
    labels_full = {n: (str(j) if j else '-') for j, ns in by_num.items() for n in ns}
    clashes = []
    for j, ns in by_num.items():
        if len(ns) > 1 and j:
            ns = sorted(ns, key=lambda n: (sub_time[n], n))
            for i, n in enumerate(ns):
                labels_full[n] = f'{j}{chr(97 + i)}'
            clashes.append(ns)
            log.note(f'Shirt {j} is shared by ' + ' and '.join(ns) + ': shown as ' + ' / '.join(labels_full[n] for n in ns) + '.')

    # ---- short names (remembered in engine/roster.json for the next match)
    shorts, new_roster = short_names(players, roster, user.get('short_names', {}), log)
    if log.errors:
        raise DataError('\n'.join(log.errors))
    if new_roster:
        roster.update(new_roster)
        json.dump(dict(sorted(roster.items())), open(ROSTER_FILE, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        log.note('New players added to engine/roster.json: ' + ', '.join(f'{k} -> {v}' for k, v in new_roster.items()) +
                 '. Edit that file if you want a different short name.')

    # ---- goalkeeper
    gk = user.get('goalkeeper')
    gk = res.resolve(gk) if gk else None
    if not gk:
        ones = [n for n in players if jersey[n] == 1]
        ones = [n for n in ones if n in starters] or ones
        gk = ones[0] if len(ones) == 1 else None
    if not gk:
        log.warn('No goalkeeper found (nobody wears shirt 1). The goalkeeper distribution table is left out; put '
                 '"goalkeeper": "Full Name" in match.json to include it.')

    # ---- match facts the logs cannot tell us
    date = None
    for source, label in ((date_arg, '--date'), (user.get('date'), 'match.json')):          # the command line wins over match.json
        if source and date is None:
            try:
                date = datetime.date.fromisoformat(str(source))
            except ValueError:
                raise DataError(f"{label}: the date '{source}' must look like 2026-11-14.")
    date = date or date_from([ev_path, ps_path])
    if not date:
        interactive = bool(sys.stdin and sys.stdin.isatty())
        d = ask('Match date (YYYY-MM-DD)', datetime.date.today().isoformat())
        try:
            date = datetime.date.fromisoformat(d)
        except ValueError:
            raise DataError(f"'{d}' is not a date like 2026-11-14.")
        if not interactive:
            log.warn("The match date is in neither the file names nor match.json, so today's date was used. "
                     'Put "date": "2026-11-14" in match.json (or run with --date 2026-11-14) and run again.')
    ga = user.get('goals_against')
    opp_goals = user.get('opposition_goals') or []
    for g in opp_goals:
        if g.get('period') not in ('1st half', '2nd half') or not isinstance(g.get('minute'), int) or not isinstance(g.get('second'), int):
            raise DataError('match.json "opposition_goals" entries need "minute", "second" and "period" ("1st half" or "2nd half"), '
                            'e.g. {"minute": 93, "second": 28, "period": "2nd half", "shirt": 7}.')
    if opp_goals and not ga and conceded is None:
        ga = {h: sum(g['period'] == h for g in opp_goals) for h in ('1st half', '2nd half')}
    if conceded is not None:
        ga = {'1st half': conceded[0], '2nd half': conceded[1]}
    if not ga and user.get('goals_against_total') is not None:      # only the final total is known: the split by half stays empty
        ga = {'1st half': None, '2nd half': None}
    if not ga:
        print(f'\nThe logs do not record the opposition goals, so please tell me ({TEAM} vs {opponent}):')
        ga = {'1st half': ask_int('  goals conceded by Hammersmith in the 1st half'),
              '2nd half': ask_int('  goals conceded by Hammersmith in the 2nd half')}
        if not sys.stdin or not sys.stdin.isatty():
            log.warn('Goals conceded were not given: 0 was assumed. Put "goals_against" in match.json or run with --conceded A B.')
    user_out = {'_notes': 'Edit a value and run make_report.py again. Delete a line to have it worked out again.',
                'opponent': opponent, 'date': date.isoformat(), 'goals_against': ga}
    if user.get('goals_against_total') is not None:
        user_out['goals_against_total'] = int(user['goals_against_total'])
    if gk:
        user_out['goalkeeper'] = gk
    for key in ('first_half_direction', 'opposition_goals', 'short_names', 'starters', 'notes', 'acknowledgement', 'possession_manual', 'passing_corrections'):
        if user.get(key):
            user_out[key] = user[key]
    json.dump(user_out, open(os.path.join(match, 'match.json'), 'w', encoding='utf-8'), indent=2, ensure_ascii=False)

    # ---- attacking direction. Coordinates are kept exactly as tagged. Normally Hammersmith attack left -> right in the 1st half
    # and right -> left in the 2nd; if the match was the other way round, match.json says "first_half_direction": "right-to-left"
    # and every caption, third, zone and arrow follows it (see common.py).
    def _mean_shot_x(half):
        s = ev[(ev['team_name'] == TEAM) & ev['event_type'].isin(['Shot', 'Goal']) & (ev['period'] == half)]
        v = pd.to_numeric(s['pitch_x'], errors='coerce').dropna()
        return float(v.mean()) if len(v) else None
    m1, m2 = _mean_shot_x('1st half'), _mean_shot_x('2nd half')
    seen = None
    if m1 is not None and m2 is not None and (m1 < 0.5) != (m2 < 0.5):
        seen = 'right-to-left' if m1 < 0.5 else 'left-to-right'
    direction = user.get('first_half_direction') or seen or 'left-to-right'
    if direction not in ('left-to-right', 'right-to-left'):
        raise DataError('match.json "first_half_direction" must be "left-to-right" or "right-to-left".')
    if seen and seen != direction:
        log.warn(f'match.json says Hammersmith attacked {direction} in the 1st half, but the shot positions in the logs point to {seen}. '
                 'Check which is right (set "first_half_direction" in match.json).')
    if direction == 'right-to-left':
        log.note('Hammersmith attacked right-to-left in the 1st half and left-to-right in the 2nd; the tagged positions are used as they are '
                 'and all captions, thirds and zones follow that direction.')

    # ---- write the cleaned logs and the config
    derived = os.path.join(match, 'data', 'derived')
    ev.drop(columns=['tsec']).to_csv(os.path.join(derived, 'events_clean.csv'), index=False)
    ps.to_csv(os.path.join(derived, 'passing_clean.csv'), index=False)
    S = lambda n: shorts[n]
    cfg = {'team': TEAM, 'opponent': opponent, 'date': date.isoformat(),
           'goals_against': {h: (None if ga[h] is None else int(ga[h])) for h in ('1st half', '2nd half')},
           'goals_against_total': (int(user['goals_against_total']) if user.get('goals_against_total') is not None else None), 'opposition_goals': opp_goals, 'first_half_direction': direction,
           'short': shorts, 'jersey': {S(n): jersey[n] for n in players}, 'jersey_labels': {S(n): labels_full[n] for n in players},
           'starters': [S(n) for n in starters], 'goalkeeper': S(gk) if gk else None, 'periods': periods,
           'clashes': [[S(n) for n in ns] for ns in clashes], 'acknowledgement': user.get('acknowledgement'), 'possession_manual': user.get('possession_manual'), 'notes': user.get('notes'),
           'files': {'events': os.path.basename(ev_path), 'passing': os.path.basename(ps_path)},
           'half_bounds': {'ht_end': ht_end, 'second_start': st, 'end': end}}
    json.dump(cfg, open(os.path.join(derived, 'match_config.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)

    write_check(match, cfg, log, len(ev), len(ps))
    return cfg, log


def write_check(match, cfg, log, n_ev, n_ps):
    lines = [f"Data check - Hammersmith FC vs {cfg['opponent']} ({cfg['date']})", '',
             f"Event log   : {cfg['files']['events']}  ({n_ev} rows)",
             f"Passing log : {cfg['files']['passing']}  ({n_ps} rows)",
             f"Opponent    : {cfg['opponent']}", f"Goals conceded: {cfg['goals_against']}",
             f"Goalkeeper  : {cfg['goalkeeper'] or '(none found)'}", f"Starters    : {', '.join(cfg['starters'])}", '']
    for title, items in (('Names corrected automatically', log.fixes), ('Warnings - worth a look', log.warnings), ('Notes', log.notes)):
        lines.append(title)
        lines += [f'  - {i}' for i in items] or ['  (none)']
        lines.append('')
    with open(os.path.join(match, 'report', 'data_check.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
