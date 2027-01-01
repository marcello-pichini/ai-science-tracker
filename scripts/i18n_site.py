#!/usr/bin/env python3
"""Static language editions for the editorial pages.

English files at the site root stay canonical. This module writes /it/, /de/,
/fr/ and /es/ from those files and from i18n/messages/<lang>.json. Discovery
summaries are an optional overlay in i18n/discoveries/<lang>.json; a missing
summary stays in English. Titles, paper names and source links are never
translated.

    python3 scripts/i18n_site.py            # refresh locale pages
    python3 scripts/i18n_site.py --check    # fail if a catalog key is missing
    python3 scripts/i18n_site.py --sync-en  # add newly found English keys
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

from site_paths import site_root

ROOT = Path(__file__).resolve().parents[1]
BASE = 'https://aisciencetracker.org/'
MESSAGES = ROOT / 'i18n' / 'messages'
DOSSIER_MESSAGES = ROOT / 'i18n' / 'dossiers.json'
DISCOVERIES = ROOT / 'i18n' / 'discoveries'
KEEP_PATH = ROOT / 'i18n' / 'keep-english.txt'

LOCALES = ('it', 'de', 'fr', 'es', 'zh')
# Thousands separator per locale, as Intl writes it (fr-FR uses a narrow no-break space).
THOUSANDS = {'it': '.', 'de': '.', 'es': '.', 'fr': '\u202f', 'zh': ','}
# CLDR minimum grouping digits 2: Intl leaves four-digit numbers ungrouped in these languages ("5560", "12.345").
MIN_GROUPING_2 = {'it', 'es'}
# Short month names as Intl writes them for {day: numeric, month: short, year: numeric}; German adds a dot after the day.
MONTHS = {
    'it': ('gen', 'feb', 'mar', 'apr', 'mag', 'giu', 'lug', 'ago', 'set', 'ott', 'nov', 'dic'),
    'de': ('Jan.', 'Feb.', 'März', 'Apr.', 'Mai', 'Juni', 'Juli', 'Aug.', 'Sept.', 'Okt.', 'Nov.', 'Dez.'),
    'fr': ('janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'),
    'es': ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sept', 'oct', 'nov', 'dic'),
    'zh': tuple(f'{m}月' for m in range(1, 13)),
}
STATIC_DATE = re.compile(r'<time datetime="(\d{4})-(\d\d)-(\d\d)">\d{1,2} [A-Za-z]{3,4} \d{4}</time>')
LOCALE_META = {
    'en': {'html': 'en', 'og': 'en_GB', 'intl': 'en-GB', 'label': 'EN', 'name': 'English', 'nav': 'Language'},
    'it': {'html': 'it', 'og': 'it_IT', 'intl': 'it-IT', 'label': 'IT', 'name': 'Italiano', 'nav': 'Lingua'},
    'de': {'html': 'de', 'og': 'de_DE', 'intl': 'de-DE', 'label': 'DE', 'name': 'Deutsch', 'nav': 'Sprache'},
    'fr': {'html': 'fr', 'og': 'fr_FR', 'intl': 'fr-FR', 'label': 'FR', 'name': 'Français', 'nav': 'Langue'},
    'es': {'html': 'es', 'og': 'es_ES', 'intl': 'es-ES', 'label': 'ES', 'name': 'Español', 'nav': 'Idioma'},
    # Simplified Chinese edition: the script subtag keeps Traditional-script readers (zh-TW, zh-HK) off it.
    'zh': {'html': 'zh-Hans', 'og': 'zh_CN', 'intl': 'zh-CN', 'label': '中文', 'name': '简体中文', 'nav': '语言'},
}

# Shared language routes embedded in the existing site chrome.
SHARED_PAGES = (
    'index.html', 'models.html', 'security.html', 'dossiers.html', 'methodology.html',
    'guide.html', 'search.html', 'dataset.html', 'contributors.html', 'contact.html',
    'model-progress.html', 'profile.html', 'alphafold-dossier.html', 'antibiotic-dossier.html',
    '404.html',
)
# Q&A page and its short answer dossiers: translated like dossiers, without the figure-and-cases layout.
ANSWER_PAGES = (
    'ai-science-questions.html', 'ai-cancer-dossier.html', 'ai-medical-imaging-dossier.html',
    'ai-diabetes-dossier.html', 'ai-vaccines-dossier.html', 'ai-nuclear-fusion-dossier.html',
    'ai-climate-dossier.html',
)
NEW_DOSSIER_PAGES = (
    'materials-dossier.html', 'mathematics-dossier.html', 'seismology-dossier.html',
    'astronomy-dossier.html', 'floods-dossier.html', 'vulnerabilities-dossier.html',
    'model-releases-dossier.html', 'open-problems-dossier.html', 'math-attack-dossier.html',
    *ANSWER_PAGES,
)
# Standalone pages carry their own language route, so adding one does not rewrite every page's chrome.
CVE_DISCLOSURE_ARTICLE = 'cve-disclosure-2026.html'
STANDALONE_PAGES = ('featured.html', 'manifesto.html', CVE_DISCLOSURE_ARTICLE)
OWN_ROUTE_PAGES = NEW_DOSSIER_PAGES + STANDALONE_PAGES
PAGES = SHARED_PAGES + OWN_ROUTE_PAGES
# The public English package redirects these retired localized dossier editions.
# Keep their last translated files intact while the English editions evolve.
FROZEN_DOSSIER_TRANSLATIONS = frozenset({
    'ai-medical-imaging-dossier.html', 'ai-nuclear-fusion-dossier.html',
    'model-releases-dossier.html', 'open-problems-dossier.html', 'vulnerabilities-dossier.html',
})
TRANSLATED_SOURCE_PAGES = tuple(page for page in PAGES if page not in FROZEN_DOSSIER_TRANSLATIONS)
SITEMAP_PAGES = tuple(page for page in PAGES if page != '404.html')
EDITORIAL_PAGES = (
    'privacy.html', 'terms.html',
    'articles.html', 'forecast-verification.html', 'article-reading-ai-science-evidence.html',
    'quarterly-report-2026-q3.html', 'about.html', 'reports.html',
    'report-medicine-biology-evidence.html', 'report-catalog-publication-trends.html',
    'annual-report-2025.html', 'report-weekly-2026-12-05.html', 'daily-report.html',
    'ai-crop-monitoring-dossier.html', 'ai-wildlife-monitoring-dossier.html', 'ai-clean-energy-dossier.html',
    'ai-autonomous-materials-labs-dossier.html', 'ai-cultural-heritage-dossier.html',
)
SITE_FOOTER = re.compile(r'<footer class="footer">.*?</footer>', re.S)

ASSET_PREFIXES = ('assets/', 'data/', 'share/', 'profiles/', 'api/', 'og/', 'docs/', 'schema/')
# insights.html and open-problems.html are generated in English only, so language editions link to the root copy.
ASSET_FILES = {'styles.css', 'feed.xml', 'sitemap.xml', 'llms.txt', 'llms-full.txt', 'robots.txt', 'insights.html', 'open-problems.html', 'research-problems.html', *EDITORIAL_PAGES}
SKIP_TAGS = {'script', 'style'}
# A grouped number such as 5,560 is one {n}; lookup() regroups it for the locale. Digits glued to letters (NG1, DN1) stay literal.
NUMBER = re.compile(r'(?<![\dA-Za-z])(?<!\d,)(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?')
KEEP_LINE = re.compile(
    r'^(?:AI Science Tracker|CC BY(?:[-\w.]*)?(?: \d+(?:\.\d+)?)?|https?://\S+|10\.\d{4,9}/\S+)$'
)
TR_CALL = re.compile(r'''(?:\btr|\brich(?:Links?)?|\bthis\.t|\bAST_t)\(\s*(['"])(.*?)\1''', re.S)

DETECT_FN = r'''
globalThis.astCleanPath = function (path) {
  path = path || '/';
  if (path === '/index.html') return '/';
  var home = path.match(/^\/(it|de|fr|es|zh)\/index\.html$/);
  if (home) return '/' + home[1] + '/';
  return path;
};
globalThis.astResolveLanguage = function (input) {
  // Navigation follows the requested URL for every visitor. Language links are explicit.
  var raw = input.path || '/';
  var path = astCleanPath(raw);
  return path === raw ? null : path + (input.search || '') + (input.hash || '');
};
globalThis.astEquivalent = function (lang, path, search, hash, pages) {
  search = search || '';
  hash = hash || '';
  pages = pages || [];
  var prefixed = String(path || '/').match(/^\/(it|de|fr|es|zh)(?=\/|$)/);
  var rest = prefixed ? path.slice(prefixed[0].length) : (path || '/');
  if (rest === '' || rest === '/' || rest === '/index.html') rest = '/';
  var prefix = lang === 'en' ? '' : '/' + lang;
  if (rest === '/') return prefix + '/' + search + hash;
  var file = rest.split('/').pop();
  var dir = rest.slice(0, rest.length - file.length);
  if ((dir === '/' || dir === '') && file === 'index.html') return prefix + '/' + search + hash;
  if ((dir === '/' || dir === '') && pages.indexOf(file) >= 0) return prefix + '/' + file + search + hash;
  var share = rest.match(/^\/share\/([^/]+)\.html$/);
  if (share) return prefix + '/#discovery=' + share[1];
  if (file === 'profile.html') return prefix + '/profile.html' + search + hash;
  return prefix + '/' + search;
};
'''

DETECT_BLOCK = re.compile(
    r'(?:globalThis\.astCleanPath = function \(path\) \{\n.*?\n\};\n)?'
    r'globalThis\.astResolveLanguage = function \(input\) \{\n.*?\n\};\n'
    r'globalThis\.astEquivalent = function \(lang, path, search, hash, pages\) \{\n.*?\n\};\n',
    re.S)


def public_url(page: str, lang: str = 'en') -> str:
    """Absolute URL. The homepage is / and /it/, never /index.html."""
    if page == 'index.html':
        return BASE if lang == 'en' else f'{BASE}{lang}/'
    if lang == 'en':
        return BASE + page
    return f'{BASE}{lang}/{page}'


def home_href(lang: str) -> str:
    return '/' if lang == 'en' else f'/{lang}/'


def rewrite_dirty_homes(text: str) -> str:
    """Replace declared /index.html URLs with the directory URL GitHub Pages already serves."""
    for code in LOCALES:
        text = text.replace(f'{BASE}{code}/index.html', f'{BASE}{code}/')
    text = text.replace(BASE + 'index.html', BASE)
    return text


def clean_home_links(text: str, home: str) -> str:
    """Point in-page home links at / or /it/. The language switcher keeps its own targets."""
    def rewrite(chunk: str) -> str:
        chunk = re.sub(
            r'(href|action)="index\.html(#[^"]*)?"',
            lambda match: f'{match.group(1)}="{home}{match.group(2) or ""}"',
            chunk)
        # Root-absolute home links (/ and /#hash) follow the page language.
        # /models.html and https:// URLs do not match.
        return re.sub(
            r'(href|action)="/(#[^"]*)?"',
            lambda match: f'{match.group(1)}="{home}{match.group(2) or ""}"',
            chunk)

    parts = re.split(r'(<nav class="menu" id="lang-switch".*?</nav>)', text, flags=re.S)
    return ''.join(part if part.startswith('<nav class="menu" id="lang-switch"') else rewrite(part) for part in parts)


def set_switcher_hrefs(text: str, page: str = 'index.html') -> str:
    def repl(match: re.Match) -> str:
        block = match.group(0)
        for code in ('en',) + LOCALES:
            href = home_href(code) + (page if page in OWN_ROUTE_PAGES else '')
            block = re.sub(
                rf'href="[^"]*"(\s[^>]*\bdata-lang="{code}")',
                f'href="{href}"\\1', block, count=1)
        return block
    return re.sub(r'<nav class="menu" id="lang-switch".*?</nav>', repl, text, count=1, flags=re.S)


def ensure_twitter(text: str) -> str:
    if 'name="twitter:title"' in text:
        return text
    title = re.search(r'<meta property="og:title" content="([^"]*)"', text)
    if not title:
        return text
    tags = f'<meta name="twitter:title" content="{title.group(1)}">\n'
    desc = re.search(r'<meta property="og:description" content="([^"]*)"', text)
    if desc:
        tags += f'<meta name="twitter:description" content="{desc.group(1)}">\n'
    return text.replace('<meta name="twitter:card"', tags + '<meta name="twitter:card"', 1)


def refresh_detection(text: str) -> str:
    updated, count = DETECT_BLOCK.subn(DETECT_FN.strip() + '\n', text)
    if count == 0 and 'function astCleanPath' not in text and 'astResolveLanguage' in text:
        raise RuntimeError('language detection script could not be refreshed')
    return updated


GLOBE_SVG = (
    '<svg class="globe" viewBox="0 0 24 24" aria-hidden="true">'
    '<circle cx="12" cy="12" r="8.25" fill="none" stroke="currentColor" stroke-width="1.6"/>'
    '<path d="M12 3.75c2.2 2.4 3.3 5.2 3.3 8.25s-1.1 5.85-3.3 8.25c-2.2-2.4-3.3-5.2-3.3-8.25s1.1-5.85 3.3-8.25z" '
    'fill="none" stroke="currentColor" stroke-width="1.6"/>'
    '<path d="M4.2 12h15.6M5.4 8.25h13.2M5.4 15.75h13.2" fill="none" stroke="currentColor" '
    'stroke-width="1.6" stroke-linecap="round"/>'
    '</svg>'
)
NAV_TOGGLE = (
    '<button type="button" class="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-label="Open menu">'
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true">'
    '<path d="M5 7h14M5 12h14M5 17h14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>'
    '</svg></button>'
    '<p class="vis-nascosto" id="nav-label-close">Close menu</p>'
)


def switcher_html(pages: tuple[str, ...]) -> str:
    """Compact language menu: a globe and the current code, opening the five editions."""
    update_href = 'a.href=astEquivalent(lang,location.pathname,location.search,location.hash,pages);'
    watch_hash = ('window.addEventListener("hashchange",function(){' + update_href + '});'
                  if pages != SHARED_PAGES else '')
    links = []
    for code in ('en',) + LOCALES:
        meta = LOCALE_META[code]
        current = ' aria-current="true"' if code == 'en' else ''
        href = home_href(code)
        links.append(
            f'<a href="{href}" hreflang="{meta["html"]}" lang="{meta["html"]}" data-lang="{code}" '
            f'aria-label="{meta["name"]}"{current}>{meta["name"]}</a>'
        )
    details = (
        '<details class="lang" id="lang-details">'
        '<summary class="lang-toggle" aria-label="Choose language">'
        + GLOBE_SVG +
        '<span class="lang-code">EN</span></summary>'
        '<nav class="menu" id="lang-switch" data-i18n-skip aria-label="Language">'
        + ''.join(links) + '</nav></details>'
    )
    script = (
        '<script>' + DETECT_FN +
        'try{var nav=document.getElementById("lang-switch");if(nav){var pages='
        + json.dumps(list(pages)) +
        # The edition code, not the BCP 47 tag (zh-Hans); the visible label is static (mark_lang_code).
        ';var current=(document.documentElement.lang||"en").toLowerCase().split("-")[0];'
        'nav.querySelectorAll("[data-lang]").forEach(function(a){var lang=a.getAttribute("data-lang");'
        + update_href + watch_hash +
        'if(lang===current)a.setAttribute("aria-current","true");else a.removeAttribute("aria-current");'
        'a.addEventListener("click",function(){try{localStorage.setItem("ast-lang",lang);}catch(e){}});});'
        'var langBox=document.getElementById("lang-details");'
        'if(langBox){document.addEventListener("click",function(e){if(langBox.open&&!langBox.contains(e.target))langBox.open=false;});'
        'langBox.addEventListener("keydown",function(e){if(e.key!=="ArrowDown"&&e.key!=="ArrowUp"&&e.key!=="Escape")return;'
        'var items=[].slice.call(nav.querySelectorAll("[data-lang]"));'
        'if(e.key==="Escape"){e.preventDefault();langBox.open=false;var summary=langBox.querySelector("summary");if(summary)summary.focus();return;}'
        'if(!items.length)return;var i=items.indexOf(document.activeElement);'
        'if(i<0){items[0].focus();e.preventDefault();return;}'
        'e.preventDefault();items[(i+(e.key==="ArrowDown"?1:items.length-1))%items.length].focus();});}'
        'var navBtn=document.querySelector(".nav-toggle");var siteNav=document.getElementById("site-nav");'
        'var groups=siteNav?Array.from(siteNav.querySelectorAll(".nav-group")):[];'
        'groups.forEach(function(group){'
        'document.addEventListener("click",function(e){if(group.open&&!group.contains(e.target))group.open=false;});'
        'group.addEventListener("keydown",function(e){if(e.key==="Escape"&&group.open){'
        'e.preventDefault();e.stopPropagation();group.open=false;group.querySelector("summary").focus();}});});'
        'var closeLabel=document.getElementById("nav-label-close");'
        'if(navBtn&&siteNav){var openLabel=navBtn.getAttribute("aria-label");'
        'var setOpen=function(open){navBtn.setAttribute("aria-expanded",open?"true":"false");'
        'siteNav.classList.toggle("is-open",!!open);'
        'if(!open)groups.forEach(function(group){group.open=false;});'
        'if(closeLabel&&openLabel)navBtn.setAttribute("aria-label",open?closeLabel.textContent:openLabel);};'
        'navBtn.addEventListener("click",function(){setOpen(navBtn.getAttribute("aria-expanded")!=="true");});'
        'document.addEventListener("click",function(e){if(navBtn.getAttribute("aria-expanded")==="true"&&!siteNav.contains(e.target)&&!navBtn.contains(e.target))setOpen(false);});'
        'document.addEventListener("keydown",function(e){if(e.key==="Escape"&&navBtn.getAttribute("aria-expanded")==="true"){setOpen(false);navBtn.focus();}});}'
        '}}catch(e){}</script>'
    )
    return details + script


def replace_switcher(text: str, block: str) -> str:
    """Swap either the old code row or the current menu for the canonical switcher."""
    start = text.find('<details class="lang" id="lang-details">')
    if start < 0:
        start = text.find('<nav class="menu" id="lang-switch"')
    if start < 0:
        return text
    marker = 'getElementById("lang-switch")'
    mid = text.find(marker, start)
    if mid < 0:
        return text
    end = text.find('</script>', mid)
    if end < 0:
        return text
    return text[:start] + block + text[end + len('</script>'):]


SKIP_LINK = '<a class="skip-link" href="#content">Skip to content</a>'


def ensure_skip_link(text: str) -> str:
    """A skip link opens the header, so it is the first focusable element; it targets <main id="content" tabindex="-1">."""
    if 'class="skip-link"' not in text:
        text = text.replace('<header class="header">', '<header class="header">' + SKIP_LINK, 1)
    text = re.sub(r'<main(?![^>]*\bid=)([^>]*)>', r'<main id="content"\1>', text, count=1)
    # tabindex="-1" lets the skip link move keyboard focus into main, not only scroll.
    return re.sub(r'<main id="content"(?![^>]*\btabindex=)', '<main id="content" tabindex="-1"', text, count=1)


def refresh_chrome(text: str, switcher: str, page: str) -> str:
    """Synchronize the skip link, the language and section menus and the header stylesheet hash."""
    text = ensure_skip_link(text)
    needle = 'try{var saved=null;try{saved=localStorage.getItem("ast-lang");}'
    if 'classList.add("js")' not in text and needle in text:
        text = text.replace(
            needle, 'try{document.documentElement.classList.add("js");}catch(e){}' + needle, 1)
    text = replace_switcher(text, switcher)

    def nav_repl(match: re.Match) -> str:
        active = '/' if page == 'index.html' else page

        def link(href: str, label: str) -> str:
            state = ' aria-current="page"' if active == href else ''
            return f'<a href="{href}"{state}>{label}</a>'

        def group(label, entries):
            links = ''.join(link(*entry) for entry in entries)
            return (f'<details class="nav-group"><summary>{label}</summary>'
                    f'<div class="nav-group-links">{links}</div></details>')

        # Disclosure links stay usable without JavaScript and use normal Tab navigation.
        links = (
            link('/', 'Discoveries') + link('models.html', 'Models') + link('security.html', 'Vulnerabilities')
            + group('Open problems', (('research-problems.html', 'Open problems in science'),
                                      ('open-problems.html', 'Math attack')))
            + group('Analysis', (('dossiers.html', 'Dossiers'), ('articles.html', 'Articles'),
                                  ('reports.html', 'Reports'), ('insights.html', 'Insight Dashboard'),
                                  ('ai-science-questions.html', 'Questions &amp; Answers')))
            + link('dataset.html', 'Data &amp; MCP')
            + group('About', (('manifesto.html', 'Manifesto'), ('methodology.html', 'Methodology'), ('about.html', 'People behind'),
                               ('contributors.html', 'Contributors'), ('featured.html', 'Featured in')))
        )
        return '<nav class="menu" id="site-nav" aria-label="Site sections">' + links + '</nav>'

    text = re.sub(
        r'<nav class="menu"(?: id="site-nav")? aria-label="Site sections">.*?</nav>',
        nav_repl, text, count=1, flags=re.S)
    if 'class="nav-toggle"' not in text and '<nav class="menu" id="site-nav"' in text:
        text = text.replace('<nav class="menu" id="site-nav"', NAV_TOGGLE + '<nav class="menu" id="site-nav"', 1)
    css = site_root(ROOT) / 'assets' / 'i18n.css'
    if css.is_file():
        digest = hashlib.sha256(css.read_bytes()).hexdigest()[:12]
        text = re.sub(
            r'((?:\.\./)?assets/i18n\.css)\?v=[a-f0-9]+',
            lambda m: f'{m.group(1)}?v={digest}', text)
    return text


def detect_html(pages: tuple[str, ...]) -> str:
    return (
        '<script>' + DETECT_FN +
        'try{document.documentElement.classList.add("js");}catch(e){}'
        'try{var dest=astResolveLanguage({path:location.pathname,search:location.search||"",hash:location.hash||""});'
        'if(dest)location.replace(dest);}catch(e){}</script>'
    )


def hreflang_html(page: str) -> str:
    lines = []
    for code in ('en',) + LOCALES:
        lines.append(f'<link rel="alternate" hreflang="{LOCALE_META[code]["html"]}" href="{public_url(page, code)}">')
    lines.append(f'<link rel="alternate" hreflang="x-default" href="{public_url(page, "en")}">')
    # Alternates are the other editions; a locale page swaps its own entry for English (retarget_head).
    for code in LOCALES:
        lines.append(f'<meta property="og:locale:alternate" content="{LOCALE_META[code]["og"]}">')
    # The primary og:locale is separate so a locale page can replace just that value.
    lines.append(f'<meta property="og:locale" content="{LOCALE_META["en"]["og"]}">')
    return '\n'.join(lines)


def dossier_modified_date(text: str) -> str:
    """Read the explicitly maintained dossier update date."""
    updated = re.search(r'<time class="dossier-updated" datetime="(\d{4}-\d{2}-\d{2})">', text)
    return date.fromisoformat(updated[1]).isoformat() if updated else ''


QA_PAGE = 'ai-science-questions.html'


def set_faq_metadata(text: str, page: str, lang: str) -> str:
    """FAQPage JSON-LD built from the rendered questions, so every language edition describes its own text."""
    def plain(fragment: str) -> str:
        return html.unescape(re.sub(r'<[^>]+>', '', fragment)).strip()
    pairs = re.findall(r'<h3 id="[^"]+" class="qa-question">(.*?)</h3>\s*<p class="qa-answer">(.*?)</p>', text, re.S)
    data = {'@context': 'https://schema.org', '@type': 'FAQPage', 'inLanguage': LOCALE_META[lang]['html'], 'url': public_url(page, lang),
            'mainEntity': [{'@type': 'Question', 'name': plain(q),
                            'acceptedAnswer': {'@type': 'Answer', 'text': plain(a)}} for q, a in pairs]}
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    metadata = f'<script type="application/ld+json" id="faq-metadata">{payload}</script>'
    pattern = r'<script type="application/ld\+json" id="faq-metadata">.*?</script>'
    if re.search(pattern, text):
        return re.sub(pattern, lambda _: metadata, text, count=1)
    return text.replace('</head>', metadata + '\n</head>', 1)


def set_dossier_metadata(text: str, page: str, lang: str) -> str:
    """Keep structured article and breadcrumb metadata aligned with the rendered edition."""
    if page == QA_PAGE:
        return set_faq_metadata(text, page, lang)
    if not page.endswith('-dossier.html'):
        return text
    h1 = re.search(r'<h1 id="page-title">([^<]+)</h1>', text)
    meta = re.search(r'<meta name="description" content="([^"]+)">', text)
    breadcrumb = re.search(r'<a href="dossiers.html" class="dossier-breadcrumb">([^<]+)</a>', text)
    if not (h1 and meta and breadcrumb):
        return text
    headline = html.unescape(h1[1])
    url = public_url(page, lang)
    publisher = {'@type': 'Organization', 'name': 'AI Science Tracker', 'url': BASE}
    data = {
        '@context': 'https://schema.org',
        '@graph': [
            {'@type': 'Article', 'headline': headline, 'description': html.unescape(meta[1]),
             'inLanguage': LOCALE_META[lang]['html'], 'mainEntityOfPage': {'@type': 'WebPage', '@id': url},
             'author': publisher, 'publisher': publisher},
            {'@type': 'BreadcrumbList', 'itemListElement': [
                {'@type': 'ListItem', 'position': 1, 'item': public_url('dossiers.html', lang),
                 'name': html.unescape(breadcrumb[1])},
                {'@type': 'ListItem', 'position': 2, 'item': url, 'name': headline},
            ]},
        ],
    }
    article = data['@graph'][0]
    updated = dossier_modified_date(text)
    if updated:
        article['dateModified'] = updated
    cover = re.search(r'<img class="dossier-cover" src="(/assets/dossiers/[^"]+)" alt="([^"]+)"', text)
    if cover:
        image_url = BASE + cover[1].lstrip('/')
        article['image'] = image_url
        og_image = f'<meta property="og:image" content="{image_url}">'
        twitter_image = f'<meta name="twitter:image" content="{image_url}">'
        text = re.sub(r'<meta property="og:image" content="[^"]*">', lambda _: og_image, text, count=1)
        if 'name="twitter:image"' in text:
            text = re.sub(r'<meta name="twitter:image" content="[^"]*">', lambda _: twitter_image, text, count=1)
        else:
            text = text.replace(og_image, og_image + '\n' + twitter_image, 1)
        text = re.sub(r'(<meta (?:property="og:image:alt"|name="twitter:image:alt") content=")[^"]*',
                      lambda match: match[1] + cover[2], text)
        text = text.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">', 1)
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    metadata = f'<script type="application/ld+json" id="dossier-metadata">{payload}</script>'
    pattern = r'<script type="application/ld\+json" id="dossier-metadata">.*?</script>'
    if re.search(pattern, text):
        return re.sub(pattern, lambda _: metadata, text, count=1)
    return text.replace('</head>', metadata + '\n</head>', 1)


def install_english_chrome(root: Path | None = None) -> None:
    """Sync the footer, switcher, first-visit redirect and hreflang links on English pages."""
    root = root or ROOT
    site = site_root(root)
    footer = SITE_FOOTER.search((site / 'index.html').read_text(encoding='utf-8')).group()
    stylesheet = hashlib.sha256((site / 'styles.css').read_bytes()).hexdigest()[:12]
    for page in PAGES + EDITORIAL_PAGES:
        # The embedded routes only affect a visitor’s current page.
        routes = (SHARED_PAGES + NEW_DOSSIER_PAGES if page in NEW_DOSSIER_PAGES
                  else SHARED_PAGES + (page,) if page in STANDALONE_PAGES else SHARED_PAGES)
        switcher = switcher_html(routes)
        path = site / page
        if not path.exists():
            continue
        text = path.read_text(encoding='utf-8')
        text = SITE_FOOTER.sub(lambda _: footer, text, count=1)
        text = re.sub(r'href="styles\.css\?v=[a-f0-9]+"',
                      f'href="styles.css?v={stylesheet}"', text, count=1)
        if 'id="lang-switch"' not in text:
            if '<nav class="menu" aria-label="Site sections">' not in text:
                continue
            text, n = re.subn(
                r'(<nav class="menu" aria-label="Site sections">.*?</nav>)',
                lambda m: m.group(1) + switcher, text, count=1, flags=re.S)
            if n != 1:
                raise RuntimeError(f'{page}: could not insert the language switcher')
        text = refresh_detection(text)
        text = refresh_embedded_detection(text, routes)
        text = refresh_chrome(text, switcher, page)
        text = rewrite_dirty_homes(text)
        text = clean_home_links(text, '/')
        text = set_switcher_hrefs(text, page)
        text = ensure_twitter(text)
        if 'astResolveLanguage' not in text.split('id="lang-switch"', 1)[0]:
            # Detection lives in <head>, before the switcher copy inside the header.
            marker = '<!-- End Cloudflare Web Analytics -->'
            if marker not in text:
                raise RuntimeError(f'{page}: missing analytics marker for the language script')
            text = text.replace(marker, marker + detect_html(routes), 1)
        if 'assets/i18n.css' not in text and '<link rel="stylesheet" href="styles.css' in text:
            digest = hashlib.sha256((site_root(ROOT) / 'assets' / 'i18n.css').read_bytes()).hexdigest()[:12]
            link = f'<link rel="stylesheet" href="assets/i18n.css?v={digest}">'
            text = re.sub(
                r'(<link rel="stylesheet" href="styles\.css\?v=[a-f0-9]+">)',
                lambda m: m.group(1) + link, text, count=1)
        if page in EDITORIAL_PAGES:
            path.write_text(text, encoding='utf-8')
            continue
        block = hreflang_html(page)
        if 'hreflang="x-default"' not in text:
            if '</head>' not in text:
                raise RuntimeError(f'{page}: missing </head>')
            text = text.replace('</head>', block + '\n</head>', 1)
        else:
            text, n = re.subn(
                r'<link rel="alternate" hreflang="en" href="https://aisciencetracker.org/[^"]*">'
                r'(?:\n<link rel="alternate" hreflang="(?!x-default)[^"]+" href="https://aisciencetracker.org/[^"]*">)*'
                r'\n<link rel="alternate" hreflang="x-default" href="https://aisciencetracker.org/[^"]*">'
                r'(?:\n<meta property="og:locale:alternate" content="[a-z]{2}_[A-Z]{2}">)+'
                r'\n<meta property="og:locale" content="[^"]+">',
                block, text, count=1)
            if n != 1:
                raise RuntimeError(f'{page}: could not refresh hreflang links')
        text = refresh_embedded_detection(text, routes)
        path.write_text(set_dossier_metadata(text, page, 'en'), encoding='utf-8')


def load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError(f'{path} must be a JSON object')
    return data


def keep_english() -> set[str]:
    if not KEEP_PATH.exists():
        return set()
    return {line.strip() for line in KEEP_PATH.read_text(encoding='utf-8').splitlines() if line.strip() and not line.startswith('#')}


def should_translate(text: str, kept: set[str]) -> bool:
    if text in kept or KEEP_LINE.match(text):
        return False
    if re.fullmatch(r'[a-z]{2}_[A-Z]{2}', text):
        return False
    if re.fullmatch(r'[\w./-]+\.(?:json|csv|md|html|txt|py|yml)', text):
        return False
    if re.fullmatch(r'[a-z][a-z0-9_]*', text) and '_' in text:
        return False
    letters = sum(ch.isalpha() for ch in text)
    if letters < 2 or len(text) <= 2:
        return False
    return True


def templatize(text: str) -> tuple[str, list[str]]:
    nums = NUMBER.findall(text)
    if not nums:
        return text, []
    return NUMBER.sub('{n}', text), nums


def short_date(year: str, month: str, day: str, lang: str) -> str:
    name = MONTHS[lang][int(month) - 1]
    if lang == 'zh':
        return f'{year}年{int(month)}月{int(day)}日'
    return f'{int(day)}. {name} {year}' if lang == 'de' else f'{int(day)} {name} {year}'


def localize_dates(text: str, lang: str) -> str:
    """English short dates in static <time> elements follow the page language; the ISO attribute stays."""
    def repl(match: re.Match) -> str:
        year, month, day = match.groups()
        return f'<time datetime="{year}-{month}-{day}">{short_date(year, month, day, lang)}</time>'
    text = STATIC_DATE.sub(repl, text)
    text = re.sub(r'<time datetime="(\d{4})-(\d\d)-(\d\d)">\1-\2-\3</time>', repl, text)
    # An ISO date in plain paragraph text (the index "As of" sentence) reads as a locale date too.
    text = re.sub(r'(<p>[^<]*?)(?<![\d-])(\d{4})-(\d\d)-(\d\d)(?![\d-])',
                  lambda m: m.group(1) + short_date(m.group(2), m.group(3), m.group(4), lang), text)
    if lang == 'it':  # Italian elides the article before "8" and "11": l’8 dic, l’11 nov
        elided = {'il': 'l’', 'Il': 'L’', 'al': 'all’', 'Al': 'All’', 'dal': 'dall’', 'Dal': 'Dall’', 'del': 'dell’', 'nel': 'nell’', 'sul': 'sull’'}
        text = re.sub(r'\b(il|Il|al|Al|dal|Dal|del|nel|sul) (<time[^>]*>)?(8|11) (?=gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)',
                      lambda m: elided[m.group(1)] + (m.group(2) or '') + m.group(3) + ' ', text)
    return text


def group_digits(whole: str, lang: str) -> str:
    """Integer digits grouped as Intl.NumberFormat(lang) groups them by default."""
    digits = whole.replace(',', '')
    if lang in MIN_GROUPING_2 and len(digits) < 5:
        return digits
    return re.sub(r'\B(?=(?:\d{3})+$)', THOUSANDS[lang], digits)


def localize_decimal(num: str, lang: str) -> str:
    """5,560.5 as Intl writes it for the page language: locale grouping and a decimal comma."""
    whole, _, frac = num.partition('.')
    return group_digits(whole, lang) + (('.' if lang == 'zh' else ',') + frac if frac else '')


def localize_static_values(text: str, lang: str, table: dict) -> str:
    """Values in the skipped static tables, written as the page scripts write them: models.html
    parameters and compute, the model-progress ECI example."""
    def params(match: re.Match) -> str:
        value = localize_decimal(match.group(2), lang)
        if match.group(3) and lang == 'zh':
            # Chinese counts in 万 and 亿, as fmtZh in models.html: 72 billion is 720亿.
            r = float(match.group(2).replace(',', '')) * {'million': 1e6, 'billion': 1e9, 'trillion': 1e12}[match.group(3)]
            unit, word, digits = (1e12, '万亿', 2) if r >= 1e12 else (1e8, '亿', 2) if r >= 1e8 else (1e4, '万', 0)
            value = f'{r / unit:.{digits}f}'
            value = (value.rstrip('0').rstrip('.') if digits else value) + word
        elif match.group(3):
            # Singular as Intl.PluralRules counts it: fr for any value below 2, it/de/es/en for exactly 1.
            number = match.group(2)
            one = float(number.replace(',', '')) < 2 if lang == 'fr' else number == '1'
            key = '{n} ' + match.group(3)
            template = (one and table.get(key + ' (singular)')) or table.get(key, key)
            value = template.replace('{n}', value)
        return match.group(1) + value + '<'
    text = re.sub(r'(data-l="Parameters">)(\d[\d,]*(?:\.\d+)?)(?: (million|billion|trillion))?<', params, text)
    text = re.sub(r'(data-l="Compute">)(\d+\.\d+)(?=×10)', lambda m: m.group(1) + localize_decimal(m.group(2), lang), text)

    def word(en: str) -> str:
        value = table.get(en)
        return value if isinstance(value, str) else en
    # models.html static rows: domains, frontier badge, access and mobile labels as render() writes them.
    text = re.sub(r'(<span class="sub2">)([^<]+)(</span>)',
                  lambda m: m.group(1) + ', '.join(html.escape(word(html.unescape(x.strip())), quote=False)
                                                   for x in m.group(2).split(',')) + m.group(3), text)
    text = re.sub(r'<span class="frontiera" title="([^"$]+)">([^<$]+)</span>',
                  lambda m: f'<span class="frontiera" title="{html.escape(word(html.unescape(m.group(1))))}">'
                            f'{html.escape(word(m.group(2)), quote=False)}</span>', text)
    text = re.sub(r'(data-l="Access">)([^<]+)<',
                  lambda m: m.group(1) + html.escape(word(html.unescape(m.group(2))), quote=False) + '<', text)
    text = re.sub(r'data-l="(Lab|Date|Parameters|Compute|Access)"', lambda m: f'data-l="{html.escape(word(m.group(1)))}"', text)
    return re.sub(r'<td>(\d+\.\d+) \((\d+\.\d+)–(\d+\.\d+)\)</td>',
                  lambda m: '<td>{} ({}–{})</td>'.format(*(localize_decimal(g, lang) for g in m.groups())), text)


def localize_vulnerability_categories(text: str, table: dict) -> str:
    """The generated category list on security.html is skipped by the leaf pass; use the same labels as the page script."""
    def repl(match: re.Match) -> str:
        name = html.unescape(match.group(2))
        translated = table.get(name) or table.get(name[:1].lower() + name[1:])
        if not isinstance(translated, str):
            return match.group(0)
        return match.group(1) + html.escape(translated[:1].upper() + translated[1:], quote=False) + match.group(3)
    return re.sub(r'(<li><a href="profiles/vulnerabilities-[^"]+\.html">)([^<]+)(</a>)', repl, text)


# Cells of the security sources table written by the site, not by a source. Every other row cell
# (source names, terms and required notices such as MITRE, NVD, CISA or ENISA) stays verbatim.
SECURITY_OWN_CELLS = frozenset({
    'AI Science Tracker derived fields',
    'Product families, categories, primary severity, priority, summary and counts are ours, CC BY 4.0.',
    'Each row keeps its original source name, licence and advisory link.',
    'Repository links, unverified: they may be fake or malicious.',
    'Exploit IDs and links only; no titles or code.',
    'Advisory IDs and links only.',
    'IDs and links only.',
    'Reference only',
    'Attribution requested',
    'CC BY 4.0 or CC0, per source',
    'SSVC decision points, CWE and affected products added to CVE records by CISA.',
    'CISA KEV catalog, public domain dedication.',
    'EPSS scores by FIRST (first.org/epss), with the score date.',
    'GitHub Advisory Database, CC BY 4.0; advisory link kept on every row.',
    'Module names and links from the Metasploit Framework, BSD-3-Clause.',
    'Template paths and links from projectdiscovery/nuclei-templates, MIT.',
    'Source: CIRCL Vulnerability-Lookup, CC BY 4.0; sightings as counts only.',
    'Product lifecycle dates from endoflife.date, MIT.',
    # Source names with descriptive English words; proper names stay as they are in the translations.
    'CISA ADP (in CVE records)',
    'GitHub Advisory Database (via OSV)',
    'PyPI, PSF, Go, RustSec, OSS-Fuzz, Haskell, Julia, opam, Drupal advisories (via OSV)',
    'MITRE CAPEC (with its ATT&CK mappings)',
    'Metasploit module metadata',
    'Nuclei templates',
    'CIRCL GCVE (GNA-1) and sightings',
    'Vendor and CERT CSAF feeds (via CIRCL)',
    'FIRST CVSS v4.0 calculator tables',
})


def localize_skipped_table_headings(text: str, table: dict) -> str:
    """Caption, column headings and the site's own cells of the generated security sources table;
    third-party terms and notices stay verbatim, and source names keep their proper names."""
    def cell(match: re.Match) -> str:
        translated = table.get(html.unescape(match.group(2)))
        return match.group(1) + html.escape(translated, quote=False) + match.group(3) if isinstance(translated, str) else match.group(0)

    def own(match: re.Match) -> str:
        return cell(match) if html.unescape(match.group(2)) in SECURITY_OWN_CELLS else match.group(0)

    def head(match: re.Match) -> str:
        return re.sub(r'(<caption>|<th scope="col">)([^<]+)(</caption>|</th>)', cell, match.group(0))

    def body(match: re.Match) -> str:
        return re.sub(r'(<td>|<a [^>]*>)([^<]+)(</td>|</a>)', own, match.group(0))
    text = re.sub(r'<div class="security-table" data-i18n-skip><table><caption>.*?</thead>', head, text, flags=re.S)
    return re.sub(r'<div class="security-table" data-i18n-skip><table>.*?</tbody>', body, text, flags=re.S)


def localize_home_pulse(text: str, lang: str, table: dict) -> str:
    """Generated home blocks inside data-i18n-skip: field labels of the latest entries and the "By year" counts."""
    text = re.sub(r'(<span class="hero-field">)([^<]+)(</span>)',
                  lambda m: m[1] + html.escape(table.get(html.unescape(m[2])) or html.unescape(m[2]), quote=False) + m[3], text)
    return re.sub(r'(<a href="profiles/year-\d{4}\.html">\d{4} \()(\d{1,3}(?:,\d{3})+)(\)</a>)',
                  lambda m: m[1] + group_digits(m[2], lang) + m[3], text)


def localize_number(num: str, lang: str | None) -> str:
    if ',' not in num or lang not in THOUSANDS:
        return num
    whole, dot, frac = num.partition('.')
    return group_digits(whole, lang) + dot + frac


def lookup(text: str, table: dict, lang: str | None = None) -> tuple[str, bool]:
    if text in table and isinstance(table[text], str):
        return table[text], True
    template, nums = templatize(text)
    if nums and template in table and isinstance(table[template], str):
        out = table[template]
        # A translation may reorder the numbers with {1}, {2}, ... (the n-th number of the English text).
        if re.search(r'\{\d\}', out):
            indexes = [int(i) for i in re.findall(r'\{(\d)\}', out)]
            if '{n}' in out or max(indexes) > len(nums) or min(indexes) < 1:
                return text, False
            return re.sub(r'\{(\d)\}', lambda m: localize_number(nums[int(m[1]) - 1], lang), out), True
        for num in nums:
            if '{n}' not in out:
                return text, False
            out = out.replace('{n}', localize_number(num, lang), 1)
        return out, True
    return text, False


def protect(pattern: str, text: str, vault: list[str]) -> str:
    def stash(match: re.Match) -> str:
        vault.append(match.group(0))
        return f'\x00{len(vault) - 1}\x00'
    return re.sub(pattern, stash, text, flags=re.S)


def restore(text: str, vault: list[str]) -> str:
    return re.sub(r'\x00(\d+)\x00', lambda m: vault[int(m.group(1))], text)


# A leaf is a phrase or sentence whose only nested tags are inline. Link text stays
# inside ⟦ ⟧ so a translation can move it. Locked titles (share pages, organization
# names) use ⟦*⟧ and keep their original element.
_STRUCT = r'p|li|h[1-4]|div|ul|ol|section|table|thead|tbody|tr|details|nav|form|figure|header|footer|main|article|script|style|blockquote|dl'
_LEAF = re.compile(
    rf'<(p|li|h[1-4]|figcaption|summary|button|label|legend|dt|dd|caption|option|th|td|a|title|desc|text)\b([^>]*)>'
    rf'((?:[^<]|<(?!/?(?:{_STRUCT})\b))*?)</\1>',
    re.S)
_INLINE = re.compile(r'<((?:a|b|strong|em|i|span|code|time|small|abbr))\b([^>]*)>(.*?)</\1>', re.S)
_ATTR = re.compile(r'(\s)(placeholder|aria-label|title|alt|content)(=)(["\'])(.*?)\4', re.S)


def _marker_key(inner: str):
    slots = []

    def repl(match: re.Match) -> str:
        tag, attrs, body = match.group(1), match.group(2), match.group(3)
        href = re.search(r'\bhref="([^"]*)"', attrs)
        target = href.group(1) if href else ''
        locked = tag == 'a' and (target.startswith(('share/', '../share/', 'profile.html?org=')))
        if locked:
            slots.append(match.group(0))
            return '⟦*⟧'
        text = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', body))).strip()
        slots.append((tag, attrs, text))
        return f'⟦{text}⟧'

    masked = _INLINE.sub(repl, inner)
    if re.search(r'<[a-zA-Z!/]', masked):
        return None, None
    return re.sub(r'\s+', ' ', html.unescape(masked)).strip(), slots


def _rebuild(translated: str, slots: list) -> str | None:
    parts = re.split(r'⟦(.*?)⟧', translated)
    if len(parts) != len(slots) * 2 + 1:
        return None
    out = []
    for index, slot in enumerate(slots):
        out.append(html.escape(parts[index * 2], quote=False))
        if isinstance(slot, str):
            out.append(slot)
        else:
            tag, attrs, _old = slot
            out.append(f'<{tag}{attrs}>{html.escape(parts[index * 2 + 1], quote=False)}</{tag}>')
    out.append(html.escape(parts[-1], quote=False))
    return ''.join(out)


def translate_label_text(inner: str, table: dict, kept: set[str], missing: list[str], lang: str | None) -> str:
    """Text beside a form control (a label that also holds a select or input), outside nested elements."""
    parts = re.split(r'(<[^>]+>)', inner)
    depth = 0
    for index, part in enumerate(parts):
        if part.startswith('<'):
            if part.startswith('</'):
                depth -= 1
            elif not part.endswith('/>') and not re.match(r'<(?:input|br|img|hr)\b', part, re.I):
                depth += 1
            continue
        key = html.unescape(part).strip()
        if depth or not key:
            continue
        translated, found = lookup(key, table, lang)
        if found:
            parts[index] = part.replace(part.strip(), html.escape(translated, quote=False), 1)
        elif should_translate(key, kept):
            missing.append(key)
    return ''.join(parts)


def translate_leaves(text: str, table: dict, kept: set[str], missing: list[str], lang: str | None = None) -> str:
    def repl(match: re.Match) -> str:
        tag, attrs, inner = match.group(1), match.group(2), match.group(3)
        key, slots = _marker_key(inner)
        if not key:
            # A container with block-level or form children: translate the leaves nested inside it.
            nested = translate_leaves(inner, table, kept, missing, lang) if '<' in inner else inner
            if tag == 'label':
                nested = translate_label_text(nested, table, kept, missing, lang)
            return f'<{tag}{attrs}>{nested}</{tag}>' if nested != inner else match.group(0)
        translated, found = lookup(key, table, lang)
        if not found:
            if should_translate(key, kept):
                missing.append(key)
            return match.group(0)
        if not slots:
            return f'<{tag}{attrs}>{html.escape(translated, quote=False)}</{tag}>'
        rebuilt = _rebuild(translated, slots)
        if rebuilt is None:
            missing.append(key)
            return match.group(0)
        return f'<{tag}{attrs}>{rebuilt}</{tag}>'

    return _LEAF.sub(repl, text)


# Opt-in: a plain-text <span data-i18n> is translated wherever it sits, even inside a locked
# share link or nested inline markup that the leaf pass skips. Editorial text only, never source titles.
_MARKED = re.compile(r'(<span\b[^>]*\bdata-i18n\b[^>]*>)([^<]*)(</span>)')


def translate_marked(text: str, table: dict, kept: set[str], missing: list[str], lang: str | None = None) -> str:
    def repl(match: re.Match) -> str:
        key = html.unescape(match.group(2)).strip()
        translated, found = lookup(key, table, lang)
        if not found:
            if should_translate(key, kept):
                missing.append(key)
            return match.group(0)
        return f'{match.group(1)}{html.escape(translated, quote=False)}{match.group(3)}'

    return _MARKED.sub(repl, text)


def translate_attributes(text: str, table: dict, kept: set[str], missing: list[str], lang: str | None = None) -> str:
    def repl(match: re.Match) -> str:
        space, name, eq, quote, raw = match.group(1), match.group(2), match.group(3), match.group(4), match.group(5)
        decoded = html.unescape(raw).strip()
        if name == 'content' and (
            'self' in decoded or decoded.startswith(('#', 'default-src')) or 'noindex' in decoded
            or 'device-width' in decoded or re.fullmatch(r'[a-z]{2}_[A-Z]{2}', decoded)
            or decoded in {'website', 'summary_large_image', 'article'}
        ):
            return match.group(0)
        translated, found = lookup(decoded, table, lang)
        if not found:
            if should_translate(decoded, kept):
                missing.append(decoded)
            return match.group(0)
        return f'{space}{name}{eq}{quote}{html.escape(translated, quote=True)}{quote}'

    return _ATTR.sub(repl, text)


def translate_document(page_html: str, table: dict, kept: set[str], lang: str | None = None) -> tuple[str, list[str]]:
    vault: list[str] = []
    missing: list[str] = []
    protected = protect(r'<script\b[^>]*>.*?</script>', page_html, vault)
    protected = protect(r'<style\b[^>]*>.*?</style>', protected, vault)
    protected = protect(
        r'<(nav|ol|ul|div|tbody)\b[^>]*\bdata-i18n-skip\b[^>]*>.*?</\1>', protected, vault)
    protected = translate_leaves(protected, table, kept, missing, lang)
    protected = translate_marked(protected, table, kept, missing, lang)
    protected = translate_attributes(protected, table, kept, missing, lang)
    return restore(protected, vault), missing


def split_url(value: str) -> tuple[str, str]:
    for mark in ('#', '?'):
        if mark in value:
            path, rest = value.split(mark, 1)
            return path, mark + rest
    return value, ''


def rewrite_url(value: str, lang: str, page: str) -> str:
    if re.match(r'^(?:https?:|data:|mailto:|#|/)', value):
        return value
    path, suffix = split_url(value)
    if page == '404.html':
        # 404.html uses a site-root <base>, so assets stay relative and translated pages gain a prefix.
        if path in PAGES:
            return f'{lang}/{path}{suffix}'
        return value
    if path in PAGES:
        return value
    if path in ASSET_FILES or any(path.startswith(prefix) for prefix in ASSET_PREFIXES):
        return f'../{path}{suffix}'
    return value


def rewrite_attrs(page_html: str, lang: str, page: str) -> str:
    def repl(match: re.Match) -> str:
        return f'{match.group(1)}={match.group(2)}{rewrite_url(match.group(3), lang, page)}{match.group(2)}'
    return re.sub(r'(href|src)=(["\'])([^"\']+)\2', repl, page_html)


def rewrite_script_paths(page_html: str) -> str:
    def repl_script(match: re.Match) -> str:
        body = match.group(2)
        for folder in ('share/', 'profiles/', 'data/', 'api/', 'og/'):
            body = body.replace(f'"{folder}', f'"../{folder}')
            body = body.replace(f"'{folder}", f"'../{folder}")
            body = body.replace(f'`{folder}', f'`../{folder}')
        return match.group(1) + body + '</script>'
    return re.sub(r'(<script\b(?![^>]*\bsrc=)[^>]*>)(.*?)(</script>)', lambda m: repl_script(m), page_html, flags=re.S)


def retarget_switcher(page_html: str, lang: str, page: str) -> str:
    """Language links are root URLs (/ and /it/), so they do not become /index.html."""
    del lang
    return set_switcher_hrefs(page_html, page)


def mark_lang_code(page_html: str, lang: str) -> str:
    """Show this edition's code before JavaScript runs."""
    label = LOCALE_META[lang]['label']
    return page_html.replace('<span class="lang-code">EN</span>', f'<span class="lang-code">{label}</span>', 1)


