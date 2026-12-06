"""Adds the passing content to the match report, matching the report's existing formatting.

Reads   passing/Match_Report_before_passing.docx  (untouched copy of the report before passing was added)
Writes  Hammersmith_FC_vs_Wiseman_FC_Match_Report - Copy.docx

Run passing_analysis.py, passing_pitch_maps.py (+ PNG export) and passing_charts.py first.
What is added:
  * Match dynamics: passing rows in the 'By half' and 'By 15-minute period' tables, and a 'Passes completed' chart
    in the empty slot of the chart grid.
  * Player stats: a 'Passes completed' column in the player table and a 'Passing by player' table.
  * Goalkeeper: a 'Distribution' table.
  * A new PASSING section (between Goalkeeper and Shots) with every passing table and visual.
"""
import copy
import json
import os
import re
import shutil
import tempfile
import zipfile
from xml.sax.saxutils import escape

import pandas as pd
from lxml import etree
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # match folder (parent of scripts/)
PASS = os.path.join(HERE, 'passing')
SRC = os.path.join(HERE, 'report', 'Match_Report_before_passing.docx')
DST = os.path.join(HERE, 'report', 'Hammersmith_FC_vs_Wiseman_FC_Match_Report - Copy.docx')

M = json.load(open(os.path.join(PASS, 'passing_metrics.json')))
KP = json.load(open(os.path.join(PASS, 'key_pass_list.json')))
P = pd.read_csv(os.path.join(PASS, 'passes_enriched.csv'))
C = pd.read_csv(os.path.join(PASS, 'chains_enriched.csv'))
T, H1, H2 = M['total'], M['by_half']['1st half'], M['by_half']['2nd half']
HALVES = ['1st half', '2nd half']
PERIODS = ['1-15', '16-30', '31-45+', '46-60', '61-75', '76-90+']

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
WP_NS = 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
A_NS = 'http://schemas.openxmlformats.org/drawingml/2006/main'
PIC_NS = 'http://schemas.openxmlformats.org/drawingml/2006/picture'
NSMAP = {'w': W_NS, 'r': R_NS, 'wp': WP_NS}
EMU = 914400


def w(tag):
    return f'{{{W_NS}}}{tag}'


# ------------------------------------------------------------------ formatting copied from the report
BORD = ('<w:tcBorders><w:top w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/><w:left w:val="none" w:sz="0" w:space="0" '
        'w:color="FFFFFF"/><w:bottom w:val="single" w:sz="4" w:space="0" w:color="D9D9D9"/><w:right w:val="none" w:sz="0" '
        'w:space="0" w:color="FFFFFF"/></w:tcBorders>')
NOBORD = ('<w:tcBorders><w:top w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/><w:left w:val="none" w:sz="0" w:space="0" '
          'w:color="FFFFFF"/><w:bottom w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/><w:right w:val="none" w:sz="0" '
          'w:space="0" w:color="FFFFFF"/></w:tcBorders>')
MAR = ('<w:tcMar><w:top w:w="50" w:type="dxa"/><w:left w:w="80" w:type="dxa"/><w:bottom w:w="50" w:type="dxa"/>'
       '<w:right w:w="80" w:type="dxa"/></w:tcMar>')
IMG_MAR = ('<w:tcMar><w:top w:w="40" w:type="dxa"/><w:left w:w="40" w:type="dxa"/><w:bottom w:w="40" w:type="dxa"/>'
           '<w:right w:w="40" w:type="dxa"/></w:tcMar>')
_B = '<w:{0} w:val="single" w:sz="4" w:space="0" w:color="auto"/>'
TBL_BORDERS = '<w:tblBorders>' + ''.join(_B.format(s) for s in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV')) + '</w:tblBorders>'
_N = '<w:{0} w:val="none" w:sz="0" w:space="0" w:color="FFFFFF"/>'
TBL_NOBORDERS = '<w:tblBorders>' + ''.join(_N.format(s) for s in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV')) + '</w:tblBorders>'
KPI_BORDERS = ('<w:tblBorders><w:top w:val="single" w:sz="4" w:space="0" w:color="D9D9D9"/>' + _N.format('left')
               + '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="D9D9D9"/>' + _N.format('right')
               + _N.format('insideH') + _N.format('insideV') + '</w:tblBorders>')
TBL_LOOK = '<w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/>'
MAROON, PINK, HEAD = '8C1D40', 'FBF3F6', 'F2F2F2'
TEXT_W = 10206          # portrait text width (dxa)
LAND_W = 15138          # landscape text width (dxa)


def run(text, sz=16, color=None, bold=False):
    rpr = ('<w:b/><w:bCs/>' if bold else '') + (f'<w:color w:val="{color}"/>' if color else '')
    rpr += f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>' if sz else ''
    return f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(str(text))}</w:t></w:r>'


def tc(content, width, align='center', fill=None, bord=BORD, mar=MAR, valign='center'):
    shd = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else ''
    jc = '<w:pPr><w:jc w:val="center"/></w:pPr>' if align == 'center' else ''
    return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{bord}{shd}{mar}<w:vAlign w:val="{valign}"/></w:tcPr>'
            f'<w:p>{jc}{content}</w:p></w:tc>')


