# Integrations

SynCiné talks to about ten external services, each wrapped in a small client in `backend/app/services/`. Only TMDB is required; everything else is optional and the app degrades gracefully when a service is missing or down. This page lists what each client is for, how it authenticates, how it caches, and which sources are unofficial. Clients are created lazily by `Ctx` (see [Backend](03-backend.md)) from the stored settings.

## Overview

| Client | Service | Used for | Auth | Status |
|---|---|---|---|---|
| `tmdb_client.py` | TMDB | Metadata, trending, upcoming, search, recommendations, streaming providers | API key (v3) or read token (v4) | **Required** |
| `trakt_client.py` | Trakt | Watchlist, history, ratings, favorites, recommendations, stats | OAuth: device code or PKCE | Recommended |
| `plex_client.py` | Your Plex server | Library, TMDB index, artwork, scrobble, ratings, admin dashboard | `X-Plex-Token` | Optional |
| `plex_auth.py` | plex.tv | PIN sign-in, server discovery, best connection, shared users | PIN → account token | Optional |
| `plex_account.py` | plex.tv providers | Account watchlist, watched/ratings outside your library, IMDb and Rotten Tomatoes scores, `watch.plex.tv` links | Account token | Optional |
| `seerr_client.py` | Seerr (Overseerr / Jellyseerr) | Title status, add requests | `X-Api-Key` | Optional |
| `letterboxd_client.py` | Letterboxd | Diary (watched titles, ratings) | None (public RSS) | Optional, read-only |
| `justwatch_client.py` | JustWatch | Direct links per service, new arrivals, charts | None | Optional, **unofficial**, off by default |
| `allocine_client.py` | AlloCiné, Filmstarts, SensaCine, Beyazperde | Cinema search and showtimes | None | Optional, **unofficial** |
| `news.py` | Film sites, YouTube | Film News feed | None; optional YouTube Data API key | Optional |

## Common rules

