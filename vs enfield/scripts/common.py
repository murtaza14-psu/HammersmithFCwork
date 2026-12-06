"""Shared names, paths and loaders for the Hammersmith FC vs Enfield Old (31.10.2026) report pipeline.

Source files (data/): the event log and the passing log. They are read exactly as recorded; only the
player names are shortened (Wiseman style: first name, 'Kofi G', 'Oscar K') and the team label is
written 'Hammersmith FC' so the same definitions as the Wiseman report apply.
"""
import os

import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # match folder (parent of scripts/)
DATA = os.path.join(HERE, 'data')
PASS_DIR = os.path.join(HERE, 'passing')
VIS = os.path.join(HERE, 'visualizations')
REPORT = os.path.join(HERE, 'report')
EVENTS_FILE = 'Hammersmith_Fc_vs_Enfield_Old_2026-10-31.csv'
PASSING_FILE = 'Hammersmith_Fc_vs_Enfield_2026-10-31_passing.csv'
TEAM, OPP = 'Hammersmith FC', 'Enfield Old'
HALVES = ['1st half', '2nd half']

# full name (as in the logs) -> short name used in maps, charts and most tables
SHORT = {'Aaron McGuigan': 'Aaron', 'Ruaridh Kay': 'Ruaridh', 'Kofi Gay': 'Kofi G', 'James Tullet': 'James',
         'Charlie Joyce': 'Charlie', 'Stavros Akriviadis': 'Stavros', 'Nick Wharton': 'Nick',
         'Charles Frimpong': 'Charles', 'Azer Sedrak': 'Azer', 'Oscar Kofi': 'Oscar K', 'Isiah Fraser': 'Isiah',
         'Tom McGivern': 'Tom', 'Oscar Quaye': 'Oscar Q'}
FULL = {v: k for k, v in SHORT.items()}
# two pairs of players share a shirt number in the logs (12: Charles / Tom, 14: Oscar K / Oscar Q); they are
# told apart as 12a / 12b and 14a / 14b everywhere a shirt number is drawn
JERSEY_LABEL = {'Charles': '12a', 'Tom': '12b', 'Oscar K': '14a', 'Oscar Q': '14b'}
STARTERS = ['Aaron', 'Ruaridh', 'Kofi G', 'James', 'Charlie', 'Stavros', 'Nick', 'Charles', 'Azer', 'Oscar K', 'Isiah']


def short(name):
    return SHORT.get(name.strip(), name.strip()) if isinstance(name, str) else name


def jersey_label(name, number):
    return JERSEY_LABEL.get(name, str(int(number)))


def clock(sec):
    return f'{int(sec) // 60}:{int(sec) % 60:02d}'


def load_events():
    ev = pd.read_csv(os.path.join(DATA, EVENTS_FILE), keep_default_na=False)
    ev['team_name'] = ev['team_name'].replace({'Hammersmith Fc': TEAM})
    ev['possession'] = ev['possession'].replace({'Hammersmith Fc': TEAM})
    for col in ('player_name', 'assist_name', 'sub_in_name'):
        ev[col] = ev[col].map(short)
    ev['t'] = ev['match_minute'].astype(int) * 60 + ev['match_second'].astype(int)
    return ev


def load_passing():
    raw = pd.read_csv(os.path.join(DATA, PASSING_FILE), keep_default_na=False)
    raw['team_name'] = raw['team_name'].replace({'Hammersmith Fc': TEAM})
    for col in ('player_name', 'receiver_name'):
        raw[col] = raw[col].map(short)
    return raw
