# API endpoints (generated from `backend/app/routers`)

All paths are under `/api`. Every router except `auth` requires a ready session (`require_ready`: signed in, temporary password already changed). The `auth` router is public except where noted. **admin** = `require_admin` (router-wide for `/admin`, per-route elsewhere). Docstrings are in French (code convention).

Regenerate: see `docs/ai/recipes.md` → *Regenerate this file*.

## `admin.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/admin/users` | `list_users` | admin |  |
| POST | `/api/admin/users` | `create_user` | admin, server edition | Compte local : l'admin choisit identifiant et mot de passe provisoire, changé à la première connexion. |
| PATCH | `/api/admin/users/{user_id}` | `update_user` | admin | `reset_two_factor: true` désactive la 2FA (téléphone perdu). |
| DELETE | `/api/admin/users/{user_id}` | `delete_user` | admin | Supprime le compte et ses données personnelles (son historique Plex reste celui du serveur). |
| GET | `/api/admin/plex/accounts` | `plex_accounts` | admin, server edition | Comptes Plex ayant accès au serveur, et ceux déjà autorisés à se connecter à SynCiné. |
| POST | `/api/admin/plex/accounts` | `allow_plex_account` | admin, server edition | Autorise un compte Plex du serveur à se connecter (crée son compte SynCiné). |
| GET | `/api/admin/plex/dashboard` | `plex_dashboard` | admin | Lectures en cours, bibliothèques (nombre de titres, analyse en cours) et état du serveur. |
| POST | `/api/admin/plex/scan` | `plex_scan` | admin | Lance l'analyse d'une bibliothèque (ou de toutes) pour détecter les nouveaux fichiers. |
| GET | `/api/admin/backups` | `list_backups` | admin | `{enabled, keep, items, last_error}`. |
| POST | `/api/admin/backups` | `backup_now` | admin | Sauvegarde immédiate puis rotation. |
| PUT | `/api/admin/backups/settings` | `backup_settings` | admin | `{enabled?, keep? (1-60)}` (ligne 1). |
| GET | `/api/admin/backups/{name}` | `download_backup` | admin | Téléchargement (nom validé par `NAME_RE`, `no-store`). |
| DELETE | `/api/admin/backups/{name}` | `delete_backup` | admin |  |
| GET | `/api/admin/servers` | `media_servers` | admin | Serveurs reliés dont l'admin voit le tableau de bord : `[{id: plex\|jellyfin, kind: plex\|jellyfin\|emby, name}]`. |
| GET | `/api/admin/jellyfin/dashboard` | `jellyfin_dashboard` | admin | Comme `/admin/plex/dashboard` (mêmes clés) pour Jellyfin / Emby. |
| POST | `/api/admin/jellyfin/scan` | `jellyfin_scan` | admin | Analyse d'une bibliothèque Jellyfin / Emby (`section_id` = ItemId du dossier) ou de toutes. |
| GET | `/api/admin/jellyfin/stats` | `jellyfin_stats` | admin | Comme `/admin/plex/stats`, d'après la dernière lecture de chaque titre par compte (`approx: true`). |
| GET | `/api/admin/plex/stats` | `plex_stats` | admin | Visionnages sur le serveur (historique Plex importé) : par compte, par jour, titres les plus vus. |

