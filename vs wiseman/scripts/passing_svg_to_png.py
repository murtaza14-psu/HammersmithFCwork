"""Rasterise SVG files with headless Chrome (same look as a browser): python scripts/passing_svg_to_png.py 1600 passing/*.svg (run from the match folder) -> .png next to each."""
import os
import re
import subprocess
import sys
import tempfile

CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'
width = int(sys.argv[1])
for svg in sys.argv[2:]:
    svg = os.path.abspath(svg)
    head = open(svg, encoding='utf-8').read(3000)
    m = re.search(r'<svg[^>]*\swidth="([\d.]+)"[^>]*\sheight="([\d.]+)"', head)
    w, h = float(m.group(1)), float(m.group(2))
    height = round(width * h / w)
    html = os.path.join(tempfile.gettempdir(), 'svg_wrap.html')
    uri = 'file:///' + svg.replace(os.sep, '/')
    with open(html, 'w', encoding='utf-8') as f:
        f.write('<!doctype html><html><head><style>html,body{margin:0;padding:0;background:white;overflow:hidden}'
                f'img{{display:block;width:{width}px;height:{height}px}}</style></head><body><img src="{uri}"></body></html>')
    png = svg[:-4] + '.png'
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1',
                    '--allow-file-access-from-files', f'--window-size={width},{height}', f'--screenshot={png}',
                    'file:///' + html.replace(os.sep, '/')], check=True, capture_output=True, timeout=120)
    print(png, width, height)
