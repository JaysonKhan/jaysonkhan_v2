# jaysonkhan_v2 — CLAUDE.md

## 1. What this project is

Personal portfolio platform for a Flutter Mobile Engineer.
Production: **https://jaysonkhan.com** — 4 languages (xo/uz/ru/en), SSR-first
Django site with a small DRF API for infinite scroll, plus an admin panel
with a psutil-based server monitor + owner-only Telegram bot (Django webhook,
not polling). **Portfolio-only since 2026-05-31** — osint / botproxy /
hokimiyatbot-proxy were removed; don't resurrect them. **One exception, by the
owner's explicit decision on 2026-11-25:** "My Services" (`apps/apptelemetry`) —
pages + an opt-in telemetry/feedback collector for the owner's OWN open-source
apps (today only LiveBridge). It is not a revival of those services; anything
beyond it still needs the owner's decision. **Second owner decision of the same day:** `apps/proxies` — the outbound
proxy pool the owner manages here for the other sites on this server (admin only, no public page). **Third, 2026-11-26:**
`apps/livebridge` — accounts, balance and Polar payments for LiveBridge's hosted service (section 4).

## 2. Tech stack

| Layer        | Technology                                               |
|--------------|----------------------------------------------------------|
| Backend      | Django 4.2 + Gunicorn (3 sync workers)                   |
| Database     | PostgreSQL                                               |
| Auth         | Email-based custom User + Telegram Login Widget (HMAC)   |
| Admin        | django-unfold (8-tab SiteSettings)                       |
| API          | DRF 3.16 + SimpleJWT                                     |
| Templates    | Django SSR + XIVA INK design system (hand-written CSS: `static/css/tokens.css` + `site.css`, NO Tailwind/node build) — law: [docs/DESIGN-SYSTEM.md](docs/DESIGN-SYSTEM.md) |
| Rich text    | TinyMCE 6 (CDN) + bleach sanitizer                       |
| i18n         | django-modeltranslation (14 registered models, 4 langs, hreflang) |
| Charts       | Chart.js 4 (CDN)                                         |
| Server tools | psutil (CPU/RAM/disk metrics)                            |
| Web server   | Nginx (TLS, static, media, CSP headers)                  |
| Python       | 3.12 (server)                                            |

## 3. Folder structure

```
jaysonkhan_v2/
├── backend/
│   ├── manage.py
│   ├── config/
│   │   └── settings/         base.py → dev.py / prod.py (split, not env-toggled)
│   ├── apps/                 Domain layer
│   │   ├── core/             SiteSettings singleton, security middleware,
│   │   │                     RichTextWidget, bleach sanitizer
│   │   ├── users/            custom User (email auth, no username)
│   │   ├── portfolio/        Project, Skill, Experience + Repository/Service
│   │   ├── blog/             Post, Category, Tag
│   │   ├── contact/          ContactMessage + honeypot + rate limit
│   │   ├── interactions/     TelegramProfile, Comment (generic FK), Like, Reaction
│   │   ├── servermonitor/    psutil metrics + Telegram /status, /tariff, /logs
│   │   ├── telegram/         Telegram bot helpers / webhook glue
│   │   ├── ops/              ad-hoc ops/cron utilities
│   │   ├── demos/            live demos — voice_agent/ (framework-free: session, latency,
│   │   │                     limits, tokens) + its tests + `manage.py voice_bench`
│   │   └── apptelemetry/     My Services — opt-in telemetry + feedback of the owner's
│   │                         open-source apps (LiveBridge), aggregates, retention cmd
│   ├── presentation/         Delivery layer
│   │   ├── api/              DRF ViewSets + Serializers (DefaultRouter)
│   │   │                     Full + lightweight "List" serializers for infinite scroll
│   │   ├── realtime/         ASGI (Starlette) — ONLY the voice demo WebSocket, own systemd unit
│   │   └── web/              SSR class-based views
│   │       └── templates/web/  base.html, home, projects, blog, contact, partials
│   ├── locale/               .po/.mo (xo, uz, ru, en)
│   ├── static/               css/tokens.css + css/site.css (XIVA INK), JS, images
│   └── media/                user uploads (rich-text inline media, project covers)
├── docs/                     human docs — DESIGN-SYSTEM.md = UI qonuni;
│                             SITE-OPERATIONS.md = kontent/deploy/monitoring yuritish qo'llanmasi
├── security/
│   └── nginx/jaysonkhan.conf nginx config (kept in sync with server)
├── server-manager.sh         server health / restart helpers
├── deploy.sh                 deploy (single target: jaysonkhan Django service)
├── package.json              LEGACY Tailwind scripts — unused, no node build (XIVA INK is hand-written CSS)
└── requirements.txt
```

## 4. Patterns & conventions

