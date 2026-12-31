"""Offline release checks. Run after release.py."""
from pathlib import Path
import sys
from zipfile import ZipFile

from lxml import html, etree
import yaml

from common import ROOT, iter_chapters


def verify(repo):
    web = html.fromstring((repo / 'docs/index.html').read_text(encoding='utf-8'))
    expected = ['ch-'+ch['num'].lower() for _, ch in iter_chapters()]
    assert web.xpath('//main/article/@id') == expected
    ids = web.xpath('//@id')
    assert len(set(ids)) == len(ids)
    assert not web.xpath('//script[@src] | //link[@rel="stylesheet"] | //img[@src]')
    links = web.xpath('//a[starts-with(@href,"#")]/@href')
    assert not {link[1:] for link in links}.difference(ids)
    assert not web.xpath('//article[not(.//h2)]')
    assert len(web.xpath('//article[.//details]')) == 34
    assert 'This chapter is being written' not in web.text_content()
    snippets = web.xpath('//div[@data-lang="yaml"]/pre/code')
    for snippet in snippets:
        list(yaml.safe_load_all(snippet.text_content()))
    print(f'HTML: {len(expected)} entries, {len(links)} local links, {len(snippets)} YAML blocks')
    with ZipFile(repo / 'The-Kubernetes-Codex.epub') as archive:
        assert archive.testzip() is None
        assert archive.infolist()[0].filename == 'mimetype'
        assert archive.read('mimetype') == b'application/epub+zip'
        names = set(archive.namelist())
        pages = {n:etree.fromstring(archive.read(n)) for n in names if n.endswith('.xhtml')}
        for name, page in pages.items():
            for ref in page.xpath('//@href|//@src'):
                if ref.startswith('https://'):
                    continue
                path, _, anchor = ref.partition('#')
                target = 'OPS/' + path if path else name
                assert target in names, (name, ref)
                if anchor:
                    assert anchor in pages[target].xpath('//@id'), (name, ref)
        for chapter in expected:
            page = pages['OPS/'+chapter+'.xhtml']
            source = web.get_element_by_id(chapter)
            assert len(source.xpath('.//figure')) == len(page.xpath('.//*[local-name()="figure"]'))
            old = [c.text_content() for c in source.xpath('.//pre')]
            new = [''.join(c.itertext()) for c in page.xpath('.//*[local-name()="pre"]')]
            assert old == new, chapter
        assert len(web.xpath('//figure')) + 1 == len([n for n in names if n.endswith('.png')])
        print(f'EPUB: {len(pages)} reading documents, images and example text verified')
    print('All offline checks passed')


if __name__ == '__main__':
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent)
