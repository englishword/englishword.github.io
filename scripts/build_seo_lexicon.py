#!/usr/bin/env python3
"""Programmatic SEO static generator for Lingose (50,335-word lexicon).

Consumes the Jekyll-rendered site shells (_site/_shells/<lang>.html) and the
installed `lingose` SQLite runtime to generate directly into `_site/`:
  1. Individual word pages:  /word/<slug>/ & /zh/word/<slug>/
  2. Root-lemma pillar pages: /roots/, /root/<root>/ & /zh/roots/, /zh/root/<root>/
  3. Exam & level word lists: /lists/, /lists/<slug>/ & /zh/lists/, /zh/lists/<slug>/
  4. Paginated A–Z directories: /words/<a..z>/ & /zh/words/<a..z>/
     plus lightweight `noindex, follow` mirrors for the 8 non-EN/ZH languages.
  5. Manifest (_site/.seo_manifest.json) consumed by build_sitemaps.py.
"""
import argparse
from collections import defaultdict
import html
import json
import os
from pathlib import Path
import re
import shutil
import string
import time
import unicodedata

from lingose_data import SITE, load_full_lexicon, write_metadata
from lingose_to_json import write_data

BASE_URL = 'https://lingose.com'
LETTERS = list(string.ascii_lowercase)
NON_EN_ZH_LANGS = ('es', 'fr', 'de', 'vi', 'ru', 'ja', 'ko', 'ar')

# Curated 17 high-intent exam & proficiency word lists (in display order)
EXAM_LISTS = [
    dict(label='OXFORD_3000', slug='oxford-3000',
         en_name='Oxford 3000', zh_name='牛津 3000 核心词',
         en_desc='The 3,000 most important core English words selected by Oxford, with IPA phonetics, IPS inline pronunciation, and ISM morpheme breakdown.',
         zh_desc='牛津 3000 核心英语词汇表：附 IPA 国际音标、IPS 音形标注、ISM 词根词缀拆解与中文释义。'),
    dict(label='OXFORD_5000', slug='oxford-5000',
         en_name='Oxford 5000', zh_name='牛津 5000 进阶词',
         en_desc='Expanded Oxford 5000 upper-intermediate to advanced English vocabulary with IPA, IPS pronunciation marks, morphemes, and root families.',
         zh_desc='牛津 5000 进阶英语词汇表：面向中高阶学习者，含 IPA 音标、IPS 标注、ISM 词素划分与同根词。'),
    dict(label='IELTS', slug='ielts',
         en_name='IELTS Vocabulary', zh_name='雅思 IELTS 核心词汇',
         en_desc='Complete IELTS English vocabulary list annotated with IPA, IPS inline phonetic notation, ISM word-formation roots, and definitions.',
         zh_desc='雅思 IELTS 完整高频词汇表，提供 IPA 音标、IPS 音形标注、ISM 词根拆解与中文释义，助力雅思听说读写备考。'),
    dict(label='TOEFL', slug='toefl',
         en_name='TOEFL Vocabulary', zh_name='托福 TOEFL 核心词汇',
         en_desc='Comprehensive TOEFL academic English word list with IPA phonetics, IPS spelling-pronunciation marks, morpheme splits, and root families.',
         zh_desc='托福 TOEFL 学术核心词汇表，含 IPA 音标、IPS 音形标注、ISM 词根词缀拆分与中英释义。'),
    dict(label='CET4', slug='cet4',
         en_name='CET-4 Vocabulary', zh_name='大学英语四级 CET-4 词汇',
         en_desc='College English Test Band 4 (CET-4) vocabulary with IPA phonetics, IPS pronunciation cues, ISM morpheme breakdown, and bilingual meanings.',
         zh_desc='大学英语四级（CET-4）完整大纲词汇表：每个单词配 IPA 音标、IPS 音形标注、ISM 词根拆解与真题高频词族。'),
    dict(label='CET6', slug='cet6',
         en_name='CET-6 Vocabulary', zh_name='大学英语六级 CET-6 词汇',
         en_desc='College English Test Band 6 (CET-6) vocabulary with IPA, IPS inline pronunciation, ISM roots, and meanings.',
         zh_desc='大学英语六级（CET-6）完整词汇表：涵盖 IPA 音标、IPS 拼读标注、ISM 词根词缀与同根词串联记忆。'),
    dict(label='GRE', slug='gre',
         en_name='GRE Vocabulary', zh_name='GRE 核心高阶词汇',
         en_desc='High-level GRE verbal reasoning English word list organized with IPA, IPS pronunciation, Latin/Greek ISM roots, and word families.',
         zh_desc='GRE 考试核心高阶词汇表：通过 ISM 拉丁/希腊词根词缀拆解与 IPA/IPS 音形标注攻克难词记忆。'),
    dict(label='SAT', slug='sat',
         en_name='SAT Vocabulary', zh_name='SAT 核心词汇',
         en_desc='SAT college admissions English vocabulary with IPA phonetics, IPS inline notation, morpheme breakdowns, and root families.',
         zh_desc='SAT 学术能力考试核心英语词汇表，提供 IPA 音标、IPS 音形标注、ISM 词根拆解与中文释义。'),
    dict(label='GMAT', slug='gmat',
         en_name='GMAT Vocabulary', zh_name='GMAT 商科核心词汇',
         en_desc='GMAT graduate business English vocabulary annotated with IPA, IPS pronunciation rules, ISM morphemes, and meanings.',
         zh_desc='GMAT 商科研究生考试核心英语词汇表，含 IPA 音标、IPS 标注与 ISM 词根词缀剖析。'),
    dict(label='BEC', slug='bec',
         en_name='BEC Business English', zh_name='BEC 商务英语词汇',
         en_desc='Cambridge Business English Certificate (BEC) vocabulary list with IPA phonetics, IPS marks, morpheme splits, and definitions.',
         zh_desc='剑桥商务英语（BEC）核心词汇表，覆盖职场与商务高频词的 IPA 音标、IPS 标注与 ISM 词根拆解。'),
    dict(label='TEM-4', slug='tem-4',
         en_name='TEM-4 Vocabulary', zh_name='英语专业四级 TEM-4 词汇',
         en_desc='Test for English Majors Band 4 (TEM-4) lexicon with IPA phonetics, IPS inline marks, ISM morphemes, and root families.',
         zh_desc='高校英语专业四级（TEM-4）完整词汇表，提供 IPA 音标、IPS 拼读规则标注与 ISM 词根家族。'),
    dict(label='TEM-8', slug='tem-8',
         en_name='TEM-8 Vocabulary', zh_name='英语专业八级 TEM-8 词汇',
         en_desc='Test for English Majors Band 8 (TEM-8) advanced vocabulary list with IPA, IPS notation, ISM morpheme segmentation, and meanings.',
         zh_desc='高校英语专业八级（TEM-8）高阶词汇表，系统呈现 IPA 音标、IPS 标注与 ISM 词根构词结构。'),
    dict(label='COCA_20000', slug='coca-20000',
         en_name='COCA 20000 Frequency', zh_name='COCA 20000 高频词表',
         en_desc='High-frequency American English words from the COCA 20,000 corpus annotated with IPA, IPS pronunciation, ISM morphemes, and meanings.',
         zh_desc='美国当代英语语料库 COCA 20000 高频词汇表，按真实语料频率配合 IPA/IPS 音形标注与 ISM 词根体系高效学习。'),
    dict(label='Primary', slug='primary',
         en_name='Primary School English', zh_name='小学英语词汇',
         en_desc='Foundational primary school English vocabulary with IPA, IPS phonics marks, ISM morphemes, and beginner-friendly definitions.',
         zh_desc='小学阶段基础英语词汇表，用直观的 IPS 拼读标注与 IPA 音标打好自然拼读基础。'),
    dict(label='Junior', slug='junior',
         en_name='Junior High English', zh_name='初中英语词汇',
         en_desc='Junior high school English curriculum vocabulary with IPA, IPS pronunciation guides, ISM morpheme splits, and root families.',
         zh_desc='初中中考核心英语词汇表，结合 IPS 音形规则与 ISM 词根词缀建立系统词汇网。'),
    dict(label='Senior', slug='senior',
         en_name='Senior High English', zh_name='高中英语词汇',
         en_desc='Senior high school English vocabulary with IPA phonetics, IPS spelling-sound notation, ISM roots, and exam definitions.',
         zh_desc='高中高考大纲英语词汇表，附 IPA 音标、IPS 音形标注、ISM 词素拆解与同根词总结。'),
    dict(label='College', slug='college',
         en_name='College English', zh_name='大学通用英语词汇',
         en_desc='Comprehensive college-level English vocabulary with IPA, IPS inline marks, ISM morpheme breakdown, and root word families.',
         zh_desc='大学阶段通用核心英语词汇表，完整标注 IPA 音标、IPS 音形记法与 ISM 词根家族。'),
]
EXAM_BY_LABEL = {item['label']: item for item in EXAM_LISTS}