def tr(cells, header=False):
    return f'<w:tr><w:trPr>{"<w:tblHeader/>" if header else "<w:cantSplit/>"}</w:trPr>{"".join(cells)}</w:tr>'


def tbl(rows, widths, borders=TBL_BORDERS):
    grid = ''.join(f'<w:gridCol w:w="{x}"/>' for x in widths)
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:tblInd w:w="-10" w:type="dxa"/>{borders}'
            f'<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="10" w:type="dxa"/><w:right w:w="10" w:type="dxa"/>'
            f'</w:tblCellMar>{TBL_LOOK}</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{"".join(rows)}</w:tbl>')


def block_row(label, values, widths, sub=False):
    """Body row of the 'Overview' / 'General' style tables; sub-rows are indented and grey like 'Held / Deflected'."""
    lab = run('     ' + label, color='6B6B6B') if sub else run(label)
    return tr([tc(lab, widths[0], 'left')] + [tc(run(v), x) for v, x in zip(values, widths[1:])])


def block_table(title, columns, rows, widths=(4506, 1900, 1900, 1900)):
    """Same layout as the report's 'Overview', 'General', 'Chance creation' and 'Defence' tables."""
    head = tr([tc(run(title, sz=22, color='222222'), widths[0], 'left')]
              + [tc(run(c, sz=15, color='6B6B6B'), x) for c, x in zip(columns, widths[1:])], header=True)
    return tbl([head] + [block_row(r[0], r[1], widths, sub=len(r) > 2 and r[2]) for r in rows], list(widths))


def grid_table(headers, rows, widths, aligns=None, total=None, highlight=()):
    """Same layout as 'By 15-minute period', 'Shots by player' and the shot list: grey bold header row,
    optional pink bold total row, optional pink highlighted rows (goals in the shot list)."""
    aligns = aligns or ['center'] * len(widths)
    head = tr([tc(run(h, sz=15, color='444444', bold=True) if h else '', x, a, fill=HEAD)
               for h, x, a in zip(headers, widths, aligns)], header=True)
    body = []
    for i, r in enumerate(rows):
        fill = PINK if i in highlight else None
        body.append(tr([tc(run(v) if v != '' else '', x, a, fill=fill) for v, x, a in zip(r, widths, aligns)]))
    if total:
        body.append(tr([tc(run(v, bold=True) if v != '' else '', x, a, fill=PINK) for v, x, a in zip(total, widths, aligns)]))
    return tbl([head] + body, list(widths))


def kpi_table(items):
    """Same as the KPI strip at the top of the Shots page: small grey label over a large number (+ grey share)."""
    width = TEXT_W // len(items)
    widths = [width] * (len(items) - 1) + [TEXT_W - width * (len(items) - 1)]
    top = tr([tc(run(lab, sz=15, color='6B6B6B'), x) for (lab, _, _, _), x in zip(items, widths)])
    cells = []
    for (lab, big, small, color), x in zip(items, widths):
        content = run(big, sz=40, color=color or '222222') + (f'<w:r><w:rPr><w:color w:val="6B6B6B"/></w:rPr>'
                                                            f'<w:t xml:space="preserve">  {escape(small)}</w:t></w:r>' if small else '')
        cells.append(tc(content, x))
    return tbl([top, tr(cells)], widths, borders=KPI_BORDERS)


def heading(text, page_break=False):
    pb = '<w:pageBreakBefore/>' if page_break else ''
    return (f'<w:p><w:pPr><w:pStyle w:val="Heading2"/><w:keepNext/>{pb}<w:spacing w:before="160" w:after="80"/></w:pPr>'
            f'<w:r><w:rPr><w:color w:val="222222"/></w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>')


def note(text, before=60, after=80, keep_next=False):
    kn = '<w:keepNext/>' if keep_next else ''
    return (f'<w:p><w:pPr>{kn}<w:spacing w:before="{before}" w:after="{after}"/></w:pPr>'
            f'{run(text, sz=15, color="6B6B6B")}</w:p>')


def spacer(after=120):
    return f'<w:p><w:pPr><w:spacing w:before="0" w:after="{after}"/><w:rPr><w:sz w:val="8"/></w:rPr></w:pPr></w:p>'


# ------------------------------------------------------------------ images
class Media:
    def __init__(self, root):
        self.root, self.rels, self.n = root, [], 0
        ids = []
        for dirpath, _, files in os.walk(os.path.join(root, 'word')):
            for f in files:
                if f.endswith('.xml'):
                    ids += [int(x) for x in re.findall(r'<wp:docPr id="(\d+)"', open(os.path.join(dirpath, f), encoding='utf-8').read())]
        self.doc_id = max(ids) + 100

    def add(self, path):
        self.n += 1
        name = f'passing_{self.n:02d}_{os.path.basename(path)}'
        shutil.copy2(path, os.path.join(self.root, 'word', 'media', name))
        rid = f'rIdPass{self.n}'
        self.rels.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
                         f'Target="media/{name}"/>')
        return rid

    def run(self, path, width_in, outline=False, descr=''):
        rid = self.add(path)
        px_w, px_h = Image.open(path).size
        cx = int(width_in * EMU)
        cy = int(cx * px_h / px_w)
        self.doc_id += 1
        did = self.doc_id
        ln = '<a:ln w="28575"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill></a:ln>' if outline else ''
        ext = 14288 if outline else 0
        name = os.path.basename(path)
        return (f'<w:r><w:rPr><w:noProof/></w:rPr><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
                f'<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="{ext}" t="{ext}" r="{ext}" b="{ext}"/>'
                f'<wp:docPr id="{did}" name="Picture {did}" descr="{escape(descr or name, {chr(34): "&quot;"})}"/>'
                f'<wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="{A_NS}" noChangeAspect="1"/></wp:cNvGraphicFramePr>'
                f'<a:graphic xmlns:a="{A_NS}"><a:graphicData uri="{PIC_NS}"><pic:pic xmlns:pic="{PIC_NS}">'
                f'<pic:nvPicPr><pic:cNvPr id="{did}" name="{escape(name)}"/><pic:cNvPicPr/></pic:nvPicPr>'
                f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
                f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/>'
                f'</a:prstGeom>{ln}</pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')