## `auth.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/auth/me` | `me` | public |  |
| POST | `/api/auth/setup` | `setup` | public, server edition | Création du compte administrateur, avec le code affiché dans les journaux du conteneur. |
| POST | `/api/auth/login` | `login` | public (no session) |  |
| POST | `/api/auth/login/2fa` | `login_two_factor` | public (ticket) | 2e étape si la 2FA est activée : `{ticket, code}` (code TOTP ou code de secours). Ticket en mémoire, 5 min, 5 essais. |
| POST | `/api/auth/2fa/setup` | `two_factor_setup` | signed in | Nouveau secret en attente + URI otpauth + QR code SVG (segno). |
| POST | `/api/auth/2fa/enable` | `two_factor_enable` | signed in | Premier code juste : active la 2FA, renvoie 10 codes de secours (une seule fois), ferme les autres sessions. |
| POST | `/api/auth/2fa/disable` | `two_factor_disable` | signed in | Code TOTP ou de secours exigé. |
| POST | `/api/auth/2fa/recovery-codes` | `two_factor_new_codes` | signed in | Nouveaux codes de secours (code exigé). |
| POST | `/api/auth/logout` | `logout` | public (no session) |  |
| POST | `/api/auth/password` | `change_password` | signed in (`current_user`, allowed with a temporary password) | Nouveau mot de passe. L'actuel est demandé, sauf juste après une connexion avec un mot de passe provisoire. |
| POST | `/api/auth/protect/code` | `protect_code` | personal edition, open access only (409 once a password exists) | Écrit dans les journaux du serveur le code demandé par `POST /api/auth/password` pour définir le premier mot de passe (champ `code`). |
| DELETE | `/api/auth/password` | `remove_password` | signed in (`current_user`, allowed with a temporary password) | Supprime le mot de passe. Version personnelle : l'accès redevient libre. Version serveur : seulement pour un compte qui peut encore se connecter avec Plex. |
| PUT | `/api/auth/profile` | `update_profile` | signed in (`current_user`, allowed with a temporary password) |  |
| POST | `/api/auth/plex/pin` | `plex_pin` | public, server edition | Étape 1 : code plex.tv. Le code est lié à ce navigateur (cookie) : personne d'autre ne peut l'utiliser. |
| POST | `/api/auth/plex/pin/{pin_id}` | `plex_check` | public, server edition | Étape 2 (interrogée en boucle) : une fois connecté sur plex.tv, vérifie que ce compte Plex est autorisé. |

## `cinema.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/cinema/countries` | `countries` | session | Pays couverts par la source de séances. |
| GET | `/api/cinema/search` | `search` | session |  |
| GET | `/api/cinema/showtimes` | `showtimes` | session | Films à l'affiche dans tes cinémas pour une date, avec leurs séances par cinéma. |

## `episodes.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/episodes/{tmdb_id}` | `show_episodes` | session |  |
| POST | `/api/episodes/mark` | `mark_episodes` | session | Marque des épisodes vus / non vus sur Trakt et sur le serveur Plex (épisodes présents). |

## `justwatch.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/justwatch/charts` | `charts` | session | Top du jour JustWatch dans ton pays (films ou séries). |
| GET | `/api/justwatch/new` | `new_on_platforms` | session |  |

## `letterboxd.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/letterboxd/diary` | `diary` | session |  |

## `library.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/library/seen` | `seen` | session | Réglage `hide_seen` : films vus + séries vues et à jour (dernier épisode diffusé atteint, sinon rien de sorti depuis le dernier visionnage, sinon série terminée). Cache par empreinte de l'état. |
| GET | `/api/library/keys` | `keys` | session | Vue compacte de tout l'état personnel (pour les boutons et badges des cartes). |
| GET | `/api/library/state/{media_type}/{tmdb_id}` | `state` | session |  |
| GET | `/api/library/watchlist` | `watchlist` | session | `seen` = `all`, `seen` ou `unseen` (filtre Vus / Pas vus). `sort` : added, release, title, year, rating, critics, audience, personal (`services/sorting.py`) ; infos de tri stockées dans MediaState (`fill_info`, tâche `watchlist_releases`), `pending_scores`. |
| POST | `/api/library/watchlist` | `add_watchlist` | session |  |
| DELETE | `/api/library/watchlist/{media_type}/{tmdb_id}` | `remove_watchlist` | session |  |
| POST | `/api/library/watched` | `mark_watched` | session |  |
| POST | `/api/library/rating` | `rate` | session |  |
| POST | `/api/library/like` | `like` | session |  |
| POST | `/api/library/dislike` | `dislike` | session |  |
| DELETE | `/api/library/dislike/{media_type}/{tmdb_id}` | `undislike` | session |  |
| GET | `/api/library/disliked` | `disliked` | session |  |
| DELETE | `/api/library/watched/{media_type}/{tmdb_id}` | `unwatch` | session |  |
| DELETE | `/api/library/like/{media_type}/{tmdb_id}` | `unlike` | session |  |
| GET | `/api/library/sync` | `sync_status` | session |  |
| POST | `/api/library/sync` | `sync_now` | session | Lance une synchronisation. max_age (s) : ne rien faire si la dernière date de moins de max_age |
| GET | `/api/library/sync/preview` | `sync_preview` | session | Simulation : ce que la synchronisation bidirectionnelle ajouterait / retirerait sur chaque service. |

