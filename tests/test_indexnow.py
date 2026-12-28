import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import indexnow


ORIGIN = f'https://{indexnow.HOST}/'


def page(path, text='Page', noindex=False, redirect=None):
    robots = '<meta content="noindex,follow" name="robots">' if noindex else ''
    refresh = f'<meta content="0; url={redirect}" http-equiv="refresh">' if redirect else ''
    return f'<head><link rel="canonical" href="{ORIGIN}{path}">{robots}{refresh}</head><p>{text}</p>'


def sitemap(*paths):
    rows = ''.join(f'<url><loc>{ORIGIN}{path}</loc></url>' for path in paths)
    return f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'


class IndexNowTest(unittest.TestCase):
    def test_persisted_sitemap_fingerprint_is_compatible(self):
        page = '<link href="styles.css?v=ab12"><main data-page-snapshot="12ab"><td>31,969</td>'
        self.assertEqual(indexnow.substantive(page), '<link href="styles.css"><main ><td>0,0</td>')  # digests in data/page-lastmod.json

    def test_menu_and_related_rotation_do_not_count_as_page_changes(self):
        body = '<main><h1>Result</h1></main>'
        menu = '<header class="header"><a href="/">Home</a></header>'
        related = '<section class="sez"><div class="wrap prosa"><h2>Related catalog entries</h2><ul>{}</ul></div></section>'
        self.assertEqual(indexnow.substantive(menu + body), indexnow.substantive(menu.replace('Home', 'New') + body))
        self.assertEqual(indexnow.notification_content(body + related.format('<li>A</li>')),
                         indexnow.notification_content(body + related.format('<li>B</li>')))

    def test_material_numbers_survive_build_noise_filter(self):
        for old, new in (
            ('<td>31,969</td>', '<td>32,489</td>'),
            ('<time>2021</time>', '<time>2022</time>'),
            ('<p class="lead">12 discoveries from 2020</p>', '<p class="lead">13 discoveries from 2020</p>'),
            ('<a href="https://example.org/paper?v=abcd">', '<a href="https://example.org/paper?v=bcde">'),
        ):
            with self.subTest(old=old):
                self.assertNotEqual(indexnow.notification_content(old), indexnow.notification_content(new))

    def test_snapshot_asset_versions_and_plain_catalog_counter_are_ignored(self):
        old = ('<link href="styles.css?v=ab12"><script src="../assets/catalog-data.js?v=ab12"></script>'
               '<main data-page-snapshot="ab12"><p class="lead">191 discoveries</p>')
        new = old.replace('ab12', 'cd34').replace('191', '192')
        self.assertEqual(indexnow.notification_content(old), indexnow.notification_content(new))

    def test_shared_header_and_footer_are_ignored_but_main_is_not(self):
        page = ('<header class="header"><nav><a href="/">Home</a></nav></header>'
                '<main><header><h1>Result</h1></header></main>'
                '<footer class="footer"><a href="/about.html">About</a></footer>')
        chrome = page.replace('Home</a>', 'Home</a><a href="/new.html">New</a>').replace('About', 'Contact')
        self.assertEqual(indexnow.notification_content(page), indexnow.notification_content(chrome))
        self.assertNotEqual(indexnow.notification_content(page),
                            indexnow.notification_content(page.replace('Result', 'Other')))

    def test_shared_homepage_totals_preserve_date_and_wording(self):
        for lead in ('<b>5548 discoveries</b> in 12 fields and 3117 organizations since 2020',
                     '<b>5548 scoperte</b> in 12 campi e 3117 organizzazioni dal 2020'):
            old = '<p class="lead" id="lead">' + lead + '</p>'
            new = old.replace('5548', '5549').replace('12', '13').replace('3117', '3116')
            with self.subTest(lead=lead):
                self.assertEqual(indexnow.notification_content(old), indexnow.notification_content(new))
                self.assertNotEqual(indexnow.notification_content(old),
                                    indexnow.notification_content(new.replace('2020', '2021')))

    def test_public_url_transitions_across_layout_move(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(indexnow, 'ROOT', Path(directory)):
            root = Path(directory)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, text=True).strip()

            def snapshot(files):
                for path, contents in files.items():
                    target = root / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(contents)
                git('add', '-A')
                return git('write-tree')

            git('init', '-q')
            stable = page('stable.html')
            old_stub = page('stable.html', redirect='stable.html')
            old = {
                'sitemap.xml': sitemap('', 'it/', 'profiles/index.html', 'deleted.html', 'retired.html',
                                       'stable.html', 'delisted.html', 'directory/'),
                'index.html': page(''), 'it/index.html': page('it/'), 'profiles/index.html': page('profiles/index.html'),
                'stable.html': stable, 'deleted.html': page('deleted.html'), 'retired.html': page('retired.html'),
                'old-name.html': page('old-name.html', noindex=True),
                'old-stub.html': old_stub,
                'retargeted.html': old_stub, 'removed-stub.html': old_stub,
                'listed.html': page('listed.html'), 'delisted.html': page('delisted.html'),
                'directory/index.html': page('directory/index.html'),
                '404.html': page('404.html'), 'it/404.html': page('it/404.html'),
            }
            base = snapshot(old)
            for name in old:
                (root / name).unlink()
            head = snapshot({'site/' + path: contents for path, contents in {
                'sitemap.xml': sitemap('', 'it/', 'profiles/index.html', 'new-name.html', 'stable.html',
                                       'listed.html', 'directory/index.html'),
                'index.html': page('', 'New home'), 'it/index.html': page('it/', 'Nuova'),
                'profiles/index.html': page('profiles/index.html', 'New profiles'), 'stable.html': stable,
                'retired.html': page('retired.html', noindex=True), 'new-name.html': page('new-name.html'),
                'old-name.html': page('new-name.html', redirect='new-name.html'),
                'old-stub.html': old_stub.replace('0; url=stable.html', f'1; URL={ORIGIN}stable.html'),
                'retargeted.html': page('new-name.html', redirect='new-name.html'),
                'listed.html': page('listed.html'), 'delisted.html': page('delisted.html'),
                'directory/index.html': page('directory/index.html'),
                'invented-stub.html': old_stub, 'new-noindex.html': page('new-noindex.html', noindex=True),
                'internal.html': '<p>Internal fixture</p>',
                '404.html': page('404.html', 'Updated'), 'it/404.html': page('it/404.html', 'Updated'),
            }.items()})
            expected = ('', 'it/', 'profiles/index.html', 'deleted.html', 'retired.html',
                        'new-name.html', 'old-name.html', 'retargeted.html', 'removed-stub.html',
                        'listed.html', 'delisted.html', 'directory/', 'directory/index.html')
            self.assertEqual(indexnow.changed_urls(base, head), sorted(ORIGIN + path for path in expected))

    def test_large_template_change_keeps_moves_and_changed_records(self):
        old, new, same, changed = [ORIGIN + 'share/' + i + '.html' for i in ('old','new','same','changed')]
        result = indexnow.material_changes([old,new,same,changed], [old,same,changed], [new,same,changed],
                                           {'same':1,'changed':1}, {'same':1,'changed':2})
        self.assertEqual(result, sorted([old,new,changed]))

    def test_live_sitemap_canonical_and_indexing_directives(self):
        from email.message import Message
        from io import BytesIO

        pages = {'': page(''), 'a': page('a', noindex=True), 'b': page('b'),
                 'c': page('c', redirect='a'), 'd': page('a'), 'e': page('e', noindex=True).replace('robots', 'googlebot')}

        def fetch(url, timeout):
            key = url[len(ORIGIN):]
            text = sitemap(*pages) if key == 'sitemap.xml' else pages[key]
            response = BytesIO(text.encode())
            response.status = 200
            response.geturl = lambda: url
            response.headers = Message()
            if key == 'b':
                response.headers['X-Robots-Tag'] = 'follow'
                response.headers['X-Robots-Tag'] = 'bingbot: NOINDEX'
            return response

        urls = [ORIGIN + path for path in pages] + [ORIGIN, ORIGIN + 'retired']
        self.assertEqual(indexnow.eligible_urls(urls, fetch), [ORIGIN])

    def test_default_fetch_identifies_client_without_following_redirects(self):
        from email.message import Message
        from io import BytesIO
        from urllib.error import HTTPError
        from urllib.request import HTTPSHandler, build_opener
        from urllib.response import addinfourl

        requests = []
        blocked = {}

        class Responses(HTTPSHandler):
            def https_open(self, request):
                url = request.full_url
                requests.append((url, request.get_header('User-agent')))
                status = blocked.get(url, 200)
                headers = Message()
                if status in (301, 302, 307, 308):
                    headers['Location'] = ORIGIN + 'redirect-target'
                body = sitemap('', 'entry') if url.endswith('sitemap.xml') else page('entry')
                response = addinfourl(BytesIO(body.encode()), headers, url, status)
                response.msg = 'OK'
                return response

        def opener(*handlers):
            return build_opener(*handlers, Responses())

        with patch.object(indexnow.urllib.request, 'build_opener', side_effect=opener), \
                patch('socket.create_connection', side_effect=AssertionError('Unexpected network request')):
            self.assertEqual(indexnow.eligible_urls([ORIGIN + 'entry']), [ORIGIN + 'entry'])
            self.assertEqual(requests, [
                (ORIGIN + 'sitemap.xml', 'AI-Science-Tracker-IndexNow/1.0'),
                (ORIGIN + 'entry', 'AI-Science-Tracker-IndexNow/1.0'),
            ])
            for url in (ORIGIN + 'sitemap.xml', ORIGIN + 'entry'):
                for status in (301, 302, 307, 308, 403):
                    with self.subTest(url=url, status=status):
                        requests.clear()
                        blocked.clear()
                        blocked[url] = status
                        with self.assertRaises(HTTPError) as raised:
                            indexnow.eligible_urls([ORIGIN + 'entry'])
                        self.assertEqual(raised.exception.code, status)
                        self.assertEqual(requests[-1][0], url)
                        self.assertNotIn(ORIGIN + 'redirect-target', [r[0] for r in requests])

    def test_every_batch_is_submitted_and_failures_propagate(self):
        urls = [ORIGIN + str(i) for i in range(10001)]
        with patch.object(indexnow, 'release_urls', return_value=urls), patch('urllib.request.urlopen') as send:
            send.return_value.__enter__.return_value.status = 200
            with self.assertRaisesRegex(ValueError, 'limit exceeded'):
                indexnow.main('base', 'head')
            send.assert_not_called()
            indexnow.send_batches(urls)
            batches = [json.loads(call.args[0].data)['urlList'] for call in send.call_args_list]
            self.assertEqual(batches, [urls[:10000], urls[10000:]])
            send.side_effect = [send.return_value, OSError('unavailable')]
            with self.assertRaises(OSError):
                indexnow.send_batches(urls)
            send.side_effect = None
            send.return_value.__enter__.return_value.status = 204
            with self.assertRaisesRegex(RuntimeError, 'HTTP 204'):
                indexnow.send_batches(urls)


if __name__ == '__main__':
    unittest.main()