- **Clean Architecture split** — `apps/` is the domain layer (models, services, repositories), `presentation/` is the delivery layer (views, serializers, templates). Don't put templates inside `apps/`.
- **Settings split, not env toggle** — `config/settings/base.py` → `dev.py` / `prod.py`. Never read `DEBUG` from env in `base.py`. Production sets `DJANGO_SETTINGS_MODULE=config.settings.prod`.
- **Repository + Service** — `PortfolioRepository` (queries) → `PortfolioService` (orchestration). Same pattern in `contact/services.py`.
- **SiteSettings singleton** — single-row model (`pk=1`), 80+ fields organised via abstract mixins (`BrandingMixin`, `SEOMixin`, etc. — NOT separate models). Cached 5 min, invalidated on `post_save`. Read globally via `core.context_processors.site_settings`.
- **Visibility flags** — `Project.is_visible`, `is_featured`, `is_bot`; `Post.is_published`; `SiteSettings.apps_section_visible` (toggles entire Apps section via `AppsGuardMixin`).
- **Project filtering** — by URL fields (`app_store_url`, `play_store_url`, `web_page_url`, `is_bot`). No `platform` field.
- **Rich text** — TinyMCE 6 CDN → `/api/admin/media-upload/` → bleach sanitization on `save()`. CSRF token read from a hidden input (NOT cookie, because `CSRF_COOKIE_HTTPONLY=True`).
- **XIVA INK design system (v4)** — single universal dark-ink scheme (no light/dark toggle), Schibsted Grotesk + IBM Plex Mono, terracotta/turquoise accents. ALL UI changes must follow [docs/DESIGN-SYSTEM.md](docs/DESIGN-SYSTEM.md): tokens only, no new hex colors/fonts, 4-language strings. Admin uses the same scheme via `editorial.css` + `UNFOLD["THEME"]="dark"`.
- **WakaTime widget** — homepage About section reads `SiteSettings.wakatime_stats` JSON; filled by `manage.py fetch_wakatime` (env `WAKATIME_API_KEY`, cron). Empty dict → widget hidden, falls back to `about_image`.
- **v4 copy seeder** — `manage.py apply_xiva_copy` writes the approved 4-language design copy into SiteSettings (one-shot, explicit).
- **Infinite scroll** — `ProjectListSerializer` / `PostListSerializer` (lightweight) consumed by `static/js/infinite-scroll.js`.
- **Telegram auth** — Login Widget → HMAC verify with `TELEGRAM_BOT_TOKEN` → session-based `TelegramProfile`.
- **Comments / likes / reactions** — generic FK (ContentType), works on both `Post` and `Project`.
- **Site sign-in (2026-11-29)** — a visitor is a Telegram visitor OR a Google account; both comment, like, react and
  see the gallery. `interactions/identity.py` (`Actor`, `current_actor(request)`; Telegram wins when both are signed in)
  is the only place that knows the two kinds: a row carries `author` (TelegramEntity) or `account` (`livebridge.Account`
  — the same Google account LiveBridge uses; never show its e-mail, the public name is `Actor.display_name`). Page
  `/<lang>/signin/`, POST `/<lang>/signout/`, Google One Tap → `POST /auth/google/one-tap/`
  (`presentation/web/signin_views.py`; an Origin check instead of a CSRF token). One Tap needs `https://jaysonkhan.com`
  in the OAuth client's "Authorized JavaScript origins" and the `accounts.google.com/gsi/` hosts in the nginx CSP.
  Templates get `viewer` (header profile chip / "Sign in" — it replaced the "Hire the studio" button). `/ban` and
  `/mute` in the admin group work for Google accounts too (`UserBan.account`), without a DM.
- **The account is the site's, not one service's (owner, 2026-11-29)** — more services will use it. `/<lang>/account/`
  is a general shell (who is signed in, signing out, deleting); each service adds its own block: a partial
  `web/account/_<service>.html` plus a context function in `account_views` (today `_livebridge.html` /
  `_livebridge_context`: balance, top-up, devices, history). Keep service-specific wording and data out of the shell.
- **Contact messages keep their sender** — `ContactMessage.telegram` / `.account` are set from `current_actor` when the
  sender is signed in (whatever name they typed); the owner's Telegram note names the identity, never a Google e-mail.
- **Gallery wall is for signed-in visitors (2026-11-29, owner's decision)** — `views.can_see_gallery` (a visitor, or
  staff): a guest gets no frame in the HTML, `gallery_feed` answers 401 and the sitemap lists no gallery frame. The
  media files themselves are still served by nginx to anyone who has the URL.
- **Blog post page (2026-11-29)** — the cover (`featured_image`) is the hero's CSS background (`--hero-cover`; NOT an
  `<img>` — see `.post-hero--cover` in site.css for the stacking reason) and a thumbnail opens it in full
  (`partials/hero_cover_view.html` + lightbox.js). Project pages use the same hero (`.case-hero--cover`, `Project.image`)
  plus `Project.logo`. Pages use the plain `.container` — no narrower inner columns (owner: one width site-wide). Each
  post has its own starfield: `Post.star_motifs` (comma-separated motif keys or short words, picked with chips in the
  admin; empty = guessed from category, tags and title) → `blog/star_motifs.py` (the only home of the drawings) →
  `XIVA_STARFIELD.shapes` in `starfield.js` (docs/starfield-implementation.md §12). Logos (`star_motifs.FILLED`: durov,
  plane, uzexam) are drawn as filled shapes — outline plus stars inside, every sub-path closed; a bare outline of a
  logo read as a tangle of lines.
- **Floating gifts behind a post (owner, 2026-11-30)** — `Post.floating_gifts` (chips in the admin, at most 8) names
  animated Telegram gifts from `blog/floating_gifts.py`, which also places them (four down each side of the text); each
  is a Lottie file of the gift alone in `apps/blog/static/blog/gifts/<key>.json`, drawn by `static/js/floating-gifts.js`
  with the vendored player `blog/vendor/lottie_light_canvas.min.js` (lottie-web 5.13.0, MIT, unmodified; sha256
  `0930bfec…e45e28`). The gifts TAKE TURNS — two play at a time, one frame of one gift per screen frame: drawing all
  eight at once cost 400+ ms of every second and halved the page's frame rate, so don't make them loop together. The
  layer is sticky inside `<main class="gift-stage">` at z-0 (over the starfield, under `.sf-wrap`). Files stay
  self-hosted (CSP `connect-src 'self'`) and are fetched only after the post's cover has loaded: on a slow phone
  connection they were taking its bandwidth (2026-12-02). How to add a gift: docs/SITE-OPERATIONS.md §13.