- **One HTTP client.** All clients use `services/http.py: http()`, a shared `httpx.AsyncClient` (15 s timeout, 5 s connect, follows redirects, user agent `syncine (self-hosted)`). Trakt sends its own `SynCine/<version>` user agent.
- **Errors.** Transport errors and HTTP errors become `ServiceError(service, French message, status)`. A missing configuration raises `NotConfigured(service)` (409). Callers that aggregate data catch `ServiceError` so one service never breaks a page.
- **Caching.** Responses go into the shared `TTLCache` (`services/cache.py`) under keys starting with the service name. Writes clear that service's cache (`cache.clear("trakt")`, `cache.clear("plex")`, `cache.clear("seerr")`). Saving any server-wide setting clears the whole cache.
- **Health.** `services/health.py: test_service()` runs a connection test per service (the Profile "Test" button and the 15-minute `services_health` job). A service that goes from OK to failing creates a `service` notification: to admins for server services (TMDB, Plex, Seerr, JustWatch), to the account for personal ones (Trakt, Letterboxd, cinemas).
- **Live progress of requests.** `services/arr_track.py: track()` (job `requests_track`, every minute; nothing to do without an open request) follows requests sent to Radarr / Sonarr: one `/queue` read per service (percent and estimated end, a season pack counted once), the title's state (`/movie?tmdbId`, `/series?tvdbId` from TMDB `external_ids`: not released yet, searching, file imported; series: `statistics.episodeFileCount` / `episodeCount`), then the media server library. Once imported, Plex is asked to scan the title's folder (`PlexClient.scan`: the Radarr / Sonarr path is mapped onto the Plex section location with the same root folder name, else the whole section of that type; at most 3 times, 10 min apart) and the library is re-read at the next minute (`refresh_library`, at most once a minute). When the title is in the library the request becomes `available` and its requester gets a `request` notification (push too), but only if SynCiné saw the request at another stage before: requests already in the library at the first pass (or after a restart) become available silently, so old requests do not flood anyone. Titles searching or not released yet are re-read every 10 minutes (`SLOW_EVERY`), unless they show up in the queue, which is read every minute. A series is available from its first episode and followed (« 8/10 épisodes ») until complete, for 30 days at most. Stages (`searching`, `not_released`, `downloading`, `arriving`, `available`) are kept in memory (`PROGRESS`, recomputed after a restart) and returned as `progress` with each request and by `GET /api/requests/progress` (by title, own requests; all for admins). Members see only the stage, percent, estimated time and episode count: no indexer, quality, path or category.
- **Request states and why nothing is downloaded.** Stages added to `arr_track`: `searching` only within `SEARCH_GRACE` (1 h) after the request was sent (`updated_at`); after that a released title with no file and nothing queued is `no_match` with `since` (movie: `_available_since`, else `inCinemas`; series: first missing aired episode), `last_search` (`lastSearchTime` of the movie / missing episodes), `night` (night search enabled for that service) and `why` (last summary from `services/arr_why.py`). A queue record with `trackedDownloadStatus` warning/error and a message makes the stage `stuck` with `message` (stalled download, import blocked). `why` and `message` are admin-only (`ADMIN_ONLY`, stripped by `progress_of(rid, admin=False)` in `/requests` and `/requests/progress`). `arr_track.NO_MATCH[kind]` holds the Radarr / Sonarr ids of `no_match` requests: the night pass puts them first every night (not subject to `days`) and runs `arr_night.interactive()` instead of the command: `GET /release`, `arr_why.record()`, then sends what Radarr / Sonarr approved (movie: the first approved; season: approved ones in their order without overlapping episodes), else hands the same results to the translated-title / VOSTFR fallbacks (`found=`). `arr_why` sums a search up by main rejection reason per source (unknown title, language, quality, size, blocklist, seeders, not better than the file, format score, delay, other) in `data/arr_why.json` (1000 titles); « Choix de la source » records it too. The Requests tab (`RequestsPanel`, `requestGroup`, `waitingDetail`, `whyDetail` in `services/requests.js`) groups requests: to approve, downloading, needs a look, no suitable version, not released yet (by date), done.
- **The rest of a series.** « Accepter et chercher les sources » adds a series with every season monitored but no search. After a source is chosen by hand for a season, the window asks about the other incomplete seasons (`RestOfSeries` in `Releases.jsx`, monitored state from `series_state`): `ArrClient.follow_rest(tvdb, season, download)` either monitors every season (and new ones, `monitorNewItems: all`) and runs `SeriesSearch`, or keeps only that season and seasons with files monitored (`monitorNewItems: none`), so the night search and RSS leave the others alone.
- **Stuck downloads.** `services/arr_queue.py: check_blocked()` (hourly `arr_blocked` job) reads the Radarr / Sonarr queues. A finished download in `importPending`, `importBlocked` or `failedPending` for more than 24 h (from its grab date, or from when SynCiné first saw it) creates one `download` notification per download for admins who keep service alerts (`notify_services`). Already-alerted downloads are kept in `data/arr_blocked.json`, so a restart or a deleted notification does not alert again.
- **Interactive search.** `ArrClient.releases()` calls Radarr / Sonarr `GET /release` (movie, season or episode) with a 150 s timeout instead of the shared 15 s: every indexer is queried. The list keeps the service's own order; the first approved release is the recommended one. `grab()` posts `guid` + `indexerId` back to `/release`; Radarr / Sonarr only keep search results for 30 minutes, so an expired one asks for a new search (410). Rejection reasons come in English; `services/arr_reasons.py` turns the known ones (Radarr 7, Sonarr 4 wording) into French templates with their values, which the interface translates like any other string; unknown ones are shown as received.
- **Night search for missing titles.** Radarr / Sonarr only search a title when it is added, then only take what goes through their RSS feed: a release published before a movie's availability date (rejected by the feed) or a missed episode is never looked at again. `services/arr_night.py: run(kind)` (jobs `night_search_radarr` / `night_search_sonarr`, every 10 min) starts one pass per night inside the window set by the admin (`radarr_night` / `sonarr_night` JSON on the shared settings row: enabled, start, end, max, days; off by default; suggested 00:00–00:55 for movies, 01:00–03:50 for episodes, local time from `TZ`). Movies: monitored, available, no file, not queued; first those not searched since they became available (from `minimumAvailability`: released → earliest digital / physical release, inCinemas → cinema date), most recent first, then the others not searched for `days` days, oldest first (`MoviesSearch`). Episodes: `/wanted/missing`, monitored series and episodes aired more than 24 h ago, not queued, grouped by season (`SeasonSearch`, or `EpisodeSearch` for one episode), seasons searched less than `days` days ago skipped, oldest first. One command at a time: wait for its end (`/command/{id}`, 5 min at most), then a 60 s pause; stop at `max`, at the end of the window, or as soon as Radarr / Sonarr health (`/health`: `IndexerStatusCheck`, `IndexerLongTermStatusCheck`) reports an indexer disabled. Releases sent are counted from the command message (`N reports downloaded`); if any, admins who keep service alerts get one `download` notification. State (night done, running pass and its progress, last 14 passes) in `data/arr_night.json`; the admin sees the journal and a preview of the next night in Profile → Connections. A restart does not lose the night: the progress (titles searched, releases sent) is written after each search; at start-up `clear_running()` unmarks the night, and the next tick resumes it if the window is still open, with what is left of `max` (titles already searched drop out by themselves, Radarr / Sonarr having updated their last search time). Otherwise the pass goes to the journal as `restart` (« interrompue par un redémarrage »). If Radarr / Sonarr cannot be reached during the pass (`ServiceError`: restart, automatic container update), the night is unmarked and the progress kept with the error: the next tick tries again while the window lasts; when it ends, the pass goes to the journal as `error` with the message. A resumed night is one journal entry with its `restarts`, and one notification for the whole night.
- **Series under a translated title.** Sonarr only knows a series by its title and scene aliases (no user aliases): a source named after the French or original title is rejected as « Unknown Series » in searches and RSS, so the episodes stay missing. `services/arr_titles.py: rescue(client, tmdb, series_id, season, langs)` runs an interactive search of the season (`GET /release`) and keeps the sources whose only rejection is « Unknown Series » and whose parsed `seriesTitle` (year stripped, ±1 year allowed) equals, once cleaned (no accents, case, punctuation), the TMDB original name, a translation in a language of the accounts (`UserSettings.language`) or an alternative title of those countries. Sonarr has not evaluated them, so SynCiné applies its rules: quality allowed by the series profile, min / max size of the quality (MiB per minute × episode runtimes), custom formats read by `/parse` and scored by the profile (≥ `minFormatScore`), series blocklist, at least one seeder. A season pack only if every episode of the season is aired, monitored, without file and not queued; otherwise one release per missing episode. Order: quality rank, format score, seeders. Sent with `seriesId` (`POST /release`). Called by the night pass after a season search that sent nothing (`night_pass(rescue=…)`, item `translated` in the journal) and by the job `translated_titles` (10 min, `fresh()`): a Sonarr series request still « searching » 20 min to 7 days after it was sent, once per request (`data/arr_titles.json`). The manual source choice sends `seriesId` / `episodeId` (or `movieId`) with the chosen source too, so an unrecognised one can be forced.
- **Documentaries in VOSTFR.** Night setting `vost` (hours, 0 = never, default 0) in `radarr_night` / `sonarr_night`. A title whose Radarr / Sonarr genres include « Documentary » becomes eligible `vost` hours after it became available (movie: `_available_since`; season: last aired episode) or was added, whichever is later (`arr_vost.due`). An eligible title not searched since then goes first in the night (even if searched less than `days` ago); the preview marks it « VOSTFR acceptée ». If the search sends nothing, `arr_night.fallback` calls `arr_vost.movie` / `arr_vost.season` (after the translated-title rescue for Sonarr): interactive search, sources whose name announces French subtitles (`VOSTFR|VOST|SUBFRENCH|STFR`) and whose only rejections are the language (« is wanted, but found ») and the custom format score; the score is recomputed without the language formats, found by Radarr / Sonarr themselves (`/parse` of the name minus `/parse` of the same name with the tag replaced by `MULTi.VFF`) and must reach the profile minimum. Best by recomputed score, quality weight, seeders; sent with `movieId` / `seriesId`. Journal items count them as `vost`. Profiles without upgrades keep the VOSTFR file when a French version comes out later.
- **Demo mode.** Without a TMDB key, `ctx.tmdb` is `MockTMDB` (`services/mock_data.py`), which returns real TMDB ids without images. `ctx.trakt_or_mock` and `ctx.plex_or_mock` do the same for pages dedicated to those services.

