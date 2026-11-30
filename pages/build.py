"""Generate the read-only Audifan archive for Cloudflare Pages."""
from __future__ import annotations

import html
import re
import shutil
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
SQL = (ROOT / "data.sql").read_text(encoding="utf-8", errors="replace")


def rows(table):
    pattern = re.compile(r"INSERT INTO `" + re.escape(table) + r"`\s*\(([^)]*)\)\s*VALUES\s*", re.I)
    result = []
    for match in pattern.finditer(SQL):
        columns = re.findall(r"`([^`]+)`", match.group(1))
        i = match.end()
        while True:
            while SQL[i].isspace() or SQL[i] == ",":
                i += 1
            if SQL[i] == ";":
                break
            if SQL[i] != "(":
                raise ValueError(f"Malformed {table} row")
            i += 1
            values = []
            while True:
                while SQL[i].isspace():
                    i += 1
                if SQL[i] == "'":
                    i += 1
                    chars = []
                    while True:
                        c = SQL[i]
                        if c == "\\":
                            i += 1
                            chars.append({"n": "\n", "r": "\r", "t": "\t", "0": ""}.get(SQL[i], SQL[i]))
                        elif c == "'" and SQL[i + 1] == "'":
                            chars.append("'")
                            i += 1
                        elif c == "'":
                            i += 1
                            break
                        else:
                            chars.append(c)
                        i += 1
                    value = "".join(chars)
                else:
                    end = i
                    while SQL[end] not in ",)":
                        end += 1
                    raw = SQL[i:end].strip()
                    value = None if raw.upper() == "NULL" else int(raw) if re.fullmatch(r"-?\d+", raw) else raw
                    i = end
                values.append(value)
                while SQL[i].isspace():
                    i += 1
                if SQL[i] == ")":
                    i += 1
                    break
                if SQL[i] != ",":
                    raise ValueError(f"Malformed {table} field")
                i += 1
            if len(values) != len(columns):
                raise ValueError(f"Unexpected {table} column count")
            result.append(dict(zip(columns, values)))
    if not result:
        raise ValueError(f"No {table} data")
    return result


def esc(value):
    return html.escape(str(value if value is not None else ""), quote=True)


class TextOnly(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "iframe", "form"}:
            self.hidden += 1
        elif not self.hidden and tag in {"br", "p", "li", "div", "h2", "h3"}:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "iframe", "form"}:
            self.hidden = max(0, self.hidden - 1)
        elif not self.hidden and tag in {"p", "li", "div", "h2", "h3"}:
            self.text.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)


def plain_html(raw):
    parser = TextOnly()
    parser.feed(str(raw))
    lines = [line.strip() for line in "".join(parser.text).splitlines()]
    return "".join(f"<p>{esc(line)}</p>" for line in lines if line)