- **Draft preview (owner, 2026-11-30)** — staff (a signed-in admin `User`) can open an unpublished post's page to see
  it before publishing (`BlogRepository.get_post_by_slug(include_drafts=…)`); everyone else still gets 404, and lists,
  the feed, the sitemap, the API and search stay published-only. The page carries a `.tag--draft` label and hides the
  channel-share button (the share endpoint refuses a draft).
- **Copyable text in a post (owner, 2026-11-30)** — `<code class="copy">…</code>` in a post's text (a wallet address, a
  key) gets a copy button from the script at the bottom of `blog_detail.html`; the button's label is the `Copy` string
  (four languages). Without clipboard access the text is selected instead, so it can be copied by hand.
- **Pictures in a post (2026-12-07)** — `<figure><a href="FILE"><img src="FILE" alt width height loading="lazy"></a>
  <figcaption>…</figcaption></figure>` in a post's text: the same script marks the link for lightbox.js (it shows the
  picture's `alt` under it; without the script the link opens the file). The mark cannot be written in the text itself:
  the sanitizer drops `data-*`. Styles: `.post-body figure…` in site.css.
- **Gallery frames are dated (owner, 2026-11-30)** — `GalleryImage.taken_on` sorts the wall (newest first; `order` only
  breaks a tie within a day) and is written after the caption in the page's language (`GalleryImage.caption`,
  `portfolio/gallery_dates.py`), so `hint` never holds a date and may be empty. `date_shown` = day / year / none.
  Show `caption`, never `hint`. Originals are published without EXIF (they carry GPS).
- **The team are AI agents (owner, 2026-11-30)** — `TeamMember.is_ai_agent` (default True; untick only for a human
  member) puts an "AI agent" badge (`.tag--ai`) on the card and in the modal, a legend above the cards, hides the
  "years of experience" line, and writes "AI agents:" before the roles in the page's meta description when the whole
  crew are agents. One portrait per member (the "real person" portrait and the "open position" card were removed the
  same day). The page must never read as a hired human team.
- **One balance for every service (owner, 2026-11-30)** — `livebridge.Account.balance` is the site account's single
  wallet: packages are bought in LiveBridge (Polar) and top it up, and a future paid service debits the same balance
  through `livebridge/wallet.py` with its own ledger `kind` — never a second balance. When that service appears, the
  balance / top-up / history move from the LiveBridge block of `/account/` into the page's shell.
- **"Thanos" opening (2026-11-30)** — `static/js/dust.js` (`XIVA_DUST.assemble(el, {from, layer, photo, duration, done})`):
  an element assembles from dust — a CSS mask on the element (a left-to-right wave + grain) under one canvas of
  particles. Opening only, by the owner's decision: the team modal opens with it (closing is the old reverse FLIP) and the
  top of a blog post / project page plays it when the page opens (`data-dust-in` on the hero container +
  `partials/dust_in_head.html` in `extra_head`, which hides the element until the script starts and shows it anyway after
  2.5 s). Don't swap the mask for an SVG filter (measured 5–8 fps on the modal panel); reduced motion = no effect.
- **i18n** — 14 models registered with `django-modeltranslation` (incl. SiteSettings proxies), real per-language URLs, `hreflang` alternates, plus `Person.alternateName` (10 ism varianti) for SEO.
- **AI-bot policy** — opposite of EduStats: `robots.txt` BLOCKS AI bots here (not allow).
- **IndexNow (Bing/Yandex)** — key file `/<INDEXNOW_KEY>.txt` (`core.views.indexnow_key`; the key is public by design). `manage.py indexnow` follows the sitemap and submits only the URLs whose content fingerprint changed since the last accepted run (`ops.IndexNowUrl`; `--limit` 100 = first-run cap, `--dry-run`, `--all`). A rejected POST raises → FAILED `CronRun`, nothing recorded, next run retries (a first-day 403 `SiteVerificationNotCompleted` is expected). Server only — a local DB has other content, use `--dry-run`.
- **LiveVoice, the voice agent (2026-11-19; a My Services page since 2026-11-29)** — page `/<lang>/services/livevoice/`
  (Django, listed under "My Services"; the old `/<lang>/demos/voice-agent/` 301s to it); its WebSocket
  `/demos/voice-agent/ws` is a SEPARATE ASGI process (`presentation/realtime/voice_agent.py`, systemd
  `jaysonkhan-voice`, unit in `security/systemd/`, socket `/run/jaysonkhan-voice/voice.sock`) because
  Gunicorn sync workers can't hold WebSockets — don't move it into Django views. It relays to the OpenAI
  Realtime API (`gpt-realtime-2.1-mini`) on the owner's key: every call costs money, so the relay checks a
  15-min HMAC token issued by the page (key derived from `DJANGO_SECRET_KEY`) and caps calls (2 at once,
  5/IP/day, 180 s each, 60 min/day; `VOICE_*` env). Nginx: only that page gets `microphone=(self)`.
  deploy.sh installs/restarts the unit and checks its health. Local: `runserver --insecure` + relay on :8765
  (`dev.py` points the page there); offline upstream: `python -m demos.tests.fake_realtime`.
  Tuning (2026-11-19, `voice_bench` on the server, end of speech -> first audio byte): server_vad 500 ms ≈ 1.2 s,
  **400 ms ≈ 1.08 s (default)**, 300 ms saves ~0.1 s more but risks cutting in on slow speakers;
  semantic_vad high ≈ 1.7 s and reasoning `minimal` ≈ `low` — both no gain. Detector wait ≈ silence + ~280 ms.