TIER_HOT_LABELS = {
    'OXFORD_3000', 'OXFORD_5000', 'CET4', 'CET6', 'CET4_CET6',
    'IELTS', 'Primary', 'Junior', 'Senior', 'College',
}
TIER_EXAM_LABELS = TIER_HOT_LABELS | {'TOEFL', 'GRE', 'SAT', 'GMAT', 'BEC'}
TIER_1_LABELS = TIER_EXAM_LABELS | {'TEM-4', 'TEM-8', 'COCA_20000'}

NON_EN_ZH_META = {
    'es': ('Palabras que empiezan por {U}', 'Palabra', 'Significado', '← Volver al índice de palabras', 'Buscar en las 50,335 palabras →'),
    'fr': ('Mots commençant par {U}', 'Mot', 'Sens', '← Retour à l’index des mots', 'Rechercher parmi 50 335 mots →'),
    'de': ('Wörter mit {U}', 'Wort', 'Bedeutung', '← Zurück zum Wortindex', 'Alle 50.335 Wörter durchsuchen →'),
    'vi': ('Từ bắt đầu bằng {U}', 'Từ', 'Nghĩa', '← Quay lại chỉ mục từ', 'Tìm kiếm trong 50.335 từ →'),
    'ru': ('Слова на букву {U}', 'Слово', 'Значение', '← Назад к индексу слов', 'Поиск по 50 335 словам →'),
    'ja': ('{U} で始まる単語', '単語', '意味', '← 単語インデックスに戻る', '50,335語から検索 →'),
    'ko': ('{U}(으)로 시작하는 단어', '단어', '뜻', '← 단어 인덱스로 돌아가기', '50,335개 단어 검색 →'),
    'ar': ('كلمات تبدأ بـ {U}', 'كلمة', 'المعنى', '← العودة إلى فهرس الكلمات', 'ابحث في 50,335 كلمة →'),
}

# Double-struck Unicode silent letters range (Mathematical Alphanumeric Symbols)
DOUBLE_STRUCK_MAP = {}
for idx, ch in enumerate(string.ascii_lowercase):
    DOUBLE_STRUCK_MAP[chr(0x1D552 + idx)] = ch
for idx, ch in enumerate(string.ascii_uppercase):
    # Note: C, H, N, P, Q, R, Z have BMP codepoints, others in 0x1D538..0x1D551
    cp = 0x1D538 + idx
    DOUBLE_STRUCK_MAP[chr(cp)] = ch
DOUBLE_STRUCK_MAP.update({'ℂ': 'C', 'ℍ': 'H', 'ℕ': 'N', 'ℙ': 'P', 'ℚ': 'Q', 'ℝ': 'R', 'ℤ': 'Z'})


WIN_RESERVED = {'con', 'prn', 'aux', 'nul'} | {f'com{i}' for i in range(1, 10)} | {f'lpt{i}' for i in range(1, 10)}


def slugify(text: str) -> str:
    norm = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode('ascii')
    s = re.sub(r'[^a-z0-9\-]+', '-', norm.lower()).strip('-')
    return f'{s}-word' if s in WIN_RESERVED else s


def root_slug(root: str) -> str:
    return f'{root}-root' if root in WIN_RESERVED else root


def first_letter(word: str) -> str:
    norm = unicodedata.normalize('NFKD', word or '').encode('ascii', 'ignore').decode('ascii').lower()
    for ch in norm:
        if 'a' <= ch <= 'z':
            return ch
    return 'a'


def esc(s) -> str:
    return html.escape(s or '', quote=True)


def split_meaning_lines(m: str):
    if not m:
        return []
    return [line.strip() for line in m.replace('\r\n', '\n').replace('\r', '\n').split('\n') if line.strip()]


def short_meaning(m: str, max_len: int = 110) -> str:
    lines = split_meaning_lines(m)
    if not lines:
        return ''
    text = '; '.join(lines)
    if len(text) <= max_len:
        return text
    return text[:max_len - 1].rstrip() + '…'


def explain_ips_marks(ips: str, lang: str):
    """Deterministically extract & explain every IPS diacritic and silent letter in `ips`."""
    if not ips:
        return []
    seen = set()
    items = []
    # Walk grapheme clusters (base + combining marks)
    i = 0
    n = len(ips)
    while i < n:
        ch = ips[i]
        if ch in DOUBLE_STRUCK_MAP:
            base = DOUBLE_STRUCK_MAP[ch]
            key = ('silent', ch)
            if key not in seen:
                seen.add(key)
                if lang == 'zh':
                    items.append((ch, f'双线体不发音字母（原字母 “{base}” 在此词中静音）'))
                else:
                    items.append((ch, f'Silent letter (double-struck “{base}” is not pronounced)'))
            i += 1
            continue

        # Collect following combining marks
        cluster = ch
        i += 1
        while i < n and unicodedata.combining(ips[i]):
            cluster += ips[i]
            i += 1

        nfd = unicodedata.normalize('NFD', cluster)
        if len(nfd) < 2:
            continue
        base = nfd[0]
        marks = set(nfd[1:])
        bl = base.lower()
        is_vowel = bl in 'aeiouy'
        key = ('mark', cluster)
        if key in seen:
            continue

        desc = None
        if '\u0304' in marks:  # macron: open / letter sound
            open_map = {'a': '/eɪ/', 'e': '/iː/', 'i': '/aɪ/', 'o': '/əʊ/', 'u': '/juː/', 'y': '/aɪ/'}
            snd = open_map.get(bl, '')
            if lang == 'zh':
                desc = f'开音符（─）：字母 {bl} 读其字母本音 {snd}'.strip()
            else:
                desc = f'Open-sound macron (─): “{bl}” takes its long letter sound {snd}'.strip()
        elif '\u030A' in marks:  # ring: schwa
            if lang == 'zh':
                desc = f'弱音符（○）：非重读弱化为央元音 /ə/'
            else:
                desc = 'Weak-sound ring (○): unstressed schwa /ə/'
        elif '\u0307' in marks:  # dot above
            if is_vowel:
                if lang == 'zh':
                    desc = f'轻音符（⦁）：字母 {bl} 读短轻音 /ɪ/'
                else:
                    desc = f'Light-sound dot (⦁): vowel “{bl}” pronounced /ɪ/'
            else:
                cons_map_en = {'s': '/z/', 't': 'voiced /ð/ (in th)', 'c': '/ʃ/ (in ch)', 'd': 'second consonant sound', 'x': '/gz/'}
                cons_map_zh = {'s': '读浊辅音 /z/', 't': '在 th 中读浊音 /ð/', 'c': '在 ch 中读 /ʃ/', 'd': '读辅音次常用音', 'x': '读 /gz/'}
                if lang == 'zh':
                    desc = f'辅音次音符（⦁）：{bl} {cons_map_zh.get(bl, "读第二常用辅音")}'
                else:
                    desc = f'Consonant dot (⦁): “{bl}” takes {cons_map_en.get(bl, "its secondary sound")}'
        elif '\u0302' in marks:  # circumflex: /ʌ/
            if lang == 'zh':
                desc = f'折音符（˄）：字母 {bl} 读短元音 /ʌ/'
            else:
                desc = f'Caret mark (˄): “{bl}” pronounced /ʌ/'
        elif '\u0303' in marks:  # tilde: long / third sound
            tilde_map = {'a': '/ɔː/', 'i': '/iː/', 'o': '/uː/', 's': '/ʒ/'}
            snd = tilde_map.get(bl, '')
            if lang == 'zh':
                desc = f'长音/三音符（∼）：{bl} 读 {snd or "长音变体"}'
            else:
                desc = f'Tilde mark (∼): “{bl}” pronounced {snd or "long variant"}'
        elif '\u0300' in marks:  # grave: changed sound
            grave_map = {'a': '/ɑː/', 'e': '/e/', 'o': '/aʊ/ (in ou/ow)', 'u': '/ʊ/'}
            snd = grave_map.get(bl, '')
            if lang == 'zh':
                desc = f'变音符（∖）：{bl} 读变音 {snd}'.strip()
            else:
                desc = f'Changed-sound mark (∖): “{bl}” shifts to {snd or "variant vowel"}'.strip()

        if desc:
            seen.add(key)
            items.append((cluster, desc))
    return items


class ShellTemplate:
    """Pre-split Jekyll shell for O(1) page assembly without repeated string scans."""
    MARKERS = ('<!--SEO_HEAD-->', '<!--SEO_BODY_CLASS-->', '<!--SEO_MAIN-->', '<!--SEO_JSONLD-->')

    def __init__(self, html_text: str):
        compact = re.sub(r'>\s+<', '><', html_text.strip())
        parts = []
        rest = compact
        for marker in self.MARKERS:
            idx = rest.find(marker)
            if idx == -1:
                raise ValueError(f'Missing marker {marker} in shell template')
            parts.append(rest[:idx])
            rest = rest[idx + len(marker):]
        parts.append(rest)
        self.parts = parts

    def render(self, head: str, body_class: str, main: str, jsonld: str) -> str:
        p = self.parts
        return ''.join((p[0], head, p[1], body_class, p[2], main, p[3], jsonld, p[4]))


