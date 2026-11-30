"""Generate the read-only Audifan archive for Cloudflare Pages."""
from __future__ import annotations

import html
import re
import shutil
from urllib.parse import urlsplit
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
    site_script = (ROOT / "pages/site.js").read_text(encoding="utf-8")
    nav = [("Home", "/"), ("Music", "/music/"), ("News", "/news/"),
           ("Guides", "/guides/"), ("Garden timer", "/community/gardentimer/"),
           ("Patches", "/patch/"), ("Help", "/help/")]
    links = "".join(f'<a href="{url}"' + (' aria-current="page"' if label == active else "") + f'>{label}</a>' for label, url in nav)
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{esc(description or 'Read-only Audifan music, news and guides archive')}"><title>{esc(title)} · Audifan archive</title>
<link rel="icon" href="/static/img/favicon.ico"><link rel="stylesheet" href="/site.css"></head>
<body><a class="skip" href="#main">Skip to content</a><header><div class="header-inner"><a href="/" class="brand"><img src="/static/img/logo_new.png" alt="Audifan.net"></a>
<nav aria-label="Main navigation">{links}</nav></div></header><main id="main" class="container">{body}</main><script>{site_script}</script>
<footer><div class="container">Independent archive of Audifan.net content about Audition Online Dance Battle. Not affiliated with Redbana. <span>Content snapshot: 2018.</span></div></footer></body></html>'''


def write(route, content):
    path = OUT / route.strip("/") / "index.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def clean_missing_links():
    """Leave historical text visible without broken links to removed account features."""
    def present(url):
        path = urlsplit(url).path
        if not path.startswith('/'):
            return True
        target = OUT / path.lstrip('/')
        return target.is_file() or (target / 'index.html').is_file()

    for page in OUT.rglob('*.html'):
        content = page.read_text(encoding='utf-8')
        content = re.sub(r'<a\b[^>]*href="(/[^"#?]+)"[^>]*>(.*?)</a>',
                         lambda m: m.group(0) if present(m.group(1)) else f'<span title="Feature unavailable in this static archive">{m.group(2)}</span>',
                         content, flags=re.S | re.I)
        content = re.sub(r'<img\b[^>]*src="(/[^"#?]+)"[^>]*>',
                         lambda m: m.group(0) if present(m.group(1)) else '', content, flags=re.I)
        page.write_text(content, encoding='utf-8')


def prune_unused_images():
    """Keep the direct upload below 1,000 files without dropping displayed art."""
    referenced = set()
    for page in OUT.rglob('*.html'):
        source = page.read_text(encoding='utf-8')
        for path in re.findall(r'(?:src|href)="(/static/img/[^"?#]+)', source):
            referenced.add(html.unescape(path).lstrip('/'))
    image_root = OUT / 'static/img'
    for image in image_root.rglob('*'):
        if image.is_file() and image.relative_to(OUT).as_posix() not in referenced:
            image.unlink()


def guide_body(name):
    return template_body(f"guides/{name}")


def template_body(name):
    source = (ROOT / "audifan/templates" / f"{name}.twig").read_text(encoding="utf-8", errors="replace")
    match = re.search(r"{% block body %}(.*?){% endblock %}", source, re.S)
    if not match:
        raise ValueError(f"No body in {name}")
    body = re.sub(r"{{\s*GLOBAL\.staticUrl\s*}}", "/static", match.group(1))
    body = re.sub(r"{{\s*GLOBAL\.theme\.colors\.(?:darkerhighlight|middle)\s*}}", "#8d56b5", body)
    if "{{" in body or "{%" in body:
        raise ValueError(f"Unresolved dynamic content in {name}")
    return body


def date(item):
    return datetime.fromtimestamp(int(item["time"]), timezone.utc).strftime("%b %d, %Y")


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    for name in ("site.css",):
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
<div class="cards"><a class="card" href="/music/"><span>Music</span><strong>{len(songs):,} tracks</strong><p>Search songs and browse the Nexon song list.</p></a>
<a class="card" href="/news/"><span>News</span><strong>{len(news):,} posts</strong><p>Browse historical updates.</p></a>
<a class="card" href="/guides/"><span>Guides</span><strong>Game references</strong><p>EXP, license, and item guides.</p></a>
<a class="card" href="/community/gardentimer/"><span>Tool</span><strong>Garden timer</strong><p>Track water, dust, fertilizer, and herbs on this device.</p></a></div>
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
    music = f'''<div class="eyebrow">Music archive</div><h1>Song list</h1><p class="intro">Songs recorded in the repository's 2018 snapshot. <a href="/music/nexonlist/">Browse the Nexon song list</a>.</p>
