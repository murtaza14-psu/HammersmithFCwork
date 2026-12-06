"""Word-report building blocks for the Hammersmith FC match reports.

The formatting helpers (tables, KPI strip, image pairs, captions, headings) are the ones used to add the passing
pages to the Wiseman report, which copy the report's own formatting. DocxPackage starts from the finished Wiseman
report (its styles, theme, numbering and header / footer design) and swaps in new content, headers and pictures.
"""
import datetime
import os
import re
import shutil
import tempfile
import zipfile
from xml.sax.saxutils import escape

from PIL import Image

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
A_NS = 'http://schemas.openxmlformats.org/drawingml/2006/main'
PIC_NS = 'http://schemas.openxmlformats.org/drawingml/2006/picture'
EMU = 914400

# ------------------------------------------------------------------ formatting copied from the Wiseman report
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


def run(text, sz=16, color=None, bold=False, italic=False, underline=False):
    rpr = ('<w:b/><w:bCs/>' if bold else '') + ('<w:i/><w:iCs/>' if italic else '') + (f'<w:color w:val="{color}"/>' if color else '')
    rpr += f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>' if sz else ''
    rpr += '<w:u w:val="single"/>' if underline else ''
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
    lab = run('     ' + label, color='6B6B6B') if sub else run(label)
    return tr([tc(lab, widths[0], 'left')] + [tc(run(v), x) for v, x in zip(values, widths[1:])])


def block_table(title, columns, rows, widths=(4506, 1900, 1900, 1900)):
    """Layout of the report's 'Overview', 'General', 'Chance creation' and 'Defence' tables."""
    head = tr([tc(run(title, sz=22, color='222222'), widths[0], 'left')]
              + [tc(run(c, sz=15, color='6B6B6B'), x) for c, x in zip(columns, widths[1:])], header=True)
    return tbl([head] + [block_row(r[0], r[1], widths, sub=len(r) > 2 and r[2]) for r in rows], list(widths))


def grid_table(headers, rows, widths, aligns=None, total=None, highlight=()):
    """Layout of 'By 15-minute period', 'Shots by player' and the shot list: grey bold header row, optional pink
    bold total row, optional pink highlighted rows (goals in the shot list)."""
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
    """KPI strip: small grey label over a large number (+ grey share). items: (label, big, small, color)."""
    width = TEXT_W // len(items)
    widths = [width] * (len(items) - 1) + [TEXT_W - width * (len(items) - 1)]
    top = tr([tc(run(lab, sz=15, color='6B6B6B'), x) for (lab, _, _, _), x in zip(items, widths)])
    cells = []
    for (lab, big, small, color), x in zip(items, widths):
        content = run(big, sz=40, color=color or '222222') + (f'<w:r><w:rPr><w:color w:val="6B6B6B"/></w:rPr>'
                                                            f'<w:t xml:space="preserve">  {escape(small)}</w:t></w:r>' if small else '')
        cells.append(tc(content, x))
    return tbl([top, tr(cells)], widths, borders=KPI_BORDERS)


def note(text, before=60, after=80, keep_next=False):
    kn = '<w:keepNext/>' if keep_next else ''
    return (f'<w:p><w:pPr>{kn}<w:spacing w:before="{before}" w:after="{after}"/></w:pPr>'
            f'{run(text, sz=15, color="6B6B6B")}</w:p>')


def spacer(after=120):
    return f'<w:p><w:pPr><w:spacing w:before="0" w:after="{after}"/><w:rPr><w:sz w:val="8"/></w:rPr></w:pPr></w:p>'


def page_break():
    return '<w:p><w:pPr><w:spacing w:before="0" w:after="0"/></w:pPr><w:r><w:br w:type="page"/></w:r></w:p>'