def layout(title, active, body, description=""):
    nav = [("Home", "/"), ("Music", "/music/"), ("News", "/news/"),
           ("Guides", "/guides/"), ("Patches", "/patch/")]
    links = "".join(f'<a href="{url}"' + (' aria-current="page"' if label == active else "") + f'>{label}</a>' for label, url in nav)
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{esc(description or 'Read-only Audifan music, news and guides archive')}"><title>{esc(title)} · Audifan archive</title>
<link rel="icon" href="/static/img/favicon.ico"><link rel="stylesheet" href="/site.css"><script src="/site.js" defer></script></head>
<body><a class="skip" href="#main">Skip to content</a><header><div class="header-inner"><a href="/" class="brand"><img src="/static/img/logo_new.png" alt="Audifan.net"></a>
<nav aria-label="Main navigation">{links}</nav></div></header><main id="main" class="container">{body}</main>
<footer><div class="container">Independent archive of Audifan.net content about Audition Online Dance Battle. Not affiliated with Redbana. <span>Content snapshot: 2018.</span></div></footer></body></html>'''


def write(route, content):
    path = OUT / route.strip("/") / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def guide_body(name):
    source = (ROOT / "audifan/templates/guides" / f"{name}.twig").read_text(encoding="utf-8", errors="replace")
    match = re.search(r"{% block body %}(.*?){% endblock %}", source, re.S)
    if not match:
        raise ValueError(f"No body in {name}")
    body = re.sub(r"{{\s*GLOBAL\.staticUrl\s*}}", "/static", match.group(1))
    if "{{" in body or "{%" in body:
        raise ValueError(f"Unresolved dynamic content in {name}")
    return body


def date(item):
    return datetime.fromtimestamp(int(item["time"]), timezone.utc).strftime("%b %d, %Y")


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    for name in ("site.css", "site.js"):
        shutil.copy2(ROOT / "pages" / name, OUT / name)
    shutil.copytree(ROOT / "public_html/static/img", OUT / "static/img",
                    ignore=shutil.ignore_patterns("profilepictures", "questsubmissions"))

    songs = rows("SongList")
    news = sorted(rows("News"), key=lambda item: int(item["time"]), reverse=True)
    licenses = rows("Licenses")
    print(f"Exporting {len(songs)} songs, {len(news)} news posts, {len(licenses)} licenses")

    latest = "".join(f'<li><time>{date(item)}</time><a href="/news/{item["id"]}/">{esc(item["title"])}</a></li>' for item in news[:6])
    home = f'''<section class="hero"><div class="eyebrow">Audifan archive</div><h1>The music, guides, and history of Audition.</h1>
<p>A read-only home for public Audifan.net content preserved in this repository. Explore the 2018 snapshot without an account.</p>
<div class="actions"><a class="button" href="/music/">Browse {len(songs):,} songs</a><a class="button secondary" href="/guides/">Explore guides</a></div></section>
<div class="cards"><a class="card" href="/music/"><span>Music</span><strong>{len(songs):,} tracks</strong><p>Search artists, titles, BPM, and game modes.</p></a>
<a class="card" href="/news/"><span>News</span><strong>{len(news):,} posts</strong><p>Browse historical updates.</p></a>
<a class="card" href="/guides/"><span>Guides</span><strong>Game references</strong><p>EXP, license, and item guides.</p></a></div>
<section class="panel"><div class="section-heading"><h2>From the archive</h2><a href="/news/">All news</a></div><ul class="news-list">{latest}</ul></section>'''
    write("/", layout("Home", "Home", home))

    modes = [("normal", "Normal"), ("night", "Night"), ("beatup", "Beat Up"), ("onetwo", "One Two Party"),
             ("ballroom", "Ballroom"), ("rhythmholic", "Rhythm Holic"), ("spacepangpang", "Space Pang Pang"),
             ("guitar", "Guitar"), ("blockbeat", "Block Beat")]
    song_rows = []
    for song in sorted(songs, key=lambda item: (str(item["artist"]).lower(), str(item["title"]).lower())):
        labels = [label for field, label in modes if isinstance(song.get(field), (int, float)) and song[field] > 0]
        length = int(song.get("length") or 0)
        terms = " ".join([str(song["artist"]), str(song["title"]), str(song["bpm"]), *labels]).lower()
        song_rows.append(f'<tr data-search="{esc(terms)}" data-modes="{esc("|".join(labels))}"><td>{esc(song["artist"])}</td><td>{esc(song["title"])}</td><td>{esc(song["bpm"])}</td><td>{length//60}:{length%60:02d}</td><td>{esc(", ".join(labels) or "—")}</td></tr>')
    options = "".join(f'<option value="{esc(label)}">{esc(label)}</option>' for _, label in modes)
    music = f'''<div class="eyebrow">Music archive</div><h1>Song list</h1><p class="intro">Songs recorded in the repository's 2018 snapshot.</p>
