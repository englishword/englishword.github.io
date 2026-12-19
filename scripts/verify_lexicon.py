#!/usr/bin/env python3
"""Verify Search JSON and _data/lexicon.json against the installed Lingose package."""
from collections import Counter
import json
import lingose
from lingose_data import SITE, load_entries

LANGUAGES = ('en', 'zh', 'es', 'fr', 'de', 'vi', 'ru', 'ja', 'ko', 'ar')


def main():
    entries, metadata = load_entries()
    saved = json.loads((SITE / '_data/lexicon.json').read_text(encoding='utf-8'))
    assert saved == metadata, 'Source identity or count changed; run python scripts/generate_lexicon.py'
    source = {row['word']: row for row in entries}
    search = {}
    for lang, name in [('en', 'words.json'), ('zh', 'words_zh.json')]:
        data = json.loads((SITE / 'assets/data' / name).read_text(encoding='utf-8'))
        assert len(data) == len(source)
        assert Counter(row['word'] for row in data) == Counter(source.keys())
        for row in data:
            expected = source[row['word']]
            assert set(row) == {'word', 'ips', 'ism', 'ipsm', 'root_lemma', 'rank', 'meaning'}
            assert all(row[key] == expected[key] for key in row if key != 'meaning'), row['word']
            assert row['meaning'] == expected['meaning_' + lang], row['word']
        keys = [((r['root_lemma'] or r['word']).casefold(), r['rank'] is None,
                 r['rank'] or '', r['word'].casefold(), r['word']) for r in data]
        assert all(a <= b for a, b in zip(keys, keys[1:])), name
        search[lang] = data
    assert [r['word'] for r in search['en']] == [r['word'] for r in search['zh']]

    samples = {'run', 'running', 'ran', 'act', 'action', 'Dept.', 'Hippomenes'}
    for field in ('ips', 'ism', 'ipsm', 'root_lemma', 'rank', 'meaning_en', 'meaning_zh'):
        samples.update([r['word'] for r in entries if r[field] is None][:3])
    samples.update(r['word'] for r in entries[::500])
    for word in samples & source.keys():
        public = lingose.lookup(word)
        row = source[word]
        assert all(public[key] == row[key] for key in ('ips', 'ism', 'ipsm', 'root_lemma', 'rank')), word
        assert public['meaning'] == {'en': row['meaning_en'], 'zh': row['meaning_zh']}, word

    for lang in LANGUAGES:
        index = SITE / ('words.md' if lang == 'en' else lang + '/words.md')
        assert '{{ site.data.lexicon.count }}' in index.read_text(encoding='utf-8')
    print(json.dumps({
        'entries': len(source),
        'package_version': metadata['package_version'],
        'search_files': len(search),
        'public_api_checks': len(samples & source.keys()),
        'sorted': True,
        'all_source_fields_match': True,
    }, ensure_ascii=False))


if __name__ == '__main__':
    main()