<div class="filters"><label>Search songs<input id="music-search" type="search" placeholder="Artist, title, or BPM"></label>
<label>Game mode<select id="music-mode"><option value="">All modes</option>{options}</select></label><span id="music-count" aria-live="polite"></span></div>
<div class="table-scroll"><table id="music-table"><thead><tr><th>Artist</th><th>Title</th><th>BPM</th><th>Length</th><th>Modes</th></tr></thead><tbody>{''.join(song_rows)}</tbody></table></div>'''
    write("/music/", layout("Music", "Music", music))
    nexon = template_body("music/nexonlist")
    write("/music/nexonlist/", layout("Nexon Song List", "Music", '<div class="eyebrow">Music archive</div><h1>Nexon Song List</h1><p class="intro">The original Nexon list preserved from Audifan.</p><div class="table-scroll legacy-guide">' + nexon + '</div>'))

    news_rows = []
    for item in news:
        news_rows.append(f'<li data-search="{esc((str(item["title"]) + " " + str(item["type"])).lower())}"><time>{date(item)}</time><a href="/news/{item["id"]}/">{esc(item["title"])}</a><span class="category">{esc(item["type"])}</span></li>')
        article = f'<div class="eyebrow">News archive</div><a class="back" href="/news/">All news</a><article class="panel article"><time>{date(item)}</time><span class="category">{esc(item["type"])}</span><h1>{esc(item["title"])}</h1><div class="article-body">{plain_html(item.get("description") or "")}</div></article>'
        write(f'/news/{item["id"]}/', layout(str(item["title"]), "News", article))
    news_page = f'<div class="eyebrow">News archive</div><h1>News & updates</h1><p class="intro">Historical posts from the 2018 snapshot.</p><label class="search-label">Search news<input id="news-search" type="search" placeholder="Title or category"></label><ul class="news-list panel" id="news-list">{"".join(news_rows)}</ul>'
    write("/news/", layout("News", "News", news_page))

    garden_script = (ROOT / 'pages/garden-timer.js').read_text(encoding='utf-8').replace('export function ', 'function ')
    garden = f'''<div class="eyebrow">Browser-only tool</div><h1>Couple Garden Timers</h1>
