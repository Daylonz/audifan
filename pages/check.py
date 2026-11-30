"""Check generated Cloudflare Pages output for missing local routes and assets."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote

root = Path(__file__).resolve().parents[1] / 'dist'


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for key in ('href', 'src'):
            if attrs.get(key):
                self.links.append(attrs[key])


missing = Counter()
pages = list(root.rglob('*.html'))
for page in pages:
    parser = Links()
    parser.feed(page.read_text(encoding='utf-8', errors='replace'))
    for url in parser.links:
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        path = unquote(parsed.path)
        if path.startswith('/'):
            target = root / path.lstrip('/')
        else:
            target = page.parent / path
        if not target.is_file() and not (target / 'index.html').is_file():
            missing[(page.relative_to(root).as_posix(), url)] += 1

print(f'{len(pages)} HTML pages; {sum(missing.values())} missing local references')
for (page, url), count in missing.most_common(50):
    print(f'{page}: {url} ({count})')
if missing:
    raise SystemExit(1)
