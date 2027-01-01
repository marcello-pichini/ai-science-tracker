"""Small English Markdown pilot. Only listed pages may advertise a companion."""
from html.parser import HTMLParser
import re
from urllib.parse import urljoin

from share_paths import share_slug

PILOT = ('2021-11-exominer', '2023-11-graphcast')
DOSSIER = 'astronomy-dossier'
LICENSE = ('Catalog text © [AI Science Tracker](https://aisciencetracker.org/) '
           '([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). '
           'Original sources retain their own terms.')


def plain(text):
    return re.sub(r'([\\`*_\[\]<>~])', r'\\\1', text.replace('&', '&amp;'))


def entry(row, url, modified):
    evidence = row['evidence']
    links = {row['source_url']: 'Original source'}
    if row.get('paper_url'):
        links.setdefault(row['paper_url'], 'Paper')
    for href in evidence['evidence_urls']:
        links.setdefault(href, 'Evidence')
    sources = '\n'.join(f'- [{label}](<{href}>)' for href, label in links.items())
    return f"""# {plain(row['title'])}

{row['id']} · Published {row['publication_date']} · Entry updated {modified}

{plain(row['organization'])} · {plain(evidence['publication_status'])}

{plain(row['summary'])}

## AI contribution

{plain(row['ai_technology'])} — {plain(evidence['ai_role'])}

## What was tested

Test type — {plain(evidence['test_type'])}

{plain(evidence['tested'])}

## Limits

{plain(evidence['unknown'])}

## Sources

{sources}

Cite the original source and credit discovery via [AI Science Tracker]({url}).

{LICENSE}
"""


class Astronomy(HTMLParser):
    """Keep the English article, including chart labels, caveats and source links."""
    blocks = {'h1': '# ', 'h2': '## ', 'h3': '### ', 'p': '', 'li': '- '}

    def __init__(self, url):
        super().__init__()
        self.url = url
        self.lines = []
        self.ids = set()
        self.block = None

    def handle_starttag(self, tag, attrs):
        if tag in self.blocks:
            self.block = tag
            self.parts = []
        elif tag == 'a' and self.block:
            href = dict(attrs)['href']
            if href.startswith('/#discovery='):
                self.ids.add(href.split('=', 1)[1])
            self.href = urljoin(self.url, href)
            self.parts.append('[')

    def handle_data(self, data):
        if self.block:
            self.parts.append(plain(data))

    def handle_endtag(self, tag):
        if tag == 'a' and self.block:
            self.parts.append(f'](<{self.href}>)')
        elif tag == self.block:
            self.lines.append(self.blocks[tag] + ''.join(self.parts).strip())
            self.block = None


def astronomy(page, url, active):
    article = Astronomy(url)
    article.feed(page[page.index('<h1 '):page.index('</main>')])
    article.close()
    if not article.ids or not article.ids <= active:
        return None
    return '\n\n'.join([*article.lines, f'[{DOSSIER}]({url}) · AI Science Tracker',
                          'Cite the original studies and credit the linked dossier for comparisons.',
                          LICENSE]) + '\n'


def generate(site, items, eligible, base, modified, retracted):
    active = {r['id']: r for r in items if not retracted(r) and r.get('status', 'active') == 'active'}
    sections = {}
    paths = {f'share/{share_slug(key)}': key for key in PILOT}
    paths[DOSSIER] = None
    for path, key in paths.items():
        html = site / (path + '.html')
        md = site / (path + '.md')
        url = base + path
        alternate = f'<link rel="alternate" type="text/markdown" href="{url}.md">\n'
        original = html.read_text() if html.exists() else ''
        page = original.replace(alternate, '')
        content = None
        if f'<link rel="canonical" href="{url}.html">' in page and 'noindex' not in page.lower():
            if key is None:
                content = astronomy(page, url + '.html', active.keys())
                category, title = 'Dossiers', 'Astronomy'
            elif key in active and key in eligible:
                row = active[key]
                content = entry(row, url + '.html', modified(row))
                category, title = row['field'].title(), row['title']
        if content:
            md.write_text(content)
            sections.setdefault(category, []).append(f'- [{plain(title)}]({url}.md)')
            page = page.replace('</head>', alternate + '</head>', 1)
        elif md.exists():
            md.unlink()
        if page != original:
            html.write_text(page)
    # A slug migration must not leave the old companion accessible.
    for old in (site / 'share').glob('*.md'):
        if 'share/' + old.stem not in paths and old.read_text().endswith(LICENSE + '\n'):
            old.unlink()
    lines = ['# AI Science Tracker evidence in Markdown', 'Selected entries and dossiers.']
    for category, links in sorted(sections.items()):
        lines.extend(['## ' + category, '\n'.join(links)])
    (site / 'evidence.md').write_text('\n\n'.join(lines) + '\n')
