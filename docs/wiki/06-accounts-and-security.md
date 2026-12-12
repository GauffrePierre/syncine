# Accounts and security

SynCiné holds tokens for several personal accounts, so security is built into the core rather than bolted on. This page explains the two editions, how the first admin is created, how sessions, passwords and login throttling work, the Plex sign-in flow, admin vs member permissions, and the HTTP-level protections (same-origin check, CSP, HTTPS redirect, HSTS). It also covers SSRF-safe fetching and the signed image relay. To report a vulnerability, follow [SECURITY.md](../../SECURITY.md).

## Editions

`CINESYNC_MODE` (`config.cinesync_mode`) selects the edition.

| | `server` (default) | `personal` |
|---|---|---|
| Who | An admin and family accounts | One person |
| Sign-in | Always required | None, unless the owner sets a password in Profile |
| How `session_user()` resolves | From the session cookie | Returns user 1 directly if it has no password, else like `server` |
| Multi-account endpoints | Available | `require_server_mode` answers 409 (setup, Plex sign-in, creating accounts, allowing Plex accounts) |

The personal edition must stay on a trusted network (LAN, Tailscale).

## First start: the setup code

On startup, `database.init_db()` checks `setup_required()`: true in `server` mode when no active admin has a password or a linked Plex account. It then generates a code such as `ABCD-1234-EF56` (`secrets.token_hex`), keeps it in `database.setup_code` and logs it. `POST /api/auth/setup` (`routers/auth.py`) compares it with `hmac.compare_digest`, is rate limited, and turns account 1 into the admin with the chosen username and password. The code is cleared once used.

## Passwords

In `services/auth.py`:

- **scrypt** from `hashlib` (`n=2**14, r=8, p=1`, 16-byte random salt, 32-byte key), stored as `scrypt$n$r$p$salt$hash` (base64).
- Verification with `hmac.compare_digest`. For unknown usernames, `check_password` still hashes against a dummy hash, so response time does not reveal whether an account exists.
- 8 to 256 characters (`validate_password`). Usernames are lowercased, 2 to 40 characters from letters, digits and `._-` (`normalize_username`).
- Accounts created by the admin get a **temporary password** (`must_change_password=True`). `require_ready` blocks every API router with 403 until it is changed; `auth.router` stays reachable so the user can do it.
- Changing a password closes the account's other sessions (`close_all_sessions`).

## Sessions and cookies

| Aspect | Implementation |
|---|---|
| Token | `secrets.token_urlsafe(32)`, sent once in the cookie |
| Storage | Only its SHA-256 digest, as `auth_sessions.token_hash` |
| Cookie | `cinesync_session`, `HttpOnly`, `SameSite=Lax`, `path=/` |
| `Secure` flag | Set when `PUBLIC_URL` starts with `https://`, or the request arrived over HTTPS (`X-Forwarded-Proto`) |
| Lifetime | 30 days, sliding: extended on use, at most one DB write per hour |
| Logout | Deletes the session row and the cookie |

Deactivating a user or resetting their password from the admin area also closes their sessions.

## Two-factor authentication (TOTP)

Optional, per account, in **Profile → My account**. `services/totp.py` implements RFC 6238 (HMAC-SHA1, 6 digits, 30 s) without a dependency; the QR code is drawn server-side by `segno`, so the secret never goes to a third-party service.

- **Setup**: `POST /api/auth/2fa/setup` stores a *pending* secret (`totp_pending`) and returns it with the `otpauth://` URI and an SVG QR code. `POST /api/auth/2fa/enable` with a valid first code moves it to `totp_secret`, returns 10 recovery codes (shown once, stored as SHA-256 in `recovery_codes`) and closes the account's other sessions.
- **Sign-in**: when `totp_secret` is set, a correct password (or an authorized Plex sign-in) opens **no session**. It returns `{two_factor_required, ticket}`; the ticket lives in memory for 5 minutes and allows 5 wrong codes. `POST /api/auth/login/2fa` with the ticket and a code opens the session.
- **Codes**: ±1 period of clock drift is accepted. The last accepted counter is stored (`totp_last_counter`), so a code cannot be replayed. A recovery code is consumed when used. Wrong codes count in the rate limiter (key `2fa:{user_id}`).
- **Lockout**: wrong codes in a row are counted on the account in the database (`totp_failures`), not only per address. From 10, the second factor is locked 1 minute, then 2, 4… (24 hours at most), and the owner gets a notification. Codes are accepted with a conditional `UPDATE` (counter or recovery-code list unchanged), so two simultaneous requests with the same code cannot both succeed.
- **Setup** requires the current password (or, for a Plex-only account, a session opened less than 10 minutes ago), and is refused while 2FA is active: replacing the secret goes through disabling it with a code. Adding a first password to a Plex-only account also needs a recent sign-in.
- **Disable / new recovery codes**: require a current code or a recovery code. Removing the password in the personal edition also clears 2FA (open access has nothing left to protect).
- **Lost phone**: an admin resets it with `PATCH /api/admin/users/{id}` `{reset_two_factor: true}` (**⋯ → Reset two-factor authentication**). Not for their own account: password and 2FA changes on oneself go through Profile, where the current password or a code is required. The secret and the codes are never returned by any endpoint.