<p class="intro">Start each countdown after you finish the action in Audition. Timers are saved in this browser on this device. Keep this page open for desktop alerts.</p>
<div class="garden-toolbar"><div><strong>Approximate Audition time</strong><div id="audition-time" aria-live="off">--:--:--</div></div>
<label class="notification-option"><input id="garden-notifications" type="checkbox"> Desktop notifications</label>
<button id="add-garden" type="button">Add garden</button></div>
<p id="garden-status" class="garden-status" role="status"></p><div id="garden-list"></div>
<script type="module">{garden_script}</script>'''
    write("/community/gardentimer/", layout("Couple Garden Timers", "Garden timer", garden))

    guides = [("licenses", "License guide", "Level, score, and reward requirements."),
              ("timebox", "Time Box", "Timers and prize references."),
              ("coupleshop", "Couple shop", "Rings, licenses, and outfits."),
              ("exp", "EXP Table", "Experience requirements and rewards."),
              ("couple", "Couple Guide", "Couple levels and features."),
              ("couplegarden", "Couple Garden", "Garden plants and rewards."),
              ("tournamenttime", "Tournament Time", "Tournament schedule and rules.")]
    cards = '<a class="card" href="/community/gardentimer/"><span>Tool</span><strong>Garden timer</strong><p>Browser-based countdowns for up to six gardens.</p></a>' + "".join(f'<a class="card" href="/guides/{slug}/"><span>Guide</span><strong>{title}</strong><p>{description}</p></a>' for slug, title, description in guides) + ''.join(f'<a class="card" href="/guides/story/{slug}/"><span>Story guide</span><strong>{title}</strong></a>' for slug, title in [('e1','Episode 1'),('e2','Episode 2'),('e3','Episode 3'),('secret','Secret Episode')])
    write("/guides/", layout("Guides", "Guides", f'<div class="eyebrow">Reference library</div><h1>Guides</h1><p class="intro">Public guides preserved from the original site.</p><div class="cards">{cards}</div>'))
    for slug, title, _ in guides:
        if slug == "licenses":
            entries = "".join(f'<tr><td>{esc(row["level"])}</td><td>{esc(row["mode"])}</td><td>{esc(row["perfects"])}</td><td>{esc(row["xperfect"])}</td><td>{esc(row["score"])}</td><td>{esc(row["reward"])}</td></tr>' for row in licenses)
            body = f'<div class="table-scroll"><table><thead><tr><th>Level</th><th>Mode</th><th>Perfects</th><th>xPerfect</th><th>Score</th><th>Reward</th></tr></thead><tbody>{entries}</tbody></table></div>'
        elif slug == 'couple':
            source = (ROOT / 'audifan/templates/guides/couple.twig').read_text(encoding='utf-8')
            hearts = [int(n) for n in re.search(r'for level,hearts in \[([^]]+)\]', source).group(1).split(',')]
            entries = ''.join(f'<tr><td>{i + 1}</td><td>{amount:,}</td></tr>' for i, amount in enumerate(hearts))
            body = f'<h2>Required hearts</h2><div class="table-scroll"><table><thead><tr><th>Couple level</th><th>Hearts</th></tr></thead><tbody>{entries}</tbody></table></div>'
        elif slug == 'couplegarden':
            source = (ROOT / 'audifan/templates/guides/couplegarden.twig').read_text(encoding='utf-8')
            table = re.search(r'<table class="itemtable">.*?</table>', source, re.S).group(0)
            body = '<h2>Seeds</h2><div class="table-scroll legacy-guide">' + re.sub(r'{{\s*GLOBAL\.staticUrl\s*}}', '/static', table) + '</div>'
        elif slug == 'tournamenttime':
            body = '<p>Daily schedule from the original guide, in Eastern time.</p><div class="table-scroll"><table><thead><tr><th>Tournament</th><th>Time</th></tr></thead><tbody>' + ''.join(f'<tr><td>{name}</td><td>{time}</td></tr>' for name, time in [('Beat Up','6:00 pm'),('Beat Rush','7:00 pm'),('Guitar','7:45 pm'),('Beginner','8:57 pm'),('Expert','9:00 pm'),('Intermediate','9:03 pm'),('Team','9:30 pm'),('Couple','10:00 pm'),('Ballroom','11:00 pm')]) + '</tbody></table></div>'
        else:
            body = f'<div class="legacy-guide">{guide_body(slug)}</div>'
        write(f'/guides/{slug}/', layout(title, "Guides", f'<div class="eyebrow">Guide archive</div><h1>{title}</h1>{body}'))

    story_requirements = {row['story_id']: row for row in rows('StoryRequirements')}
    story_modes = {row['mode_id']: row['mode_name'] for row in rows('Modes')}
    story_songs = {row['id']: row for row in songs}
    for slug, episode, title in [('e1', 1, 'Episode 1'), ('e2', 2, 'Episode 2'),
                                  ('secret', 3, 'Secret Episode'), ('e3', 4, 'Episode 3')]:
        chapter_links = ' '.join(f'<a href="/guides/story/{part}/">{esc(label)}</a>' for part, _, label in [('e1',1,'Episode 1'),('e2',2,'Episode 2'),('e3',4,'Episode 3'),('secret',3,'Secret Episode')])
        chapters = []
        for story in sorted((row for row in rows('Stories') if row['story_episode'] == episode), key=lambda row: row['story_number']):
            req = story_requirements.get(story['story_id'], {})
            song = story_songs.get(story['story_song'], {})
            details = [f'Mode: {esc(story_modes.get(story["story_mode"], "Unknown"))}',
                       f'EXP reward: {esc(story["story_reward"])}']
            if song:
                details.append(f'Song: {esc(song["artist"])} — {esc(song["title"])} ({esc(song["bpm"])} BPM)')
            requirements = [f'{key.title()}: {value}' for key, value in req.items()
                            if key not in {'story_id', 'inexact', 'players', 'rounds'} and isinstance(value, int) and value > 0]
            if story['story_public']:
                details.extend([f'Players: {req.get("players", 1)}', f'Rounds: {req.get("rounds", 1)}'])
            chapters.append(f'<section class="panel"><h2>{esc(story["story_number"])}. {esc(story["story_name"])}</h2><p>{" · ".join(details)}</p><p>{esc(" · ".join(requirements) or "No additional requirements")}</p></section>')
        write(f'/guides/story/{slug}/', layout(f'Story Guide: {title}', 'Guides', f'<div class="eyebrow">Story guide</div><h1>{title}</h1><p>{chapter_links}</p>{"".join(chapters)}'))

    help_pages = [("commentsyntax", "Comment syntax"), ("editprofile", "Edit profile"),
                  ("expcalculator", "EXP calculator"), ("facebook", "Facebook"),
                  ("friends", "Friends"), ("gardentimer", "Garden timer"),
                  ("happybox", "Happy Box"), ("quests", "Quests"), ("vip", "VIP")]
    help_cards = ''.join(f'<a class="card" href="/help/{slug}/"><strong>{esc(title)}</strong></a>' for slug, title in help_pages)
    write('/help/', layout('Help', 'Help', f'<div class="eyebrow">Help archive</div><h1>Help</h1><div class="cards">{help_cards}</div>'))
    for slug, title in help_pages:
        body = template_body(f'help/{slug}')
        write(f'/help/{slug}/', layout(title, 'Help', f'<div class="eyebrow">Help archive</div><h1>{esc(title)}</h1><p class="intro">Historical instructions from the original site. Account features described here are no longer available.</p><div class="legacy-guide">{body}</div>'))

    patch_files = sorted((ROOT / 'audifan/templates/patch/patchinfo').glob('*.twig'), reverse=True)
    patches_by_year = {}
    for file in patch_files:
        stamp = file.stem
        if not re.fullmatch(r'\d{8}', stamp):
            continue
        year = stamp[:4]
        patches_by_year.setdefault(year, []).append(stamp)
        body = file.read_text(encoding='utf-8', errors='replace').replace('{{ GLOBAL.staticUrl }}', '/static')
        body = re.sub(r'{{\s*GLOBAL\.staticUrl\s*}}', '/static', body)
        if '{{' in body or '{%' in body:
            body = re.sub(r'{{.*?}}|{%.*?%}', '', body, flags=re.S)
        label = datetime.strptime(stamp, '%Y%m%d').strftime('%B %d, %Y')
        write(f'/patch/{stamp}/', layout(f'{label} Patch', 'Patches', f'<div class="eyebrow">Patch archive</div><a class="back" href="/patch/">All patches</a><h1>{label} Patch</h1><div class="legacy-guide panel">{body}</div>'))
    archive = ''
    for year, stamps in sorted(patches_by_year.items(), reverse=True):
        links = ''.join(f'<li><a href="/patch/{stamp}/">{datetime.strptime(stamp, "%Y%m%d").strftime("%B %d, %Y")} Patch</a></li>' for stamp in stamps)
        archive += f'<section class="panel"><h2>{year} <a href="/patch/all/{year}/">View all</a></h2><ul>{links}</ul></section>'
        write(f'/patch/all/{year}/', layout(f'{year} Patches', 'Patches', f'<div class="eyebrow">Patch archive</div><h1>{year} patches</h1><ul class="panel">{links}</ul>'))
    write('/patch/', layout('Patches', 'Patches', f'<div class="eyebrow">Patch archive</div><h1>Patch history</h1>{archive}'))
    write('/patch/manualpatches/', layout('Manual patches', 'Patches', f'<h1>Manual patches</h1><div class="legacy-guide">{template_body("patch/manualpatches")}</div>'))
    (OUT / "_headers").write_text("/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n  X-Frame-Options: DENY\n", encoding="utf-8")
    (OUT / "404.html").write_text(layout("Not found", "", '<div class="eyebrow">404</div><h1>Page not found</h1><p class="intro">This archive only includes public read-only content. <a href="/">Go home</a>.</p>'), encoding="utf-8")
    clean_missing_links()
    prune_unused_images()


if __name__ == "__main__":
    main()
