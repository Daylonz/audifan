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
scripts = list(root.rglob('*.js')) + list(root.rglob('*.mjs'))
if scripts:
    raise SystemExit(f'Unexpected JavaScript upload files: {scripts}')
files = list(root.rglob('*'))
files = [file for file in files if file.is_file()]
if len(files) > 1000:
    raise SystemExit(f'Dashboard upload limit exceeded: {len(files)} files')
oversized = [file for file in files if file.stat().st_size > 25 * 1024 * 1024]
if oversized:
    raise SystemExit(f'Cloudflare asset size limit exceeded: {oversized}')
garden = (root / 'community/gardentimer/index.html').read_text(encoding='utf-8')
if '<script type="module">' not in garden or 'function deadlineFor(' not in garden:
    raise SystemExit('Garden timer script was not embedded')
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

print(f'{len(pages)} HTML pages; {len(files)} total files; {sum(missing.values())} missing local references')
for (page, url), count in missing.most_common(50):
    print(f'{page}: {url} ({count})')
if missing:
    raise SystemExit(1)