class DocxPackage:
    """A .docx built on the Wiseman report's package (styles, theme, numbering, header / footer look)."""

    def __init__(self, template_docx):
        self.work = tempfile.mkdtemp(prefix='match_report_')
        with zipfile.ZipFile(template_docx) as z:
            z.extractall(self.work)
        word = os.path.join(self.work, 'word')
        self.word = word
        for f in os.listdir(word):
            if re.match(r'(header|footer)\d+\.xml$', f):
                os.remove(os.path.join(word, f))
        shutil.rmtree(os.path.join(word, 'media'))
        os.makedirs(os.path.join(word, 'media'))
        self.header_tpl = None
        self.rels = []                # (rId, type, target)
        self.n_img = self.n_hdr = self.n_ftr = 0
        self.doc_id = 1000
        self.bm_id = 0
        self.toc = []                 # (level, text, bookmark)
        rels = open(os.path.join(word, '_rels', 'document.xml.rels'), encoding='utf-8').read()
        keep = ('styles', 'numbering', 'settings', 'webSettings', 'footnotes', 'endnotes', 'fontTable', 'theme')
        self.base_rels = [m.group(0) for m in re.finditer(r'<Relationship [^>]*/>', rels)
                          if any(f'/relationships/{k}"' in m.group(0) for k in keep)]
        self.doc_open = re.search(r'<w:document [^>]*>', open(os.path.join(word, 'document.xml'), encoding='utf-8').read()).group(0)

    # ---- parts
    def add_header(self, tpl_header_xml, section_name, subtitle):
        self.n_hdr += 1
        x = tpl_header_xml
        x = re.sub(r'(<w:spacing w:val="30"/><w:sz w:val="15"/><w:szCs w:val="15"/></w:rPr><w:t>)[^<]*(</w:t>)', lambda m: m.group(1) + escape(section_name) + m.group(2), x)
        x = re.sub(r'(<w:sz w:val="14"/><w:szCs w:val="14"/></w:rPr><w:t>)[^<]*(</w:t>)', lambda m: m.group(1) + escape(subtitle) + m.group(2), x)
        name = f'header{self.n_hdr}.xml'
        open(os.path.join(self.word, name), 'w', encoding='utf-8').write(x)
        rid = f'rIdH{self.n_hdr}'
        self.rels.append((rid, 'header', name))
        return rid

    def add_footer(self, tpl_footer_xml):
        self.n_ftr += 1
        name = f'footer{self.n_ftr}.xml'
        open(os.path.join(self.word, name), 'w', encoding='utf-8').write(tpl_footer_xml)
        rid = f'rIdF{self.n_ftr}'
        self.rels.append((rid, 'footer', name))
        return rid

    def add_image(self, path):
        self.n_img += 1
        name = f'image{self.n_img}{os.path.splitext(path)[1]}'
        shutil.copy2(path, os.path.join(self.word, 'media', name))
        rid = f'rIdI{self.n_img}'
        self.rels.append((rid, 'image', 'media/' + name))
        return rid

    def image_run(self, path, width_in, outline=False, descr=''):
        rid = self.add_image(path)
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

    # ---- block helpers that need the package (pictures, bookmarks)
    def image_pair(self, items, width_in=3.4, outline=True, widths=None):
        """Two pictures side by side in a borderless table; each with an optional bold title above and caption below."""
        cells = []
        for it in items:
            paras = ''
            if it.get('title'):
                paras += (f'<w:p><w:pPr><w:keepNext/><w:spacing w:after="20"/></w:pPr><w:r><w:rPr><w:b/><w:bCs/><w:color w:val="333333"/>'
                          f'</w:rPr><w:t xml:space="preserve">{escape(it["title"])}</w:t></w:r></w:p>')
            paras += (f'<w:p><w:pPr><w:spacing w:after="40"/><w:jc w:val="center"/></w:pPr>'
                      f'{self.image_run(it["img"], it.get("width", width_in), it.get("outline", outline), it.get("caption") or it.get("title", ""))}</w:p>')
            if it.get('caption'):
                paras += f'<w:p><w:pPr><w:spacing w:after="120"/></w:pPr>{run(it["caption"], sz=16)}</w:p>'
            cells.append(f'<w:tc><w:tcPr><w:tcW w:w="{TEXT_W // 2}" w:type="dxa"/>{NOBORD}{IMG_MAR}</w:tcPr>{paras}</w:tc>')
        return tbl([tr(cells)], [TEXT_W // 2, TEXT_W // 2], borders=TBL_NOBORDERS)

    def chart_grid(self, rows, width_in=3.4):
        """Grid of titled charts, two per row (the report's chart grid on the Match dynamics page)."""
        trs = []
        for pair_ in rows:
            cells = []
            for it in pair_:
                if it is None:
                    cells.append(f'<w:tc><w:tcPr><w:tcW w:w="{TEXT_W // 2}" w:type="dxa"/>{NOBORD}{IMG_MAR}</w:tcPr><w:p/></w:tc>')
                    continue
                paras = (f'<w:p><w:pPr><w:keepNext/><w:spacing w:after="20"/></w:pPr><w:r><w:rPr><w:b/><w:bCs/><w:color w:val="333333"/>'
                         f'</w:rPr><w:t xml:space="preserve">{escape(it["title"])}</w:t></w:r></w:p>'
                         f'<w:p><w:pPr><w:spacing w:after="60"/><w:jc w:val="center"/></w:pPr>'
                         f'{self.image_run(it["img"], it.get("width", width_in), False, it["title"])}</w:p>')
                cells.append(f'<w:tc><w:tcPr><w:tcW w:w="{TEXT_W // 2}" w:type="dxa"/>{NOBORD}{IMG_MAR}</w:tcPr>{paras}</w:tc>')
            trs.append(tr(cells))
        return tbl(trs, [TEXT_W // 2, TEXT_W // 2], borders=TBL_NOBORDERS)

    def image_full(self, img, width_in=7.0, outline=False, caption=None, descr=''):
        out = (f'<w:p><w:pPr><w:spacing w:after="40"/><w:jc w:val="center"/></w:pPr>'
               f'{self.image_run(img, width_in, outline, descr or caption or os.path.basename(img))}</w:p>')
        if caption:
            out += f'<w:p><w:pPr><w:spacing w:after="120"/></w:pPr>{run(caption, sz=16)}</w:p>'
        return out

    def bookmark(self, label):
        """Returns (start_xml, end_xml, name); a bookmark the table of contents points to."""
        self.bm_id += 1
        name = f'_Toc{900000 + self.bm_id}'
        return f'<w:bookmarkStart w:id="{self.bm_id}" w:name="{name}"/>', f'<w:bookmarkEnd w:id="{self.bm_id}"/>', name

    def heading(self, text, page_break_before=False, toc=True):
        pb = '<w:pageBreakBefore/>' if page_break_before else ''
        s, e, name = self.bookmark(text)
        if toc:
            self.toc.append((1, text, name))
        return (f'<w:p><w:pPr><w:pStyle w:val="Heading2"/><w:keepNext/>{pb}<w:spacing w:before="160" w:after="80"/></w:pPr>'
                f'{s}<w:r><w:rPr><w:color w:val="222222"/></w:rPr><w:t xml:space="preserve">{escape(text)}</w:t></w:r>{e}</w:p>')

    def section_mark(self, text):
        """Zero-length bookmark at the start of a report section (listed in the contents in bold)."""
        s, e, name = self.bookmark(text)
        self.toc.append((0, text, name))
        return s + e

    # ---- write the package
    def save(self, document_body, out_path, title):
        word = self.word
        doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + self.doc_open + '<w:body>' + document_body + '</w:body></w:document>')
        open(os.path.join(word, 'document.xml'), 'w', encoding='utf-8').write(doc)
        base = ''.join(self.base_rels)
        types = {'header': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/header',
                 'footer': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer',
                 'image': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/image'}
        extra = ''.join(f'<Relationship Id="{rid}" Type="{types[t]}" Target="{tg}"/>' for rid, t, tg in self.rels)
        open(os.path.join(word, '_rels', 'document.xml.rels'), 'w', encoding='utf-8').write(
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + base + extra + '</Relationships>')
        ct_path = os.path.join(self.work, '[Content_Types].xml')
        ct = open(ct_path, encoding='utf-8').read()
        ct = re.sub(r'<Override PartName="/word/(header|footer)\d+\.xml"[^>]*/>', '', ct)
        add = ''.join(f'<Override PartName="/word/header{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/>'
                      for i in range(1, self.n_hdr + 1))
        add += ''.join(f'<Override PartName="/word/footer{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
                       for i in range(1, self.n_ftr + 1))
        ct = ct.replace('</Types>', add + '</Types>')
        if 'Extension="png"' not in ct:
            ct = ct.replace('<Default ', '<Default Extension="png" ContentType="image/png"/><Default ', 1)
        open(ct_path, 'w', encoding='utf-8').write(ct)
        core = os.path.join(self.work, 'docProps', 'core.xml')
        c = open(core, encoding='utf-8').read()
        c = re.sub(r'<dc:title>.*?</dc:title>', f'<dc:title>{escape(title)}</dc:title>', c)
        now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        c = re.sub(r'(<dcterms:(created|modified)[^>]*>)[^<]*', lambda m: m.group(1) + now, c)
        open(core, 'w', encoding='utf-8').write(c)
        if os.path.exists(out_path):
            os.remove(out_path)
        with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as z:
            names = ['[Content_Types].xml']
            for dp, _, files in os.walk(self.work):
                for f in files:
                    rel = os.path.relpath(os.path.join(dp, f), self.work).replace(os.sep, '/')
                    if rel != '[Content_Types].xml':
                        names.append(rel)
            for rel in names:
                z.write(os.path.join(self.work, rel), rel)
        shutil.rmtree(self.work, ignore_errors=True)
        return out_path
