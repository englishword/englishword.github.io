#!/usr/bin/env python3
"""Generate Sitemap Index (/sitemap.xml) and sharded sub-sitemaps in _site/.

Splits sitemaps cleanly by content type so Google Search Console reports
indexing progress independently for core editorial pages, exam lists, root
families, A–Z directories, English words, and Chinese words.
"""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path

from lingose_data import SITE

BASE_URL = 'https://lingose.com'
MAX_PER_SITEMAP = 25000
LANG_CODES = ('zh', 'es', 'fr', 'de', 'vi', 'ru', 'ja', 'ko', 'ar')


def write_urlset(path: Path, urls, lastmod: str):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for u in urls:
        loc = html.escape(BASE_URL + u, quote=False)
        lines.append(f'<url><loc>{loc}</loc><lastmod>{lastmod}</lastmod></url>')
    lines.append('</urlset>\n')
    path.write_text('\n'.join(lines), encoding='utf-8')


def collect_core_urls(site_dir: Path, generated_set: set):
    urls = []
    for f in sorted(site_dir.rglob('index.html')):
        rel_dir = f.parent.relative_to(site_dir).as_posix()
        url_path = '/' if rel_dir == '.' else f'/{rel_dir}/'
        if url_path in generated_set:
            continue
        # Exclude temporary shells and 8-language noindex word directories
        if url_path.startswith('/_shells/'):
            continue
        parts = [p for p in url_path.split('/') if p]
        if len(parts) >= 3 and parts[0] in LANG_CODES and parts[0] != 'zh' and parts[1] == 'words':
            continue
        # Skip any file explicitly marked noindex
        head_chunk = f.read_bytes()[:4096].decode('utf-8', errors='ignore')
        if 'noindex' in head_chunk.lower():
            continue
        urls.append(url_path)
    return urls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site-dir', type=Path, default=SITE / '_site')
    args = parser.parse_args()
    site_dir = args.site_dir.resolve()
    manifest_path = site_dir / '.seo_manifest.json'
    if not manifest_path.exists():
        raise FileNotFoundError(f'Missing {manifest_path}. Run build_seo_lexicon.py first.')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))

    # Remove old generated sitemap-*.xml first
    for old in site_dir.glob('sitemap*.xml'):
        old.unlink()

    lastmod = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    generated_set = set(
        manifest['lists'] + manifest['roots_en'] + manifest['roots_zh']
        + manifest['words_en'] + manifest['words_zh'] + manifest['words_dir']
    )
    core_urls = collect_core_urls(site_dir, generated_set)

    sitemaps = []

    def add_sharded(prefix_name: str, urls):
        if not urls:
            return
        if len(urls) <= MAX_PER_SITEMAP:
            fn = f'{prefix_name}.xml'
            write_urlset(site_dir / fn, urls, lastmod)
            sitemaps.append((fn, len(urls)))
        else:
            for i in range(0, len(urls), MAX_PER_SITEMAP):
                idx = i // MAX_PER_SITEMAP + 1
                chunk = urls[i:i + MAX_PER_SITEMAP]
                fn = f'{prefix_name}-{idx}.xml'
                write_urlset(site_dir / fn, chunk, lastmod)
                sitemaps.append((fn, len(chunk)))

    add_sharded('sitemap-core', core_urls)
    add_sharded('sitemap-lists', manifest['lists'])
    add_sharded('sitemap-directory', manifest['words_dir'])
    add_sharded('sitemap-roots-en', manifest['roots_en'])
    add_sharded('sitemap-roots-zh', manifest['roots_zh'])
    add_sharded('sitemap-words-en', manifest['words_en'])
    add_sharded('sitemap-words-zh', manifest['words_zh'])

    # Write Sitemap Index (/sitemap.xml)
    idx_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for fn, _ in sitemaps:
        idx_lines.append(f'<sitemap><loc>{BASE_URL}/{fn}</loc><lastmod>{lastmod}</lastmod></sitemap>')
    idx_lines.append('</sitemapindex>\n')
    (site_dir / 'sitemap.xml').write_text('\n'.join(idx_lines), encoding='utf-8')

    # Clean up temporary manifest so it isn't deployed publicly
    manifest_path.unlink()

    total_urls = sum(c for _, c in sitemaps)
    print(f'Wrote sitemap.xml index with {len(sitemaps)} sub-sitemaps ({total_urls:,} URLs total):')
    for fn, cnt in sitemaps:
        print(f'  /{fn:28s} {cnt:6,d} URLs')


if __name__ == '__main__':
    main()
