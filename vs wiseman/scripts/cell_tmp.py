import pandas as pd

# Load the match event data (keep_default_na=False keeps blanks as '' so we test them explicitly)
df = pd.read_csv('../data/Hammersmith_FC_vs_Wiseman_FC_2026-10-17_new.csv', keep_default_na=False)
mine = df[df['team_name'] == 'Hammersmith FC'].copy()

# Time windows. The 'period' column decides the half, 'match_minute' decides the window inside it:
#   1st half: 0-15, 15-30, 30-end of 1st half (everything recorded as '1st half')
#   2nd half: start-60, 60-75, 75-end of match (everything recorded as '2nd half')
# A window includes its start minute and excludes its end minute (15:00 belongs to 15-30).
def window(row):
    m = row['match_minute']
    if row['period'] == '1st half':
        return '0-15' if m < 15 else '15-30' if m < 30 else '30-end of 1st half'
    if row['period'] == '2nd half':
        return '46-60' if m < 60 else '60-75' if m < 75 else '75-end of match'
    return None

mine['window'] = mine.apply(window, axis=1)
order = ['0-15', '15-30', '30-end of 1st half', '46-60', '60-75', '75-end of match']

# Same definitions as the earlier cells
shots = mine[mine['event_type'].isin(['Shot', 'Goal'])].copy()
shots.loc[shots['event_type'] == 'Goal', 'outcome'] = 'on_target'   # a goal is a shot on target
duels = mine[mine['event_type'] == 'Duel']
interceptions = mine[mine['event_type'] == 'Interception']
chances = shots[shots['assist_name'].str.strip() != '']             # shots that came from a pass

def count(frame, mask=None):
    f = frame if mask is None else frame[mask]
    return f.groupby('window').size().reindex(order, fill_value=0)

table = pd.DataFrame({
    'Total shots': count(shots),
    'Shots on target': count(shots, shots['outcome'] == 'on_target'),
    '  of which goals': count(shots, shots['event_type'] == 'Goal'),
    'Shots off target': count(shots, shots['outcome'] == 'off_target'),
    'Shots blocked': count(shots, shots['outcome'] == 'blocked'),
    'Duels': count(duels),
    'Duels won': count(duels, duels['outcome'] == 'won'),
    'Duels lost': count(duels, duels['outcome'] == 'lost'),
    'Interceptions': count(interceptions),
    'Chances created': count(chances),
}).T
table['Total'] = table.sum(axis=1)
print('Hammersmith FC - 15 minute windows')
print(table.to_string())

# Checks: the windows add up to the totals worked out in the earlier cells
assert mine['window'].notna().all()
assert table.loc['Total shots', 'Total'] == len(shots)
assert table.loc['Shots on target'].drop('Total').sum() + table.loc['Shots off target'].drop('Total').sum()        + table.loc['Shots blocked'].drop('Total').sum() == len(shots)
assert table.loc['Duels won', 'Total'] + table.loc['Duels lost', 'Total'] <= table.loc['Duels', 'Total']
print()
print('Duels with no outcome recorded:', (duels['outcome'] == '').sum())