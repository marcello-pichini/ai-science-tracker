#!/usr/bin/env python3
"""Notify IndexNow of public pages changed between two deployed Git snapshots.

Usage: indexnow.py BASE_SHA HEAD_SHA   (the key file <key>.txt sits in the site root)
"""
import json
import re
import subprocess
import sys
import urllib.request
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin

from site_paths import site_root
from share_paths import share_slug

ROOT = Path(__file__).resolve().parent.parent
HOST = 'aisciencetracker.org'
ORIGIN = f'https://{HOST}/'
KEY = next(p.stem for p in site_root(ROOT).glob('*.txt') if re.fullmatch(r'[0-9a-f]{32}', p.stem))


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def without_chrome(text):
    # A menu or footer edit rewrites every page without changing what any page says.
    return re.sub(r'<(header|footer) class="\1">.*?</\1>', '', text, flags=re.S)


def substantive(text):
    # Sitemap digest, persisted in data/page-lastmod.json by generate_share.py.
    text = re.sub(r'data-page-snapshot="[0-9a-f]+"|\?v=[0-9a-f]+', '', without_chrome(text))
    return re.sub(r'\d+', '0', text)


def notification_content(text):
    text = re.sub(r' data-page-snapshot="[0-9a-f]+"', '', without_chrome(text))
    # Related links on a discovery page rotate as the catalog grows; the record itself did not change.
    text = re.sub(r'<section class="sez"><div class="wrap prosa"><h2>Related catalog entries</h2>.*?</section>',
                  '', text, flags=re.S)
    # Only local stylesheet/script versions, never query parameters on cited sources.
    text = re.sub(r'(\b(?:href|src)="(?!//)[.\w/-]+\.(?:css|js))\?v=[0-9a-f]+"', r'\1"', text)
    # The generated home lead in each language displays the same three catalog totals.
    # Keep its date, wording, and all numbers elsewhere (including profile-specific counts).
    text = re.sub(
        r'(<p class="lead" id="lead"><b>)[\d,]+'
        r'( (?:discoveries|scoperte|Entdeckungen|découvertes|descubrimientos)</b> [^\d<]+ )[\d,]+'
        r'( [^\d<]+ )[\d,]+( (?:organizations|organizzazioni|Organisationen|organisations|organizaciones)\b)',
        r'\1#\2#\3#\4', text)
    return re.sub(r'(<p class="lead">)[\d,]+( discoveries</p>)', r'\1#\2', text)


def snapshot(revision):
    blobs = {}
    for entry in git('ls-tree', '-rz', revision).split('\0'):
        if entry:
            info, path = entry.split('\t', 1)
            if path.endswith('.html') or path in ('site/sitemap.xml', 'sitemap.xml'):
                blobs[path] = info.split()[-1]
    prefix = 'site/' if 'site/sitemap.xml' in blobs else ''
    sitemap = ET.fromstring(git('show', f'{revision}:{prefix}sitemap.xml'))
    urls = {}
    for loc in sitemap.findall('{*}url/{*}loc'):
        url = loc.text
        if url and url.startswith(ORIGIN):
            path = unquote(url[len(ORIGIN):])
            urls[path + 'index.html' if url.endswith('/') else path] = url
    pages = {path[len(prefix):]: blob for path, blob in blobs.items()
             if path.startswith(prefix) and path.endswith('.html')}
    return pages, urls


class PageHead(HTMLParser):
    def __init__(self, text, address):
        super().__init__()
        self.address = address
        self.canonical = None
        self.refresh = None
        self.noindex = False
        self.feed(text.partition('</head>')[0])

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'link' and 'canonical' in (attrs.get('rel') or '').lower().split():
            self.canonical = attrs.get('href')
        if tag == 'meta':
            content = attrs.get('content') or ''
            if (attrs.get('http-equiv') or '').lower() == 'refresh':
                target = re.search(r';\s*url\s*=\s*(.*)', content, re.I)
                self.refresh = urljoin(self.address, target[1].strip(' \'"')) if target else self.address
            if (attrs.get('name') or '').lower() in ('robots', 'bingbot', 'googlebot', 'yepbot'):
                self.noindex |= bool({'none', 'noindex'}.intersection(re.split(r'[,\s]+', content.lower())))


def read_blob(batch, blob):
    if not blob:
        return ''
    batch.stdin.write(blob.encode() + b'\n')
    batch.stdin.flush()
    header = batch.stdout.readline().split()
    if len(header) != 3 or header[1] != b'blob':
        raise ValueError(f'Cannot read Git blob {blob}')
    content = batch.stdout.read(int(header[2]))
    if batch.stdout.read(1) != b'\n':
        raise ValueError(f'Incomplete Git blob {blob}')
    return content.decode('utf-8')