## `media.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/media/suggestions` | `get_suggestions` | session |  |
| GET | `/api/media/watchlist-releases` | `watchlist_releases` | session | Réglage `recent_days` (0 = off) : watchlist non vue sortie récemment (film : salles ou VOD dans le pays ; série : dernier épisode). Aussi en tête du carrousel (`highlights`). |
| GET | `/api/media/highlights` | `highlights` | session | Diapositives du carrousel de Découvrir : tendance, cinéma, streaming (Plex + plateformes), pour toi. |
| GET | `/api/media/{media_type}/{tmdb_id}` | `full_detail` | session |  |

## `news.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/news` | `feed` | session |  |
| GET | `/api/news/image` | `image` | session | Image d'un article, relayée et réduite (adresse signée par le serveur, voir services/news.py). |
| GET | `/api/news/catalog` | `catalog` | session |  |
| PUT | `/api/news/sources` | `set_sources` | session | Liste des sources du compte. Une source personnelle n'est gardée que si elle était déjà connue |
| POST | `/api/news/sources/custom` | `add_custom` | session | Ajoute un site (flux RSS ou page), ou une chaîne YouTube, après vérification. |

## `notifications.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/notifications` | `list_notifications` | session |  |
| POST | `/api/notifications/read-all` | `read_all` | session |  |
| POST | `/api/notifications/check` | `check_now` | session | Lance immédiatement la vérification pour ce compte (normalement toutes les 24 h). |
| POST | `/api/notifications/{notification_id}/read` | `mark_read` | session |  |
| DELETE | `/api/notifications/{notification_id}` | `remove` | session |  |

## `plex.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/plex/sections` | `sections` | session |  |
| GET | `/api/plex/library` | `library` | session | `seen` = `all`, `seen` ou `unseen` (filtre Vus / Pas vus). Mêmes `sort` que la watchlist (notes critique / public de Plex). |
| GET | `/api/plex/sections/{section_id}/items` | `section_items` | session |  |
| GET | `/api/plex/search` | `search` | session |  |
| GET | `/api/plex/status/{media_type}/{tmdb_id}` | `status` | session |  |
| GET | `/api/plex/quality/{media_type}/{tmdb_id}` | `quality` | session | file quality from the account's Plex (`services/media_quality.py`) |
| GET | `/api/plex/image` | `image` | session |  |
| POST | `/api/plex/auth/pin` | `auth_pin` | admin | Étape 1 : crée un code. "link" : à saisir sur plex.tv/link. "window" : fenêtre app.plex.tv. |
| POST | `/api/plex/auth/pin/{pin_id}` | `auth_check` | admin | Étape 2 (interrogée en boucle) : une fois connecté, renvoie la liste de tes serveurs. |
| GET | `/api/plex/servers` | `servers` | admin |  |
| POST | `/api/plex/servers/select` | `select_server` | admin |  |
| POST | `/api/plex/auth/logout` | `logout` | admin |  |
| GET | `/api/plex/watch-link/{media_type}/{tmdb_id}` | `watch_link` | session | Lien watch.plex.tv d'un titre (ouvert par l'app Plex sur iPhone / iPad), ou null. |

