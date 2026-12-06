"""Make a Hammersmith FC match report from two files.

  1. Make a folder next to this file, e.g.  vs Mice Men
  2. Drop the two CSV files in it (the event log and the passing log - any file names)
  3. Run:   python make_report.py "vs Mice Men"          (or drag the folder onto make_report.bat)

Everything is produced inside that folder:
  data/            the two files (originals kept in data/original/)
  passing/         passing maps and tables
  visualizations/  shot, duel, interception, foul and offside maps
  report/          the Word report (.docx), a PDF copy, the charts and data_check.txt

Options:  --conceded A B   goals conceded in the 1st / 2nd half (otherwise you are asked once; saved in match.json)
          --date YYYY-MM-DD   the match date, if it is not in the file names (otherwise saved in match.json)
          --no-word        do not use Word (the contents page numbers are then not measured and no PDF is made)
          --open           open the finished report in Word
"""
import argparse
import glob
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(ROOT, 'engine')
sys.path.insert(0, ENGINE)

STEPS = [('Passing analysis', 'passing_analysis.py'),
         ('Shot, duel, interception, foul and offside maps', 'event_maps.py'),
         ('Numbered interception and duel maps', 'numbered_event_maps.py'),
         ('Passing maps', 'passing_pitch_maps.py'),
         ('Turning the maps into pictures', 'svg_to_png.py'),
         ('Charts', 'charts.py')]


def say(msg=''):
    print(msg, flush=True)


def is_old_style(folder):
    """The first two matches (vs enfield, vs wiseman) were built with their own scripts/ folder; leave them alone."""
    return os.path.isdir(os.path.join(folder, 'scripts')) and not os.path.exists(os.path.join(folder, 'match.json'))


def pick_folder(arg):
    if arg:
        for cand in (arg, os.path.join(ROOT, arg)):
            if os.path.isdir(cand):
                return os.path.abspath(cand)
        sys.exit(f'Folder not found: {arg}')
    cands = [d for d in sorted(glob.glob(os.path.join(ROOT, '*'))) if os.path.isdir(d) and os.path.basename(d).lower().startswith('vs')
             and not is_old_style(d)]
    fresh = [d for d in cands if glob.glob(os.path.join(d, '*.csv'))]
    if len(fresh) == 1:
        say(f'Using {os.path.basename(fresh[0])} (it has new CSV files in it).')
        return fresh[0]
    pool = fresh or cands
    if not pool:
        sys.exit('No match folder found. Make a folder called e.g. "vs Mice Men" next to make_report.py, put the two CSV files in it and run again.')
    say('Which match?')
    for i, d in enumerate(pool, 1):
        say(f'  {i}. {os.path.basename(d)}')
    if not sys.stdin or not sys.stdin.isatty():
        sys.exit('Give the folder name:  python make_report.py "vs Mice Men"')
    while True:
        a = input('Number: ').strip()
        if a.isdigit() and 1 <= int(a) <= len(pool):
            return pool[int(a) - 1]


