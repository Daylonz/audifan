# Audifan static archive

This fork includes a Cloudflare Pages version of the public Audifan.net archive. The build exports public song, news, story, and license records from the committed `data.sql` snapshot and preserves the original Nexon list, public guides, help articles, dated patch entries, and images. The Couple Garden Timer runs in the browser and saves timers on that device. The deployed site has no PHP runtime, login, account actions, or database connection.

## Build locally

```sh
python3 pages/build.py
```

Open `dist/index.html` through a local static server to preview routes and assets. The generated `dist/` directory is ignored by Git.
The build embeds the small browser scripts in HTML so `dist/` contains no `.js` or `.mjs` files. It also leaves out images that no generated page references, keeping the upload below Cloudflare Pages' 1,000-file drag-and-drop limit. Song search and the garden timer remain interactive.

## Cloudflare Pages

Connect this repository to a Cloudflare Pages project. Set the production branch to `master`, the **build command** to `python3 pages/build.py`, and the **output directory** to `dist`. The project needs no environment variables, Functions, or database. Only files from `dist/` are deployed.

The source PHP application remains in the repository as an archive; Cloudflare Pages does not execute it. The build reads `data.sql` at build time and writes public records into static HTML. Account data and private tables are never exported. News and music reflect the 2018 snapshot and will not update unless their source files change and the site is rebuilt.

Static output includes Home, Music and the Nexon list, News and article pages, guides (including four Story episodes), Help articles, the full dated Patch Archive, the Couple Garden Timer, a 404 page, and public images. The garden timers use browser storage; desktop notifications work while the page is open. Account, community profiles and boards, store, ticket, upload, and other server dependent features cannot function as static files and are omitted. Historical links to those features are displayed as plain text.

Run `python3 pages/check.py` after building to check local links and assets.