def mark_switcher(page_html: str, lang: str) -> str:
    def repl(match: re.Match) -> str:
        block = match.group(0).replace(' aria-current="true"', '')
        block = block.replace('aria-label="Language"', f'aria-label="{LOCALE_META[lang]["nav"]}"', 1)
        return block.replace(f'data-lang="{lang}"', f'data-lang="{lang}" aria-current="true"', 1)
    return re.sub(r'<nav class="menu" id="lang-switch".*?</nav>', repl, page_html, count=1, flags=re.S)


RUNTIME_FILE = 'runtime.js'


DISCOVERIES_FILE = 'discoveries.js'  # translated summaries: megabytes read only by the catalog home and profiles


def summary_source(text: str) -> str:
    """Fingerprint of the English summary a translation was written from."""
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]


def current_translations(discoveries: dict, root: Path) -> dict:
    """A translation written for an older English summary is left out, so the page shows the current English text."""
    path = root / 'data' / 'discoveries.json'
    if not path.exists():  # a page-only build without the catalog keeps the layer as it is
        return {entry_id: {'summary': row['summary']} for entry_id, row in discoveries.items()}
    english = {r['id']: r['summary'] for r in json.loads(path.read_text(encoding='utf-8'))}
    return {entry_id: {'summary': row['summary']} for entry_id, row in discoveries.items()
            if entry_id in english and row.get('source') == summary_source(english[entry_id])}