def png(name):
    path = os.path.join(PASS, name)
    assert os.path.exists(path), path
    return path


def image_pair(media, items, width_in=3.4, outline=True):
    """Two pictures side by side in a borderless table (like the report's paired pitch maps), each with an optional
    bold title above and a caption below (same size as the report's pitch-map captions)."""
    cells = []
    for it in items:
        paras = ''
        if it.get('title'):
            paras += (f'<w:p><w:pPr><w:keepNext/><w:spacing w:after="20"/></w:pPr><w:r><w:rPr><w:b/><w:bCs/><w:color w:val="333333"/>'
                      f'</w:rPr><w:t xml:space="preserve">{escape(it["title"])}</w:t></w:r></w:p>')
        paras += (f'<w:p><w:pPr><w:spacing w:after="40"/><w:jc w:val="center"/></w:pPr>'
                  f'{media.run(png(it["img"]), it.get("width", width_in), outline, it.get("caption") or it.get("title", ""))}</w:p>')
        if it.get('caption'):
            paras += f'<w:p><w:pPr><w:spacing w:after="120"/></w:pPr>{run(it["caption"], sz=16)}</w:p>'
        cells.append(f'<w:tc><w:tcPr><w:tcW w:w="{TEXT_W // 2}" w:type="dxa"/>{NOBORD}{IMG_MAR}</w:tcPr>{paras}</w:tc>')
    return tbl([tr(cells)], [TEXT_W // 2, TEXT_W // 2], borders=TBL_NOBORDERS)


def image_full(media, img, width_in=7.0, outline=False, caption=None, descr=''):
    out = (f'<w:p><w:pPr><w:spacing w:after="40"/><w:jc w:val="center"/></w:pPr>'
           f'{media.run(png(img), width_in, outline, descr or caption or img)}</w:p>')
    if caption:
        out += f'<w:p><w:pPr><w:spacing w:after="120"/></w:pPr>{run(caption, sz=16)}</w:p>'
    return out


# ------------------------------------------------------------------ helpers for numbers
def pair(a, b):
    return f'{a}/{b}'


def dash(v):
    return '-' if v in (0, None) else str(v)


# ------------------------------------------------------------------ XML plumbing
WRAP = (f'<w:body xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:wp="{WP_NS}" xmlns:a="{A_NS}" xmlns:pic="{PIC_NS}">{{}}</w:body>')


def frag(xml):
    return list(etree.fromstring(WRAP.format(xml).encode('utf-8')))


def text_of(el):
    return ''.join(t.text or '' for t in el.iter(w('t')))


def first_cell_texts(tblel):
    row = tblel.find(w('tr'))
    return [text_of(c).strip() for c in row.findall(w('tc'))]


def find_table(body, pred):
    hits = [t for t in body.iter(w('tbl')) if pred(t)]
    assert len(hits) == 1, len(hits)
    return hits[0]


def set_cell_text(tcel, text):
    p = tcel.find(w('p'))
    runs = p.findall(w('r'))
    for r in runs[1:]:
        p.remove(r)
    for pe in p.findall(w('proofErr')):
        p.remove(pe)
    ts = runs[0].findall(w('t'))
    for t in ts[1:]:
        runs[0].remove(t)
    ts[0].text = text
    ts[0].set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')


def set_width(tcel, width):
    tcel.find(w('tcPr')).find(w('tcW')).set(w('w'), str(width))


# ------------------------------------------------------------------ 1. match dynamics
def match_dynamics(body, media):
    ov = find_table(body, lambda t: first_cell_texts(t)[:1] == ['Overview'])
    rows = ov.findall(w('tr'))
    assert text_of(rows[2]).startswith('Ball possession')
    widths = [4506, 1900, 1900, 1900]
    new = [('Passes completed', [str(T['passes']), str(H1['passes']), str(H2['passes'])]),
           ('Passing chains / ending in a shot', [pair(T['chains'], T['chains_to_shot']), pair(H1['chains'], H1['chains_to_shot']),
                                                  pair(H2['chains'], H2['chains_to_shot'])])]
    anchor = rows[2]
    for label, vals in new:
        el = frag(block_row(label, vals, widths))[0]
        anchor.addnext(el)
        anchor = el

    per = find_table(body, lambda t: first_cell_texts(t)[1:2] == ['1-15'])
    rows = per.findall(w('tr'))
    assert text_of(rows[1]).startswith('Possession')
    bp = M['by_period']
    widths = [2706] + [1250] * 6
    new = [('Passes completed', [str(bp[k]['passes']) for k in PERIODS]),
           ('Passing chains / ending in a shot', [pair(bp[k]['chains'], bp[k]['chains_to_shot']) for k in PERIODS])]
    anchor = rows[1]
    for label, vals in new:
        el = frag(block_row(label, vals, widths))[0]
        anchor.addnext(el)
        anchor = el

    note_p = next(p for p in body.iter(w('p')) if text_of(p).startswith('Periods follow match minutes'))
    note_p.addnext(frag(note('Passing rows come from the passing log (see the Passing section): each pass counts in the '
                             'period in which its chain ended.', before=0, after=80))[0])

    grid = find_table(body, lambda t: first_cell_texts(t)[:2] == ['Ball possession, %', 'Shots'])
    empty = grid.findall(w('tr'))[-1].findall(w('tc'))[1]
    assert text_of(empty).strip() == ''
    for p in empty.findall(w('p')):
        empty.remove(p)
    for el in frag('<w:p><w:pPr><w:spacing w:after="20"/></w:pPr><w:r><w:rPr><w:b/><w:bCs/><w:color w:val="333333"/></w:rPr>'
                   '<w:t>Passes completed</w:t></w:r></w:p>'
                   f'<w:p><w:pPr><w:spacing w:after="60"/><w:jc w:val="center"/></w:pPr>'
                   f'{media.run(png("chart_passes_completed_per_period.png"), 3143250 / EMU, False, "Passes completed per 15-minute period")}</w:p>'):
        empty.append(el)


# ------------------------------------------------------------------ 2. player stats
def players_by_no():
    return {r['jersey']: r for r in M['players']}


def player_stats(body):
    pt = find_table(body, lambda t: first_cell_texts(t)[:3] == ['#', 'Player', 'Appearance'])
    grid = pt.find(w('tblGrid'))
    cols = grid.findall(w('gridCol'))
    head = first_cell_texts(pt)
    at = head.index('Chances created')
    new_w = 1000
    newcol = copy.deepcopy(cols[at])
    newcol.set(w('w'), str(new_w))
    cols[at].addnext(newcol)
    total_w = sum(int(c.get(w('w'))) for c in grid.findall(w('gridCol')))
    assert total_w <= LAND_W, total_w
    pt.find(w('tblPr')).find(w('tblW')).set(w('w'), str(total_w))
    by_no = players_by_no()
    seen = set()
    for i, row in enumerate(pt.findall(w('tr'))):
        cells = row.findall(w('tc'))
        cell = copy.deepcopy(cells[at])
        set_width(cell, new_w)
        num = text_of(cells[0]).strip()
        if i == 0:
            set_cell_text(cell, 'Passes completed')
        elif num:
            r = by_no[int(num)]
            assert text_of(cells[1]).strip() == r['name'], (num, text_of(cells[1]))
            set_cell_text(cell, str(r['passes']))
            seen.add(int(num))
        else:
            assert text_of(cells[1]).strip() == 'Team total'
            set_cell_text(cell, str(T['passes']))
        cells[at].addnext(cell)
    assert seen == set(by_no), seen ^ set(by_no)

    # the note paragraph after the table ends the landscape section: move its section break to a new last paragraph
    note_p = pt.getnext()
    assert text_of(note_p).startswith('Shots include goals')
    sect = note_p.find(w('pPr')).find(w('sectPr'))
    note_p.find(w('pPr')).remove(sect)
    rows = []
    for r in sorted(M['players'], key=lambda r: r['jersey']):
        rows.append([str(r['jersey']), r['name'], str(r['passes']), dash(r['halves']['1st half']), dash(r['halves']['2nd half']),
                     dash(r['received']), dash(r['key_passes']), dash(r['assists']), dash(r['opp_half_passes']),
                     f"{r['chains_involved']}/{r['chains_started']}", r['top_target']])
    tot = ['', 'Team total', str(T['passes']), str(H1['passes']), str(H2['passes']), str(sum(r['received'] for r in M['players'])),
           str(T['key_passes']), str(T['assists']), str(T['opp_half_passes']),
           f"{T['chains']}/{sum(r['chains_started'] for r in M['players'])}", '']
    assert sum(r['passes'] for r in M['players']) == T['passes'] and sum(r['chains_started'] for r in M['players']) == T['chains']
    assert sum(r['received'] for r in M['players']) == M['receivers_known']
    headers = ['#', 'Player', 'Passes completed', '1st half', '2nd half', 'Passes received', 'Final pass to a shot', 'Assists',
               'Passes in opposition half', 'Chains involved / started', 'Main target']
    widths = [575, 1500, 1300, 1100, 1100, 1300, 1300, 1000, 1300, 1500, 2064]
    assert sum(widths) <= LAND_W
    aligns = ['center', 'left'] + ['center'] * 8 + ['left']
    xml = (heading('Passing by player', page_break=True)
           + grid_table(headers, rows, widths, aligns, total=tot)
           + note(f"From the passing log, which records completed passes only. Passes received counts the receptions the log "
                  f"records: the next passer in a chain, plus the shooter for the 34 chain-ending shots matched to the shot log. "
                  f"The log does not name who received the last pass of any other chain, and one 1st-half entry (25:22) records "
                  f"Jamo passing to himself, so passes received ({M['receivers_known']}) is lower than passes completed "
                  f"({T['passes']}). Main target = team-mate who received the most of the player's passes.", before=80, after=0))
    anchor = note_p
    for el in frag(xml):
        anchor.addnext(el)
        anchor = el
    end = frag('<w:p><w:pPr><w:spacing w:before="0" w:after="0"/><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr></w:pPr></w:p>')[0]
    end.find(w('pPr')).append(sect)                      # sectPr comes after rPr inside pPr
    anchor.addnext(end)


# ------------------------------------------------------------------ 3. goalkeeper distribution
def goalkeeper(body):
    saves = find_table(body, lambda t: first_cell_texts(t) == ['#', 'Time', 'Half', 'Save type'])
    el = saves.getnext()
    while el.find(w('pPr')) is None or el.find(w('pPr')).find(w('sectPr')) is None:
        el = el.getnext()
    sect_p = el
    gk = P[P['player_name'] == 'Sean']
    r = players_by_no()[1]
    assert len(gk) == r['passes']

    def col(q):
        starts = int((C[C['half'].isin(q['half'].unique())]['starter'] == 'Sean').sum()) if len(q) else 0
        tg = q[q['receiver_full'].notna()]['receiver_full'].value_counts()
        top = ', '.join(f'{n} {k}' for n, k in tg.head(3).items())
        return [str(len(q)), str(starts), top]
    vals = [col(gk), col(gk[gk['half'] == '1st half']), col(gk[gk['half'] == '2nd half'])]
    labels = ['Passes completed', 'Passing chains started', 'Main targets (passes)']
    xml = (heading('Distribution')
           + block_table('Sean (1)', ['Total', '1st half', '2nd half'], [(lab, [v[i] for v in vals]) for i, lab in enumerate(labels)])
           + note('From the passing log; the goalkeeper\'s passes are also shown on the player pass maps in the Passing section.'))
    anchor = sect_p.getprevious()
    for e in frag(xml):
        anchor.addnext(e)
        anchor = e
    return sect_p


# ------------------------------------------------------------------ 4. the passing section
def caption_sequence(half, chain):
    q = P[(P['half'] == half) & (P['chain_number'] == chain)].sort_values('pass_in_chain')
    return ', '.join(f'{n} {p}' for n, p in zip(q['pass_in_chain'], q['player_name']))


def outcome_word(o):
    return {'Them': 'won by Wiseman', 'Out of play': 'out of play', 'Stoppage': 'stoppage', 'Shot': 'shot', 'Goal': 'goal'}[o]


def clock(sec):
    return f'{int(sec) // 60}:{int(sec) % 60:02d}'


def passing_section(media, header_rid, footer_rid):
    th = lambda d: d['thirds']
    S = []
    S.append(heading('Passing overview'))
    S.append(kpi_table([('Passes completed', str(T['passes']), None, None),
                        ('Passing chains', str(T['chains']), None, None),
                        ('Passes per chain', f"{T['avg_chain_length']}", None, None),
                        ('Longest chain', str(T['longest_chain']), None, None),
                        ('Chains to a shot', str(T['chains_to_shot']), None, None),
                        ('Assists', str(T['assists']), None, MAROON)]))
    S.append(spacer(160))
    D = [T, H1, H2]
    th = lambda d: d['thirds']
    S.append(block_table('Passing', ['Total', '1st half', '2nd half'], [
        ('Passes completed', [str(d['passes']) for d in D]),
        ('Passes in own half', [str(d['own_half_passes']) for d in D], True),
        ('Passes in opposition half', [str(d['opp_half_passes']) for d in D], True),
        ('Passes from own / middle / attacking third', ['/'.join(str(th(d)[z]) for z in th(d)) for d in D]),
        ('Final pass to a shot / assists', [pair(d['key_passes'], d['assists']) for d in D]),
    ]))
    for d in D:
        assert d['own_half_passes'] + d['opp_half_passes'] == d['passes'] == sum(d['thirds'].values())
    S.append(spacer(160))
    S.append(block_table('Passing chains', ['Total', '1st half', '2nd half'], [
        ('Passing chains', [str(d['chains']) for d in D]),
        ('Ended in a shot / goal', [pair(d['chains_by_outcome']['Shot'], d['chains_by_outcome']['Goal']) for d in D], True),
        ('Ended with Wiseman winning the ball', [str(d['chains_by_outcome']['Them']) for d in D], True),
        ('Ended out of play / stoppage', [pair(d['chains_by_outcome']['Out of play'], d['chains_by_outcome']['Stoppage']) for d in D], True),
        ('Average passes per chain', [str(d['avg_chain_length']) for d in D]),
        ('Average passes in chains ending in a shot', [str(d['avg_chain_length_to_shot']) for d in D]),
        ('Chains of 3+ / 5+ / 10+ passes', [f"{d['chains_3plus']}/{d['chains_5plus']}/{d['chains_10plus']}" for d in D]),
        ('Longest chain (time it ended)', [f"{d['longest_chain']} ({d['longest_chain_time']})" for d in D]),
    ]))
    S.append(note('The passing log records completed passes only. A chain is an unbroken run of completed Hammersmith passes; '
                  'it ends with what the player who received the last pass did next: a shot, Wiseman winning the ball, the ball '
                  'going out of play, or a stoppage. Halves and thirds are measured in Hammersmith\'s attacking direction '
                  '(thirds as for interceptions).', before=80))
    m = M['shot_chain_matching']
    S.append(note(f"{m['matched_to_event_log']} of the {m['shot_chains']} chain-ending shots match a shot in the shot log "
                  f"(within 4 seconds, with the chain's last passer as the assist); the shots at "
                  f"{', '.join(sorted((u.split()[-1] for u in m['unmatched']), key=lambda s: int(s.split(':')[0]) * 60 + int(s.split(':')[1])))} "
                  f"appear only in the passing log. 'Final pass to a shot' is counted from the passing log, so it differs "
                  f"slightly from 'Key passes' and 'Chances created', which come from the match event log.", before=0, after=120))
    S.append(image_pair(media, [{'img': 'chart_passes_per_period.png', 'title': 'Passes completed per 15-minute period',
                                 'width': 3143250 / EMU},
                                {'img': 'chart_chains_per_period.png', 'title': 'Passing chains per 15-minute period',
                                 'width': 3143250 / EMU}], outline=False))

    # by 15-minute period
    bp = M['by_period']
    S.append(heading('Passing by 15-minute period', page_break=True))
    prow = lambda label, f: [label] + [f(bp[k]) for k in PERIODS]
    S.append(grid_table([''] + PERIODS, [
        prow('Passes completed', lambda d: str(d['passes'])),
        prow('   in opposition half', lambda d: str(d['opp_half_passes'])),
        prow('Passing chains', lambda d: str(d['chains'])),
        prow('   ending in a shot / goal', lambda d: pair(d['chains_by_outcome']['Shot'], d['chains_by_outcome']['Goal'])),
        prow('   won by Wiseman / out / stoppage', lambda d: f"{d['chains_by_outcome']['Them']}/{d['chains_by_outcome']['Out of play']}"
                                                         f"/{d['chains_by_outcome']['Stoppage']}"),
        prow('Average passes per chain', lambda d: str(d['avg_chain_length'])),
        prow('Longest chain', lambda d: str(d['longest_chain'])),
        prow('Final pass to a shot', lambda d: str(d['key_passes'])),
    ], [2706] + [1250] * 6, ['left'] + ['center'] * 6))
    assert sum(bp[k]['passes'] for k in PERIODS) == T['passes'] and sum(bp[k]['chains'] for k in PERIODS) == T['chains']
    S.append(note('Passes carry no time of their own, so each pass counts in the period in which its chain ended '
                  '(31-45+ includes first-half stoppage time and 76-90+ runs to the end of the match).'))

    S.append(heading('Passing chains through the match'))
    S.append(note('Every chain at the time it ended: stem height = passes in the chain, colour = how it ended; white circles mark '
                  'the goals that came from a chain.', before=0, keep_next=True))
    S.append(image_full(media, 'chart_chain_timeline.png', 7.0, descr='Passing chains through the match'))

    S.append(heading('Chain length and outcome'))
    S.append(image_full(media, 'chart_chain_length_outcomes.png', 7.0, descr='Chains by number of passes and outcome'))

    S.append(heading('Chains by length', page_break=True))
    B = M['length_buckets']
    S.append(grid_table(['Passes in chain', 'Chains', '1st half', '2nd half', 'Shot', 'Goal', 'Won by Wiseman', 'Out of play',
                         'Stoppage'],
                        [[b['bucket'], str(b['chains']), str(b['1st half']), str(b['2nd half']), dash(b['Shot']), dash(b['Goal']),
                          dash(b['Them']), dash(b['Out of play']), dash(b['Stoppage'])] for b in B],
                        [1400, 1000, 1000, 1000, 950, 950, 1350, 1300, 1256],
                        total=['Total', str(T['chains']), str(H1['chains']), str(H2['chains']), str(T['chains_by_outcome']['Shot']),
                               str(T['chains_by_outcome']['Goal']), str(T['chains_by_outcome']['Them']),
                               str(T['chains_by_outcome']['Out of play']), str(T['chains_by_outcome']['Stoppage'])]))
    S.append(heading('Longest passing chains'))
    rows = [[str(i), r['time'], r['half'][:3], str(r['passes']), r['sequence'].replace(' > ', ' › '), outcome_word(r['outcome'])[0].upper() + outcome_word(r['outcome'])[1:]]
            for i, r in enumerate(M['longest_chains'], 1)]
    S.append(grid_table(['#', 'Ended', 'Half', 'Passes', 'Sequence (shirt numbers in passing order)', 'Outcome'], rows,
                        [500, 800, 700, 800, 5806, 1600], ['center', 'center', 'center', 'center', 'left', 'center']))

    lc = {h: C[C['half'] == h].sort_values(['chain_length', 't'], ascending=[False, True]).iloc[0] for h in HALVES}
    S.append(heading('Longest chains, pass by pass'))
    S.append(image_pair(media, [
        {'img': f'longest_chain_{h[:3]}.png',
         'caption': f"Longest chain in {'first' if h == '1st half' else 'second'} half: {int(lc[h]['chain_length'])} passes ending "
                    f"{clock(lc[h]['t'])}, {outcome_word(lc[h]['outcome'])}. Order: {caption_sequence(h, int(lc[h]['chain_number']))}."}
        for h in HALVES]))
    shot_res = pd.read_csv(os.path.join(PASS, 'shot_results.csv'), index_col=0).iloc[:, 0].to_dict()
    ls = {}
    for h in HALVES:
        cc = C[(C['half'] == h) & C['to_shot']]
        cc = cc[[f'{h}|{n}' in shot_res for n in cc['chain_number']]]
        ls[h] = cc.sort_values(['chain_length', 't'], ascending=[False, True]).iloc[0]
    kp_by_chain = {(k['half'], k['chain']): k for k in KP}
    S.append(heading('Longest moves ending in a shot', page_break=True))
    items = []
    for h in HALVES:
        k = kp_by_chain[(h, int(ls[h]['chain_number']))]
        items.append({'img': f'longest_shot_move_{h[:3]}.png',
                      'caption': f"Longest move ending in a shot in {'first' if h == '1st half' else 'second'} half: "
                                 f"{int(ls[h]['chain_length'])} passes, shot by {k['shooter']} at {k['time']} "
                                 f"({k['result'].lower()}). Only shots confirmed in the shot log are considered."})
    S.append(image_pair(media, items))

    S.append(heading('Where chains started'))
    S.append(image_pair(media, [
        {'img': 'chain_starts_1st.png', 'caption': 'First pass of every chain in first half (attacking left to right), coloured by '
         'how the chain ended. Number = shirt of the first passer.'},
        {'img': 'chain_starts_2nd.png', 'caption': 'The same for the second half (attacking right to left).'}]))
    cs = M['chain_starts']
    rows = []
    for z in ['Own third', 'Middle third', 'Attacking third']:
        a, b = cs['1st half'][z], cs['2nd half'][z]
        rows.append([z, f"{a['chains'] + b['chains']}/{a['to_shot'] + b['to_shot']}", f"{a['chains']}/{a['to_shot']}",
                     f"{b['chains']}/{b['to_shot']}"])
    S.append(grid_table(['Chains started in / ending in a shot', 'Total', '1st half', '2nd half'], rows,
                        [4506, 1900, 1900, 1900], ['left'] + ['center'] * 3))

    # pitch maps
    S.append(heading('Pass network', page_break=True))
    S.append(image_pair(media, [
        {'img': 'pass_network_1st.png', 'caption': 'Pass network in first half (attacking left to right): each circle is a '
         'player\'s average passing position, sized by passes made; lines join pairs with 2 or more passes between them.'},
        {'img': 'pass_network_2nd.png', 'caption': 'Pass network in second half (attacking right to left): same reading as '
         'the first half.'}]))
    S.append(heading('Passing zones'))
    S.append(image_pair(media, [
        {'img': 'pass_zones_1st.png', 'caption': 'Completed passes played from each zone in first half (attacking left to '
         'right); darker card = more passes.'},
        {'img': 'pass_zones_2nd.png', 'caption': 'Completed passes played from each zone in second half (attacking right to '
         'left).'}]))

    S.append(heading('Where passes were played', page_break=True))
    S.append(image_pair(media, [
        {'img': 'pass_heatmap_1st.png', 'caption': 'Pass heat map in first half (attacking left to right). A darker shade '
         'implies more passes played from the area; each dot is one completed pass.'},
        {'img': 'pass_heatmap_2nd.png', 'caption': 'Pass heat map in second half (attacking right to left).'}]))
    S.append(heading('Key passes'))
    S.append(image_pair(media, [
        {'img': 'key_passes_1st.png', 'caption': 'Key passes in first half (attacking left to right): the last pass before each '
         'shot, joined to where the shot was taken. Numbers match the key pass list.'},
        {'img': 'key_passes_2nd.png', 'caption': 'Key passes in second half (attacking right to left).'}]))
    S.append(heading('Key pass list', page_break=True))
    rows, hl = [], []
    for i, k in enumerate(KP):
        rows.append([str(k['n']), k['time'], k['half'][:3], f"{k['passer_no']}  {k['passer']}", k['shooter'] or '-',
                     k['result'], str(k['chain_length'])])
        if k['result'] == 'Goal':
            hl.append(i)
    assert len(KP) == T['key_passes']
    S.append(grid_table(['#', 'Time', 'Half', 'Passer', 'Shooter', 'Shot outcome', 'Passes in chain'], rows,
                        [600, 1000, 900, 2300, 2300, 1806, 1300], ['center', 'center', 'center', 'left', 'left', 'center', 'center'],
                        highlight=set(hl)))
    S.append(note('Time = when the chain ended in the passing log. Shooter and outcome come from the shot log; '
                  '\'Not in shot log\' marks the three shots that appear only in the passing log.'))

    S.append(heading('Player passing', page_break=True))
    S.append(image_pair(media, [{'img': 'chart_player_completed.png', 'title': 'Completed passes by player', 'width': 3.35},
                                {'img': 'chart_pass_matrix.png', 'title': 'Who passed to whom', 'width': 3.35}], outline=False))
    S.append(note('Left: completed passes per player, split by half. Right: passes from each player (rows) to '
                  'each team-mate (columns, shirt numbers), recorded receivers plus the identified shooter of key passes.'))
    S.append(heading('Most frequent passing combinations'))
    rows = [[str(i), c['from'], c['to'], str(c['total']), dash(c['1st half']), dash(c['2nd half'])]
            for i, c in enumerate([c for c in M['combinations'] if c['total'] >= 7], 1)]
    S.append(grid_table(['#', 'From', 'To', 'Passes', '1st half', '2nd half'], rows, [700, 3000, 3000, 1200, 1150, 1156],
                        ['center', 'left', 'left', 'center', 'center', 'center']))
    S.append(note('All pairs with 7 or more passes from one player to the other (recorded receivers plus the identified '
                  'shooter of key passes).'))

    S.append(heading('Player pass maps', page_break=True))
    S.append(note('Every completed pass each player played, both halves together and shown attacking left to right (the second half is '
                  'turned round). Each dot is a completed pass, placed where it was played from.',
                  before=0, keep_next=True))
    S.append(image_full(media, 'player_pass_maps.png', 6.75, descr='Player pass maps'))

    S.append(f'<w:p><w:pPr><w:spacing w:before="0" w:after="0"/><w:rPr><w:sz w:val="2"/><w:szCs w:val="2"/></w:rPr>'
             f'<w:sectPr><w:headerReference w:type="default" r:id="{header_rid}"/>'
             f'<w:footerReference w:type="default" r:id="{footer_rid}"/><w:pgSz w:w="11906" w:h="16838"/>'
             f'<w:pgMar w:top="1050" w:right="850" w:bottom="750" w:left="850" w:header="420" w:footer="360" w:gutter="0"/>'
             f'<w:cols w:space="720"/><w:docGrid w:linePitch="360"/></w:sectPr></w:pPr></w:p>')
    return ''.join(S)


# ------------------------------------------------------------------ main
def main():
    work = tempfile.mkdtemp(prefix='report_')
    with zipfile.ZipFile(SRC) as z:
        z.extractall(work)
    media = Media(work)
    word = os.path.join(work, 'word')

    # new header (PASSING) and footer for the passing section, copied from the Shots section's
    hdr = open(os.path.join(word, 'header5.xml'), encoding='utf-8').read()
    assert hdr.count('<w:t>SHOTS</w:t>') == 1
    open(os.path.join(word, 'header7.xml'), 'w', encoding='utf-8').write(hdr.replace('<w:t>SHOTS</w:t>', '<w:t>PASSING</w:t>'))
    shutil.copy2(os.path.join(word, 'footer5.xml'), os.path.join(word, 'footer8.xml'))
    ct_path = os.path.join(work, '[Content_Types].xml')
    ct = open(ct_path, encoding='utf-8').read()
    ct = ct.replace('</Types>', '<Override PartName="/word/header7.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                                'wordprocessingml.header+xml"/><Override PartName="/word/footer8.xml" ContentType="application/'
                                'vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>')
    open(ct_path, 'w', encoding='utf-8').write(ct)

    doc_path = os.path.join(word, 'document.xml')
    tree = etree.parse(doc_path)
    body = tree.getroot().find(w('body'))

    match_dynamics(body, media)
    player_stats(body)
    gk_end = goalkeeper(body)
    anchor = gk_end
    for el in frag(passing_section(media, 'rIdPassHdr', 'rIdPassFtr')):
        anchor.addnext(el)
        anchor = el
    assert first_cell_texts(anchor.getnext())[:3] == ['Total', 'On target', 'Saved']   # the Shots section follows

    tree.write(doc_path, xml_declaration=True, encoding='UTF-8', standalone=True)
    rels_path = os.path.join(word, '_rels', 'document.xml.rels')
    rels = open(rels_path, encoding='utf-8').read()
    extra = ''.join(media.rels) + (
        '<Relationship Id="rIdPassHdr" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header7.xml"/>'
        '<Relationship Id="rIdPassFtr" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer8.xml"/>')
    open(rels_path, 'w', encoding='utf-8').write(rels.replace('</Relationships>', extra + '</Relationships>'))

    tmp_out = DST + '.tmp'
    with zipfile.ZipFile(SRC) as zin, zipfile.ZipFile(tmp_out, 'w', zipfile.ZIP_DEFLATED) as zout:
        names = zin.namelist()
        for n in names:                                    # keep the original part order ([Content_Types].xml first)
            zout.write(os.path.join(work, n), n)
        for dirpath, _, files in os.walk(work):
            for f in files:
                n = os.path.relpath(os.path.join(dirpath, f), work).replace(os.sep, '/')
                if n not in names:
                    zout.write(os.path.join(dirpath, f), n)
    os.replace(tmp_out, DST)
    shutil.rmtree(work)
    print('written', DST, 'images added:', media.n)


if __name__ == '__main__':
    main()