## TMDB — `tmdb_client.py`

- **Auth**: a key starting with `eyJ` is treated as a v4 read access token (`Authorization: Bearer`), anything else as a v3 `api_key` parameter.
- **What**: `trending`, `search_multi`, `discover`, `upcoming` (with regional release dates), `now_playing`, `on_the_air`, `recommendations`, `similar`, `detail` / `basic`, `season`, `collection`, `providers` (watch providers), `provider_catalog`, `regions`, `genres`.
- **Languages**: the detail asks for the user's language; `translations` (appended) give an English synopsis when TMDB has none in that language and the original-language one for the VO / VF button (`synopsis()`); videos are filtered on the user's language, English and none, so for titles in another original language `detail()` reads `/videos` in that language once more (cached) to offer the VO trailer next to the local one (`trailers()`).
- **Caching**: per call, from 10 min (search) to 7 days (genres, regions, provider catalogue); providers 12 h unless `fresh=True` (used by the availability job). Keys include a hash of the API key. At most 10 concurrent requests (`_sem`).
- **Streaming availability** comes from TMDB's watch providers, which are **powered by JustWatch data**. `services/enrich.py: stream_providers` keeps subscription, free and ads offers.
- **Attribution**: TMDB's terms require crediting it. The Profile's About section (`components/profile/About.jsx`) shows "This product uses the TMDB API but is not endorsed or certified by TMDB", and the README carries the TMDB logo. Keep both if you touch those files.