## `requests.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/requests` | `list_requests` | session |  |
| POST | `/api/requests` | `create_request` | session |  |
| GET | `/api/tmdb/{media_type}/{tmdb_id}/trailer` | `trailer` | session | YouTube key of the title's trailer (`{key}` or null): preview when hovering a poster |
| GET | `/api/plex/theme/{media_type}/{tmdb_id}` | `theme` | session | theme music of a title in the Plex library, relayed (path checked against `THEME_PATH`, audio only, 8 MB max, `sandbox` CSP) |
| POST | `/api/arr/title/tv/{tmdb_id}/rest` | `series_rest` | main admin | after a source chosen for `season`: `download` true = every season monitored (new ones too) + SeriesSearch; false = only this season and seasons with files stay monitored, `monitorNewItems` none |
| GET | `/api/requests/progress` | `requests_progress` | session | live progress of followed requests by title (`movie:603` → stage, percent, eta, episodes, date, server): own requests, all for admins |
| GET | `/api/requests/choices/{media_type}/{tmdb_id}` | `new_request_choices` | admin | same as below, for the admin's own request from a title page |
| GET | `/api/requests/{request_id}/accept` | `accept_options` | admin | destination, categories (suggested one), quality profiles |
| POST | `/api/requests/{request_id}/send` | `send_request` | admin | accepts (optional `category`, `quality_profile`): Radarr / Sonarr, else Seerr |
| POST | `/api/requests/{request_id}/cancel` | `cancel_request` | session | cancel by clicking again: a member their own pending one; an admin any open one (member notified). Sent to Radarr / Sonarr + main admin: its queued downloads are removed from the client, then the title is removed if it has no file yet, else kept unmonitored (files untouched); returns `arr`: absent / kept / removed |
| PATCH | `/api/requests/{request_id}` | `update_request` | session |  |
| DELETE | `/api/requests/{request_id}` | `delete_request` | session |  |