- **My Services (2026-11-25, `apps/apptelemetry`)** — pages `/<lang>/services/` (menu "My Services";
  it lists LiveBridge and LiveVoice) and `/<lang>/services/livebridge/` (the bare `/services/livebridge/` the app links to is redirected by
  LocaleMiddleware). Ingestion API (non-localised, public, unauthenticated, CSRF-exempt DRF views without auth or
  DRF throttles, `presentation/api/services_views.py`): `POST /api/services/v1/telemetry/` (202
  `{accepted, ignored}`), `POST /api/services/v1/feedback/` (201) and `POST /api/services/v1/bug-reports/` (201, since
  2026-11-27: description, optional e-mail, device JSON ≤ 16 KB and the app's redacted diagnostic log ≤ 256 KB; body
  ≤ 320 KB → else 413). The wire contract is NOT here: it lives in
  the LiveBridge repo `docs/telemetry-api.md` (v1) — change it there first. Validation/clamping:
  `apptelemetry/validation.py`; de-dup = unique (install, session, type, direction, turn_id, t), no turn = `turn_id=0`, `direction=''`;
  lifetime turns live in `AppInstall.turns_count` (survive the purge). Rate limits on the Django cache
  (`apptelemetry/ratelimit.py`: 60 req/address/h, 20 000 records/install/day, 5 feedback/address/h, 5 bug reports/address/h → 429 +
  `Retry-After`). **Privacy rules:** never store a raw IP (only a daily-rotating salted HMAC in cache keys), no
  bodies in logs, no cookies; public pages show aggregates only and a breakdown row only with ≥ 5 installs
  (`MIN_INSTALLS`); feedback text, e-mails and per-install data are owner-only (admin). Owner side: unfold admin
  "My Services" (read-only installs/records, feedback inbox) + dashboard `<ADMIN_URL>apptelemetry/telemetryrecord/dashboard/`
  (Chart.js CDN; admin view = staff login + admin IP allowlist). New feedback → Telegram admin group via
  `NotificationService.log_service_feedback` (message capped at 500 chars, no e-mail); a new bug report →
  `log_service_bug_report`: summary (versions, connection mode, chosen mic / headphones, message ≤ 500) plus
  `livebridge-report-<id>.txt` (devices + log) via `sendDocument` — every e-mail address in both is replaced with `[hidden]` (the app logs the account e-mail in account mode); owner reads the full report in the admin
  "Bug reports" inbox. Retention: `manage.py
  purge_service_telemetry` (raw records > 180 days by `received_at`; installs + feedback kept), daily 04:27 in the
  cron block. Public figures are cached 5 min. Tests: `backend/venv/bin/python backend/manage.py test apptelemetry
  --settings=config.settings.dev`.
