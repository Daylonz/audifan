# Audifan static archive

This fork includes a read-only Cloudflare Pages version of the public Audifan.net content. The Pages build exports song and news records from the committed `data.sql` snapshot and keeps selected static guides and images. It has no PHP runtime, login, account actions, or database connection.

## Build locally

```sh
python3 pages/build.py
```

Open `dist/index.html` through a local static server to preview routes and assets. The generated `dist/` directory is ignored by Git.

## Cloudflare Pages

Connect this repository to a Cloudflare Pages project. Set the production branch to `master`, the **build command** to `python3 pages/build.py`, and the **output directory** to `dist`. The project needs no environment variables, Functions, or database. Only files from `dist/` are deployed.

The source PHP application remains in the repository as an archive; Cloudflare Pages does not execute it. The build reads `data.sql` at build time and writes public records into static HTML. Account data and private tables are never exported. News and music reflect the 2018 snapshot and will not update unless their source files change and the site is rebuilt.

Static output includes Home, Music, News and article pages, Guides (License, Time Box, Couple Shop), Patch History, a 404 page, and the original public images. Account, community, store, ticket, upload, and other database driven features are left out of navigation and output.