## `arr.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/arr/{kind}/options` | `options` | server admin | Radarr / Sonarr root folders and quality profiles |
| GET | `/api/arr/{kind}/night` | `night_journal` | server admin | night search for missing titles: `running` (start of the current pass) and `log` (last passes: night, candidates, searched, grabbed, stop, items) |
| GET | `/api/arr/{kind}/night/preview` | `night_preview` | server admin | what the next night would search, in order (`count`, `max`, `items`: label, missing, last, since); nothing is started |
| GET | `/api/arr/title/{media_type}/{tmdb_id}` | `title_quality` | server admin | title in Radarr / Sonarr: current profile, root folder and matching `category`, files or seasons, `categories`, offered profiles (absent: suggested category) |
| POST | `/api/arr/title/{media_type}/{tmdb_id}/quality` | `change_quality` | server admin | new profile (+ optional `category`: moves to its folder with `moveFiles`, relabels sent requests) + search; `replace` deletes current files (chosen seasons) first, before any move; `search=false` (from the source choice): no automatic search, the admin picks the source and Radarr / Sonarr replace the file on import |
| POST | `/api/arr/title/{media_type}/{tmdb_id}/add` | `add_title` | server admin | add without automatic search (`category`, `quality_profile`, `title`/`year`/`poster`), for interactive search; records the request as sent (a member's pending one is accepted and the member notified); returns `state` (added / listed / available) and `request_id`; a new series waits up to 10 s for Sonarr's episodes |
| POST | `/api/arr/title/{media_type}/{tmdb_id}/search` | `auto_search` | server admin | no source chosen: Radarr / Sonarr search and download by themselves (MoviesSearch / SeriesSearch) |
| POST | `/api/arr/title/{media_type}/{tmdb_id}/undo` | `undo_add` | server admin | no source chosen, add cancelled (`request_id`, `remove` = the title was just added): withdrawn from Radarr / Sonarr; the admin's request is deleted, a member's goes back to pending |
| GET | `/api/arr/title/tv/{tmdb_id}/episodes?season=` | `episodes` | server admin | Sonarr episodes of a season (id, number, title, has_file) |
| GET | `/api/arr/title/{media_type}/{tmdb_id}/releases?season=&episode=` | `releases` | server admin | interactive search (`/release`, up to 150 s): sources in Radarr / Sonarr order, `recommended` = first approved; rejection reasons become French templates + params (`services/arr_reasons.py`), translated client-side |
| GET | `/api/arr/title/{media_type}/{tmdb_id}/files?season=&episode=` | `files` | server admin | files already downloaded (movie, season or episode: name, quality, size, video, audio, languages, format score), to compare with sources |
| POST | `/api/arr/title/{media_type}/{tmdb_id}/grab` | `grab` | server admin | download a source (`guid`, `indexer_id`), even a rejected one; 410 when Radarr / Sonarr's 30-min cache expired |

## `search.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/search` | `global_search` | session |  |

## `seerr.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/seerr/status/{media_type}/{tmdb_id}` | `status` | session |  |

## `swipe.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/swipe/queue` | `queue` | session |  |
| POST | `/api/swipe` | `swipe` | session |  |
| POST | `/api/swipe/undo` | `undo` | session | Annule le dernier swipe (localement ; retire aussi de la watchlist Trakt si besoin). |
| GET | `/api/swipe/stats` | `stats` | session |  |
| DELETE | `/api/swipe/history` | `reset` | session |  |

## `tmdb.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/tmdb/trending` | `trending` | session |  |
| GET | `/api/tmdb/search` | `search` | session |  |
| GET | `/api/tmdb/upcoming` | `upcoming` | session | kind : "cinema" (sorties en salles), "streaming" (sorties numériques + séries) ou "all". |
| GET | `/api/tmdb/on_the_air` | `on_the_air` | session |  |
| GET | `/api/tmdb/genres` | `genres` | session |  |
| GET | `/api/tmdb/collection/{collection_id}` | `collection` | session |  |
| GET | `/api/tmdb/tv/{tv_id}/season/{season_number}` | `season` | session |  |
| GET | `/api/tmdb/{media_type}/{tmdb_id}` | `detail` | session | Fiche TMDB seule. La fiche complète agrégée est sur /api/media/{type}/{id}. |
| GET | `/api/tmdb/{media_type}/{tmdb_id}/providers` | `providers` | session |  |
| GET | `/api/tmdb/{media_type}/{tmdb_id}/similar` | `similar` | session |  |

## `tonight.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/tonight` | `tonight` | session |  |

## `trakt.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/trakt/oauth/info` | `oauth_info` | session |  |
| POST | `/api/trakt/device/start` | `device_start` | session |  |
| POST | `/api/trakt/device/poll` | `device_poll` | session |  |
| GET | `/api/trakt/oauth/start` | `oauth_start` | session |  |
| GET | `/api/trakt/oauth/callback` | `oauth_callback` | session |  |
| POST | `/api/trakt/disconnect` | `disconnect` | session |  |
| GET | `/api/trakt/watchlist` | `watchlist` | session |  |
| GET | `/api/trakt/history` | `history` | session |  |
| GET | `/api/trakt/ratings` | `ratings` | session |  |
| GET | `/api/trakt/recommendations` | `recommendations` | session |  |

## `user.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/settings` | `get_settings` | session |  |
| PUT | `/api/settings` | `update_settings` | session |  |
| GET | `/api/settings/status` | `connection_status` | session |  |
| POST | `/api/settings/test/{service}` | `test_connection` | session |  |
| GET | `/api/meta/countries` | `countries` | session |  |
| GET | `/api/meta/providers` | `providers_catalog` | session | Plateformes disponibles dans le pays configuré (films + séries), triées par popularité. |
| GET | `/api/stats/activity` | `stats_activity` | session | Statistiques détaillées. period : day / week / month / year ; offset : fenêtres vers le passé ; |
| GET | `/api/stats/events` | `stats_events` | session |  |
| POST | `/api/stats/import` | `stats_import` | session |  |
| GET | `/api/stats` | `stats` | session |  |

## `push.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| GET | `/api/push/config` | `config` | session | Clé publique VAPID + nombre d'appareils abonnés du compte. |
| POST | `/api/push/subscribe` | `subscribe` | session | `{endpoint, keys{p256dh, auth}}`. Services push en liste blanche (`push.PUSH_HOSTS`, https). Un endpoint n'appartient qu'à un compte (repris s'il était à un autre). 10 appareils max. |
| POST | `/api/push/unsubscribe` | `unsubscribe` | session | `{endpoint}`. Appelé aussi à la déconnexion. |
| POST | `/api/push/test` | `test` | session | Notification d'essai sur cet appareil. |

## `jellyfin.py`

| Method | Path | Handler | Access | Notes |
|---|---|---|---|---|
| POST | `/api/jellyfin/server` | `connect_server` | admin | `{url, public_url?, api_key}` ; vérifie `/System/Info/Public` + `/Users` (clé d'admin), enregistre nom / id / type (jellyfin\|emby). |
| DELETE | `/api/jellyfin/server` | `disconnect_server` | admin | |
| GET | `/api/jellyfin/users` | `server_users` | admin | Comptes du serveur + compte SynCiné relié. |
| POST | `/api/jellyfin/link` | `link_account` | session | `{username, password}` vérifiés par le serveur ; un compte Jellyfin = un seul compte SynCiné. |
| DELETE | `/api/jellyfin/link` | `unlink_account` | session | |
| GET | `/api/jellyfin/image/{item_id}` | `image` | session | Image relayée (`kind` = Primary \| Backdrop). |

Aussi : `POST /api/auth/jellyfin` (connexion avec un compte autorisé), `POST /api/admin/jellyfin/accounts` (autoriser un compte du serveur).

| POST | `/api/auth/jellyfin/quickconnect` | `jellyfin_quick_connect_start` | public (server mode) | Quick Connect : nouvelle demande, renvoie `{id, code}` (le secret reste côté serveur). `GET` : `{enabled}`. `POST …/{id}` : `{status: pending}` ou connexion (session ou ticket 2FA). |
| POST | `/api/jellyfin/link/quickconnect` | `link_quick_connect_start` | user | Relier son compte par Quick Connect (`current_password` ou connexion récente) ; `POST …/{id}` : `pending` ou `linked`. |
| GET | `/api/admin/watchlists` | `family_watchlists` | admin (server mode) | Watchlists partagées (`UserSettings.share_watchlist`, choix du compte) : seulement les titres hors de portée du compte (ni sur ses plateformes, ni dans la bibliothèque à laquelle il a accès), sans état personnel ; `shared` = voulus par plusieurs. |
| GET | `/api/media/tv/{tmdb_id}/airing` | `tv_airing` | user | Prochaine diffusion : épisode, date TMDB, heure exacte UTC (TVmaze, rapprochée de l'épisode TMDB), plateformes de l'utilisateur, diffuseur, lien de crédit TVmaze. |
| POST | `/api/media/suggestions/feedback` | `suggestion_feedback` | user | « Plus / moins comme ça » sur une suggestion (`value` 1, -1, ou 0 pour retirer) ; `GET /api/media/suggestions?available=true` : seulement ce que l'utilisateur peut regarder. |
| GET | `/api/tonight` (ajouts) | `tonight` | user | `tz_offset_min` (fuseau de l'appareil) ; section `finish` (séries presque finies, `remaining`) ; `habit` = `{prefer: tv|movie, share_tv, evenings, weekday}` ou `null`. |
| GET | `/api/media/family` | `family_row` | user | « La famille a aimé » (comptes qui partagent leurs goûts, comme l'appelant). `GET /api/media/family/partners` : `{sharing, results: [{id, name}]}`. `members=` (ids, virgules) : seulement ces membres. `GET /api/tonight?with_users=2,3` (ancien : `with_user=`) : soirée à plusieurs (sections `together_watchlist`, `together`, `together_with` = noms), 404 si l'un ne partage pas ; avec une envie à thème ou `kids`, `suggestions` = titres du thème vus par aucun membre. `kids=true` : âge du plus jeune enfant du foyer (`UserSettings.family_kids` : `petits`/`enfants`/`ados`) et titres familiaux ; réponse `kids`. |
