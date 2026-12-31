"""Build the reflowable EPUB 3 edition from the checked HTML. Requires lxml."""
from datetime import datetime, timezone
from html import escape
import re
import json
import subprocess
import hashlib
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED

from lxml import etree, html

from build import cover_art
from common import ROOT, edge_path, DIST, MARKERS, SHELL, css_text, load_book


def page(title, body):
    return f'''<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="en" lang="en">
<head><title>{escape(title)}</title><link rel="stylesheet" href="reader.css" type="text/css"/></head>
<body>{body}</body></html>'''


def cover():
    chart = cover_art().replace('<svg ', '<svg x="340" y="565" width="820" height="820" ')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1800" viewBox="0 0 1200 1800">
<title>The Kubernetes Codex</title>
<style>text{{font-family:sans-serif;fill:#f5faf8}} .ring,.tick{{stroke:#63d4c8;fill:none}}
.pod,.deg,.teal{{fill:#63d4c8}} .alt{{fill:#f0c277}} .off{{stroke:#ef8663;fill:none}}
.deg{{font-size:12px}} .title{{font-weight:bold;font-size:156px;letter-spacing:-5px}}</style>
<rect width="1200" height="1800" fill="#05252a"/>
<text x="86" y="124" font-size="31" letter-spacing="5" class="teal">PLATFORM ENGINEERING  /  FIELD GUIDE</text>
{chart}
<g class="title"><text x="80" y="325">The</text><text x="75" y="485" class="teal">Kubernetes</text>
<text x="75" y="648">Codex</text></g>
<text x="86" y="1490" font-size="55">From your first Pod to</text>
<text x="86" y="1560" font-size="55">operating at scale</text>
<path stroke="#63d4c8" stroke-width="3" d="M86 1630H1114"/>
<text x="86" y="1710" class="teal" font-size="34">FIRST EDITION     /     KUBERNETES v1.36</text></svg>'''


def vector(raw):
    css = css_text()
    tokens = dict(re.findall(r'--([\w-]+):\s*([^;]+);', css.split('}', 1)[0]))
    styles = css[css.index('.fig svg text'):css.index('/* ---------- figure-number')]
    styles = re.sub(r'var\(--([\w-]+)\)', lambda m: tokens[m[1]], styles).replace('.fig svg ', '')
    defs = MARKERS[MARKERS.index('<defs>'):MARKERS.index('</svg>')]
    root = etree.fromstring(raw.encode())
    view = root.get('viewBox')
    w, h = view.split()[2:]
    content = raw.split('>', 1)[1]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="{view}">'
            f'<title>{escape(root.get("aria-label"))}</title><style>{styles}</style>{defs}'
            f'<rect width="100%" height="100%" fill="white"/>{content}')


def artwork(files):
    # Some readers ignore SVG style rules. Reuse the local print renderer.
    folder = ROOT / '_tmp' / 'art'
    folder.mkdir(parents=True, exist_ok=True)
    jobs, images = [], {}
    for key, svg in files.items():
        if not key.endswith('.png'):
            continue
        root = etree.fromstring(svg.encode())
        dest = folder / hashlib.sha256(svg.encode()).hexdigest()
        image = dest.with_suffix('.png')
        images[key] = image
        if image.exists():
            continue
        pagefile = dest.with_suffix('.html')
        pagefile.write_text('<!doctype html><meta charset="utf-8"><style>body{margin:0}svg{display:block}</style>'+svg, encoding='utf-8')
        jobs.append(dict(html=str(pagefile), png=str(image), width=int(float(root.get('width'))),
                         selector='body > svg', scale=1 if key == 'cover.png' else 2))
    if jobs:
        jobfile = folder / 'jobs.json'
        jobfile.write_text(json.dumps(dict(browser=str(edge_path()), profile=str(folder/'profile'), jobs=jobs)), encoding='utf-8')
        subprocess.run(['node',str(ROOT/'tools'/'shoot.mjs'),str(jobfile)], check=True, timeout=900, stdout=subprocess.DEVNULL)
    for key, image in images.items():
        files[key] = image.read_bytes()


def main():
    book = load_book()
    files = {'reader.css': (SHELL / 'reader.css').read_text(encoding='utf-8'), 'cover.png': cover()}
    src = (DIST / 'kubernetes-codex.html').read_text(encoding='utf-8')
    figures = iter(re.findall(r'<figure class="fig".*?(<svg.*?</svg>)', src, re.S))
    doc = html.fromstring(src)
    sections = doc.xpath('//main/*[@id="preface" or self::article]')
    ids = {key: sec.get('id') for sec in sections for key in sec.xpath('descendant-or-self::*/@id')}
    assert len(sections) == 37
    toc = []
    ncx = []
    spine = ['cover.xhtml', 'nav.xhtml']
    files['cover.xhtml'] = page(book['title'], '<div class="cover"><img alt="The Kubernetes Codex" src="cover.png"/></div>')
    for sec in sections:
        name = sec.get('id')
        title = sec.get('data-title', 'How to read this book')
        if name.startswith('ch-'):
            title = name[3:].upper() + ' · ' + title
        for btn in sec.xpath('.//button'):
            btn.drop_tree()
        for tag in sec.xpath('.//details|.//summary'):
            tag.tag = 'div' if tag.tag == 'details' else 'strong'
        for svg in sec.xpath('.//svg'):
            key = f'diagram-{len(files)}.png'
            files[key] = vector(next(figures))
            svg.getparent().replace(svg, etree.Element('img', src=key, alt=svg.get('aria-label')))
        for a in sec.xpath('.//a[starts-with(@href,"#")]'):
            ref = a.get('href')[1:]
            a.set('href', f'{ids[ref]}.xhtml#{ref}')
        # Stack wide tables for narrow, paginated screens. Retain all headers.
        for table in sec.xpath('.//table'):
            headers = [th.text_content() for th in table.xpath('./thead/tr[1]/th')]
            if len(headers) < 3:
                continue
            grouped = etree.Element('div', {'class': 'records'})
            for row in table.xpath('./tbody/tr'):
                record = etree.SubElement(grouped, 'div', {'class': 'record'})
                for i, cell in enumerate(row.xpath('./td|./th')):
                    cell.tag = 'div'
                    cell.attrib.clear()
                    if i < len(headers):
                        label = etree.Element('b')
                        label.text = headers[i] + ' — '
                        label.tail, cell.text = cell.text, None
                        cell.insert(0, label)
                    record.append(cell)
            table.getparent().replace(table, grouped)
        for node in sec.xpath('.//span[@class="sn" or @class="fn" or @class="lang"]|.//p[@class="ch-num"]/b'):
            node.tail = ' ' + (node.tail or '')
        sub = ''.join(f'<li><a href="{name}.xhtml#{h.get("id")}">{escape(h.text_content())}</a></li>'
                      for h in sec.xpath('.//h2[@id]'))
        ncx.append(f'<navPoint id="p{len(spine)}" playOrder="{len(ncx)+1}"><navLabel><text>{escape(title)}</text></navLabel><content src="{name}.xhtml"/></navPoint>')
        branch = f'<ol>{sub}</ol>' if name != 'preface' else ''
        toc.append(f'<li><a href="{name}.xhtml">{escape(title)}</a>{branch}</li>')
        files[name+'.xhtml'] = page(title, etree.tostring(sec, encoding='unicode', method='xml', with_tail=False))
        spine.append(name+'.xhtml')
    assert next(figures, None) is None
    files['nav.xhtml'] = page('Contents', '<nav epub:type="toc"><h1>Contents</h1><ol>'+''.join(toc)+'</ol></nav>')
    artwork(files)
    uid = "urn:uuid:4205a86b-3e7c-45f0-9b55-90c5ba8c0713"
    files["toc.ncx"] = (f'<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head>'
                        f'<meta name="dtb:uid" content="{uid}"/><meta name="dtb:depth" content="1"/>'
                        '<meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>'
                        f'<docTitle><text>{escape(book["title"])}</text></docTitle><navMap>{"".join(ncx)}</navMap></ncx>')
    types = {'ncx':'application/x-dtbncx+xml','png':'image/png','xhtml' :'application/xhtml+xml', 'svg':'image/svg+xml', 'css':'text/css'}
    manifest = []
    keys = {name: f'item{i}' for i,name in enumerate(files)}
    for name, data in files.items():
        media = types[name.split('.')[-1]]
        if media not in ('text/css', 'image/png'):
            etree.fromstring(data.encode())
        props = {'nav.xhtml':' properties="nav"', 'cover.png':' properties="cover-image"'}.get(name, '')
        manifest.append(f'<item id="{keys[name]}" href="{name}" media-type="{media}"{props}/>')
    order = ''.join(f'<itemref idref="{keys[n]}"/>' for n in spine)
    modified = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    package = f'''<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">{uid}</dc:identifier>
<dc:title>{escape(book['title'])}</dc:title><dc:language>en</dc:language>
<meta property="dcterms:modified">{modified}</meta></metadata>
<manifest>{''.join(manifest)}</manifest><spine toc="{keys['toc.ncx']}">{order}</spine></package>'''
    with ZipFile(DIST / 'The-Kubernetes-Codex.epub', 'w', compression=ZIP_DEFLATED) as z:
        z.writestr('mimetype', 'application/epub+zip', compress_type=ZIP_STORED)
        z.writestr('META-INF/container.xml', '''<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OPS/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>''')
        z.writestr('OPS/book.opf', package)
        for name, data in files.items():
            z.writestr('OPS/'+name, data)
    print(f'EPUB built with {len(spine)} reading order entries')


if __name__ == '__main__':
    main()