def run_step(match, name, script, log_path, extra_env=None):
    env = dict(os.environ, MATCH_DIR=match, PYTHONIOENCODING='utf-8', PYTHONUTF8='1', MPLBACKEND='Agg')
    t0 = time.time()
    p = subprocess.run([sys.executable, os.path.join(ENGINE, script)], env=env, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', cwd=match)
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(f'\n===== {name} ({script}) =====\n{p.stdout}\n{p.stderr}\n')
    if p.returncode != 0:
        out = (p.stdout + '\n' + p.stderr).strip()
        say(f'\nSTOPPED at: {name}')
        if 'DataError:' in out:
            say('The data needs a fix before the report can be made:\n')
            say(out[out.rindex('DataError:') + len('DataError:'):].strip())
        elif 'DATA PROBLEM' in out:
            say(out[out.index('DATA PROBLEM'):].strip())
        elif 'PermissionError' in out:
            say('A file could not be written. If the report is open in Word, close it and run again.\n')
            say('\n'.join(out.splitlines()[-4:]))
        else:
            say('\n'.join(out.splitlines()[-25:]))
        say(f'\n(full details in {log_path})')
        sys.exit(1)
    return time.time() - t0


def word_measure(match, docx, pdf, entries):
    """Pages of the contents entries as Word lays the document out (and a PDF copy). None when Word cannot be used."""
    derived = os.path.join(match, 'data', 'derived')
    bm_file, out_file = os.path.join(derived, 'toc_bookmarks.txt'), os.path.join(derived, 'toc_measured.json')
    with open(bm_file, 'w', encoding='ascii') as f:
        f.write('\n'.join(e[2] for e in entries))
    if os.path.exists(out_file):
        os.remove(out_file)
    try:
        r = subprocess.run(['cscript', '//nologo', os.path.join(ENGINE, 'word_tools.vbs'), docx, pdf, bm_file, out_file],
                           capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        say(f'  (Word could not be used: {e})')
        return None
    if r.returncode != 0 or not os.path.exists(out_file):
        say('  (Word is not available' if 'NO_WORD' in r.stdout else f'  (Word could not measure the pages: {r.stdout.strip()[:200]}')
        say('   - the report is still complete; open it in Word, press Ctrl+A then F9 to refresh the contents page numbers.)')
        return None
    return json.load(open(out_file))


def main():
    for stream in (sys.stdout, sys.stderr):                    # player names with accents must not crash the Windows console
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description='Make a match report from the two log files in a match folder.')
    ap.add_argument('folder', nargs='?', help='the match folder, e.g. "vs Mice Men"')
    ap.add_argument('--conceded', nargs=2, type=int, metavar=('FIRST_HALF', 'SECOND_HALF'))
    ap.add_argument('--date', metavar='YYYY-MM-DD', help='match date, if it is not in the file names')
    ap.add_argument('--no-word', action='store_true')
    ap.add_argument('--open', action='store_true')
    args = ap.parse_args()

    match = pick_folder(args.folder)
    if is_old_style(match):
        sys.exit(f'{os.path.basename(match)} was made with its own scripts and is left untouched. '
                 'Make a new folder (e.g. "vs Mice Men") for a new match.')
    say(f'\nMatch folder: {match}\n')
    import prepare
    try:
        cfg, log = prepare.run(match, conceded=args.conceded, date_arg=args.date)
    except prepare.DataError as e:
        say('The data needs a fix before the report can be made:\n')
        say(str(e))
        sys.exit(1)
    say(f"Hammersmith FC vs {cfg['opponent']}  ({cfg['date']})   conceded: {cfg['goals_against']['1st half']} + {cfg['goals_against']['2nd half']}")
    say(f"Goalkeeper: {cfg['goalkeeper'] or 'not found'}   Starters: {len(cfg['starters'])}   Windows: {', '.join(cfg['periods'])}")
    for n in log.notes:
        say(f'  note: {n}')
    for f in log.fixes:
        say(f'  fixed: {f}')
    say()

    report_dir = os.path.join(match, 'report')
    log_path = os.path.join(report_dir, 'build_log.txt')
    open(log_path, 'w', encoding='utf-8').write('')
    derived = os.path.join(match, 'data', 'derived')
    pages_file = os.path.join(derived, 'toc_pages.json')
    if os.path.exists(pages_file):
        os.remove(pages_file)                                   # stale page numbers from an earlier run
    total = time.time()
    for i, (name, script) in enumerate(STEPS, 1):
        say(f'[{i}/{len(STEPS) + 1}] {name} ...')
        run_step(match, name, script, log_path)

    say(f'[{len(STEPS) + 1}/{len(STEPS) + 1}] Word report ...')
    run_step(match, 'Word report', 'build_report.py', log_path)
    docx = glob.glob(os.path.join(report_dir, '*_Match_Report.docx'))[0]
    pdf = docx[:-5] + '.pdf'
    if os.path.exists(pdf):                                     # a PDF from an earlier run would be out of date
        try:
            os.remove(pdf)
        except OSError:
            say('  (the old PDF could not be replaced - close it if it is open)')
    if not args.no_word:
        used = None
        for _ in range(3):
            entries = json.load(open(os.path.join(derived, 'toc_entries.json')))
            pages = word_measure(match, docx, pdf, entries)
            if pages is None or pages == used:
                break
            json.dump(pages, open(pages_file, 'w'))
            used = pages
            say('      fitting the contents page numbers ...')
            run_step(match, 'Word report (page numbers)', 'build_report.py', log_path)
        else:
            say('  (the contents page numbers did not settle; check them in Word)')
    try:                                                       # things only the analysis can see
        m = json.load(open(os.path.join(match, 'passing', 'passing_metrics.json')))['shot_chain_matching']
        if m.get('chain_shots_not_in_event_log'):
            log.warn(f"{len(m['chain_shots_not_in_event_log'])} passing chain(s) end in a shot that is not in the event log "
                     f"({'; '.join(m['chain_shots_not_in_event_log'][:6])}): the shot result for those is shown as 'not in shot log'.")
    except (OSError, ValueError, KeyError):
        pass
    say(f'\nDone in {time.time() - total:.0f} s.')
    say(f'\n  Report : {docx}')
    if os.path.exists(pdf):
        say(f'  PDF    : {pdf}')
    say(f'  Folders: {match}\\passing, \\visualizations, \\report\\charts')
    if log.warnings:
        say(f'\nPlease check before sending ({len(log.warnings)}) - also in report\\data_check.txt:')
        for w in log.warnings:
            say(f'  - {w}')
    say('\nThe acknowledgement page is a draft for you to edit. Goals conceded and the opponent come from match.json in the match folder.')
    if args.open:
        try:
            os.startfile(docx)
        except OSError:
            pass


if __name__ == '__main__':
    main()
