"""Turn the pitch maps (SVG) into PNGs for the Word file, using headless Chrome (or Edge) so they look as in a browser.

  python svg_to_png.py            (needs MATCH_DIR) converts passing/*.svg and visualizations/*.svg at 1600 px wide,
                                  and visualizations/*_numbered.svg at 2400 px wide.
"""
import concurrent.futures
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PASS_DIR, VIS  # noqa: E402

BROWSERS = [r'C:\Program Files\Google\Chrome\Application\chrome.exe', r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
            os.path.expandvars(r'%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe'),
            r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe', r'C:\Program Files\Microsoft\Edge\Application\msedge.exe']


def find_browser():
    for b in BROWSERS:
        if os.path.exists(b):
            return b
    for name in ('chrome', 'msedge', 'google-chrome', 'chromium'):
        b = shutil.which(name)
        if b:
            return b
    sys.exit('DATA PROBLEM: neither Google Chrome nor Microsoft Edge was found, so the maps cannot be turned into pictures.')


def convert(browser, svg, width):
    head = open(svg, encoding='utf-8').read(3000)
    m = re.search(r'<svg[^>]*\swidth="([\d.]+)"[^>]*\sheight="([\d.]+)"', head)
    w, h = float(m.group(1)), float(m.group(2))
    height = round(width * h / w)
    work = tempfile.mkdtemp(prefix='svg2png_')
    try:
        html = os.path.join(work, 'wrap.html')
        uri = 'file:///' + svg.replace(os.sep, '/')
        with open(html, 'w', encoding='utf-8') as f:
            f.write('<!doctype html><html><head><style>html,body{margin:0;padding:0;background:white;overflow:hidden}'
                    f'img{{display:block;width:{width}px;height:{height}px}}</style></head><body><img src="{uri}"></body></html>')
        png = svg[:-4] + '.png'
        subprocess.run([browser, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                        '--allow-file-access-from-files', f'--user-data-dir={os.path.join(work, "profile")}',
                        f'--window-size={width},{height}', f'--screenshot={png}', 'file:///' + html.replace(os.sep, '/')],
                       check=True, capture_output=True, timeout=180)
        if not os.path.exists(png):
            raise RuntimeError(f'no picture was written for {svg}')
        return png, width, height
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    svgs = sorted(glob.glob(os.path.join(PASS_DIR, '*.svg')) + glob.glob(os.path.join(VIS, '*.svg')))
    jobs = [(os.path.abspath(s), 2400 if s.endswith('_numbered.svg') else 1600) for s in svgs]
    browser = find_browser()
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for png, w, h in pool.map(lambda j: convert(browser, *j), jobs):
            done += 1
    print(f'{done} pictures written (browser: {os.path.basename(browser)})')


if __name__ == '__main__':
    main()