## Push notifications

`services/push.py` implements Web Push without a third-party service: VAPID key pair in `data/vapid.pem` (mode 600, created on first use), payload encrypted for each device (`http-ece`, aes128gcm, RFC 8291), ES256 VAPID token signed with `cryptography` (RFC 8292). Every committed `Notification` is also pushed: session events collect new rows (`after_flush`) and hand them to a single worker thread after commit, so requests and jobs never wait. The text is rendered in the recipient's interface language (`services/messages.py`).

Subscription endpoints come from the browser, so they are treated as untrusted URLs: only `https` endpoints on known push services (`fcm.googleapis.com`, `push.services.mozilla.com`, `push.apple.com`, `notify.windows.com`) are accepted. An endpoint belongs to one account at a time (subscribing moves it), at most 10 devices per account, and logging out unsubscribes the device. 404/410 answers from the push service delete the subscription. If `vapid.pem` is lost (new data folder), devices simply need to turn notifications on again.

## Login rate limiting

`RateLimiter` counts **failures** in a 15-minute sliding window, per key type:

| Key | Limit | Catches |
|---|---|---|
| `pair:{ip}\|{username}` | 8 | Someone mistyping or guessing one account from one address |
| `ip:{ip}` | 30 | One address trying many usernames |
| `user:{username}` | 50 | One account targeted from many addresses (high, so an attacker cannot easily lock someone out) |
| `all:` | 300 | Global ceiling against distributed attacks |

`guard_attempts(request, subject, trusted)` raises 429 when any key is over its limit. The subject is prefixed by its use (`login:alice`, `2fa:3`, `setup`), so an invented username cannot drain another counter. A success resets the `pair` and `user` keys but never `ip` or `all`. Memory is bounded (`MAX_KEYS = 10_000`). Creating a Plex sign-in PIN counts against `pin:{ip}` (20 per 15 minutes).

**Known devices.** After a full sign-in, the device gets a signed cookie `cinesync_device` (account id + nonce, HMAC with `secret.key`, one year, path `/api/auth`). It grants no access. It only exempts that device from the `ip` and `all` caps for its own account, so a distributed attack that fills the global cap cannot lock out existing users. Per-account caps (`pair`, `user`) still apply.

The client address is `request.client.host`. uvicorn runs with `--proxy-headers` and only honours `X-Forwarded-For` from addresses in **`FORWARDED_ALLOW_IPS`** (image default `127.0.0.1,172.16.0.0/12`: the container itself and Docker networks). A client therefore cannot spoof its address to escape the limiter. If your proxy lives elsewhere, add its address.

## Signing in with Plex