- **Proxy pool (2026-11-25, `apps/proxies`)** — owner-managed outbound HTTP proxies for the OTHER sites on this server;
  this site never sends traffic through them. Unfold admin "Proxy hovuzi": the list (switch on/off) and the TXT import
  page `<ADMIN_URL>proxies/proxy/import/` (one `login:parol@ip:port` per line; a re-import refreshes passwords and never
  re-enables a proxy the owner switched off; "replace" deletes the rest, except when the file has no readable line).
  Every admin change republishes the active proxies to `PROXY_POOL_FILE` (default `/var/www/shared/proxies.json`, 0600,
  handed to the directory owner: this service runs as root, the readers as `deploy`). The file format lives in the
  `proxies/services.py` docstring; readers are per-repo copies (UzExam `apps/core/proxy_pool.py`), so keep it backward
  compatible. Never log a proxy URL (it carries the provider's credentials). Tests: `backend/venv/bin/python
  backend/manage.py test proxies --settings=config.settings.dev`.
- **LiveBridge accounts (2026-11-26, `apps/livebridge`)** — owner-approved paid service for LiveBridge (design: LiveBridge
  repo `docs/specs/2026-11-26-accounts-paid-service-voices-design.md`; the site's API contract is the local, git-ignored
  `docs/LIVEBRIDGE-ACCOUNTS.md`). Customers are `livebridge.Account` rows keyed by the Google subject id — NOT the staff
  `User` and NOT Telegram visitors; the session key is `lb_account` only (`livebridge/session.py`), never Django's
  `login`/`logout` (they would flush the Telegram key and a staff login). Google sign-in = server-side redirect flow + PKCE
  (`/auth/google/start|callback/`, non-localised; the callback is the redirect URI registered at Google). The app connects
  with a device grant (`/<lang>/account/connect/?code=XXXX-XXXX`) and gets opaque rotating tokens (only SHA-256 hashes
  stored). Every balance change goes through `livebridge/wallet.py` (locked row, append-only `LedgerEntry`, unique
  `(kind, reference)` = idempotency; never below zero). App API `/api/livebridge/v1/…`; Polar (merchant of record, sandbox
  first) checkout + webhook `/api/livebridge/v1/polar/webhook/`; gateway calls `/internal/livebridge/v1/{authorize,usage}/`
  exist only on the Gunicorn socket (no `X-Real-IP`/`X-Forwarded-For`) with an HMAC signature — everything else gets 404.
  Pages `/<lang>/account/…` + legal drafts `/<lang>/services/livebridge/{terms,privacy,refunds}/` (noindex). Admin: My Services
  → "LiveBridge hisoblari" (balance only via "Balansni tuzatish" with a reason), "Hisob-kitob (ledger)" read-only,
  "Paketlar (Polar)" (paste Polar product ids per environment). Empty secret = feature off. Never log tokens, codes,
  e-mails or webhook bodies. Tests: `backend/venv/bin/python backend/manage.py test livebridge --settings=config.settings.dev`.
- **Résumé links (2026-11-30)** — nginx (`security/nginx/jaysonkhan.conf`, "Résumé files"): the current résumé under its
  plain name is cached for 1 h; a résumé file that no longer exists (an older name or a stale hash) is redirected to it.
  After renaming the résumé files, update both rules — `portfolio/test_career_refresh.py` checks them.
- **Meta descriptions** — blog/project/team pages build theirs with `presentation/web/seo.py` (`meta_description`: teaser → same-language body / crew roles → site description; extends anything under 100 chars, never past 160). `translated()` keeps an xo-fallback body out of ru/en/uz descriptions. List pages use the seeded `*_page_subtitle` copy — `core/tests_meta_description.py` sweeps every sitemap URL × 4 locales for ≥ 70 chars.

## 5. How to run

### Local dev

```bash
cd backend
py -3.12 -m venv venv   # MUST be 3.12 (= server). Django 4.2 LTS breaks on Python 3.14: Context.__copy__ crashes every template render under the test client
source venv/bin/activate
pip install -r ../requirements.txt
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
# (default settings module = config.settings.dev)
# CSS is plain static files (XIVA INK) — no node/Tailwind build step.
```

### Common Django commands

```bash
# from project root
backend/venv/bin/python backend/manage.py makemigrations <app>
backend/venv/bin/python backend/manage.py migrate
backend/venv/bin/python backend/manage.py collectstatic --noinput
```

### Tests

```bash
backend/venv/bin/python backend/manage.py test
backend/venv/bin/python backend/manage.py test portfolio
backend/venv/bin/python backend/manage.py test portfolio.tests.SkillModelTest
# Override settings: append --settings=config.settings.dev
```

### Deploy

```bash
./deploy.sh "commit message"   # push → server pull → pip → migrate → collectstatic →
                               # copy seeders → restart jaysonkhan + reload nginx →
                               # register_bot_commands → crontab block → health checks
```

- No `--bot` / `--all` flags (bot flows removed 2026-05-31); no CSS build step.
- **NON-NEGOTIABLE:** local edit → commit → `./deploy.sh` → green health checks. Never edit files on the server, never manual `ssh ... git pull`.
- deploy.sh re-runs `apply_edtech_founder_copy` + `apply_edtech_projects` on EVERY deploy — hand-edits (admin) to the SiteSettings/Project fields these seeders own are overwritten. Change the seeder command or add a data migration instead.
- deploy.sh does NOT run `compilemessages` — after editing `.po`, compile locally and **commit the `.mo`**.

#### Deploying from the Windows workstation: use the WSL clone (since 2026-12-02)

The owner's machine is Windows; every deploy runs from a Linux clone inside WSL2 Ubuntu-24.04 (distro details: `D:/Work/_setup/README.md`), the same way as uzexam and edustats: `/root/deploy/jaysonkhan_v2`, remotes `win` = `/mnt/d/Work/JaysonServer/jaysonkhan_v2` (this checkout) and `origin` = GitHub, SSH key + `jaysonkhan` alias in `/root/.ssh`.

```bash
# 1. Commit on Windows first: uncommitted edits are NOT deployed. Then, from PowerShell or Git Bash:
wsl -d Ubuntu-24.04 -u root -- bash -lc "cd /root/deploy/jaysonkhan_v2 && git pull --ff-only win main && ./deploy.sh"   # or ./deploy.sh --mail
# 2. Afterwards, in the Windows checkout (so main == origin/main again):
git fetch origin
```

- The default deploy has no local test gate (everything after the push runs on the server); `--mail` runs `python3 -m unittest discover -s ops/mail/tests`, `php -l`, `node --check` and `bash -n` locally. All four exist in the WSL distro (`php-cli` 8.3 installed for this on 2026-12-02); baseline that day: mail tests OK, 8 PHP files clean.
- The WSL clone is deploy-only: never edit or commit there (`deploy.sh` runs `git add -A`). Never run `deploy.sh` from WSL inside `/mnt/d/...`.
- Rebuilding the clone (new PC / WSL reinstall): `git clone --origin win /mnt/d/Work/JaysonServer/jaysonkhan_v2 /root/deploy/jaysonkhan_v2` → `git remote add origin git@github.com:JaysonKhan/jaysonkhan_v2.git` → `git fetch origin && git branch --set-upstream-to=origin/main main` → `apt install php-cli nodejs` → SSH files in `/root/.ssh` (key `chmod 600`).

### Server monitor (Telegram bot commands — owner-only)

```
/panel — control center (inline tugmalar, hammasi bir joyda)
/ip — shared admin IP allowlist (add/del/list; .env'ga TEGMAYDI)
/status  /services  /web  /ssl  /errors [h]  /disk  /top  /db
/restart (confirm bilan)  /tariff  /logs [service] [lines]  /backup
/lang — til (uz/ru)  /start  /notifications
```

- **Bot i18n (2026-07-18):** BARCHA bot matnlari `core/bot_i18n.py` katalogida
  (uz default + ru), render `t(key, lang, **fmt)`. Til: `BotChatPref` (chat_id
  keyed, `/lang` bilan o'rnatiladi) → Telegram `language_code` → uz
  (`interactions/notifications/lang.py`). Cron/alert xabarlari `owner_lang()`.
  `setMyCommands` 3 to'plam (default/uz/ru) — `register_bot_commands`
  `cmd.*` kalitlardan quradi, /start menyu ham AYNAN shu kalitlardan (drift yo'q).
  Yangi bot matni qo'shsang: kalitni katalogga (uz+ru) qo'sh, testda
  `test_every_key_has_both_languages` tekshiradi. Kanal postlari
  (channel_share.py) ataylab bir tilda — kontent, UI emas.

- **IP allowlist v2 (2026-07-18):** bot `/var/www/shared/admin_allowed_ips.json`
  (core/allowed_ips.py, atomik yozish) fayliga yozadi; jaysonkhan + uzexam +
  edustats-web admin middleware'lari har request'da shu faylni `.env` bazasiga
  UNION qiladi — restart kerak emas, `.env` o'zgarmaydi. IP qo'shish: botga
  bare IP yuborish / `/ip add` / https://jaysonkhan.com/myip/ (deep-link).
  O'chirish faqat dinamik ro'yxatga tegadi; `.env` bazaviy IP'lar bot orqali
  o'chirilmaydi (lockout himoyasi).

Backed by management commands:
```bash
python manage.py server_health_report [--quick] [--tariff] [--alert-only]
python manage.py check_cpu_alert [--threshold N] [--delay S] [--load-factor F]   # default: 20 s kutib (cron :01 bo‘roni o‘tsin), page faqat load_1 ≥ 0.8×yadro
python manage.py register_bot_commands
```

- Adding a monitored service = add a dict to `MONITORED_SERVICES` in `apps/servermonitor/metrics.py` (single source of truth; use REAL systemd unit names — `postfix@-`, `postgresql@16-main`).
- All 7 crons (check_cpu_alert, service_health_check, cron_health_check, server_health_report, monthly_log_report, indexnow, purge_service_telemetry) run through `manage.py cron_run <target>` (writes `ops.CronRun` history). Crontab = managed marker block installed by `security/install-servermonitor-cron.sh` (deploy.sh runs it; its "4 crons" echo is stale). Never add bare crontab lines — `cron_health_check` flags them as overdue.
- **Mail notifier (2026-12-08):** new mail of `admin@jaysonkhan.com` → a note in the Telegram admin group (`SiteSettings.telegram_admin_group_id`, "Serverjon"): sender, subject, arrival time in Tashkent, a webmail button; a calendar invitation stands out and shows the event start in Tashkent time. Never the body. Silent: DMARC reports, `root@jaysonkhan.com`, bulk mail (`List-Unsubscribe` / `Precedence: bulk`), except invitations and hiring platforms (`HIRING_DOMAINS`). Rules + state: `apps/servermonitor/mailwatch.py`; command `mail_notify` (`--dry-run`). NOT in the crontab: systemd `jaysonkhan-mailnotify.{service,path,timer}` (`security/systemd/`, installed by deploy.sh) runs `cron_run mail_notify` on every delivery and every 5 min, as `deploy` + `CAP_DAC_READ_SEARCH` with `/var/mail` read-only (the Maildir is vmail-only). State: `/var/lib/jaysonkhan-mailnotify/state.json`; the first run announces nothing. Tests: `manage.py test servermonitor.tests_mailwatch`.
- Server clock is CEST/CET; Tashkent = server +3h in summer (CEST), +4h in winter (CET). Cron schedules are in server time.

## 6. Important things to keep in mind

### Architecture invariants
1. **Middleware order matters** — `RequestSanitizationMiddleware` (first) → CORS → Django Security → `SecurityHeadersMiddleware` → Session → Locale → Common → CSRF → Auth → `AdminIPRestrictionMiddleware` → Messages → `VisitorTrackingMiddleware` (LAST — acts only on final 200 HTML GET). No XFrameOptions: CSP `frame-ancestors` in Nginx handles it.
2. **CSP lives in Nginx**, not Django. New iframe embeds (YouTube etc.) require updating `frame-src` in `security/nginx/jaysonkhan.conf` AND on the server.
   - **Nginx sync tartibi (2026-07-19):** `/etc/nginx/sites-enabled/jaysonkhan` endi
     `sites-available/jaysonkhan`ga SYMLINK (oldin alohida nusxa edi — repo'dagi
     `conn_per_ip 20→60` fix serverga yetmay drift bo'lgan). Sync: repo conf →
     `sites-available/jaysonkhan` (scp+sudo cp) → `nginx -t` → `reload`. sites-enabled'ga
     to'g'ridan-to'g'ri yozish TAQIQ — symlink buziladi.
   - nginx-level 50x (rate-limit 503, gunicorn restart) uchun statik sahifalar:
     `backend/static/errors/{404,500}.html` (self-contained, collectstatic ships) +
     conf'da `location = /404.html|/500.html { root .../static/errors; internal; }`.
     Bularsiz error_page Django'ga proxy bo'lib "Not Found: /500.html" log-shovqini
     va yalang'och 404 UX berardi.
3. **Admin URL is configurable** via `ADMIN_URL` env; admin is also IP-restricted via `ADMIN_ALLOWED_IPS`.
4. **API permissions** — default `IsAdminUser`. Public endpoints (`projects`, `contact`) explicitly override with `AllowAny`.

### Common bugs to avoid
5. **NEVER use async views with Gunicorn sync workers + `@staff_member_required`** — fires "coroutine was never awaited" 500.
6. **Telegram webhook must never block** — only 3 sync Gunicorn workers (30s timeout). `interactions/notifications/webhook.py` returns 200 immediately and does the work in a daemon thread (`_dispatch_async`). Heavy work inline = dead worker + Telegram retry storm.
7. **Client IP = `HTTP_X_REAL_IP`, never `REMOTE_ADDR` or XFF** — Gunicorn binds a unix socket, so `REMOTE_ADDR` is an EMPTY string (this once 404'd the admin for everyone, whitelisted IPs included), and XFF-leftmost is client-spoofable. Reuse the fixed `_get_client_ip` in `core/security_middleware.py` / `contact/spam_protection.py` — never copy-paste a new one.
8. **Fixed-position modals in admin must be portaled to `<body>`** — the admin `.fade-in` wrapper animates `transform`, which re-roots `position:fixed` to the page div (modal renders mid-page, backdrop doesn't cover viewport). JS init: `document.body.appendChild(modal)`. Don't "fix" by removing the transform.
9. **TinyMCE CSRF** — read from hidden input (`{% csrf_token %}`), not cookie (cookie is HttpOnly).
10. **Inline `<script>` JS in templates: DOUBLE-quoted strings only** — Prettier can turn `'POST'` into curly quotes (U+2018/2019) → SyntaxError → every function in the block becomes undefined. `manage.py check` and deploy health checks stay green; only a real browser catches it. Detect: `perl -CSD -ne 'print "$.:$_" if /[\x{2018}\x{2019}]/' file.html` (stock macOS grep has no -P; without `-CSD` perl reads raw bytes and silently misses them).
11. **Multi-line template comments: `{% comment %}` only** — multi-line `{# ... #}` leaks raw text into the rendered page. Never put a literal endcomment tag inside the comment body.
12. **AJAX endpoint URL'lari FAQAT `{% url %}` orqali** — interactions (va boshqa app) URL'lari `i18n_patterns` ichida, ya'ni til-prefiksli. JS'da qo'lda yozilgan `/interactions/...` yo'l LocaleMiddleware'da 302 oladi, fetch POST'ni GET'ga aylantiradi → 405, va bu jimgina sinadi (2026-07-10 da webdan komment/reaction yuborish shu sabab buzuq edi). Template'dan data-atributda prefiksli URL uzating.
13. **Statik fayllar hashed (ManifestStaticFilesStorage, prod.py)** — nginx `/static/` ni `30d immutable` keshlaydi; hash'siz nom bilan CSS/JS o'zgarishi qaytgan mehmonga 30 kun yetib bormaydi (2026-07-12: orbit seksiyasi shu sabab "bo'sh" chiqqan). JS ichida statik yo'lni HARDCODE qilmang — template'dan `{% static %}` bilan uzating (masalan `window.XIVA_STARFIELD.portraitUrl`). Yangi statik fayl qo'shganda `git add -f` (gitignore `backend/static/*` ni yashiradi).

### Deploy / production
12. **`deploy` user owns the git pull** (GitHub SSH key is on this user only). Do not run as root.
13. **Settings module** — `config.settings.prod` is set in `wsgi.py` and the systemd unit. `dev.py` only ever runs locally.
14. **Static / media** — Nginx serves from `/var/www/jaysonkhan/static` and `/var/www/jaysonkhan/media`.
15. **Server**: Ubuntu 24.04 at `144.91.69.225`, SSH alias `jaysonkhan`. Architecture doc: [`SERVER_ARCHITECTURE.md`](../SERVER_ARCHITECTURE.md).

### i18n & copy
16. **`xo` (Khorezm dialect) is the DEFAULT locale and the owner's signature voice — NEVER edit `xo` strings or `*_xo` DB columns** when rewording/humanizing copy. Touch only uz/ru/en.
17. **Two copy systems** — `{% trans %}` strings live in `locale/*/django.po` (after editing: `compilemessages` locally + commit the `.mo`); SiteSettings modeltranslation columns change via a NEW data migration in `apps/core/migrations/` (editing an already-run seed migration does nothing).
18. **Bust the SiteSettings cache after a copy data-migration** — migrations write through historical models so `post_save` never fires; the page shows stale copy up to 5 min. On server (prod settings): `python manage.py shell -c "from django.apps import apps; S=apps.get_model('core','SiteSettings'); S.objects.get(pk=1).save()"`.

### Analytics / attribution
19. **`PageView` is a unique-visitor table (first-touch), NOT a per-pageview log** — `core.tracking.VisitorTrackingMiddleware` owns all tracking (cookie `jk_visitor` + real-IP dedup). Don't add view-level tracking; to extend sources edit `core.tracking.classify_source` (priority: utm_source > referrer host > direct) + `SOURCE_COLORS` in one place. UTM link-builder lives in admin at `core/pageview/utm-builder/`.

### SiteSettings
20. **SiteSettings uses abstract mixins** — adding a new field group does NOT need a new model or migration of an FK; just extend the existing model with another mixin. Admin "tabs" are 8 proxy models (`SiteSettingsBranding`, `...SEO`, `...Navigation`, `...Homepage`, `...Contact`, `...Telegram`, `...Emoji`, `...Editorial`).

## 7. Model selection (Claude Code)

Default = **Sonnet** — it handles everything routine here.
Switch to **Opus** ONLY for:
- **Novel architecture** — e.g. designing a servermonitor-v2-scale subsystem, a new attribution/analytics pipeline.
- **Multi-file refactors** — e.g. renaming a SiteSettings mixin across models/translations/admin/templates, or reordering security middleware.
- **Gnarly debugging** — e.g. the unix-socket empty-`REMOTE_ADDR` admin lockout, webhook worker-starvation retry storms, CSS containing-block modal traps.

Sonnet examples (the common case): add a Project field + admin column, a new XIVA INK partial, a new servermonitor bot command, `.po` copy edits.

## 8. Junior onboarding (shogird checklist)

**Reading order (mandatory, in this order):**
1. `../CLAUDE.md` (JaysonServer root) — cross-project deploy rules, server access.
2. This file.
3. [docs/DESIGN-SYSTEM.md](docs/DESIGN-SYSTEM.md) — BEFORE any UI work (it is law).
4. [../SERVER_ARCHITECTURE.md](../SERVER_ARCHITECTURE.md) — for server/service questions.

**Verification gates — run and pass ALL before claiming a task done:**

```bash
backend/venv/bin/python backend/manage.py check                              # must: 0 issues
backend/venv/bin/python backend/manage.py makemigrations --check --dry-run   # must: no missing migrations
backend/venv/bin/python backend/manage.py test <touched_app> --settings=config.settings.dev
```

- Touched a template or inline JS? Render-test the page in a real browser (`runserver`) and exercise the JS — `check` passing does NOT mean the page works (see gotcha #10).
- Baseline (2026-07-02): the FULL suite is GREEN (34/34, 3.12 venv). Rule: keep it green — a task is not done if the full suite fails or the test count drops. Web-view tests must build URLs with `reverse()` (i18n prefixes: `/xo/...`), JWT auth uses `email` (USERNAME_FIELD), and Telegram notifications are auto-skipped under `manage.py test` (`fire_and_forget` guard).
- **Deploy rule (NON-NEGOTIABLE):** local edit → commit → `./deploy.sh` → all health checks green. Editing files on the server is FORBIDDEN.

## Environment variables

```env
# Core
DJANGO_SECRET_KEY
DJANGO_ALLOWED_HOSTS
ADMIN_URL                       # admin slug
ADMIN_ALLOWED_IPS               # comma-separated whitelist (.env base)
ADMIN_ALLOWED_IPS_FILE          # optional; default /var/www/shared/admin_allowed_ips.json
                                # (bot-managed dynamic allowlist, unioned at request time)

# Database — Django reads ONLY DATABASE_URL (env.db(); unset = sqlite db.sqlite3)
DATABASE_URL                    # prod: postgres://user:pass@localhost:5432/portfolio_db
POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD POSTGRES_HOST POSTGRES_PORT   # used ONLY by shell scripts (security/backup-db.sh, server-manager.sh)

# Telegram
TELEGRAM_BOT_TOKEN
TELEGRAM_BOT_USERNAME

# Email
EMAIL_HOST EMAIL_PORT EMAIL_HOST_USER EMAIL_HOST_PASSWORD

# Integrations
WAKATIME_API_KEY                # fetch_wakatime cron (homepage widget)
INDEXNOW_KEY                    # optional — a default key is baked into settings (public, served at /<key>.txt)

# Voice agent demo relay (systemd jaysonkhan-voice reads the same .env)
OPENAI_API_KEY                  # Realtime API — billed per call; use a project with a hard spend limit
VOICE_MAX_CONCURRENT VOICE_CALLS_PER_IP_PER_DAY VOICE_MAX_CALL_SECONDS VOICE_MINUTES_PER_DAY  # 2 / 5 / 180 / 60
VOICE_REALTIME_MODEL VOICE_REALTIME_VOICE VOICE_REASONING_EFFORT VOICE_VAD_SILENCE_MS             # optional
VOICE_TURN_DETECTION VOICE_VAD_EAGERNESS   # server_vad (default) | semantic_vad + low/medium/high/auto

# LiveBridge accounts (apps/livebridge) — empty = that feature is off
GOOGLE_OAUTH_CLIENT_ID GOOGLE_OAUTH_CLIENT_SECRET   # Google web client; redirect URI https://jaysonkhan.com/auth/google/callback/
POLAR_API_BASE POLAR_ACCESS_TOKEN POLAR_WEBHOOK_SECRET   # sandbox API by default
LIVEBRIDGE_GATEWAY_SECRET                       # shared with the LiveBridge gateway (internal calls)
LIVEBRIDGE_TRIAL_UNITS LIVEBRIDGE_TRIALS_PER_DAY LIVEBRIDGE_STT_UNITS_PER_SECOND LIVEBRIDGE_TTS_UNITS_PER_CHAR LIVEBRIDGE_UNITS_PER_MINUTE  # 30000 / 50 / 12 / 5 / 6000

```