def discoveries_script(discoveries: dict) -> str:
    return 'globalThis.AST_DISCOVERIES=' + json.dumps(discoveries, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c') + ';\n'


def runtime_script(lang: str, messages: dict) -> str:
    root = '' if lang == 'en' else '../'
    payload = {
        'AST_MESSAGES': messages,
    }
    raw = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    intl = LOCALE_META[lang]['intl']
    return (
        'Object.assign(globalThis,' + raw + ');'
        f'globalThis.AST_SITE_ROOT={json.dumps(root)};'
        f'globalThis.AST_INTL_LOCALE={json.dumps(intl)};'
        'if(globalThis.CatalogUI){CatalogUI.messages=AST_MESSAGES;CatalogUI.dateLocale=AST_INTL_LOCALE;}\n'
    )


def runtime_tag(lang: str, page: str, body: str) -> str:
    """One cacheable bundle per language instead of ~2.4 MB inlined into every page."""
    digest = hashlib.sha256(body.encode('utf-8')).hexdigest()[:12]
    # 404.html resolves against a site-root <base>.
    src = f'{lang}/{RUNTIME_FILE}' if page == '404.html' else RUNTIME_FILE
    return f'<script src="{src}?v={digest}"></script>'


def discoveries_tag(body: str) -> str:
    return f'<script src="{DISCOVERIES_FILE}?v={hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]}"></script>'


def refresh_embedded_detection(text: str, pages: tuple[str, ...]) -> str:
    """Replace an already-inserted copy of the detector with the current one."""
    if 'astResolveLanguage' not in text:
        return text
    # Replace the head detector as a unit: historical callers read browser/storage hints.
    return re.sub(r'<script>\s*(?:globalThis\.astCleanPath|globalThis\.astResolveLanguage).*?</script>',
                  lambda _: detect_html(pages), text, count=1, flags=re.S)


TITLE_SUFFIX = ' · AI Science Tracker'


def snippet_width(text: str) -> int:
    """Search-snippet length; a CJK character takes about two Latin character widths (as tests/test_seo.py counts)."""
    return sum(2 if '\u2e80' <= ch <= '\u9fff' or '\uff00' <= ch <= '\uffef' else 1 for ch in text)


def fit_locale_title(page_html: str, limit: int = 60) -> str:
    """Drop the site suffix from a translated title that would not fit a search result, as fit_title does for English."""
    def fix(match: re.Match) -> str:
        title = html.unescape(match[1])
        if snippet_width(title) > limit:
            title = title.removesuffix(TITLE_SUFFIX)
        return f'<title>{html.escape(title, quote=False)}</title>'
    return re.sub(r'<title>(.*?)</title>', fix, page_html, count=1, flags=re.S)


def retarget_head(page_html: str, page: str, lang: str, table: dict | None = None) -> str:
    meta = LOCALE_META[lang]
    page_html = fit_locale_title(page_html)
    page_html = re.sub(r'<html lang="en"', f'<html lang="{meta["html"]}"', page_html, count=1)
    if page != '404.html':
        english = public_url(page, 'en')
        local = public_url(page, lang)
        page_html = page_html.replace(f'<link rel="canonical" href="{english}">', f'<link rel="canonical" href="{local}">')
        page_html = page_html.replace(f'<meta property="og:url" content="{english}">', f'<meta property="og:url" content="{local}">')
        page_html = page_html.replace('"inLanguage":"en"', f'"inLanguage":"{meta["html"]}"')
        # Page JSON-LD must describe the language edition a crawler actually sees.
        heading = re.search(r'<h1[^>]*>([^<]+)</h1>', page_html)
        description = re.search(r'<meta name="description" content="([^"]*)">', page_html)
        table = table or {}
        def local_page(match):
            value = json.loads(match[1])
            kind = value.get('@type') if isinstance(value, dict) else None
            if kind == 'CollectionPage' and page in {'dossiers.html', 'models.html'}:
                if heading:
                    value['name'] = html.unescape(heading[1])
                if description:
                    value['description'] = html.unescape(description[1])
            elif page == CVE_DISCLOSURE_ARTICLE and kind is None and isinstance(value, dict):
                for node in value.get('@graph', []):
                    if node.get('@type') == 'Article' and node.get('url') == english:
                        node.update({'@id': local + '#article', 'url': local, 'inLanguage': meta['html'],
                                     'mainEntityOfPage': {'@type': 'WebPage', '@id': local}})
                        if heading:
                            node['headline'] = html.unescape(heading[1])
                        if description:
                            node['description'] = html.unescape(description[1])
                    elif node.get('@type') == 'BreadcrumbList' and heading:
                        trail = node['itemListElement']
                        trail[0]['item'] = BASE + lang + '/'
                        trail[1]['name'] = table.get('Articles', 'Articles')
                        trail[-1].update({'name': html.unescape(heading[1]), 'item': local})
                payload = json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
                return '<script type="application/ld+json">' + payload + '</script>'
            elif kind == 'WebPage' and value.get('url') == english:
                title = table.get(value.get('name', '') + TITLE_SUFFIX) or table.get(value.get('name', ''))
                if isinstance(title, str):
                    value['name'] = title.removesuffix(TITLE_SUFFIX)
                if isinstance(table.get(value.get('description')), str):
                    value['description'] = table[value['description']]
            else:
                return match[0]
            value['url'] = local
            value['inLanguage'] = meta['html']
            trail = value.get('breadcrumb', {}).get('itemListElement', [])
            if len(trail) == 2:
                trail[0]['item'] = BASE + lang + '/'
                trail[1]['name'], trail[1]['item'] = value['name'], local
            payload = json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
            return '<script type="application/ld+json">' + payload + '</script>'
        page_html = re.sub(r'<script type="application/ld\+json">\s*(.*?)\s*</script>',
                           local_page, page_html, flags=re.S)
    # Every translated page, 404 included, declares its own primary locale; English becomes an alternate.
    page_html = page_html.replace(
        f'<meta property="og:locale" content="{LOCALE_META["en"]["og"]}">',
        f'<meta property="og:locale" content="{meta["og"]}">')
    page_html = page_html.replace(
        f'<meta property="og:locale:alternate" content="{meta["og"]}">',
        f'<meta property="og:locale:alternate" content="{LOCALE_META["en"]["og"]}">')
    return page_html


def benchmark_message_keys(root: Path) -> set[str]:
    """Descriptive source strings that assets/public-benchmarks.js passes through tr(): the selection label after
    " · " in a source name and the attribution sentence (third-party names inside it stay as written)."""
    folder = root / 'data' / 'benchmarks'
    keys: set[str] = set()
    if not folder.is_dir():
        return keys
    for path in folder.glob('*.json'):
        data = json.loads(path.read_text(encoding='utf-8'))
        for source in data.get('sources', []):
            keys.update(source[field] for field in ('scope', 'selection', 'maintenance', 'attribution') if isinstance(source.get(field), str))
            if ' · ' in source.get('name', ''):
                keys.add(source['name'].split(' · ', 1)[1])
        for record in data.get('records', []):
            keys.update(record[field] for field in ('direction', 'date_basis', 'unit', 'caution') if isinstance(record.get(field), str))
    return keys


def manifest_message_keys(root: Path) -> set[str]:
    """Texts that assets/dataset.js translates at runtime from the component manifest (not from a tr() call).

    Benchmark components carry source-written names and scopes, so only their shared notes are translated."""
    path = root / 'api' / 'v1' / 'manifest.json'
    if not path.exists():
        return set()
    keys = set()
    for component_id, component in json.loads(path.read_text(encoding='utf-8')).get('components', {}).items():
        fields = ['unit', 'doi_note']
        if not component_id.startswith('benchmark-'):
            fields += ['label', 'coverage']
        elif component_id == 'benchmark-registry':
            fields += ['label', 'coverage']
        else:
            fields.append('coverage')  # benchmark names stay as the source wrote them; the scope sentence is ours
        if not component.get('license_url'):
            fields.append('license')
        keys.update(component[field] for field in fields if isinstance(component.get(field), str))
        keys.update(key.replace('_', ' ') for key in component.get('dates', {}))
    keys.update(benchmark_message_keys(root))
    return keys


def js_message_keys(root: Path | None = None) -> set[str]:
    root = root or ROOT
    keys = manifest_message_keys(root)
    source = site_root(root)
    files = list((source / 'assets').glob('*.js')) + [source / name for name in PAGES if (source / name).exists()]
    files.append(root / 'scripts' / 'i18n_site.py')
    for path in files:
        if not path.exists():
            continue
        for match in TR_CALL.finditer(path.read_text(encoding='utf-8', errors='ignore')):
            keys.add(match.group(2).encode('utf-8').decode('unicode_escape') if '\\' in match.group(2) else match.group(2))
    return keys


def required_keys(root: Path | None = None) -> tuple[set[str], list[str]]:
    """English strings the catalogs must cover, plus prose that is still untranslated."""
    root = root or ROOT
    kept = keep_english()
    needed = set(js_message_keys(root)) | SECURITY_OWN_CELLS
    dossier_keys = load_json(DOSSIER_MESSAGES)
    missing_preview = []
    empty = {}
    for page in TRANSLATED_SOURCE_PAGES:
        path = site_root(root) / page
        if not path.exists():
            continue
        _translated, missing = translate_document(path.read_text(encoding='utf-8'), empty, kept)
        for item in missing:
            template, nums = templatize(item)
            key = template if nums and item not in dossier_keys else item
            needed.add(key)
            missing_preview.append(f'{page}: {key}')
    return needed, missing_preview


def sync_english_catalog(root: Path | None = None) -> int:
    root = root or ROOT
    needed, _ = required_keys(root)
    # Texts that scripts translate at runtime must live in the shared bundle, not only in the page-local dossier table.
    needed -= set(load_json(DOSSIER_MESSAGES)) - js_message_keys(root)
    path = MESSAGES / 'en.json'
    current = load_json(path)
    for key in sorted(needed):
        current.setdefault(key, key)
    # Drop keys that the pages no longer use, so a stale translation cannot hide a gap.
    current = {key: current[key] for key in sorted(needed)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return len(current)


def locked_link_errors(root: Path | None = None) -> list[str]:
    """Link text inside a share-page link is never translated: it must be the record's own title, a
    string in keep-english.txt, or wrapped in <span data-i18n> so the translation pass picks it up."""
    root = root or ROOT
    titles = set()
    for name in ('discoveries.json', 'archived-discoveries.json'):
        path = root / 'data' / name
        if path.exists():
            titles.update(row.get('title', '') for row in json.loads(path.read_text(encoding='utf-8')))
    kept = keep_english()
    errors = []
    for page in TRANSLATED_SOURCE_PAGES:
        path = site_root(root) / page
        if not path.exists():
            continue
        text = re.sub(r'<script\b[^>]*>.*?</script>', '', path.read_text(encoding='utf-8'), flags=re.S)
        for match in re.finditer(r'<a\b[^>]*\bhref="(?:\.\./)?share/[^"]*"[^>]*>(.*?)</a>', text, re.S):
            if 'data-i18n' in match.group(1):
                continue
            label = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', match.group(1)))).strip()
            if label not in titles and should_translate(label, kept):
                errors.append(f'{page}: share link text {label!r} is not a record title; mark it data-i18n or keep it English on purpose')
    return errors


def placeholder_problem(key: str, value) -> str:
    """Number placeholders: as many positional {n} as the key, or indexed {1}..{k} within the key's count, never mixed.
    A value without numbers (a singular such as 'mille miliardi') is allowed."""
    if not isinstance(value, str):
        return ''
    need, have = key.count('{n}'), value.count('{n}')
    indexed = [int(i) for i in re.findall(r'\{(\d)\}', value)]
    if indexed:
        return 'mixed or out-of-range numbered placeholders' if have or max(indexed) > need or min(indexed) < 1 else ''
    return f'{have} of {need} number placeholders' if have and have != need else ''


def catalog_errors(root: Path | None = None) -> list[str]:
    root = root or ROOT
    english = load_json(MESSAGES / 'en.json')
    errors = locked_link_errors(root)
    needed, _ = required_keys(root)
    dossier_messages = load_json(DOSSIER_MESSAGES)
    for key in sorted(needed - set(english) - (set(dossier_messages) - js_message_keys(root))):
        errors.append(f'en.json is missing {key!r}')
    for lang in LOCALES:
        for key, translations in dossier_messages.items():
            if not translations.get(lang):
                errors.append(f'dossiers.json is missing {lang} for {key!r}')
        table = load_json(MESSAGES / f'{lang}.json')
        values = [*((key, value[lang]) for key, value in dossier_messages.items() if value.get(lang)), *table.items()]
        errors.extend(f'{lang}: {problem} in {key!r}' for key, value in values
                      for problem in [placeholder_problem(key, value)] if problem)
        # A question in Chinese translates a question: catches swapped values such as a nav label and a Q&A heading.
        if lang == 'zh':
            errors.extend(f'zh: question for a non-question key {key!r}' for key, value in values
                          if isinstance(value, str) and value.rstrip().endswith('？') and not key.rstrip().endswith('?'))
        for key in sorted(set(english) - set(table)):
            errors.append(f'{lang}.json is missing {key!r}')
        for key, value in table.items():
            if not isinstance(value, str) or not value.strip():
                errors.append(f'{lang}.json has an empty value for {key!r}')
        discoveries = load_json(DISCOVERIES / f'{lang}.json')
        for entry_id, row in discoveries.items():
            if not isinstance(row, dict) or not isinstance(row.get('summary', ''), str):
                errors.append(f'{lang} discovery {entry_id} needs a summary string')
    return errors


def write_locale_pages(root: Path | None = None, strict: bool = True) -> None:
    root = root or ROOT
    kept = keep_english()
    english = load_json(MESSAGES / 'en.json')
    problems = []
    dossier_messages = load_json(DOSSIER_MESSAGES)
    for lang in LOCALES:
        table = load_json(MESSAGES / f'{lang}.json')
        discoveries = load_json(DISCOVERIES / f'{lang}.json')
        # English catalog values are the source strings; a locale file may omit nothing checked above.
        merged = dict(table)
        # Editorial strings stay out of the runtime bundle shared by other pages.
        dossier_table = merged | {key: values[lang] for key, values in dossier_messages.items()}
        out_dir = site_root(root) / lang
        out_dir.mkdir(parents=True, exist_ok=True)
        runtime_body = runtime_script(lang, merged)
        (out_dir / RUNTIME_FILE).write_text(runtime_body, encoding='utf-8')
        discoveries_body = discoveries_script(current_translations(discoveries, root))
        (out_dir / DISCOVERIES_FILE).write_text(discoveries_body, encoding='utf-8')
        for page in TRANSLATED_SOURCE_PAGES:
            source = site_root(root) / page
            if not source.exists():
                continue
            text = source.read_text(encoding='utf-8')
            # Markdown companions reproduce only the English article.
            text = re.sub(r'<link rel="alternate" type="text/markdown" href="[^"]+">\n', '', text)
            if 'id="lang-switch"' not in text:
                continue
            has_dossier_copy = 'dossier' in page or page == QA_PAGE or page in (
                'guide.html', 'models.html', 'model-progress.html', 'security.html', 'methodology.html',
                'contributors.html', 'featured.html', CVE_DISCLOSURE_ARTICLE,
            )
            text, missing = translate_document(text, dossier_table if has_dossier_copy else merged, kept, lang)
            text = localize_static_values(text, lang, merged)
            # Bare numbers such as stat tiles are not prose, so the catalogs never see them.
            text = re.sub(r'>(\d{1,3}(?:,\d{3})+)<', lambda m: '>' + group_digits(m.group(1), lang) + '<', text)
            text = localize_dates(text, lang)
            if page == 'index.html':
                text = localize_home_pulse(text, lang, merged)
            if page == 'security.html':
                text = localize_vulnerability_categories(text, merged)
                text = localize_skipped_table_headings(text, merged)
            if missing:
                problems.extend(f'{lang}/{page}: {item}' for item in missing[:8])
                if len(missing) > 8:
                    problems.append(f'{lang}/{page}: {len(missing) - 8} more untranslated strings')
            text = retarget_head(text, page, lang, dossier_table if has_dossier_copy else merged)
            text = mark_switcher(text, lang)
            text = mark_lang_code(text, lang)
            if page != '404.html':
                text = retarget_switcher(text, lang, page)
            if page != '404.html':
                text = rewrite_script_paths(text)
            text = set_dossier_metadata(text, page, lang)
            text = rewrite_attrs(text, lang, page)
            text = clean_home_links(text, home_href(lang))
            if 'dossier' not in page:
                injection = runtime_tag(lang, page, runtime_body) + (discoveries_tag(discoveries_body) if page in ('index.html', 'profile.html') else '')
                text = text.replace('</head>', injection + '\n</head>', 1)
            (out_dir / page).write_text(text, encoding='utf-8')
    if problems and strict:
        preview = '\n'.join(problems[:40])
        raise SystemExit(f'Untranslated prose ({len(problems)}):\n{preview}')
    if english_only_enabled():
        apply_english_only(root)
    # Silence unused in case a locale inherits English explicitly.
    del english


def english_only_enabled() -> bool:
    """Retirement is a separate opt-in release, never the default language policy."""
    return os.environ.get('AST_ENGLISH_ONLY') == '1'


def english_redirect_map() -> dict[str, str]:
    """Map localized routes to their exact English equivalents."""
    return {public_url(page, lang): public_url(page)
            for lang in LOCALES for page in SITEMAP_PAGES if page != 'profile.html'}


def apply_english_only(root: Path | None = None) -> None:
    """Generate compatibility pages; keep translation sources and locale 404 status."""
    root = root or ROOT
    site = site_root(root)
    for path in site.rglob('*.html'):
        if path.relative_to(site).parts[0] in LOCALES:
            continue
        text = path.read_text(encoding='utf-8')
        text = re.sub(r'<link rel="alternate" hreflang="[^"]+"[^>]*>\n?', '', text)
        text = re.sub(r'<meta property="og:locale:alternate"[^>]*>\n?', '', text)
        text = re.sub(r'<details\b[^>]*id="lang-details".*?</details>', '', text, flags=re.S)
        path.write_text(text, encoding='utf-8')
    for lang in LOCALES:
        for page in SITEMAP_PAGES:
            target = public_url(page)
            # Query and fragment belong to the requested page, including deep links.
            script = 'location.replace(' + json.dumps(target) + '+location.search+location.hash);'
            text = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
                    '<meta name="viewport" content="width=device-width, initial-scale=1">'
                    '<meta name="robots" content="noindex,follow">'
                    '<title>Page moved · AI Science Tracker</title>'
                    f'<link rel="canonical" href="{target}">'
                    f'<script>{script}</script></head><body>'
                    f'<p>This page is available in English. <a href="{target}">Continue to the page</a>.</p>'
                    '</body></html>\n')
            (site / lang / page).write_text(text, encoding='utf-8')
        # A custom 404 remains an error response, with root-relative assets and links.
        (site / lang / '404.html').write_text((site / '404.html').read_text(encoding='utf-8'), encoding='utf-8')


def sitemap_entries() -> str:
    """Extra <url> rows for language editions, with hreflang alternates on every static page."""
    if english_only_enabled():
        return ''.join(f'<url><loc>{html.escape(public_url(page), quote=True)}</loc></url>\n'
                       for page in SITEMAP_PAGES)
    rows = []
    for page in SITEMAP_PAGES:
        links = [f'<xhtml:link rel="alternate" hreflang="en" href="{html.escape(public_url(page, "en"), quote=True)}"/>']
        for code in LOCALES:
            links.append(f'<xhtml:link rel="alternate" hreflang="{LOCALE_META[code]["html"]}" href="{html.escape(public_url(page, code), quote=True)}"/>')
        links.append(f'<xhtml:link rel="alternate" hreflang="x-default" href="{html.escape(public_url(page, "en"), quote=True)}"/>')
        block = ''.join(links)
        rows.append(f'<url><loc>{html.escape(public_url(page, "en"), quote=True)}</loc>{block}</url>\n')
        for code in LOCALES:
            rows.append(f'<url><loc>{html.escape(public_url(page, code), quote=True)}</loc>{block}</url>\n')
    return ''.join(rows)


def main() -> None:
    if '--sync-en' in sys.argv:
        count = sync_english_catalog()
        print(f'{count} English message keys')
        return
    errors = catalog_errors() if '--check' in sys.argv or '--sync-en' not in sys.argv else []
    if '--check' in sys.argv:
        if errors:
            raise SystemExit('\n'.join(errors[:50]))
        print('language catalogs cover every English key')
        return
    if errors and '--sync-en' not in sys.argv:
        raise SystemExit('\n'.join(errors[:50]))
    install_english_chrome()
    write_locale_pages()
    print(f'wrote {", ".join(LOCALES)} editions of {len(PAGES)} pages')


if __name__ == '__main__':
    main()