def write_html(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')


def build_head(title: str, desc: str, canonical: str, lang: str,
               og_type: str = 'website', hreflang_pairs=None, robots: str = None) -> str:
    og_locale = 'zh_CN' if lang == 'zh' else 'en_US'
    t = esc(title)
    d = esc(desc)
    c = esc(canonical)
    chunks = [
        f'<title>{t}</title>',
        f'<link rel="canonical" href="{c}">',
        f'<meta name="description" content="{d}">',
        f'<meta property="og:title" content="{t}">',
        f'<meta property="og:type" content="{og_type}">',
        f'<meta property="og:url" content="{c}">',
        f'<meta property="og:description" content="{d}">',
        f'<meta property="og:locale" content="{og_locale}">',
    ]
    if robots:
        chunks.append(f'<meta name="robots" content="{esc(robots)}">')
    if hreflang_pairs:
        for code, url in hreflang_pairs:
            chunks.append(f'<link rel="alternate" hreflang="{code}" href="{esc(url)}">')
    return ''.join(chunks)


def jsonld_tag(obj) -> str:
    # Escape </script> defensively
    raw = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return f'<script type="application/ld+json">{raw}</script>'


def breadcrumb_html(items) -> str:
    parts = []
    last = len(items) - 1
    for i, (label, href) in enumerate(items):
        if i:
            parts.append('<span aria-hidden="true">/</span>')
        if href and i != last:
            parts.append(f'<a href="{href}">{esc(label)}</a>')
        else:
            parts.append(f'<span>{esc(label)}</span>')
    return '<nav class="seo-breadcrumb" aria-label="Breadcrumb">' + ''.join(parts) + '</nav>'


def breadcrumb_ld(items):
    return {
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': i + 1, 'name': label, 'item': BASE_URL + href}
            for i, (label, href) in enumerate(items)
        ],
    }


def az_nav_html(base_path: str, active: str = None, available=None) -> str:
    avail = set(available) if available is not None else set(LETTERS)
    links = []
    for c in LETTERS:
        u = c.upper()
        if c == active:
            links.append(f'<strong>{u}</strong>')
        elif c in avail:
            links.append(f'<a href="{base_path}{c}/">{u}</a>')
    return '<nav class="az-nav" aria-label="A-Z">' + ' '.join(links) + '</nav>'


def pager_html(base_path: str, current: int, total: int) -> str:
    if total <= 1:
        return ''
    parts = ['<nav class="pager-nav" aria-label="Pagination">']
    def page_url(p):
        return base_path if p == 1 else f'{base_path}{p}/'
    if current > 1:
        parts.append(f'<a href="{page_url(current - 1)}">‹</a>')
    window = sorted({1, total, *(range(max(1, current - 2), min(total, current + 2) + 1))})
    prev = 0
    for p in window:
        if prev and p > prev + 1:
            parts.append('<span>…</span>')
        if p == current:
            parts.append(f'<strong>{p}</strong>')
        else:
            parts.append(f'<a href="{page_url(p)}">{p}</a>')
        prev = p
    if current < total:
        parts.append(f'<a href="{page_url(current + 1)}">›</a>')
    parts.append('</nav>')
    return ''.join(parts)


def word_priority_score(group, entry_labels, frequencies):
    """Lower tuple = higher priority for sitemap ordering and preview sorting."""
    best_freq = 999999
    labels = set()
    for e in group:
        f = frequencies.get(e['word'].lower())
        if f is not None and f < best_freq:
            best_freq = f
        labels.update(entry_labels.get(e['sort_position'], ()))
    tier = 3
    if labels & TIER_HOT_LABELS or best_freq <= 5000:
        tier = 0
    elif labels & TIER_EXAM_LABELS:
        tier = 1
    elif labels & TIER_1_LABELS or best_freq < 999999:
        tier = 2
    return (tier, best_freq, group[0]['word'].lower())


def select_word_slugs(groups, entry_labels, frequencies, tier: str):
    selected = []
    for slug, grp in groups.items():
        has_meaning = any(e['meaning_en'] or e['meaning_zh'] for e in grp)
        if not has_meaning:
            continue
        if tier == 'all':
            selected.append(slug)
            continue
        labels = set()
        best_freq = 999999
        for e in grp:
            labels.update(entry_labels.get(e['sort_position'], ()))
            f = frequencies.get(e['word'].lower())
            if f is not None and f < best_freq:
                best_freq = f
        if tier == 'hot' and ((labels & TIER_HOT_LABELS) or best_freq <= 5000):
            selected.append(slug)
        elif tier == 'exam' and ((labels & TIER_EXAM_LABELS) or best_freq <= 5000):
            selected.append(slug)
        elif tier == 'tier1' and ((labels & TIER_1_LABELS) or best_freq < 999999):
            selected.append(slug)
    selected.sort(key=lambda s: word_priority_score(groups[s], entry_labels, frequencies))
    return selected


def pick_primary(grp):
    """Pick the primary canonical entry from a slug group (prefer lowercase & meaning_en)."""
    def key(e):
        return (
            0 if (e['meaning_en'] and e['meaning_zh']) else (1 if (e['meaning_en'] or e['meaning_zh']) else 2),
            0 if e['word'].islower() else 1,
            e['word'],
        )
    return min(grp, key=key)