def changed_urls(base, head):
    before, old_urls = snapshot(base)
    after, new_urls = snapshot(head)
    urls = set()
    # Catalog releases can rewrite thousands of files. Stream just the changed blobs
    # through one git process, keeping only the current pair of pages in memory.
    with subprocess.Popen(['git', 'cat-file', '--batch'], cwd=ROOT,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as batch:
        for path in before.keys() | after.keys():
            old_blob, new_blob = before.get(path), after.get(path)
            old_url, new_url = old_urls.get(path), new_urls.get(path)
            if path.split('/')[-1] == '404.html' or (not old_blob and not new_url):
                continue
            if old_blob == new_blob and old_url == new_url:
                continue
            old, new = read_blob(batch, old_blob), read_blob(batch, new_blob)
            if old_url == new_url and notification_content(old) == notification_content(new):
                continue
            address = ORIGIN + quote(path)
            new_head = PageHead(new, address)
            if new_blob and new_url and not new_head.noindex and new_head.refresh is None:
                urls.add(new_url)
            if old_url:
                urls.add(old_url)
            elif old_blob and (not new_blob or new_head.refresh is not None):
                # Even an unlisted, noindex organization page may have public links.
                # Notify its former address when retired, never the target on its behalf.
                old_head = PageHead(old, address)
                if old_head.refresh is None and old_head.canonical == address:
                    urls.add(address)
                elif old_head.refresh is not None and old_head.refresh != new_head.refresh:
                    urls.add(address)
    return sorted(urls)


def material_changes(urls, before, after, old_records, new_records):
    """For template-wide diffs, notify location and record changes only."""
    affected = set(before) ^ set(after)
    affected.update(ORIGIN + 'share/' + quote(share_slug(key)) + '.html'
                    for key in old_records.keys() | new_records.keys()
                    if old_records.get(key) != new_records.get(key))
    return sorted(set(urls) & affected)


def release_urls(base, head):
    urls = changed_urls(base, head)
    if len(urls) <= 100:
        return urls

    def records(revision):
        data = {}
        for name in ('discoveries', 'archived-discoveries'):
            for row in json.loads(git('show', f'{revision}:data/{name}.json')):
                data[row['id']] = (name, row)
        for key, value in json.loads(git('show', f'{revision}:data/plain-language.json'))['records'].items():
            data[key] = (data.get(key), value)
        return data

    previous = set(snapshot(base)[1].values())
    current = set(snapshot(head)[1].values())
    selected = material_changes(urls, previous, current, records(base), records(head))
    # A bulk change in listing policy is already reflected in the published sitemap.
    # Preserve normal small moves. Never queue a site-wide withdrawal.
    if len(previous - current) > 100:
        selected = [url for url in selected if url in current]
        if ORIGIN in urls and ORIGIN in current and ORIGIN not in selected:
            selected.append(ORIGIN)
    print(f'Large page change: selected {len(selected)} location or record changes from {len(urls)} URLs.')
    return selected


class DirectOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def eligible_urls(urls, fetch=None):
    """Use the deployed English sitemap and verify the actual response before notifying."""
    if not urls:
        return []
    if fetch is None:
        opener = urllib.request.build_opener(DirectOnly())
        opener.addheaders = [('User-Agent', 'AI-Science-Tracker-IndexNow/1.0')]
        fetch = opener.open
    with fetch(ORIGIN + 'sitemap.xml', timeout=20) as response:
        sitemap = ET.fromstring(response.read())
    listed = {row.findtext('{*}loc') for row in sitemap.findall('{*}url')}
    if ORIGIN not in listed:
        raise ValueError('Unexpected public sitemap')
    eligible = []
    for url in sorted(set(urls) & listed):
        parsed = urlsplit(url)
        if not url.startswith(ORIGIN) or parsed.fragment or parsed.query:
            continue
        with fetch(url, timeout=20) as response:
            if response.status != 200 or response.geturl() != url:
                raise ValueError('Unexpected page response')
            directives = ','.join(response.headers.get_all('X-Robots-Tag', []))
            if re.search(r'\b(noindex|none)\b', directives, re.I):
                continue
            page = PageHead(response.read().decode('utf-8'), url)
            if page.canonical == url and not page.noindex and page.refresh is None:
                eligible.append(url)
    return eligible


def main(base, head):
    urls = release_urls(base, head)
    if len(urls) > 100:
        raise ValueError(f'Automatic notification limit exceeded ({len(urls)} URLs). No request sent.')
    urls = eligible_urls(urls)
    if not urls:
        print('No eligible changed pages.')
        return
    send_batches(urls)


def send_batches(urls):
    for start in range(0, len(urls), 10000):
        batch = urls[start:start + 10000]
        body = json.dumps({'host': HOST, 'key': KEY, 'keyLocation': f'{ORIGIN}{KEY}.txt',
                           'urlList': batch}).encode()
        req = urllib.request.Request('https://www.bing.com/indexnow', body,
                                     {'Content-Type': 'application/json; charset=utf-8'})
        with urllib.request.urlopen(req, timeout=30) as response:
            if response.status not in (200, 202):
                raise RuntimeError(f'Unexpected IndexNow response: HTTP {response.status}')
            print(f'IndexNow: batch {start // 10000 + 1}, {len(batch)} URLs, HTTP {response.status}')


if __name__ == '__main__':
    main(*sys.argv[1:3])
