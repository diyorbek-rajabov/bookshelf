# Diyorbek's Bookshelf

A personal website that shows the books I have read as a quiet, three-dimensional bookshelf.
One admin adds books in the Django admin; they appear on the site at once, no redeploy.
The site is in Uzbek (Latin, default), Russian and English.

- **Backend:** Python 3.11+ · Django 5.2 · Django REST Framework · django-modeltranslation · Pillow
- **Frontend:** Django templates + vanilla ES modules + CSS. No framework, no build step.
- **Storage:** SQLite in development, PostgreSQL in production (`DATABASE_URL`).

---

## Quick start (about 5 minutes)

You need Python 3.11 or newer.

```bash
git clone <this repo> bookshelf && cd bookshelf
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env                 # Windows: copy .env.example .env
# put a real SECRET_KEY into .env:
python -c "import secrets; print(secrets.token_urlsafe(50))"

python backend/manage.py migrate
python backend/manage.py seed_books          # 5 genres, 26 sample books with generated covers
python backend/manage.py fetch_covers        # optional: real covers from Open Library (needs internet)
python backend/manage.py createsuperuser
python backend/manage.py runserver
```

- Site: <http://127.0.0.1:8000/> (redirects to `/uz/`, or to `/ru/` / `/en/` by your browser language)
- Admin: <http://127.0.0.1:8000/manage/>: the path is `ADMIN_URL` in `.env`

The compiled translations (`backend/locale/*/LC_MESSAGES/django.mo`) are in the repository, so nothing else is needed.

## Adding a book

1. Open the admin → **Books → Add book**.
2. Fill in the **UZ** tab (title and synopsis are required in Uzbek). RU and EN are optional: an empty
   translation shows the Uzbek text.
3. Upload a cover (JPG, PNG or WebP, at most 5 MB). The preview shows the spine colour taken from the
   cover and the text colour picked for contrast. To choose them yourself, type a hex value or use the picker.
4. Save. A WebP thumbnail (400 px wide) and the cover's dominant colour are generated. Refresh the site:
   the book is on the shelf, in its genre tab.

The `order` field sorts the shelf (lower first; equal values put the newest first). Untick **published** to hide a
book everywhere (shelf, API, detail page, sitemap) without deleting it.

## Commands

| Command | What it does |
| --- | --- |
| `python backend/manage.py seed_books` | Creates or updates 5 genres and 26 sample books (uz/ru/en) with Pillow-drawn covers. Safe to run again. |
| `python backend/manage.py seed_books --reset` | Deletes **all** books and genres first. |
| `python backend/manage.py fetch_covers` | Replaces the drawn covers of the sample books with real covers from Open Library (pinned cover ids). Never touches covers uploaded in the admin. |
| `python backend/manage.py fetch_covers --search [slug …]` | Also searches Open Library (English title + author) for books without a pinned id. `--force` replaces uploaded covers too. |
| `python backend/manage.py translations extract` | Collects UI strings from templates and Python into `backend/locale/*/LC_MESSAGES/django.po`, keeping existing translations. |
| `python backend/manage.py translations compile` | Compiles `.po` → `.mo`. |
| `python backend/manage.py translations check` | Fails if any string is untranslated or a `.mo` is out of date (it is also run by the tests). |
| `pytest` | Runs the test suite (models, API, admin, views, i18n). |
| `ruff check . && ruff format --check .` | Lint and formatting. |

`translations` is a small pure-Python replacement for `makemessages` / `compilemessages`, because GNU gettext is
usually missing on Windows and in slim containers. If gettext is installed, Django's own commands work on the same
files.

## How it is built

```
backend/                    everything that runs on the server (Python / Django)
  manage.py
  config/                   settings (base / dev / prod / test), urls, wsgi, static storage
  apps/books/
    models.py               Genre, Book (slug, thumbnails, spine colours, spine width)
    translation.py          translated fields: Genre.name, Book.title / synopsis / my_review / favorite_quote
    admin.py                tabbed uz/ru/en admin, list thumbnails, live cover + spine preview
    api.py, serializers.py, api_urls.py    read-only DRF API
    views.py, urls.py       server-rendered pages (home, detail, about), robots.txt
    sitemaps.py             sitemap with hreflang alternates
    services/images.py      upload validation, WebP thumbnails, dominant colour, WCAG contrast
    services/placeholders.py     Pillow-drawn seed covers
    services/openlibrary.py      Open Library cover search and download
    management/commands/    seed_books, fetch_covers, translations
    tests/                  pytest suite
  locale/{uz,ru,en}/        UI translations
frontend/                   everything the browser gets
  templates/                base, home, detail, about, 404, 500
  static/css/main.css       all site styles (design tokens at the top)
  static/js/                app.js (page wiring), shelf.js (3D shelf), tabs.js (accessible tabs)
  static/fonts/             self-hosted Noto Serif + Inter (Latin, Latin Extended, Cyrillic; OFL)
  static/img/               wood wall, plank and paper textures (SVG)
  static/admin/books/       admin preview script and styles
```