<div class="filters"><label>Search songs<input id="music-search" type="search" placeholder="Artist, title, or BPM"></label>
<label>Game mode<select id="music-mode"><option value="">All modes</option>{options}</select></label><span id="music-count" aria-live="polite"></span></div>
<div class="table-scroll"><table id="music-table"><thead><tr><th>Artist</th><th>Title</th><th>BPM</th><th>Length</th><th>Modes</th></tr></thead><tbody>{''.join(song_rows)}</tbody></table></div>'''
    write("/music/", layout("Music", "Music", music))

    news_rows = []
    for item in news:
        news_rows.append(f'<li data-search="{esc((str(item["title"]) + " " + str(item["type"])).lower())}"><time>{date(item)}</time><a href="/news/{item["id"]}/">{esc(item["title"])}</a><span class="category">{esc(item["type"])}</span></li>')
        article = f'<div class="eyebrow">News archive</div><a class="back" href="/news/">All news</a><article class="panel article"><time>{date(item)}</time><span class="category">{esc(item["type"])}</span><h1>{esc(item["title"])}</h1><div class="article-body">{plain_html(item.get("description") or "")}</div></article>'
        write(f'/news/{item["id"]}/', layout(str(item["title"]), "News", article))
    news_page = f'<div class="eyebrow">News archive</div><h1>News & updates</h1><p class="intro">Historical posts from the 2018 snapshot.</p><label class="search-label">Search news<input id="news-search" type="search" placeholder="Title or category"></label><ul class="news-list panel" id="news-list">{"".join(news_rows)}</ul>'
    write("/news/", layout("News", "News", news_page))

    guides = [("licenses", "License guide", "Level, score, and reward requirements."),
              ("timebox", "Time Box", "Timers and prize references."),
              ("coupleshop", "Couple shop", "Rings, licenses, and outfits.")]
    cards = "".join(f'<a class="card" href="/guides/{slug}/"><span>Guide</span><strong>{title}</strong><p>{description}</p></a>' for slug, title, description in guides)
    write("/guides/", layout("Guides", "Guides", f'<div class="eyebrow">Reference library</div><h1>Guides</h1><p class="intro">Public guides preserved from the original site.</p><div class="cards">{cards}</div>'))
    for slug, title, _ in guides:
        if slug == "licenses":
            entries = "".join(f'<tr><td>{esc(row["level"])}</td><td>{esc(row["mode"])}</td><td>{esc(row["perfects"])}</td><td>{esc(row["xperfect"])}</td><td>{esc(row["score"])}</td><td>{esc(row["reward"])}</td></tr>' for row in licenses)
            body = f'<div class="table-scroll"><table><thead><tr><th>Level</th><th>Mode</th><th>Perfects</th><th>xPerfect</th><th>Score</th><th>Reward</th></tr></thead><tbody>{entries}</tbody></table></div>'
        else:
            body = f'<div class="legacy-guide">{guide_body(slug)}</div>'
        write(f'/guides/{slug}/', layout(title, "Guides", f'<div class="eyebrow">Guide archive</div><h1>{title}</h1>{body}'))

    patch_news = [item for item in news if "patch" in (str(item["title"]) + " " + str(item["type"])).lower()]
    patches = "".join(f'<li><time>{date(item)}</time><a href="/news/{item["id"]}/">{esc(item["title"])}</a></li>' for item in patch_news)
    write("/patch/", layout("Patches", "Patches", f'<div class="eyebrow">Patch archive</div><h1>Patch history</h1><p class="intro">Patch posts from historical news.</p><ul class="news-list panel">{patches}</ul>'))
    (OUT / "_headers").write_text("/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n  X-Frame-Options: DENY\n", encoding="utf-8")
    (OUT / "404.html").write_text(layout("Not found", "", '<div class="eyebrow">404</div><h1>Page not found</h1><p class="intro">This archive only includes public read-only content. <a href="/">Go home</a>.</p>'), encoding="utf-8")


if __name__ == "__main__":
    main()