Members can sign in with a Plex account that the admin has allowed (`routers/admin.py: allow_plex_account`, which lists the server's shared users via `plex_auth.server_users`).

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as SynCiné /api/auth
  participant P as plex.tv

  B->>A: POST /plex/pin (mode link or window)
  A->>P: create PIN (client id = shared plex_client_id)
  A-->>B: PIN id, code, link or auth URL + cookie cinesync_plex_pin (nonce)
  Note over A: _pending_pins[pin id] = (nonce, expiry)
  B->>P: user enters the code on plex.tv/link (or signs in in a window)
  loop polling
    B->>A: POST /plex/pin/{id} (with nonce cookie)
    A->>A: nonce matches this browser?
    A->>P: check PIN → account token?
  end
  A->>P: account_info(token), server_access(token, machine id)
  A->>A: find active User with this plex_user_id
  A->>A: store member's plex.tv token and own server token
  A-->>B: session cookie + /auth/me payload
```

- The **PIN is bound to the browser** that created it by a random nonce in an `HttpOnly` cookie scoped to `/api/auth`. A PIN id stolen or planted from elsewhere is rejected (410).
- If the Plex account is not linked to an active user, the attempt counts as a failure and returns 403.
- The admin's own server linking uses a separate flow in `routers/plex.py` (`/api/plex/auth/pin`). Its PINs are remembered per admin (`_server_pins`), and the check is a `POST`, so the same-origin check applies. This prevents a trap link from attaching someone else's Plex account to the family server.

## Signing in with Jellyfin / Emby

- **Linking is not signing in.** A user links their Jellyfin account (`POST /api/jellyfin/link`) to get their library and watched titles; that requires their SynCiné password (or a sign-in less than 10 minutes old for accounts without one, `auth.confirm_identity`) and creates a security notification. Signing in to SynCiné with that account (`POST /api/auth/jellyfin`) also needs `User.jellyfin_login`, granted only by an admin (allowing the account in Admin → Accounts, or the per-account checkbox) and cleared on unlink.
- **The server is only asked for allowed accounts.** `/auth/jellyfin` first looks up an active account with `jellyfin_login` whose stored Jellyfin username matches (case-insensitive); otherwise it answers 401 without contacting Jellyfin, so SynCiné cannot be used to test passwords of other server accounts. Every failure gives the same 401; the Jellyfin user id returned must match the linked one. Empty passwords are refused.
- **No lockout through SynCiné.** Jellyfin disables an account after a few failed logins (3 by default) and only resets the counter on success, so each targeted Jellyfin username gets at most 2 failures per 24 hours through SynCiné (`jellyfin_limiter`, key `jf:<username>`), for sign-in and linking alike. Sign-in and linking also have their own `login_limiter` subjects (`jflogin:`, `jflink:`), and known devices are exempt from the per-address and global caps.
- **Quick Connect (Jellyfin 10.8+).** When the server has it enabled (`GET /QuickConnect/Enabled`, cached 5 min), sign-in and linking use it and the password endpoints answer 409: the Jellyfin password is never typed into SynCiné. `POST /api/auth/jellyfin/quickconnect` (or `/api/jellyfin/link/quickconnect`, after `confirm_identity`) starts a request on the server; the secret stays in memory in SynCiné (`services/quick_connect.py`: 10 minutes, single use, 500 at most, 5 per address) and the browser only gets an opaque id and the 6-digit code. The browser polls `…/{id}` every 2 s; once the user approves the code in Jellyfin, SynCiné exchanges the secret for a token (`AuthenticateWithQuickConnect`). Sign-in then needs an active account with `jellyfin_login` for that Jellyfin user id, otherwise the new token is revoked at once; a link request can only be completed by the account that started it. Each successful sign-in or link revokes the previous token of the account.
- **Tokens.** Each account gets its own `DeviceId`; unlinking revokes the token on the server (`/Sessions/Logout`); disconnecting the server, or linking a different one, clears every linked account and sign-in permission. Jellyfin requests never follow redirects (keys and passwords stay on the configured host), and the image relay only passes JPEG, PNG, WebP or GIF up to 8 MB, served with `Content-Security-Policy: sandbox`.

## Admin vs member

| Guard | Where | Effect |
|---|---|---|
| `require_ready` | All routers except `auth` (in `main.py`) | Signed in and temporary password changed |
| `require_admin` | `admin.router`, admin routes in `plex.py` | 403 for members |
| `ADMIN_FIELDS` | `routers/user.py: update_settings` | Members get 403 when trying to set server settings (`GLOBAL_FIELDS` + `plex_token`) |
| `SettingsOut.from_model(admin=…)` | `schemas/settings.py` | Members do not see `plex_url` or `seerr_url`, and see secrets only as "set / not set" |
| `test_connection` | `routers/user.py` | Members get no `details` for server services |
| `visible()` | `routers/requests.py` | Members see only the status of other people's requests, not their note or name |
| `Ctx.plex` / `plex_or_mock` | `services/context.py` | A member without their own Plex token has no Plex access at all: no library (not even demo data), no badges or "Play on Plex" links, no server name in the status |
| `can_request()` | `routers/requests.py` | Add requests (which add titles to the Plex server) are limited to admins and Plex-linked accounts |

`update_user` and `delete_user` also protect the last admin and account 1, which holds the server settings.

## HTTP protections in `main.py`

- **Same-origin check (CSRF)** — middleware `same_origin_only`: for `POST`, `PUT`, `PATCH`, `DELETE` on `/api/`, if an `Origin` header is present it must equal the request's own `scheme://host[:port]`, an origin from `CORS_ORIGINS`, or the origin of `PUBLIC_URL`. Otherwise 403. This comes on top of `SameSite=Lax` cookies. Scheme, host **and port** must match, since other apps on the same machine often share its host name.
- **Security headers** on every response: a strict `Content-Security-Policy` (`default-src 'self'`, `script-src 'self'` with no inline scripts, images from `https:`, YouTube trailers from `youtube-nocookie.com` only, `frame-ancestors 'none'`…), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, a restrictive `Permissions-Policy` and `Cross-Origin-Opener-Policy: same-origin`.
- **HTTPS redirect** — middleware `https_only_on_public_domain`: when `PUBLIC_URL` is `https://…` and a request for that host arrives over plain HTTP, it answers `308` to the HTTPS URL, whatever the proxy does. It is skipped when the proxy announces `X-Forwarded-Proto: https`, so an untrusted proxy can't cause a redirect loop.
- **HSTS** — only when `HSTS_SECONDS > 0`, `PUBLIC_URL` is HTTPS, and the request's host is the `PUBLIC_URL` host. Sending HSTS on a shared address (an IP, a Tailscale machine name) would force HTTPS on every other service of that machine.
- API docs are off unless `API_DOCS=true`.

## SSRF-safe fetching

Users can add their own news sources, so the server fetches URLs it did not choose. `services/safe_fetch.py`:

- accepts only `http`/`https` URLs without credentials;
- resolves the host and refuses it unless **every** address is public (`is_global`, not multicast, IPv4-mapped IPv6 unwrapped);
- follows redirects manually (at most 4) and re-checks each hop;
- caps the body at 3 MB.

Catalogue sources (fixed, trusted URLs in `services/news.py: CATALOG`) use the normal client; custom sources and article images always go through `safe_fetch`.

## Signed image relay

Article images are served through `GET /api/news/image?u=<url>&s=<signature>`:

- `services/news.py: proxied(url)` signs the URL with HMAC-SHA256 using the server secret (`services/secret.py`: `data/secret.key`, created with mode `0600`). Only URLs that came out of a feed are signed.
- The route rejects bad signatures with 403, so it cannot be used as an open proxy.
- The image is fetched with `safe_fetch`, decoded with Pillow (size-capped), resized to 640 px WebP and cached on disk in `data/cache/news-images` (pruned above 300 MB). Visitors' addresses are not exposed to the news sites. Every 30 minutes the scheduler job `news_warm` (`news.warm`) re-reads each active account's feeds and fetches the images of the first 60 articles one at a time (an image shared by several accounts once per pass), so the page rarely waits for a news site.

Plex artwork is relayed the same way through `GET /api/plex/image` so the Plex token never reaches the browser (paths must start with `/library/`). Theme music too, through `GET /api/plex/theme/{type}/{id}`: the path comes from the library index and must match `/library/metadata/<n>/theme/<n>`, only an `audio/*` answer of 8 MB at most is relayed, with a `sandbox` CSP.

## Secrets never reach the browser

- Radarr / Sonarr (settings, categories, night search, a title's quality and folder, source choice and grab, undo, automatic search) are main-admin only (`require_server_admin`); their settings, status and health are never shown to members. A member may cancel only their own pending request (`POST /requests/{id}/cancel`).
- `SECRET_FIELDS` (`tmdb_api_key`, `plex_token`, `trakt_client_secret`, `seerr_api_key`, `youtube_api_key`, `jellyfin_api_key`, `radarr_api_key`, `sonarr_api_key`) are returned only as a masked preview (`••••` + last 4 characters) to admins, and as `••••` or `null` to members.
- When the masked value comes back unchanged in `PUT /api/settings`, it is ignored, so saving a form never overwrites a key.
- OAuth tokens (Trakt, plex.tv) are never serialised at all.
- On disk, the entrypoint makes the data folder `700` and its files `600`, owned by `PUID:PGID`, and the server runs without root. Back up `cinesync.db` like a secret.
- The shipped `docker-compose.yml` and Unraid template run the container read-only, with `no-new-privileges` and all capabilities dropped but those the entrypoint needs; the server process itself has none (see [Release and deploy](11-release-and-deploy.md#docker-compose)).

## See also

- [SECURITY.md](../../SECURITY.md) for private vulnerability reports
- [Data model](05-data-model.md) for per-user scoping
- [Integrations](08-integrations.md)
- [Release and deploy](11-release-and-deploy.md) for reverse proxy settings
- [Testing](10-testing.md): `backend/tests/test_accounts.py` covers most of this page