## Trakt — `trakt_client.py`

- **Auth**: OAuth without a client secret (Trakt deprecated it; `trakt_client_secret` is still sent if set, for old apps).
  - **Device code** (recommended for self-hosting): `POST /api/trakt/device/start`, then `POST /api/trakt/device/poll` until connected. The user types a code on Trakt's activation page.
  - **PKCE**: `GET /api/trakt/oauth/start` returns the authorize URL; Trakt redirects to `/api/trakt/oauth/callback` (needs an HTTPS `PUBLIC_URL`). State and verifier are stored in the account's settings.
- Tokens are refreshed automatically when less than 12 hours remain (`_ensure_fresh`, guarded by a lock); a 401 triggers one refresh and one retry. HTTP 420 (free-account limit) becomes a clear 409 error.
- **Per account**: the Trakt app id is a server setting, but tokens are per account. Cache keys include the account id.
- **Paging**: `_get_all` reads every page of list endpoints. Bulk writes use `add_many(path, refs)`, which reports `not_found` titles (used by the [sync engine](07-sync-engine.md)).
- `watchlist_limit()` reads `/users/settings` to detect free-account limits.

## Plex — three clients

| Client | Talks to | Token | Notes |
|---|---|---|---|
| `PlexClient` (`plex_client.py`) | Your Plex Media Server | Server token | `library()` (cached 10 min) and `index()` map items to TMDB ids from their `Guid`. `image()` relays artwork through `GET /api/plex/image` so the token stays server-side. `scrobble`, `unscrobble`, `rate`. Cache keys include a token hash, since results depend on the account |
| `plex_auth` (`plex_auth.py`) | `plex.tv/api/v2` | PIN, then account token | `create_pin` (mode `link`: code on plex.tv/link; mode `window`: app.plex.tv popup returning to `/plex-done.html`), `check_pin`, `list_servers`, `best_connection` (tests local, then remote, then relay URIs, plus the raw local IP when `*.plex.direct` DNS is blocked), `account_info`, `server_access`, `server_users` |
| `PlexAccount` (`plex_account.py`) | `discover.provider.plex.tv`, `metadata.provider.plex.tv` | Account token | Watchlist read/add/remove, watched and ratings for titles not in your library, `scores()` (IMDb, Rotten Tomatoes), `watch_url()` (`watch.plex.tv` link used to open the iOS app) |

