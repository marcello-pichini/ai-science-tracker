#!/usr/bin/env python3
"""Serve the working website at its public URL paths for local development."""

import argparse
import io
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SHARED_PATHS = frozenset(('api', 'data', 'docs', 'schema', 'CHANGELOG.md',
                          'CITATION.cff', 'LICENSE', 'LICENSE-CODE', 'README.md'))


class SiteHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.md': 'text/markdown; charset=utf-8'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT / 'site', **kwargs)

    def send_head(self):
        path = Path(self.translate_path(self.path))
        if path.parent in (ROOT / 'site/profiles', ROOT / 'site/share') and not path.exists():
            from profile_redirects import moved, routes
            from share_paths import SLUGS
            target = routes().get(path.name) if path.parent.name == 'profiles' else None
            if path.parent.name == 'share' and path.suffix == '.html' and path.stem in SLUGS:
                target = f'../share/{SLUGS[path.stem]}.html'
            if target:
                body = moved(target).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                return io.BytesIO(body)
        # The English package adds the shared link without rewriting each source page.
        site = ROOT / 'site'
        page = path / 'index.html' if path.is_dir() and self.path.split('?')[0].endswith('/') else path
        if (page.parent in (site, site / 'profiles', site / 'share') and page.suffix == '.html'
                and page.is_file() and (site / 'ai-safety.html').is_file()):
            from safety_navigation import safety_navigation
            body = safety_navigation(page.read_text(encoding='utf-8'), '' if page.parent == site else '../').encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            return io.BytesIO(body)
        return super().send_head()

    def translate_path(self, path):
        site = Path(self.directory)
        target = Path(super().translate_path(path))
        relative = target.relative_to(site)
        if relative.parts and relative.parts[0] in SHARED_PATHS:
            return str(site.parent / relative)
        return str(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8800)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), SiteHandler) as server:
        print(f'Preview at http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()


if __name__ == '__main__':
    main()
