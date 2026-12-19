#!/usr/bin/env python3
"""Automated SEO & integrity verification gate for the built _site/ output."""
import argparse
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from lingose_data import SITE

BASE_URL = 'https://lingose.com'
NS = {'sm': 'http://www.sitemaps.org/schemas/sitemap/0.9'}
NON_EN_ZH_LANGS = ('es', 'fr', 'de', 'vi', 'ru', 'ja', 'ko', 'ar')


def check_page_seo(path: Path, expect_noindex: bool = False):
    text = path.read_text(encoding='utf-8')
    rel = '/' + path.relative_to(path.parents[len(path.parents) - 1]).as_posix()
    assert '<title>' in text and '</title>' in text, f'Missing title: {path}'
    m_t = re.search(r'<title>([^<]+)</title>', text)
    assert m_t and len(m_t.group(1).strip()) >= 10, f'Short/empty title in {path}: {m_t.group(1) if m_t else None}'
    assert '<meta name="description"' in text, f'Missing meta description: {path}'
    assert 'property="og:image"' in text, f'Missing og:image: {path}'
    h1s = re.findall(r'<h1\b[^>]*>.*?</h1>', text, re.S)
    assert len(h1s) == 1, f'Expected exactly 1 <h1>, found {len(h1s)} in {path}'
    if expect_noindex:
        assert 'noindex' in text.lower(), f'Expected noindex in {path}'
    else:
        assert '<link rel="canonical"' in text, f'Missing canonical in {path}'
    # Validate all JSON-LD blocks
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S):
        json.loads(block)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site-dir', type=Path, default=SITE / '_site')
    args = parser.parse_args()
    site_dir = args.site_dir.resolve()

    # 1. Ensure temporary build artifacts are removed
    assert not (site_dir / '_shells').exists(), '_shells directory leaked into _site/'
    assert not (site_dir / '.seo_manifest.json').exists(), '.seo_manifest.json leaked into _site/'
    assert (site_dir / '404.html').exists(), 'Missing 404.html'
    assert (site_dir / 'images/og-lingose.png').exists(), 'Missing images/og-lingose.png'

    # 2. Check all editorial pages (everything outside /word/, /root/, /lists/, /words/*)
    editorial_checked = 0
    for f in sorted(site_dir.rglob('*.html')):
        rel = '/' + f.relative_to(site_dir).as_posix()
        if rel.startswith('/google') or rel == '/404.html':
            continue
        parts = [p for p in rel.split('/') if p]
        is_generated = (
            (parts and parts[0] in ('word', 'root', 'roots', 'lists'))
            or (len(parts) >= 2 and parts[0] == 'zh' and parts[1] in ('word', 'root', 'roots', 'lists'))
            or (len(parts) >= 2 and parts[0] == 'words' and parts[1] != 'index.html')
            or (len(parts) >= 3 and parts[1] == 'words' and parts[2] != 'index.html')
        )
        if not is_generated:
            check_page_seo(f, expect_noindex=False)
            editorial_checked += 1

    # 3. Check 8-language noindex word pages (all 208)
    noindex_checked = 0
    for lang in NON_EN_ZH_LANGS:
        for f in sorted((site_dir / lang / 'words').glob('*/index.html')):
            check_page_seo(f, expect_noindex=True)
            noindex_checked += 1
    assert noindex_checked == 8 * 26, f'Expected 208 noindex pages, found {noindex_checked}'

    # 4. Validate Sitemap Index & every sub-sitemap XML + verify targets exist
    index_xml = ET.parse(site_dir / 'sitemap.xml').getroot()
    sub_locs = [el.text for el in index_xml.findall('sm:sitemap/sm:loc', NS)]
    assert len(sub_locs) >= 6, f'Expected >=6 sub-sitemaps, got {sub_locs}'

    total_urls = 0
    seen_urls = set()
    sample_check = []
    for sub_loc in sub_locs:
        assert sub_loc.startswith(BASE_URL + '/'), sub_loc
        fn = sub_loc[len(BASE_URL) + 1:]
        sub_path = site_dir / fn
        assert sub_path.exists(), f'Missing sub-sitemap: {fn}'
        root = ET.parse(sub_path).getroot()
        locs = [el.text for el in root.findall('sm:url/sm:loc', NS)]
        assert 0 < len(locs) <= 50000, f'Invalid URL count in {fn}: {len(locs)}'
        for i, loc in enumerate(locs):
            assert loc.startswith(BASE_URL + '/'), loc
            assert loc not in seen_urls, f'Duplicate URL in sitemaps: {loc}'
            seen_urls.add(loc)
            rel_path = loc[len(BASE_URL):].lstrip('/')
            assert not re.match(r'^google[A-Za-z0-9_\-]+\.html$', rel_path), f'Verification file leaked to sitemap: {loc}'
            assert rel_path != '404.html', f'404 leaked to sitemap: {loc}'
            parts = [p for p in rel_path.split('/') if p]
            if len(parts) >= 3 and parts[0] in NON_EN_ZH_LANGS and parts[1] == 'words':
                raise AssertionError(f'Noindex non-EN/ZH word page leaked into sitemap: {loc}')
            target = site_dir / rel_path / 'index.html' if rel_path else site_dir / 'index.html'
            assert target.exists(), f'Sitemap URL target missing: {target}'
            if i < 5 or i % 500 == 0:
                sample_check.append(target)
        total_urls += len(locs)

    # 5. Deep-check representative generated pages (words, roots, lists, dirs)
    for key_rel in (
        'index.html', 'zh/index.html', 'about/index.html', 'zh/about/index.html',
        'word/education/index.html', 'zh/word/education/index.html',
        'word/abandon/index.html', 'zh/word/abandon/index.html',
        'word/march/index.html', 'zh/word/march/index.html',
        'root/duc/index.html', 'zh/root/duc/index.html',
        'roots/index.html', 'zh/roots/index.html',
        'lists/index.html', 'zh/lists/index.html',
        'lists/ielts/index.html', 'zh/lists/ielts/index.html',
        'words/a/index.html', 'zh/words/a/index.html',
    ):
        sample_check.append(site_dir / key_rel)

    for target in set(sample_check):
        check_page_seo(target, expect_noindex=False)
        # Verify hreflang targets exist
        txt = target.read_text(encoding='utf-8')
        for href in re.findall(r'<link rel="alternate" hreflang="[^"]+" href="([^"]+)"', txt):
            assert '//' not in href.replace('https://', ''), f'Double slash in hreflang: {href} ({target})'
            rel = href[len(BASE_URL):].lstrip('/')
            alt_file = site_dir / rel / 'index.html' if rel else site_dir / 'index.html'
            assert alt_file.exists(), f'Broken hreflang target {href} referenced from {target}'

    # 6. Check total size & max HTML page size
    total_bytes = 0
    total_files = 0
    max_html = (0, '')
    for f in site_dir.rglob('*'):
        if f.is_file():
            sz = f.stat().st_size
            total_bytes += sz
            total_files += 1
            if f.suffix == '.html' and sz > max_html[0]:
                max_html = (sz, '/' + f.relative_to(site_dir).as_posix())

    total_mb = total_bytes / (1024 * 1024)
    max_html_kb = max_html[0] / 1024
    assert total_mb < 900, f'_site size {total_mb:.1f} MB approaches GitHub Pages 1 GB limit!'
    assert max_html_kb < 300, f'Oversized HTML page {max_html[1]}: {max_html_kb:.1f} KB'

    # 7. Check Lingose brand present in EN/ZH homepage title and no outdated 6,099 in about
    for hp in (site_dir / 'index.html', site_dir / 'zh/index.html'):
        ht = hp.read_text(encoding='utf-8')
        assert 'Lingose' in re.search(r'<title>(.*?)</title>', ht).group(1), f'Missing Lingose in title: {hp}'
    for ap in (site_dir / 'about/index.html', site_dir / 'zh/about/index.html'):
        at = ap.read_text(encoding='utf-8')
        assert '6,099' not in at and '50335' in at.replace(',', ''), f'Outdated word count in {ap}'

    print(json.dumps({
        'passed': True,
        'editorial_pages_checked': editorial_checked,
        'noindex_pages_checked': noindex_checked,
        'sitemaps': len(sub_locs),
        'sitemap_total_urls': total_urls,
        'deep_checked_samples': len(set(sample_check)),
        'total_site_files': total_files,
        'total_site_mb': round(total_mb, 2),
        'largest_html_kb': round(max_html_kb, 1),
        'largest_html_path': max_html[1],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