`Ctx` exposes `plex` (member's own token, else the admin's), `plex_own` (member's token only: their watched state and ratings), `plex_admin` (admin token: full history, sessions, scans) and `plex_account`. The admin links the server once (`/api/plex/auth/pin`, `/api/plex/servers/select`); members get their own tokens when they sign in with Plex (see [Accounts and security](06-accounts-and-security.md)).

## Jellyfin / Emby — `jellyfin_client.py`

One client for both servers (same API; Emby differs only in a few paths and in the web link format). The admin links the server in Profile with its address, an optional public address (used in "Play" links) and an **API key**; SynCiné reads the server name, id and type (`/System/Info/Public`) and stores them as server-wide settings (`jellyfin_*` in `GLOBAL_FIELDS`, the key in `SECRET_FIELDS`).

- **Accounts**: each user links their own Jellyfin account (username + password checked by the server with `AuthenticateByName`); SynCiné keeps only the user id and the access token. The admin can authorize server accounts (`POST /api/admin/jellyfin/accounts`) so that people sign in to SynCiné with their Jellyfin credentials (`POST /api/auth/jellyfin`, 2FA still applies). A member without a linked account sees nothing of the server, like Plex.
- **Library**: items are normalized to the same shape as Plex items (`rating_key`, TMDB `id`, `plex_url` = play link, `in_plex`, plus `server`), so Library, badges, Tonight and title pages work with either server. `ctx.media` is Plex if linked, otherwise Jellyfin. Images go through `/api/jellyfin/image/{id}` (the internal address and key never reach the browser).
- **Watched**: Jellyfin is a watched source in the sync engine (movies, fully watched series); marking watched / unwatched in SynCiné also sets it on Jellyfin (`PlayedItems`). No watchlist or ratings (Jellyfin has none to sync).
- **History**: the account's played movies and episodes go into `watch_events` (`source="jellyfin"`, see [Sync engine](07-sync-engine.md#history-import-and-statistics-servicehistorypy)), so Statistics include them.
- **Resume**: Tonight's "Resume" row reads started items (`/UserItems/Resume`, or `/Users/{id}/Items/Resume` on Emby and older Jellyfin, with the playback position) then the next episode of shows in progress (`/Shows/NextUp`), one entry per show.
- **Notifications**: "added to the server" (`notify_episode_via` / `notify_movie_via` value `plex`, kept for existing settings) uses the account's media server, Plex or Jellyfin / Emby: episodes added in the last two days (`recent_episodes`, by `DateCreated`) and watchlist titles now in the library.
- **Admin dashboard**: current playback (`/Sessions`, normalized like Plex sessions by `session_summary`), libraries (`/Library/VirtualFolders`) with scan (`/Items/{id}/Refresh`, `/Library/Refresh`), running tasks, and 30-day stats from each account's last plays (`approx: true`).
- **Auth headers**: `Authorization: MediaBrowser … Token="…"` (recent Jellyfin) and `X-Emby-Token` (Emby).
- Not yet: viewing history for statistics, now-playing dashboard, episode-level links.

## Seerr — `seerr_client.py`

- **Auth**: `X-Api-Key` header on `<seerr_url>/api/v1`.
- `media_status()` (cached 2 min) and `request()` (TV requests default to all seasons). Status codes map to labels in `STATUS`.
- SynCiné never downloads anything. Requests go through `routers/requests.py`: sent directly to Seerr for admins and members with `can_request_direct`, otherwise queued for the admin.

## Letterboxd — `letterboxd_client.py`

- Reads `https://letterboxd.com/<username>/rss/` with `feedparser`; no login. Cached 30 min.
- Provides recent diary entries with TMDB ids, watched dates and ratings. Read-only: SynCiné never writes to Letterboxd, and the watchlist is not available over RSS.

## JustWatch — `justwatch_client.py` (unofficial)

- Uses JustWatch's **internal GraphQL API** (`apis.justwatch.com/graphql`). It can change without notice.
- Disabled by default; the admin enables it with `justwatch_enabled`. When it fails, the app falls back to TMDB data.
- Provides `offers()` (direct deep links per service), `new_titles()` (new arrivals on your services), `charts()` and `packages()`. JustWatch package ids match TMDB provider ids.
- Cache: 1 h to 7 days depending on the call.

## Cinemas — `allocine_client.py` (unofficial)

- Public JSON endpoints of Webedia's sites, chosen by country in `SITES`: France (AlloCiné), Germany (Filmstarts), Spain and Mexico (SensaCine), Turkey (Beyazperde).
- `search(query, country)` (cached 1 day) and `showtimes(theater_id, day, country)` (cached 30 min), with version labels (VO, VOST…) and booking links.
- Errors are reported as service `cinema`. Each account picks its own cinemas.

## Film News — `news.py`

- Feeds are parsed with `feedparser` and reduced to plain text (no HTML is ever rendered). Cache: 30 min per feed.
- `CATALOG` holds verified French and English sources; defaults depend on the UI language (`DEFAULTS`).
- Members can add any site (the feed is discovered in the page) or YouTube channel. Custom URLs are fetched with `safe_fetch` and must be verified through `POST /api/news/sources/custom` before they can be saved.
- YouTube uses the public channel feed. If it fails and the admin set `youtube_api_key`, the official YouTube Data API v3 is used as a fallback.
- Article images go through the signed relay (`/api/news/image`). See [Accounts and security](06-accounts-and-security.md#signed-image-relay).

## Adding an integration

1. Write `services/<name>_client.py` with a class that takes its credentials in `__init__`, uses `http()`, raises `ServiceError("<name>", ...)` and caches with keys starting with `"<name>"`.
2. Store its settings in `UserSettings` (nullable or with a default; see [Data model](05-data-model.md)). Add the field to `GLOBAL_FIELDS` if it is a server setting, and to `SECRET_FIELDS` if it is a secret.
3. Expose it as a `cached_property` on `Ctx` returning `None` when not configured.
4. Add a connection test in `services/health.py` (`SERVICES`, `LABELS`, `used_services`, `test_service`).
5. Add its label to `NotConfigured` in `services/errors.py` and the English translations of its messages.

## See also

- [Backend](03-backend.md)
- [Sync engine](07-sync-engine.md)
- [Accounts and security](06-accounts-and-security.md)
- [README data sources](../../README.en.md#data-sources)

## TVmaze — `tvmaze.py`

Public API without a key (https://api.tvmaze.com), used for one thing: the exact time of a series' next episode, which TMDB doesn't have (TMDB only gives a date). `GET /api/media/tv/{id}/airing` looks the show up by IMDb id (then TheTVDB id), cached 7 days, and reads its next episode (`/shows/{id}?embed=nextepisode`, cached 3 hours); the `airstamp` is UTC and the browser shows it in the device's time zone. TVmaze's episode replaces TMDB's when they are in the same season (TMDB's is sometimes the one that aired earlier that day); with a different numbering scheme (seasons by year), the time is used only when the date is the same. Failures return nothing and the TMDB date stays. Data is CC BY-SA: the interface credits TVmaze next to the time. Rate limit: 20 requests per 10 seconds per address, well above what the caches let through.