`.env`, `db.sqlite3`, `media/` and `staticfiles/` stay in the repository root (none of them are committed).

### API

All endpoints are public, read-only and JSON. Text comes back in the request's language: the URL prefix
(`/ru/api/...`) or, for `/api/...`, the `Accept-Language` header. Empty translations fall back to Uzbek. Image URLs are absolute.
Responses carry `Cache-Control: public, max-age=60` (`API_CACHE_SECONDS`) and an `ETag`.

| Endpoint | Notes |
| --- | --- |
| `GET /<lang>/api/books/?genre=<slug>&status=<read\|reading\|want_to_read>` | Published books, ordered by `order`, then newest. No pagination. Invalid `status` → 400. |
| `GET /<lang>/api/books/<slug>/` | Detail with synopsis, review, quote, external link. Unpublished → 404. |
| `GET /<lang>/api/genres/` | Only genres that have published books, with `book_count`. |

### The shelf

- Each book is a small CSS 3D box: the spine (colour, vertical title, author initials), the front cover and the back
  cover. The centred book turns about 78° and comes forward to show its cover. Its caption (title, author, year) appears below.
- **Infinite loop with a bounded DOM:** only the books that can be on screen (± a number of slots that depends on the
  viewport width) exist as nodes. Nodes that leave the window are recycled for books entering it, so the DOM stays
  at about 37 books however far you scroll.
- **60 fps:** moving writes transforms only. Layout is read once, on resize (ResizeObserver). Covers are
  400 px WebP thumbnails, loaded only for books within three places of the centre.
- **Input:** arrow buttons, ← → keys (anywhere outside the tabs), Home / End when the shelf has focus, Enter to open,
  mouse wheel / trackpad, drag with mouse or touch (with flick). Click a side book to bring it to the centre, then click the centred book to open it.
- **Tabs:** "All" plus the genres from the API. Switching slides the shelf out and the filtered books in (~450 ms).
- **State in the URL:** `?genre=…&book=…` is kept up to date. The detail page's "Back to shelf" link returns to
  the same book in the same tab.
- **Accessibility:** tabs follow the WAI-ARIA tabs pattern. The shelf is a labelled region (`aria-roledescription="carousel"`)
  with an `aria-live` announcement such as "Book 3 of 12: …". Only the centred book is focusable. Focus styles are visible,
  and the alt text is the book title.
- **Reduced motion:** with `prefers-reduced-motion: reduce` the centred book faces you flat (no tilt) and every change is instant.
- **States:** a skeleton while loading, a message for an empty genre, and an error with a "Try again" button if the API fails.
  Without JavaScript, a plain list of links is shown.

### Detail page

`/<lang>/books/<slug>/` is rendered on the server. It has `<title>`, a meta description (the first 160 characters of the
synopsis), canonical, `hreflang` links for uz/ru/en and `x-default`, Open Graph and Twitter tags with the cover as the image,
and schema.org `Book` JSON-LD.

## Decisions and defaults

These were not fixed in the brief. This is what the code does:

- **Spine colour storage.** `spine_color` / `spine_text_color` are optional manual overrides. The colour extracted from the
  cover is stored separately in `cover_color` and is recomputed whenever the cover changes, so changing the cover never
  leaves a stale colour. The spine uses `spine_color` → `cover_color` → a neutral fallback. The text uses `spine_text_color`
  or whichever of ink (#1C1B19) and white has the higher WCAG contrast.
- **Spine width** maps 80–900 pages linearly onto 28–56 px (clamped). Books without a page count get 38 px.
- **Looping** starts at 5 books in the current tab. A tab with fewer books is a finite shelf. Looping 2–3 books would fill the
  screen with copies of the same few covers.
- **Slugs** are generated from the Uzbek title (`Oʻtkan kunlar` → `otkan-kunlar`), made unique with `-2`, `-3`…, and are not
  changed when the title changes (links stay stable). You can edit them in the admin.
- **Uploads** are checked by content (Pillow decodes them; only JPEG/PNG/WebP), by size (≤ 5 MB) and by pixel count, and
  are stored under random names (`covers/YYYY/MM/<uuid>.<ext>`). Old files are deleted when a cover is replaced or a book is deleted.
- **Admin language** follows the browser (`Accept-Language`). The admin URL is not language-prefixed.
- **Python version:** the brief asks for 3.12. The code and tests run on 3.11+ (developed on 3.11, which was installed).
- **HSTS preload** is off by default because it is hard to undo. Turn it on with `SECURE_HSTS_PRELOAD=True` once HTTPS is final.
- **Sample data:** 26 well-known books. Synopses and reviews were written for the seed. `seed_books` draws covers offline;
  `fetch_covers` downloads real ones from the [Open Library Covers API](https://openlibrary.org/dev/docs/api/covers).
  Cover artwork belongs to its publishers. Showing it on a personal, non-commercial reading list is common practice,
  but replace or remove a cover if a rights holder asks. In the admin, **Find cover on Open Library** (an action in the book list)
  does the same for books you add yourself.
- **Book heights** on the shelf vary between 86 % and 100 % (derived from the slug, so a book always has the same height).
- **`cover_source`** records where a cover came from (`placeholder`, `openlibrary:<id>`, or empty for an upload), so
  automated fetching never overwrites a cover you uploaded.

## Configuration (`.env`)

| Variable | Default | |
| --- | --- | --- |
| `SECRET_KEY` | none | Required. |
| `DEBUG` | `False` (`True` in dev settings) | |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated. |
| `CSRF_TRUSTED_ORIGINS` | none | e.g. `https://books.example.com` |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | e.g. `postgres://user:pass@127.0.0.1:5432/bookshelf` |
| `ADMIN_URL` | `manage/` | Use something unguessable in production. |
| `DJANGO_SETTINGS_MODULE` | `config.settings.dev` (manage.py), `config.settings.prod` (wsgi) | |
| `MEDIA_ROOT` | `<project>/media` | Uploaded covers. |
| `API_CACHE_SECONDS` | `60` | |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SECURE_HSTS_PRELOAD` | `True`, 1 year, `False` | prod only |

## Deploying (Ubuntu + nginx + gunicorn + PostgreSQL)

```bash
# as root
apt install python3 python3-venv postgresql nginx certbot python3-certbot-nginx
sudo -u postgres createuser bookshelf -P
sudo -u postgres createdb bookshelf -O bookshelf
adduser --system --group --home /srv/bookshelf bookshelf
mkdir -p /var/www/bookshelf/media && chown bookshelf:www-data /var/www/bookshelf/media

# as the bookshelf user, in /srv/bookshelf/app
git clone <this repo> app && cd app
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env    # then edit it:
#   DJANGO_SETTINGS_MODULE=config.settings.prod
#   SECRET_KEY=<long random string>
#   DEBUG=False
#   ALLOWED_HOSTS=books.example.com
#   CSRF_TRUSTED_ORIGINS=https://books.example.com
#   DATABASE_URL=postgres://bookshelf:<password>@127.0.0.1:5432/bookshelf
#   ADMIN_URL=<something-private>/
#   MEDIA_ROOT=/var/www/bookshelf/media
export DJANGO_SETTINGS_MODULE=config.settings.prod
.venv/bin/python backend/manage.py migrate
.venv/bin/python backend/manage.py collectstatic --noinput
.venv/bin/python backend/manage.py createsuperuser
```

Static files are served by WhiteNoise from the app: they are hashed, gzip-compressed and cached for a year, and the ES module
imports are rewritten to the hashed names. Uploaded media is served by nginx.

`/etc/systemd/system/bookshelf.service`:

```ini
[Unit]
Description=Bookshelf (gunicorn)
After=network.target postgresql.service

[Service]
User=bookshelf
Group=www-data
WorkingDirectory=/srv/bookshelf/app
Environment=DJANGO_SETTINGS_MODULE=config.settings.prod
ExecStart=/srv/bookshelf/app/.venv/bin/gunicorn --chdir backend config.wsgi:application \
          --bind unix:/run/bookshelf/gunicorn.sock --workers 3 --timeout 30
RuntimeDirectory=bookshelf
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

`/etc/nginx/sites-available/bookshelf`:

```nginx
server {
    listen 80;
    server_name books.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name books.example.com;
    # ssl_certificate / ssl_certificate_key: added by certbot

    client_max_body_size 6m;           # covers are limited to 5 MB

    # Uploaded covers: served directly by nginx. Names are random, so cache them for a long time.
    location /media/ {
        alias /var/www/bookshelf/media/;
        expires 30d;
        add_header Cache-Control "public, immutable";
        add_header X-Content-Type-Options nosniff;
        # never execute or render anything uploaded as HTML
        types { image/jpeg jpg jpeg; image/png png; image/webp webp; }
        default_type application/octet-stream;
    }

    location / {
        proxy_pass http://unix:/run/bookshelf/gunicorn.sock;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_redirect off;
    }
}
```

```bash
ln -s /etc/nginx/sites-available/bookshelf /etc/nginx/sites-enabled/
systemctl daemon-reload && systemctl enable --now bookshelf
certbot --nginx -d books.example.com
nginx -t && systemctl reload nginx
```

To update: `git pull && .venv/bin/pip install -r requirements.txt && .venv/bin/python backend/manage.py migrate && .venv/bin/python backend/manage.py collectstatic --noinput && systemctl restart bookshelf`.

Back up the database (`pg_dump bookshelf`) and `/var/www/bookshelf/media/`.

## Fonts and licences

Noto Serif and Inter are self-hosted woff2 subsets (Latin, Latin Extended, Cyrillic), so Uzbek `oʻ gʻ` and Russian render with
the intended fonts. Both are under the SIL Open Font License 1.1 (`frontend/static/fonts/OFL-*.txt`). The seed cover generator uses a Noto Serif TTF
(`backend/apps/books/services/assets/`).