def main():
    t0 = time.time()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site-dir', type=Path, default=SITE / '_site')
    parser.add_argument('--word-tier', choices=('hot', 'exam', 'tier1', 'all'), default='all')
    parser.add_argument('--refresh-json', action='store_true',
                        help='Also refresh source assets/data/words*.json and _data/lexicon.json')
    args = parser.parse_args()
    site_dir = args.site_dir.resolve()

    entries, entry_labels, frequencies, metadata = load_full_lexicon()
    if args.refresh_json:
        projected = [{k: row[k] for k in
                      ('word', 'ips', 'ism', 'ipsm', 'root_lemma', 'rank', 'meaning_en', 'meaning_zh')}
                     for row in entries]
        write_data(projected)
        write_metadata(metadata)
        # Keep built _site/assets/data synchronized too
        for fn in ('words.json', 'words_zh.json'):
            src = SITE / 'assets/data' / fn
            dst = site_dir / 'assets/data' / fn
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    # Load Jekyll-rendered shells
    shells_dir = site_dir / '_shells'
    shells = {}
    for code in ('en', 'zh') + NON_EN_ZH_LANGS:
        sp = shells_dir / f'{code}.html'
        if not sp.exists():
            raise FileNotFoundError(f'Missing Jekyll shell: {sp}. Run `bundle exec jekyll build` first.')
        shells[code] = ShellTemplate(sp.read_text(encoding='utf-8'))

    # Group entries by canonical slug & by root_lemma
    slug_groups = defaultdict(list)
    root_entries = defaultdict(list)
    exam_entries = defaultdict(list)
    for row in entries:
        sl = slugify(row['word'])
        if not sl:
            continue
        slug_groups[sl].append(row)
        rl = (row['root_lemma'] or '').strip().lower()
        if rl:
            root_entries[rl].append(row)
        for lbl in entry_labels.get(row['sort_position'], ()):
            if lbl in EXAM_BY_LABEL:
                exam_entries[lbl].append(row)

    # Multi-word roots (>= 2 words) become pillar pages
    indexed_roots = sorted(r for r, rows in root_entries.items() if len(rows) >= 2)
    indexed_roots_set = set(indexed_roots)

    # Selected word slugs for standalone pages (priority ordered)
    selected_slugs = select_word_slugs(slug_groups, entry_labels, frequencies, args.word_tier)
    selected_slugs_set = set(selected_slugs)
    alpha_slugs = sorted(selected_slugs)
    alpha_index = {s: i for i, s in enumerate(alpha_slugs)}

    manifest = {
        'word_tier': args.word_tier,
        'lexicon_count': len(entries),
        'lexicon_version': metadata['package_version'],
        'lists': [],
        'roots_en': [],
        'roots_zh': [],
        'words_en': [],
        'words_zh': [],
        'words_dir': [],
    }

    def render_table_rows(rows, lang: str, show_root: bool = False):
        prefix = '/zh' if lang == 'zh' else ''
        mcol = 'meaning_zh' if lang == 'zh' else 'meaning_en'
        out = []
        for r in rows:
            sl = slugify(r['word'])
            w_html = esc(r['word'])
            if sl in selected_slugs_set:
                w_html = f'<a href="{prefix}/word/{sl}/">{w_html}</a>'
            ipa_val = f'/{esc(r["ipa"])}/' if r['ipa'] else ''
            m_raw = r[mcol] or r['meaning_en'] or r['meaning_zh'] or ''
            m_html = '<br>'.join(esc(line) for line in split_meaning_lines(m_raw))
            if show_root:
                rl = (r['root_lemma'] or '').strip().lower()
                if rl in indexed_roots_set:
                    r_html = f'<a href="{prefix}/root/{root_slug(rl)}/">{esc(rl)}</a>'
                else:
                    r_html = esc(rl)
                out.append(
                    f'<tr><td>{w_html}</td><td>{ipa_val}</td><td>{esc(r["ips"])}</td>'
                    f'<td>{esc(r["ism"])}</td><td>{r_html}</td><td>{m_html}</td></tr>'
                )
            else:
                out.append(
                    f'<tr><td>{w_html}</td><td>{ipa_val}</td><td>{esc(r["ips"])}</td>'
                    f'<td>{esc(r["ism"])}</td><td>{esc(r["ipsm"])}</td><td>{m_html}</td></tr>'
                )
        return ''.join(out)

    # =========================================================================
    # 1. EXAM & LEVEL VOCABULARY LISTS (/lists/ & /zh/lists/)
    # =========================================================================
    for lang in ('en', 'zh'):
        prefix = '/zh' if lang == 'zh' else ''
        shell = shells[lang]
        # /lists/ overview index
        cards = []
        for ex in EXAM_LISTS:
            cnt = len(exam_entries[ex['label']])
            nm = ex['zh_name'] if lang == 'zh' else ex['en_name']
            ds = ex['zh_desc'] if lang == 'zh' else ex['en_desc']
            cnt_txt = f'{cnt:,} 个单词' if lang == 'zh' else f'{cnt:,} words'
            cards.append(
                f'<a class="list-card" href="{prefix}/lists/{ex["slug"]}/">'
                f'<div class="list-card-title">{esc(nm)}</div>'
                f'<div class="list-card-meta">{cnt_txt}</div>'
                f'<p style="margin:.45rem 0 0;font-size:.88rem;color:#5c5a5a">{esc(ds[:95])}</p></a>'
            )
        if lang == 'zh':
            title = '英语考试与分级词汇表大全（17 套核心词表）| Lingose'
            h1 = '英语考试与分级词汇表大全'
            desc = '精选 17 套权威英语考试与分级词表（牛津 3000/5000、雅思、托福、四六级、GRE、SAT、GMAT、专四专八、COCA 20000），附 IPA 音标、IPS 标注与词根拆解。'
            bc = [('Lingose', '/zh/'), ('考试词表', '/zh/lists/')]
            intro = '每套词表均支持按字母浏览与高频词根聚合，所有词条直达单词音形意详情页。'
        else:
            title = 'English Exam & Core Vocabulary Lists (17 Lists) | Lingose'
            h1 = 'English Exam & Core Vocabulary Lists'
            desc = 'Browse 17 curated English vocabulary lists (Oxford 3000/5000, IELTS, TOEFL, CET-4/6, GRE, SAT, GMAT, COCA 20000) with IPA, IPS pronunciation, and ISM morphemes.'
            bc = [('Lingose', '/'), ('Exam Lists', '/lists/')]
            intro = 'Explore 17 structured exam and proficiency word lists with IPA phonetics, IPS inline pronunciation, ISM morpheme breakdowns, and root-family links.'

        url_path = f'{prefix}/lists/'
        hrefs = [('en', f'{BASE_URL}/lists/'), ('zh', f'{BASE_URL}/zh/lists/'), ('x-default', f'{BASE_URL}/lists/')]
        head = build_head(title, desc, BASE_URL + url_path, lang, 'website', hrefs)
        main_html = (
            f'<div class="container pb-6 pt-6 pt-md-10 pb-md-10"><div class="row"><div class="col-12">'
            f'{breadcrumb_html(bc)}<h1 class="title">{esc(h1)}</h1><p>{esc(intro)}</p>'
            f'<div class="list-cards-grid">{"".join(cards)}</div></div></div></div>'
        )
        ld = jsonld_tag({'@context': 'https://schema.org', '@graph': [
            {'@type': 'CollectionPage', 'name': h1, 'url': BASE_URL + url_path, 'description': desc, 'inLanguage': lang},
            breadcrumb_ld(bc),
        ]})
        write_html(site_dir / url_path.lstrip('/') / 'index.html', shell.render(head, 'page-lists', main_html, ld))
        manifest['lists'].append(url_path)

        # Individual exam list overview + non-empty A-Z subpages
        for ex in EXAM_LISTS:
            rows = sorted(exam_entries[ex['label']], key=lambda r: (r['word'].lower(), r['word']))
            by_let = defaultdict(list)
            root_counts = defaultdict(int)
            for r in rows:
                by_let[first_letter(r['word'])].append(r)
                rl = (r['root_lemma'] or '').strip().lower()
                if rl in indexed_roots_set:
                    root_counts[rl] += 1
            avail_letters = sorted(by_let.keys())
            top_roots = sorted(root_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:30]
            # Preview top 40 highest-frequency words
            preview_rows = sorted(rows, key=lambda r: (frequencies.get(r['word'].lower(), 999999), r['word'].lower()))[:40]
            nm = ex['zh_name'] if lang == 'zh' else ex['en_name']
            ds = ex['zh_desc'] if lang == 'zh' else ex['en_desc']
            ex_base = f'{prefix}/lists/{ex["slug"]}/'
            if lang == 'zh':
                ov_title = f'{nm}（{len(rows):,} 词）— 音标、IPS 标注与词根拆解 | Lingose'
                bc = [('Lingose', '/zh/'), ('考试词表', '/zh/lists/'), (nm, ex_base)]
                th = ('单词', 'IPA', 'IPS', 'ISM', '词根', '释义')
                sec_az = '按字母 A–Z 浏览'
                sec_roots = '本词表高频核心词根 Top 30'
                sec_prev = '高频代表词汇预览'
                summary = f'共收录 <strong>{len(rows):,}</strong> 个英语单词，涵盖 {len(root_counts):,} 个词根家族。'
            else:
                ov_title = f'{nm} ({len(rows):,} Words) — IPA, IPS Pronunciation & Roots | Lingose'
                bc = [('Lingose', '/'), ('Exam Lists', '/lists/'), (nm, ex_base)]
                th = ('Word', 'IPA', 'IPS', 'ISM', 'Root', 'Meaning')
                sec_az = 'Browse A–Z'
                sec_roots = 'Top 30 Word Roots in This List'
                sec_prev = 'High-Frequency Sample Words'
                summary = f'Covers <strong>{len(rows):,}</strong> English words across {len(root_counts):,} root-lemma families.'

            hrefs = [
                ('en', f'{BASE_URL}/lists/{ex["slug"]}/'),
                ('zh', f'{BASE_URL}/zh/lists/{ex["slug"]}/'),
                ('x-default', f'{BASE_URL}/lists/{ex["slug"]}/'),
            ]
            head = build_head(ov_title, ds, BASE_URL + ex_base, lang, 'website', hrefs)
            root_chips = ''.join(
                f'<a href="{prefix}/root/{root_slug(r)}/">{esc(r)} ({c})</a>' for r, c in top_roots
            )
            thead = ''.join(f'<th>{h}</th>' for h in th)
            main_html = (
                f'<div class="container pb-6 pt-6 pt-md-10 pb-md-10"><div class="row"><div class="col-12">'
                f'{breadcrumb_html(bc)}<h1 class="title">{esc(nm)}</h1>'
                f'<p>{esc(ds)}</p><p>{summary}</p>'
                f'<div class="word-section"><h2>{sec_az}</h2>{az_nav_html(ex_base, None, avail_letters)}</div>'
                f'<div class="word-section"><h2>{sec_roots}</h2><div class="hub-chip-list">{root_chips}</div></div>'
                f'<div class="word-section"><h2>{sec_prev}</h2>'
                f'<div class="word-table-scroll"><table class="seo-table"><thead><tr>{thead}</tr></thead>'
                f'<tbody>{render_table_rows(preview_rows, lang, show_root=True)}</tbody></table></div></div>'
                f'</div></div></div>'
            )
            ld = jsonld_tag({'@context': 'https://schema.org', '@graph': [
                {'@type': 'CollectionPage', 'name': nm, 'url': BASE_URL + ex_base, 'description': ds, 'inLanguage': lang},
                breadcrumb_ld(bc),
            ]})
            write_html(site_dir / ex_base.lstrip('/') / 'index.html', shell.render(head, 'page-list-detail', main_html, ld))
            manifest['lists'].append(ex_base)

            # A-Z subpages for this exam list (paginate at 400 rows to stay well under 150KB)
            LIST_PAGE_SIZE = 400
            for c in avail_letters:
                lrows = by_let[c]
                U = c.upper()
                total_p = max(1, (len(lrows) + LIST_PAGE_SIZE - 1) // LIST_PAGE_SIZE)
                l_base = f'{ex_base}{c}/'
                for pno in range(1, total_p + 1):
                    chunk = lrows[(pno - 1) * LIST_PAGE_SIZE: pno * LIST_PAGE_SIZE]
                    p_url = l_base if pno == 1 else f'{l_base}{pno}/'
                    p_sfx_en = '' if pno == 1 else f' (Page {pno})'
                    p_sfx_zh = '' if pno == 1 else f'（第 {pno} 页）'
                    if lang == 'zh':
                        lt = f'{nm} — {U} 开头单词{p_sfx_zh}（共 {len(lrows)} 词）| Lingose'
                        lh1 = f'{nm}：{U} 开头单词{p_sfx_zh}'
                        ldesc = f'{nm}中 {U} 开头的 {len(lrows)} 个英语单词，含 IPA 音标、IPS 音形标注、ISM 词素拆解与中文释义。'
                        lbc = [('Lingose', '/zh/'), ('考试词表', '/zh/lists/'), (nm, ex_base), (U, p_url)]
                        back_txt = f'← 返回{nm}总览'
                    else:
                        lt = f'{nm}: Words Starting with {U}{p_sfx_en} ({len(lrows)} Words) | Lingose'
                        lh1 = f'{nm} — Letter {U}{p_sfx_en}'
                        ldesc = f'{len(lrows)} {nm} English words starting with {U}, with IPA phonetics, IPS inline pronunciation, ISM morphemes, and meanings.'
                        lbc = [('Lingose', '/'), ('Exam Lists', '/lists/'), (nm, ex_base), (U, p_url)]
                        back_txt = f'← Back to {nm}'
                    en_alt = f'{BASE_URL}/lists/{ex["slug"]}/{c}/' + ('' if pno == 1 else f'{pno}/')
                    zh_alt = f'{BASE_URL}/zh/lists/{ex["slug"]}/{c}/' + ('' if pno == 1 else f'{pno}/')
                    hrefs = [('en', en_alt), ('zh', zh_alt), ('x-default', en_alt)]
                    head = build_head(lt, ldesc, BASE_URL + p_url, lang, 'website', hrefs)
                    pgr = pager_html(l_base, pno, total_p)
                    main_html = (
                        f'<div class="container pb-6 pt-6 pt-md-10 pb-md-10"><div class="row"><div class="col-12">'
                        f'{breadcrumb_html(lbc)}<h1 class="title">{esc(lh1)}</h1>'
                        f'{az_nav_html(ex_base, c, avail_letters)}{pgr}'
                        f'<div class="word-table-scroll"><table class="seo-table"><thead><tr>{thead}</tr></thead>'
                        f'<tbody>{render_table_rows(chunk, lang, show_root=True)}</tbody></table></div>'
                        f'{pgr}<p><a href="{ex_base}">{esc(back_txt)}</a></p></div></div></div>'
                    )
                    ld = jsonld_tag({'@context': 'https://schema.org', '@graph': [
                        {'@type': 'CollectionPage', 'name': lh1, 'url': BASE_URL + p_url, 'description': ldesc, 'inLanguage': lang},
                        breadcrumb_ld(lbc),
                    ]})
                    write_html(site_dir / p_url.lstrip('/') / 'index.html', shell.render(head, 'page-list-letter', main_html, ld))
                    manifest['lists'].append(p_url)

    print(f'[{time.time() - t0:.1f}s] Built exam lists: {len(manifest["lists"])} pages')

    # =========================================================================
    # 2. ROOT-LEMMA WORD FAMILY PILLAR PAGES (/roots/, /root/<r>/ & /zh/...)
    # =========================================================================
    roots_by_letter = defaultdict(list)
    for r in indexed_roots:
        roots_by_letter[first_letter(r)].append(r)
    top_50_roots = sorted(indexed_roots, key=lambda r: (-len(root_entries[r]), r))[:60]

    for lang in ('en', 'zh'):
        prefix = '/zh' if lang == 'zh' else ''
        shell = shells[lang]
        r_index_url = f'{prefix}/roots/'
        if lang == 'zh':
            ititle = f'英语词根家族大全（{len(indexed_roots):,} 组同根词族）| Lingose'
            ih1 = f'英语词根家族大全（{len(indexed_roots):,} 组）'
            idesc = f'系统整理 {len(indexed_roots):,} 个英语多词同根词族（覆盖 46,227 词），按字母 A–Z 与高频词根探索同源词的 IPA 音标、IPS 标注与 ISM 构词规律。'
            ibc = [('Lingose', '/zh/'), ('词根家族', r_index_url)]
            sec_top = '最大词根家族 Top 60'
            sec_az = '按字母 A–Z 浏览全部词根'
        else:
            ititle = f'English Word Root Families A–Z ({len(indexed_roots):,} Roots) | Lingose'
            ih1 = f'English Word Root Families ({len(indexed_roots):,})'
            idesc = f'Explore {len(indexed_roots):,} English root-lemma word families covering 46,227 words, complete with IPA phonetics, IPS pronunciation, and ISM morpheme splits.'
            ibc = [('Lingose', '/'), ('Root Families', r_index_url)]
            sec_top = 'Top 60 Largest Root Families'
            sec_az = 'Browse All Root Families A–Z'

        top_chips = ''.join(
            f'<a href="{prefix}/root/{root_slug(r)}/">{esc(r)} ({len(root_entries[r])})</a>' for r in top_50_roots
        )
        hrefs = [('en', f'{BASE_URL}/roots/'), ('zh', f'{BASE_URL}/zh/roots/'), ('x-default', f'{BASE_URL}/roots/')]
        head = build_head(ititle, idesc, BASE_URL + r_index_url, lang, 'website', hrefs)
        main_html = (
            f'<div class="container pb-6 pt-6 pt-md-10 pb-md-10"><div class="row"><div class="col-12">'
            f'{breadcrumb_html(ibc)}<h1 class="title">{esc(ih1)}</h1><p>{esc(idesc)}</p>'
            f'<div class="word-section"><h2>{sec_az}</h2>{az_nav_html(r_index_url, None, roots_by_letter.keys())}</div>'
            f'<div class="word-section"><h2>{sec_top}</h2><div class="hub-chip-list">{top_chips}</div></div>'
            f'</div></div></div>'
        )
        ld = jsonld_tag({'@context': 'https://schema.org', '@graph': [
            {'@type': 'CollectionPage', 'name': ih1, 'url': BASE_URL + r_index_url, 'description': idesc, 'inLanguage': lang},
            breadcrumb_ld(ibc),
        ]})
        write_html(site_dir / r_index_url.lstrip('/') / 'index.html', shell.render(head, 'page-roots-index', main_html, ld))
        manifest[f'roots_{lang}'].append(r_index_url)

        # /roots/<letter>/ index pages
        for c in LETTERS:
            rlist = roots_by_letter.get(c, [])
            if not rlist:
                continue
            U = c.upper()
            rl_url = f'{r_index_url}{c}/'
            rows_html = []
            for r in rlist:
                members = root_entries[r]
                sample = ', '.join(m['word'] for m in members[:6])
                rows_html.append(
                    f'<tr><td><a href="{prefix}/root/{root_slug(r)}/">{esc(r)}</a></td>'
                    f'<td>{len(members)}</td><td>{esc(sample)}</td></tr>'
                )
            if lang == 'zh':
                lt = f'{U} 开头英语词根家族（{len(rlist)} 组）| Lingose'
                lh1 = f'{U} 开头的英语词根（{len(rlist)} 组）'
                ldesc = f'浏览 {len(rlist)} 组以字母 {U} 开头的英语核心词根家族及代表同根词。'
                lbc = [('Lingose', '/zh/'), ('词根家族', r_index_url), (U, rl_url)]
                th = '<tr><th>词根</th><th>词数</th><th>代表同根词</th></tr>'
            else:
                lt = f'English Word Roots Starting with {U} ({len(rlist)} Families) | Lingose'
                lh1 = f'Word Roots Starting with {U} ({len(rlist)})'
                ldesc = f'Browse {len(rlist)} English root-lemma word families starting with {U}, with family sizes and representative derivative words.'
                lbc = [('Lingose', '/'), ('Root Families', r_index_url), (U, rl_url)]
                th = '<tr><th>Root</th><th>Words</th><th>Sample Family Members</th></tr>'
            hrefs = [('en', f'{BASE_URL}/roots/{c}/'), ('zh', f'{BASE_URL}/zh/roots/{c}/'), ('x-default', f'{BASE_URL}/roots/{c}/')]
            head = build_head(lt, ldesc, BASE_URL + rl_url, lang, 'website', hrefs)
            main_html = (
                f'<div class="container pb-6 pt-6 pt-md-10 pb-md-10"><div class="row"><div class="col-12">'
                f'{breadcrumb_html(lbc)}<h1 class="title">{esc(lh1)}</h1>'
                f'{az_nav_html(r_index_url, c, roots_by_letter.keys())}'
                f'<div class="word-table-scroll"><table class="seo-table"><thead>{th}</thead>'
                f'<tbody>{"".join(rows_html)}</tbody></table></div></div></div></div>'
            )
            ld = jsonld_tag({'@context': 'https://schema.org', '@graph': [
                {'@type': 'CollectionPage', 'name': lh1, 'url': BASE_URL + rl_url, 'description': ldesc, 'inLanguage': lang},
                breadcrumb_ld(lbc),
            ]})
            write_html(site_dir / rl_url.lstrip('/') / 'index.html', shell.render(head, 'page-roots-letter', main_html, ld))
            manifest[f'roots_{lang}'].append(rl_url)

        # Individual /root/<r>/ pillar pages (5,524 per lang)
        th_root = ('单词', 'IPA', 'IPS', 'ISM', 'IPSM', '释义') if lang == 'zh' else ('Word', 'IPA', 'IPS', 'ISM', 'IPSM', 'Meaning')
        thead_root = ''.join(f'<th>{h}</th>' for h in th_root)
        n_roots = len(indexed_roots)
        for idx, r in enumerate(indexed_roots):
            members = root_entries[r]
            c = first_letter(r)
            U = c.upper()
            r_url = f'{prefix}/root/{root_slug(r)}/'
            sample_words = ', '.join(m['word'] for m in members[:5])
            ex_set = []
            seen_ex = set()
            for m in members:
                for lbl in entry_labels.get(m['sort_position'], ()):
                    if lbl in EXAM_BY_LABEL and lbl not in seen_ex:
                        seen_ex.add(lbl)
                        ex_set.append(EXAM_BY_LABEL[lbl])
            ex_badges = ''.join(
                f'<a class="word-badge" href="{prefix}/lists/{ex["slug"]}/">'
                f'{esc(ex["zh_name"] if lang == "zh" else ex["en_name"])}</a>'
                for ex in ex_set[:10]
            )
            if lang == 'zh':
                rt = f'词根 “{r}” 同根词大全（{len(members)} 个英语单词）— 音标、词素拆解与释义 | Lingose'
                rh1 = f'词根 “{r}” 同根词家族（{len(members)} 词）'
                rdesc = f'词根 {r} 衍生的全部 {len(members)} 个英语同根词（如 {sample_words}），逐词展示 IPA 音标、IPS 音形标注、ISM 词素划分与中文释义。'
                rbc = [('Lingose', '/zh/'), ('词根家族', '/zh/roots/'), (U, f'/zh/roots/{c}/'), (r, r_url)]
                switch_html = f'<a class="word-lang-switch" href="/root/{root_slug(r)}/">English →</a>'
                prev_lbl = '← 上一个词根：'
                next_lbl = '下一个词根：'
            else:
                rt = f'Root “{r}” Word Family ({len(members)} English Words) — IPA, IPS & Morphemes | Lingose'
                rh1 = f'Root “{r}” Word Family ({len(members)} Words)'
                rdesc = f'All {len(members)} English words in the “{r}” root-lemma family (including {sample_words}) with IPA phonetics, IPS pronunciation, ISM morpheme breakdown, and meanings.'
                rbc = [('Lingose', '/'), ('Root Families', '/roots/'), (U, f'/roots/{c}/'), (r, r_url)]
                switch_html = f'<a class="word-lang-switch" href="/zh/root/{root_slug(r)}/">中文词族 →</a>'
                prev_lbl = '← Prev root: '
                next_lbl = 'Next root: '

            nav_links = []
            if idx > 0:
                pr = indexed_roots[idx - 1]
                nav_links.append(f'<a href="{prefix}/root/{root_slug(pr)}/">{prev_lbl}{esc(pr)}</a>')
            if idx + 1 < n_roots:
                nr = indexed_roots[idx + 1]
                nav_links.append(f'<a href="{prefix}/root/{root_slug(nr)}/">{next_lbl}{esc(nr)} →</a>')
            nav_html = '<nav class="pager-nav">' + ' '.join(nav_links) + '</nav>'

            hrefs = [('en', f'{BASE_URL}/root/{root_slug(r)}/'), ('zh', f'{BASE_URL}/zh/root/{root_slug(r)}/'), ('x-default', f'{BASE_URL}/root/{root_slug(r)}/')]
            head = build_head(rt, rdesc, BASE_URL + r_url, lang, 'article', hrefs)
            main_html = (
                f'<div class="container pb-6 pt-6 pt-md-10 pb-md-10"><div class="row"><div class="col-12">'
                f'{breadcrumb_html(rbc)}'
                f'<div class="word-header-row"><h1 class="title">{esc(rh1)}</h1>{switch_html}</div>'
                f'<p>{esc(rdesc)}</p>'
                + (f'<div class="word-badges">{ex_badges}</div>' if ex_badges else '')
                + f'<div class="word-table-scroll"><table class="seo-table"><thead><tr>{thead_root}</tr></thead>'
                f'<tbody>{render_table_rows(members, lang, show_root=False)}</tbody></table></div>'
                f'{nav_html}</div></div></div>'
            )
            ld = jsonld_tag({'@context': 'https://schema.org', '@graph': [
                {'@type': 'CollectionPage', 'name': rh1, 'url': BASE_URL + r_url, 'description': rdesc, 'inLanguage': lang,
                 'isPartOf': {'@type': 'WebSite', '@id': 'https://lingose.com/#website'}},
                breadcrumb_ld(rbc),
            ]})
            write_html(site_dir / r_url.lstrip('/') / 'index.html', shell.render(head, 'page-root-family', main_html, ld))
            manifest[f'roots_{lang}'].append(r_url)

    print(f'[{time.time() - t0:.1f}s] Built root families: {len(manifest["roots_en"])} EN + {len(manifest["roots_zh"])} ZH')

    # =========================================================================
    # 3. INDIVIDUAL WORD PAGES (/word/<slug>/ & /zh/word/<slug>/)
    # =========================================================================
    n_alpha = len(alpha_slugs)
    for lang in ('en', 'zh'):
        prefix = '/zh' if lang == 'zh' else ''
        shell = shells[lang]
        is_zh = (lang == 'zh')
        fam_th = ('单词', 'IPA', 'IPS', 'ISM', 'IPSM', '释义') if is_zh else ('Word', 'IPA', 'IPS', 'ISM', 'IPSM', 'Meaning')
        fam_thead = ''.join(f'<th>{h}</th>' for h in fam_th)
        manifest_key = f'words_{lang}'

        for sl in selected_slugs:
            grp = slug_groups[sl]
            p = pick_primary(grp)
            word = p['word']
            ipa = p['ipa'] or ''
            ips = p['ips'] or ''
            ism = p['ism'] or ''
            ipsm = p['ipsm'] or ''
            rl = (p['root_lemma'] or '').strip().lower()
            c = first_letter(word)
            U = c.upper()
            w_url = f'{prefix}/word/{sl}/'

            # Aggregate exam labels and best frequency across group variants
            ex_seen = set()
            ex_list = []
            best_freq = None
            for e in grp:
                f = frequencies.get(e['word'].lower())
                if f is not None and (best_freq is None or f < best_freq):
                    best_freq = f
                for lbl in entry_labels.get(e['sort_position'], ()):
                    if lbl in EXAM_BY_LABEL and lbl not in ex_seen:
                        ex_seen.add(lbl)
                        ex_list.append(EXAM_BY_LABEL[lbl])

            # Definitions
            en_lines = split_meaning_lines(p['meaning_en'] or '')
            zh_lines = split_meaning_lines(p['meaning_zh'] or '')
            # Fallback from sibling variant if primary lacked one language
            if not en_lines:
                for e in grp:
                    if e['meaning_en']:
                        en_lines = split_meaning_lines(e['meaning_en'])
                        break
            if not zh_lines:
                for e in grp:
                    if e['meaning_zh']:
                        zh_lines = split_meaning_lines(e['meaning_zh'])
                        break

            # Root family members
            family = root_entries.get(rl, []) if rl else []
            fam_count = len(family)
            has_root_page = rl in indexed_roots_set

            # Build SEO title & description
            ex_names_short = ', '.join((e['zh_name'] if is_zh else e['en_name']) for e in ex_list[:3])
            if is_zh:
                root_tag = f'（词根 {rl}）' if rl else ''
                title = f'{word} 怎么记：词根词缀、音标发音与同根词{root_tag} | Lingose'
                h1 = f'{word} — 音标、词根与词义'
                m_sum = short_meaning('\n'.join(zh_lines or en_lines), 54)
                desc_parts = [f'{word} 音形意：']
                if ipa:
                    desc_parts.append(f'/{ipa}/，')
                if ips:
                    desc_parts.append(f'IPS {ips}，')
                if ism:
                    desc_parts.append(f'词素 {ism}，')
                if m_sum:
                    desc_parts.append(f'{m_sum}。')
                if has_root_page:
                    desc_parts.append(f'词根 {rl}({fam_count}词)。')
                if ex_names_short:
                    desc_parts.append(f'{ex_names_short}。')
                desc = ''.join(desc_parts)[:160]
                bc = [('Lingose', '/zh/'), ('词库', '/zh/words/'), (U, f'/zh/words/{c}/')]
                if has_root_page:
                    bc.append((f'词根 {rl}', f'/zh/root/{root_slug(rl)}/'))
                bc.append((word, w_url))
                switch_html = f'<a class="word-lang-switch" href="/word/{sl}/">English →</a>'
            else:
                title = f'{word} — Pronunciation (IPA/IPS), Morphemes & Root Family | Lingose'
                h1 = f'{word} — Pronunciation, Morphemes & Meaning'
                m_sum = short_meaning('\n'.join(en_lines or zh_lines), 56)
                desc_parts = [f'{word}']
                if ipa:
                    desc_parts.append(f' /{ipa}/')
                if ips or ism:
                    inner = ', '.join(x for x in (f'IPS: {ips}' if ips else '', f'ISM: {ism}' if ism else '') if x)
                    desc_parts.append(f' ({inner})')
                if m_sum:
                    desc_parts.append(f': {m_sum}')
                if has_root_page:
                    desc_parts.append(f' Root "{rl}" ({fam_count} words).')
                elif ex_names_short:
                    desc_parts.append(f' {ex_names_short}.')
                desc_text = ''.join(desc_parts)
                if desc_text and desc_text[-1] not in '.…':
                    desc_text += '.'
                desc = desc_text[:160]
                bc = [('Lingose', '/'), ('Words', '/words/'), (U, f'/words/{c}/')]
                if has_root_page:
                    bc.append((f'Root: {rl}', f'/root/{root_slug(rl)}/'))
                bc.append((word, w_url))
                switch_html = f'<a class="word-lang-switch" href="/zh/word/{sl}/">中文释义 →</a>'

            # 4-pillar IPSM hero grid
            ism_val = esc(ism) if ism else '—'
            if has_root_page and ism:
                ism_val = f'{esc(ism)} <small>(<a href="{prefix}/root/{root_slug(rl)}/">{esc(rl)}</a>)</small>'
            hero_html = (
                '<div class="word-hero-grid">'
                f'<div class="wm"><b>IPA</b><span>{("/" + esc(ipa) + "/") if ipa else "—"}</span></div>'
                f'<div class="wm"><b>IPS</b><span>{esc(ips) if ips else "—"}</span></div>'
                f'<div class="wm"><b>ISM</b><span>{ism_val}</span></div>'
                f'<div class="wm"><b>IPSM</b><span>{esc(ipsm) if ipsm else "—"}</span></div>'
                '</div>'
            )

            # Badges (frequency + exam lists)
            badges = []
            if best_freq is not None:
                flbl = f'高频词频排名 #{best_freq:,}' if is_zh else f'Frequency Rank #{best_freq:,}'
                badges.append(f'<span class="word-badge word-badge-freq">{flbl}</span>')
            for ex in ex_list:
                badges.append(
                    f'<a class="word-badge" href="{prefix}/lists/{ex["slug"]}/">'
                    f'{esc(ex["zh_name"] if is_zh else ex["en_name"])}</a>'
                )
            badges_html = f'<div class="word-badges">{"".join(badges)}</div>' if badges else ''

            # Meanings section
            if is_zh:
                m_items = ''.join(f'<li>{esc(line)}</li>' for line in (zh_lines or en_lines))
                sec_meaning = f'<section class="word-section"><h2>中文释义</h2><ul class="meaning-list">{m_items}</ul>'
                if en_lines and zh_lines:
                    en_items = ''.join(f'<li>{esc(line)}</li>' for line in en_lines)
                    sec_meaning += f'<details class="w-det"><summary>查看英文原版释义</summary><ul class="meaning-list">{en_items}</ul></details>'
                sec_meaning += '</section>'
            else:
                m_items = ''.join(f'<li>{esc(line)}</li>' for line in (en_lines or zh_lines))
                sec_meaning = f'<section class="word-section"><h2>Meaning &amp; Definition</h2><ul class="meaning-list">{m_items}</ul></section>'

            # Variants table (only for the ~106 merged capitalization/punctuation collisions)
            variants_html = ''
            if len(grp) > 1:
                v_title = '拼写与大小写变体' if is_zh else 'Capitalization & Spelling Variants'
                variants_html = (
                    f'<div class="word-section"><h2>{v_title}</h2>'
                    f'<div class="word-table-scroll"><table class="seo-table"><thead><tr>{fam_thead}</tr></thead>'
                    f'<tbody>{render_table_rows(grp, lang, show_root=False)}</tbody></table></div></div>'
                )

            # Deterministic IPS pronunciation & ISM morpheme explainer
            marks = explain_ips_marks(ips, lang)
            morphemes = [seg for seg in ism.split('-') if seg] if ism else []
            expl_parts = []
            if len(morphemes) >= 2:
                joined_m = ' + '.join(f'<strong>{esc(seg)}</strong>' for seg in morphemes)
                if is_zh:
                    expl_parts.append(
                        f'<p><strong>ISM 构词拆解：</strong>{esc(word)} 可划分为 {len(morphemes)} 个词素（{joined_m}）'
                        + (f'，核心词根为 <a href="/zh/root/{root_slug(rl)}/"><strong>{esc(rl)}</strong></a>。' if has_root_page else '。')
                        + '</p>'
                    )
                else:
                    expl_parts.append(
                        f'<p><strong>Morpheme structure (ISM):</strong> {esc(word)} breaks into {len(morphemes)} morphemes ({joined_m})'
                        + (f', anchored on root <a href="/root/{root_slug(rl)}/"><strong>{esc(rl)}</strong></a>.' if has_root_page else '.')
                        + '</p>'
                    )
            elif has_root_page:
                if is_zh:
                    expl_parts.append(f'<p><strong>词根归属：</strong>核心词根为 <a href="/zh/root/{root_slug(rl)}/"><strong>{esc(rl)}</strong></a>（共 {fam_count} 个同根词）。</p>')
                else:
                    expl_parts.append(f'<p><strong>Root family:</strong> belongs to root <a href="/root/{root_slug(rl)}/"><strong>{esc(rl)}</strong></a> ({fam_count} words).</p>')
            if marks:
                mlis = ''.join(f'<li><span class="mark-glyph">{esc(g)}</span> {esc(d)}</li>' for g, d in marks)
                expl_parts.append(f'<ul class="ips-mark-list">{mlis}</ul>')
            if is_zh:
                expl_parts.append('<p class="w-note">查看 <a href="/zh/ipa-ips/">IPA 与 IPS 对照表</a> · <a href="/zh/documents/04-ips-notation/">IPS 极简教程</a></p>')
            else:
                expl_parts.append('<p class="w-note">See <a href="/ipa-ips/">IPA &amp; IPS table</a> · <a href="/documents/04-ips-notation/">IPS tutorial</a></p>')
            expl_title = 'IPS 发音规则与 ISM 构词解析' if is_zh else 'Pronunciation Marks &amp; Morpheme Breakdown'
            sec_expl = f'<section class="word-section"><h2>{expl_title}</h2>{"".join(expl_parts)}</section>'

            # Word family section (top 10 frequency-prioritized sibling chips + link to full root page)
            sec_family = ''
            if fam_count >= 2:
                siblings = [m for m in family if slugify(m['word']) != sl]
                siblings.sort(key=lambda m: (
                    0 if slugify(m['word']) in selected_slugs_set else 1,
                    frequencies.get(m['word'].lower(), 999999),
                    m['word'].lower(),
                ))
                chips = []
                seen_sib_sl = set()
                for m in siblings:
                    msl = slugify(m['word'])
                    if msl in seen_sib_sl:
                        continue
                    seen_sib_sl.add(msl)
                    ips_sub = f' <small>{esc(m["ips"])}</small>' if m['ips'] else ''
                    if msl in selected_slugs_set:
                        chips.append(f'<a href="{prefix}/word/{msl}/">{esc(m["word"])}{ips_sub}</a>')
                    else:
                        chips.append(f'<span class="hub-chip">{esc(m["word"])}{ips_sub}</span>')
                    if len(chips) >= 10:
                        break
                if is_zh:
                    ftitle = f'词根 “{rl}” 高频同根词（共 {fam_count} 词）'
                    fbtn = f'查看词根 “{rl}” 全部 {fam_count} 个同根词详表 →'
                else:
                    ftitle = f'Word Family: Root “{rl}” ({fam_count} Words)'
                    fbtn = f'View all {fam_count} words in root “{rl}” →'
                sec_family = (
                    f'<section class="word-section"><h2>{esc(ftitle)}</h2>'
                    f'<div class="hub-chip-list">{"".join(chips)}</div>'
                    f'<p class="w-more"><a href="{prefix}/root/{root_slug(rl)}/">{esc(fbtn)}</a></p></section>'
                )

            # Prev / Next alphabetical links
            ai = alpha_index[sl]
            pn = []
            if ai > 0:
                psl = alpha_slugs[ai - 1]
                pn.append(f'<a href="{prefix}/word/{psl}/">← {esc(pick_primary(slug_groups[psl])["word"])}</a>')
            if ai + 1 < n_alpha:
                nsl = alpha_slugs[ai + 1]
                pn.append(f'<a href="{prefix}/word/{nsl}/">{esc(pick_primary(slug_groups[nsl])["word"])} →</a>')
            pn_html = '<nav class="pager-nav">' + ' '.join(pn) + '</nav>'

            cta_html = (
                '<div class="word-cta-box">'
                + ('<p><strong>在任意英文网页自动显示 IPSM 标注：</strong>安装 Lingose 浏览器插件或在线搜索全部 50,335 词。</p>'
                   '<a class="button button-primary" href="/zh/search/">搜索更多单词</a>'
                   if is_zh else
                   '<p><strong>Read any webpage with inline IPSM notation:</strong> try the Lingose browser extension or search 50,335 words.</p>'
                   '<a class="button button-primary" href="/search/">Search Lexicon</a>')
                + '</div>'
            )

            hrefs = [('en', f'{BASE_URL}/word/{sl}/'), ('zh', f'{BASE_URL}/zh/word/{sl}/'), ('x-default', f'{BASE_URL}/word/{sl}/')]
            head = build_head(title, desc, BASE_URL + w_url, lang, 'article', hrefs)
            main_html = (
                f'<main class="container w-main w-narrow">'
                f'{breadcrumb_html(bc)}'
                f'<div class="word-header-row"><h1 class="title">{esc(h1)}</h1>{switch_html}</div>'
                f'{hero_html}{badges_html}{sec_meaning}{variants_html}{sec_expl}{sec_family}{pn_html}{cta_html}'
                f'</main>'
            )
            ld = jsonld_tag({'@context': 'https://schema.org', '@graph': [
                {
                    '@type': 'DefinedTerm',
                    'name': word,
                    'description': short_meaning('\n'.join((zh_lines or en_lines) if is_zh else (en_lines or zh_lines)), 180),
                    'url': BASE_URL + w_url,
                    'inLanguage': lang,
                    'inDefinedTermSet': {'@type': 'DefinedTermSet', '@id': f'{BASE_URL}{prefix}/words/'},
                },
                breadcrumb_ld(bc),
            ]})
            write_html(site_dir / w_url.lstrip('/') / 'index.html', shell.render(head, 'page-word-detail', main_html, ld))
            manifest[manifest_key].append(w_url)

    print(f'[{time.time() - t0:.1f}s] Built word pages: {len(manifest["words_en"])} EN + {len(manifest["words_zh"])} ZH')

    # =========================================================================
    # 4. PAGINATED A–Z DIRECTORIES (EN & ZH indexed; 8 other langs noindex)
    # =========================================================================
    words_by_letter = defaultdict(list)
    for row in entries:
        words_by_letter[first_letter(row['word'])].append(row)
    for c in LETTERS:
        words_by_letter[c].sort(key=lambda r: (r['word'].lower(), r['word']))

    DIR_PAGE_SIZE = 250
    for lang in ('en', 'zh'):
        prefix = '/zh' if lang == 'zh' else ''
        shell = shells[lang]
        is_zh = (lang == 'zh')
        th = ('单词', 'IPA', 'IPS', 'ISM', '词根', '释义') if is_zh else ('Word', 'IPA', 'IPS', 'ISM', 'Root', 'Meaning')
        thead = ''.join(f'<th>{h}</th>' for h in th)
        for c in LETTERS:
            lrows = words_by_letter[c]
            U = c.upper()
            total_p = max(1, (len(lrows) + DIR_PAGE_SIZE - 1) // DIR_PAGE_SIZE)
            l_base = f'{prefix}/words/{c}/'
            for pno in range(1, total_p + 1):
                chunk = lrows[(pno - 1) * DIR_PAGE_SIZE: pno * DIR_PAGE_SIZE]
                p_url = l_base if pno == 1 else f'{l_base}{pno}/'
                p_sfx_en = '' if pno == 1 else f' — Page {pno}'
                p_sfx_zh = '' if pno == 1 else f'（第 {pno} 页）'
                if is_zh:
                    title = f'{U} 开头的英语单词{p_sfx_zh}（共 {len(lrows):,} 词）| Lingose'
                    h1 = f'{U} 开头的英语单词{p_sfx_zh}'
                    desc = f'按字母浏览 {len(lrows):,} 个 {U} 开头的英语单词（第 {pno}/{total_p} 页），含 IPA 音标、IPS 音形标注、ISM 词素划分与中文释义。'
                    bc = [('Lingose', '/zh/'), ('词库 A–Z', '/zh/words/'), (U, p_url)]
                    back_txt = '← 返回词库索引'
                else:
                    title = f'English Words Starting with {U}{p_sfx_en} ({len(lrows):,} Words) | Lingose'
                    h1 = f'Words Starting with {U}{p_sfx_en}'
                    desc = f'Browse {len(lrows):,} English words starting with {U} (page {pno} of {total_p}) with IPA phonetics, IPS pronunciation, ISM morphemes, and meanings.'
                    bc = [('Lingose', '/'), ('Words A–Z', '/words/'), (U, p_url)]
                    back_txt = '← Back to word index'
                en_alt = f'{BASE_URL}/words/{c}/' + ('' if pno == 1 else f'{pno}/')
                zh_alt = f'{BASE_URL}/zh/words/{c}/' + ('' if pno == 1 else f'{pno}/')
                hrefs = [('en', en_alt), ('zh', zh_alt), ('x-default', en_alt)]
                head = build_head(title, desc, BASE_URL + p_url, lang, 'website', hrefs)
                pgr = pager_html(l_base, pno, total_p)
                main_html = (
                    f'<div class="container pb-6 pt-6 pt-md-10 pb-md-10"><div class="row"><div class="col-12">'
                    f'{breadcrumb_html(bc)}<h1 class="title">{esc(h1)}</h1>'
                    f'{az_nav_html(f"{prefix}/words/", c)}{pgr}'
                    f'<div class="word-table-scroll"><table class="seo-table"><thead><tr>{thead}</tr></thead>'
                    f'<tbody>{render_table_rows(chunk, lang, show_root=True)}</tbody></table></div>'
                    f'{pgr}<p><a href="{prefix}/words/">{esc(back_txt)}</a></p></div></div></div>'
                )
                ld = jsonld_tag({'@context': 'https://schema.org', '@graph': [
                    {'@type': 'CollectionPage', 'name': h1, 'url': BASE_URL + p_url, 'description': desc, 'inLanguage': lang},
                    breadcrumb_ld(bc),
                ]})
                write_html(site_dir / p_url.lstrip('/') / 'index.html', shell.render(head, 'page-word-directory', main_html, ld))
                manifest['words_dir'].append(p_url)

    # Lightweight `noindex, follow` mirrors for the 8 non-EN/ZH languages (zero 404s, zero duplicate bloat)
    for lang in NON_EN_ZH_LANGS:
        shell = shells[lang]
        t_tpl, col_w, col_m, back_lbl, search_cta = NON_EN_ZH_META[lang]
        thead = f'<th>{esc(col_w)}</th><th>IPA</th><th>IPS</th><th>ISM</th><th>Root</th><th>{esc(col_m)}</th>'
        for c in LETTERS:
            lrows = words_by_letter[c]
            U = c.upper()
            # Top 100 core words starting with U, linking directly to canonical /word/<slug>/
            preview = sorted(lrows, key=lambda r: (frequencies.get(r['word'].lower(), 999999), r['word'].lower()))[:100]
            p_url = f'/{lang}/words/{c}/'
            h1 = t_tpl.format(U=U)
            title = f'{h1} | Lingose'
            desc = f'{h1} ({len(lrows):,} English words with IPA, IPS pronunciation and ISM morphemes).'
            head = build_head(title, desc, f'{BASE_URL}/words/{c}/', 'en', 'website', None, robots='noindex, follow')
            main_html = (
                f'<div class="container pb-6 pt-6 pt-md-10 pb-md-10"><div class="row"><div class="col-12">'
                f'<h1 class="title">{esc(h1)}</h1>'
                f'{az_nav_html(f"/{lang}/words/", c)}'
                f'<p><a class="button button-primary" href="/{lang}/search/">{esc(search_cta)}</a> '
                f'<a style="margin-left:.75rem" href="/words/{c}/">English full list ({len(lrows):,}) →</a></p>'
                f'<div class="word-table-scroll"><table class="seo-table"><thead><tr>{thead}</tr></thead>'
                f'<tbody>{render_table_rows(preview, "en", show_root=True)}</tbody></table></div>'
                f'<p style="margin-top:1rem"><a href="/{lang}/words/">{esc(back_lbl)}</a></p>'
                f'</div></div></div>'
            )
            write_html(site_dir / p_url.lstrip('/') / 'index.html', shell.render(head, 'page-word-directory', main_html, ''))

    # Clean up temporary Jekyll shells so they are never published
    if shells_dir.exists():
        shutil.rmtree(shells_dir)

    manifest_path = site_dir / '.seo_manifest.json'
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
    total_gen = (
        len(manifest['lists']) + len(manifest['roots_en']) + len(manifest['roots_zh'])
        + len(manifest['words_en']) + len(manifest['words_zh']) + len(manifest['words_dir'])
        + len(NON_EN_ZH_LANGS) * len(LETTERS)
    )
    print(f'[{time.time() - t0:.1f}s] Done! Generated {total_gen:,} lexicon HTML pages (tier={args.word_tier}).')


if __name__ == '__main__':
    main()
