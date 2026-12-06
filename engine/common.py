"""Shared paths, names and loaders for the match-report engine.

Every step runs with the environment variable MATCH_DIR pointing at the match folder (make_report.py sets it).
prepare.py has already cleaned the two logs and written data/derived/match_config.json, which holds everything
that differs from match to match: opponent, date, short names, shirt labels, starters, goalkeeper, window labels.
"""
import json
import os
import sys

import pandas as pd

ENGINE = os.path.dirname(os.path.abspath(__file__))
HERE = os.environ.get('MATCH_DIR')
if not HERE:
    sys.exit('MATCH_DIR is not set - start the report with make_report.py')
HERE = os.path.abspath(HERE)
DATA = os.path.join(HERE, 'data')
DERIVED = os.path.join(DATA, 'derived')
PASS_DIR = os.path.join(HERE, 'passing')
VIS = os.path.join(HERE, 'visualizations')
REPORT = os.path.join(HERE, 'report')
TEMPLATE = os.path.join(ENGINE, 'template', 'report_template.docx')

CFG = json.load(open(os.path.join(DERIVED, 'match_config.json'), encoding='utf-8'))
TEAM = 'Hammersmith FC'
OPP = CFG['opponent']
HALVES = ['1st half', '2nd half']
SHORT = CFG['short']                                   # full name (as in the cleaned logs) -> short name
FULL = {v: k for k, v in SHORT.items()}
JERSEY_LABEL = CFG['jersey_labels']                    # short name -> shirt label (12a / 12b for a shared number)
JERSEY = CFG['jersey']                                 # short name -> shirt number
STARTERS = CFG['starters']                             # short names
GOALKEEPER = CFG.get('goalkeeper')                     # short name or None
FIRST_HALF_DIRECTION = CFG.get('first_half_direction') or 'left-to-right'      # which way Hammersmith attacked in the 1st half
# the 2nd half is the other way round. Coordinates are kept exactly as tagged (pitch_x 0 = left goal as seen on pitch.svg);
# only the attacking-direction logic (thirds, zones, arrows, captions) follows the direction.
ATTACK_RIGHT = {'1st half': FIRST_HALF_DIRECTION == 'left-to-right', '2nd half': FIRST_HALF_DIRECTION != 'left-to-right'}
DIRECTION = {h: 'right' if ATTACK_RIGHT[h] else 'left' for h in ATTACK_RIGHT}     # for the map code
FLIP_HALF = '2nd half' if FIRST_HALF_DIRECTION == 'left-to-right' else '1st half'  # the half that is turned round to read 'attacking right'
DIR_TEXT = {'1st half': 'left to right' if ATTACK_RIGHT['1st half'] else 'right to left',
            '2nd half': 'left to right' if ATTACK_RIGHT['2nd half'] else 'right to left'}
PERIODS = CFG['periods']                               # labels of the six windows W1..W6


class DataError(Exception):
    """The input data cannot be used as it is; the message says what to fix."""


def round_half_up(x, nd=0):
    """62.5 -> 63 (Python's round() rounds halves to the nearest even number, which gave 62 for 30/48 in one table and 63 in another)."""
    import math
    f = 10 ** nd
    v = math.floor(x * f + 0.5 + 1e-9)
    return int(v) if nd == 0 else v / f


def short(name):
    return SHORT.get(name.strip(), name.strip()) if isinstance(name, str) else name


def jersey_label(name, number):
    return JERSEY_LABEL.get(name, str(int(number)))


def clock(sec):
    return f'{int(sec) // 60}:{int(sec) % 60:02d}'


def load_events():
    ev = pd.read_csv(os.path.join(DERIVED, 'events_clean.csv'), keep_default_na=False)
    for col in ('player_name', 'assist_name', 'sub_in_name'):
        ev[col] = ev[col].map(short)
    ev['t'] = ev['match_minute'].astype(int) * 60 + ev['match_second'].astype(int)
    return ev


def load_passing():
    raw = pd.read_csv(os.path.join(DERIVED, 'passing_clean.csv'), keep_default_na=False)
    for col in ('player_name', 'receiver_name'):
        raw[col] = raw[col].map(short)
    return raw
