<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/syncine-dark.png" />
    <img src="docs/logo/syncine-light.png" width="200" alt="SynCiné" />
  </picture>
</h1>

<p align="center">
  <b>The film lover's companion, self-hosted.</b><br />
  Streaming, cinemas, watchlist and recommendations, all in one app.
</p>

<p align="center">
  <a href="README.md">Français</a> · <b>English</b>
</p>

<p align="center">
  <img src="docs/screenshots/desktop-discover.webp" alt="SynCiné Discover page" width="900" />
</p>

---

Discover, track and find all your films and series, **whatever streaming service they are on**, and never miss what's showing **at the cinemas in your town**.

SynCiné brings **Trakt**, **TMDB** and **JustWatch** streaming availability together and keeps them in sync, in a single interface with **recommendations made for you**. Optional extras: your **Letterboxd** diary, your **Plex**, **Jellyfin** or **Emby** library, and add requests downloaded by **Radarr** and **Sonarr** (or passed on to **Seerr**).

Two editions: **personal**, just for you, or **server**, with an administrator and **family accounts**. Once online, SynCiné installs as an **app** on phones, tablets and computers (PWA), in French, English, Italian, German or Spanish.

## Support SynCiné

SynCiné is free, open source and ad-free. If you enjoy it, you can buy **the developer a coffee… and some kibble for Claude, the developer's cat** 🐱☕

<a href="https://ko-fi.com/pierre_et_chat"><img src="https://ko-fi.com/img/githubbutton_sm.svg" alt="Support SynCiné on Ko-fi" height="36" /></a>

## Contents

- [Preview](#preview)
- [Features](#features)
- [Data sources](#data-sources)
- [Installation](#installation)
- [Getting started](#getting-started)
- [HTTPS access and mobile app](#https-access-and-mobile-app)
- [Updates and backups](#updates-and-backups)
- [Settings](#settings)
- [Security](#security)
- [Development](#development)
- [Contributors](#contributors)
- [Credits and license](#credits-and-license)

## Preview

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/desktop-detail.webp" alt="Title page" /><br /><sub><b>Title page</b>: where to watch, ratings, trailer, cast, seasons.</sub></td>
    <td width="50%"><img src="docs/screenshots/desktop-cinema.webp" alt="Cinema showtimes" /><br /><sub><b>Your cinemas</b>: today's and this week's showtimes, original or dubbed.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/desktop-watchlist.webp" alt="Watchlist" /><br /><sub><b>Watchlist</b>: one list, kept in sync across Trakt, Plex and Letterboxd.</sub></td>
    <td><img src="docs/screenshots/desktop-tonight.webp" alt="Tonight" /><br /><sub><b>Tonight</b>: only what you can start right now.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/desktop-stats.webp" alt="Statistics" /><br /><sub><b>Statistics</b>: per day, week, month or year.</sub></td>
    <td><img src="docs/screenshots/desktop-admin-plex.webp" alt="Admin area" /><br /><sub><b>Admin area</b> (server edition): Plex streams, accounts, requests.</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/mobile-discover.webp" alt="Discover on a phone" width="200" />
  &nbsp;
  <img src="docs/screenshots/mobile-detail.webp" alt="Title page on a phone" width="200" />
  &nbsp;
  <img src="docs/screenshots/mobile-swipe.webp" alt="Swipe mode" width="200" />
  &nbsp;
  <img src="docs/screenshots/mobile-onboarding.webp" alt="First-run assistant" width="200" />
</p>

<p align="center"><sub>Screenshots come from a demo account. The interface is shown in French; it is also available in English, Italian, German and Spanish.</sub></p>

## Features

**Recommendations that know you**

This is the heart of SynCiné: suggestions built from **everything you've watched**, whatever the service, and meant to be watched tonight rather than left in a list.

- **All your history counts**: ratings (down to half stars), favourites, watchlist, titles watched on Trakt, Plex, Jellyfin, Emby or Letterboxd, swipe-mode choices. What you loved recently weighs more than what you watched five years ago; what you rated low or dismissed pushes similar titles down.
- **Your taste profile**: genres, directors, series creators and actors who keep showing up in your favourites bring their other titles forward ("Directed by Denis Villeneuve, whom you like").
- **Every suggestion says why**: "Because you liked Dune", "With Florence Pugh, often in your favourites"…
- **"More like this / Less like this"** on every card: the list adjusts at once, and your choices shape the next ones.
- **Variety**: never a whole list drawn from one film, one title per franchise, films and series mixed, and references that change every day. A title suggested several times without catching your interest makes way for others.
- **Available first, without losing discovery**: what you can start on your services or in your library comes first, but at least a third of the list stays discovery. Obscure or poorly rated titles are left out.
- **Tonight** learns your habits (a series on Tuesdays, a film on Saturdays), offers to **finish** series you've almost completed and to **resume** what you've started.
- **For the family** (server edition, if each person wants to): "The family loved", the favourites of relatives whose tastes are close to yours, and a **group evening**: pick who's watching and SynCiné looks for what everyone will like and nobody has seen. **With the kids**, it keeps only titles for their age.

**Discover**
- Trending titles, what's new on your services, films in cinemas, and your **personalised suggestions** (see above), with a "Only what I can watch" filter.
- Daily charts per streaming service; "Like / Not interested / Watched" right on the posters.
- **Recent releases from your watchlist** highlighted for the period you choose (film out in cinemas or on streaming, new season, new episode).
- **Seen / Not seen** filter on every tab, and an option to stop suggesting what you've already seen (a series with new episodes is still suggested).
- **Swipe mode** to sort dozens of titles quickly: seen it, want to see it, not interested.
- **Tonight**: a selection limited to what you can watch right now, filtered by length and mood (18 moods, including *Hidden gems* and *Classics*), with a “Finish up” row (series you started and almost finished), a “Watch again” row, and your habits for the day (a series on weekdays, a film at the weekend…).

**At the cinema**
- Showtimes at **your usual cinemas** (France, Germany, Spain, Turkey, Mexico), with a "films only" filter (no operas or concerts).
- Cinema and streaming releases in your country, as a grid or a calendar.
- For an announced film: its cinema release date in your country and its first streaming release worldwide.
- Still in cinemas? SynCiné tells you, and can request it for the day it comes out digitally.

**Film News**
- The latest reviews, news and videos from your favourite sources in one feed: IndieWire, Variety, Letterboxd Journal, Little White Lies, Écran Large, AlloCiné…
- Add any website or YouTube channel by pasting its address. Articles open on the original site, where your account or subscription still works.

**Where to watch**
- For every title, the services it's on in your country: subscription, rent, buy. Your own subscriptions come first.
- A "Watch on…" button that opens the right page, and the app itself on phones where possible.
- Audience rating (TMDB) and, with a Plex account linked, IMDb and Rotten Tomatoes; trailer, cast, collection.
- **Video clips, like on Plex**: rest the mouse on a poster to see its trailer (▶ on phones and tablets). At the top of a title page, the **theme music** of a series in your Plex library plays on arrival, then the trailer takes over when you hover. Sound and autoplay are set in Profile → Preferences.
- **In your language**: synopsis and trailer in your language when they exist, an **original / translated** button for the synopsis, and the original-version trailer next to it.

**Track**
- **Watchlist, watched titles, ratings and favourites** gathered from Trakt, Plex and Letterboxd, and synced both ways (with a preview and safeguards).
- Series tracking season by season, episode by episode, with the **next episode** of a running series: day and time in your local time, and which of your services it comes out on.
- Sort by release date, date added, overall rating, critics score, audience score, year or your own rating.
- **Notifications**, under the bell and as push notifications on your phone or computer: a watchlist title lands on one of your services, a new episode of a show you follow is out, a service stops responding. You choose when to be told (as soon as it airs, when it's on your services, or when it lands on your Plex, Jellyfin or Emby server) and for which episodes (each one, the first or last of the season, or the full season).
- Detailed **statistics** of your history: hours, films, episodes, genres, days and times you watch.

**For the family (server edition)**
- One administrator and an account for each member: everyone has their own watchlist, ratings, history and services.
- Sign in with a password, or with a Plex or Jellyfin / Emby account the administrator has allowed (with Jellyfin, through a **Quick Connect** code, without typing the Jellyfin password).
- **Add requests**: a member requests a title missing from the library; the administrator is notified and accepts or declines it (see *Your library* below). Some members can be accepted without approval.
- **Family** (if each person wants to): “The family loved” in Discover, filterable by member, and a **group evening** in Tonight: pick who's watching (your common watchlists, then what you'd all like).
- **With the kids**: set the ages of the household's children in Preferences (3-6, 7-10, 11-14); “With the kids” in Tonight keeps only titles for their age.
- **Shared watchlists** (if each person wants to): the administrator sees what the family wants to watch but can't find on their services or in the library.
- **Server dashboard** (Plex, Jellyfin or Emby, or several at once): what's playing (bandwidth, transcoding), libraries and scans, statistics.

**Your library**
- **File quality**: the page of a title in your Plex library shows, in its first lines, its resolution (4K, 1080p…), HDR or Dolby Vision, codec, audio (format, channels, Atmos), audio and subtitle languages, and size. Movies show each version; series episodes are grouped by quality, with their seasons.
- **Radarr and Sonarr**: an accepted request goes straight to Radarr (movies) or Sonarr (series), which find and download the title. Nothing is downloaded before the administrator agrees.
- **Categories**: movies, shows, documentaries, concerts; series, cartoons, anime… each with its folder and default quality. SynCiné suggests the right category from the title's genre (documentary, concert film, stand-up, Japanese animation…).
- **Request in one click**: the administrator requests a title from its page or from an icon on posters, without leaving the list. They pick the category and quality, then **Send** (Radarr / Sonarr search by themselves) or **Accept and search for sources** to pick the source themselves. Same window to accept a member's request.
- **Cancel a request**: clicking an open request again cancels it (a member, their own while it is pending). Downloads in progress are stopped; the title is removed from Radarr / Sonarr if it has no file yet, otherwise the files are kept and nothing else is downloaded.
- **Choose the source (interactive search)**: from the title page, the sources the indexers found for a movie, a season or an episode, next to what is already downloaded, with the one Radarr / Sonarr recommend at the top. Sort by quality, size, age or seeders, 1080p / 2160p filter; rejected sources stay visible with their translated reason and can be forced. No source chosen after adding a title: **Cancel the request** or **Leave it to automatic search**.
- **Quality and folder**: change a title's quality or category, even right after its request. Another category moves the files already downloaded; another quality starts a new download, replacing the files if you wish (every season or only some). From the source choice, the list is searched again with the new quality and you pick the version, which replaces the old one on import.
- **Night search for missing titles**: Radarr and Sonarr only search a title when it is added, then only through their RSS feed; a release out before the expected date, or a missed episode, is never looked at again. Every night, within the chosen window, SynCiné runs the searches for missing movies and episodes one by one, with a pause between two, a maximum per night and a stop if an indexer is cut off. Optionally, a documentary still without a French version after a chosen delay (72 h for instance) is taken with French subtitles. A season released under its French or original title, which Sonarr rejects (« Unknown Series »), is taken by SynCiné with Sonarr's rules (profile, size, formats). Off by default; preview and journal in Profile → Connections.
- **Followed live**: once a request has gone to Radarr or Sonarr, its progress shows in the requests list, on the title page and on the poster: searching, downloading (percentage and time left), importing, then **available** once Plex has scanned the file. A series is available from its first episode ("8/10 episodes"). Members see the stage and the percentage; the administrator also sees why a released title is not downloaded yet ("12 versions found: 8 not in French, 4 too big"). The Requests tab is sorted by state: to approve, downloading, needs a look, no suitable version, not released yet, done.
- **What about the other seasons?** After downloading a season by choosing the source, SynCiné asks whether to download the rest of the series automatically or stop there for now.
- **Stuck downloads**: a finished download that Radarr or Sonarr has not managed to import for more than 24 hours (wrong season, fake file, manual import required…) sends the administrator a notification with the reason Radarr / Sonarr gives. Checked every hour, one alert per download; it follows the "Service outages" setting.

**Everywhere**
- Installable app (PWA) on iPhone, iPad, Android and desktop, designed for every screen size, light or dark theme.
- A **first-run assistant** for every new account, in two journeys: the administrator sets the server up (TMDB key, library, Trakt, family accounts), a member has nothing to install and gets a tour of the app.
- A **settings search**, and on desktop a menu you arrange as you like.
- Interface in **French**, **English**, **Italian**, **German** and **Spanish**, notifications included.
- **Fast**: the server prepares the heaviest pages ahead of time (Tonight, suggestions) and keeps TMDB answers on disk, within TMDB's limits. Going back from a title page returns you to the same place in the list.

## Data sources

| Service | Used for | |
|---|---|---|
| [TMDB](https://www.themoviedb.org) | Title details, trending, releases, search, streaming availability | **Required** (free key) |
| [Trakt](https://trakt.tv) | Watchlist, history, ratings, recommendations | Recommended |
| [JustWatch](https://www.justwatch.com) | Direct links to each service, new arrivals, charts | Optional (unofficial API, can be turned off) |
| AlloCiné · Filmstarts · SensaCine · Beyazperde | Showtimes at your cinemas | Optional (unofficial source) |
| [Letterboxd](https://letterboxd.com) | Your film diary (public RSS feed) | Optional |
| Film websites and YouTube channels | Film News (public RSS feeds, chosen by each user) | Optional |
| [Plex](https://www.plex.tv) | Your library, playback, history, family accounts | Optional |
| [Jellyfin](https://jellyfin.org) · [Emby](https://emby.media) | Your library, playback, watched titles, history, family accounts | Optional |
| [TVmaze](https://www.tvmaze.com) | Exact day and time of a series' next episode (CC BY-SA data) | Automatic, no key |
| [Radarr](https://radarr.video) · [Sonarr](https://sonarr.tv) | Download the movies and series of accepted requests | Optional |
| [Seerr](https://github.com/seerr-team/seerr) | Requests to add titles to your library (instead of Radarr / Sonarr) | Optional |

SynCiné never downloads anything itself. A request accepted by the administrator is passed on to Radarr or Sonarr (or Seerr), which handle it according to your settings.

## Installation

SynCiné runs in **a single Docker container** (interface and server) and keeps everything in a SQLite database.

> 🟧 **On Unraid, SynCiné is available in the app store** (Community Applications): **Apps** tab, search for **SynCine**, then **Install**.

### Pick an edition

| | **Server** edition | **Personal** edition |
|---|---|---|
| For | You and your family | Just you |
| Sign-in | Yes: password, Plex, Jellyfin or Emby account | No |
| Accounts, requests, admin area | Yes | — |
| Where to use it | Local network, Tailscale, or the Internet behind an HTTPS proxy | Trusted networks only (local network, Tailscale) |
| Setting | `CINESYNC_MODE=server` | `CINESYNC_MODE=personal` |

### With Docker (any Linux machine, NAS, mini PC…)

Requirements: Docker with the Compose plugin. The image is published for PCs (amd64) and ARM (Raspberry Pi 4/5, ARM NAS).

1. Create a `syncine` folder and, inside it, a `docker-compose.yml` file:

   ```yaml
   services:
     syncine:
       image: ghcr.io/gauffrepierre/syncine:latest
       container_name: syncine
       restart: unless-stopped
       ports:
         - "3000:8000"              # interface port on the machine: 3000
       volumes:
         - ./data:/app/data         # database (back it up)
       environment:
         - CINESYNC_MODE=server     # or personal (one person, no sign-in)
         - PUBLIC_URL=              # SynCiné's HTTPS address, if you have one (see below)
         - TZ=Europe/Paris
         - PUID=1000                # data owner: output of the "id" command
         - PGID=1000
       # Recommended: read-only container without unneeded privileges (remove if your system does not accept it)
       read_only: true
       tmpfs:
         - /tmp
       security_opt:
         - no-new-privileges:true
       cap_drop:
         - ALL
       cap_add: [CHOWN, DAC_OVERRIDE, FOWNER, SETUID, SETGID]
   ```

2. Start it:

   ```bash
   docker compose up -d
   ```

3. Open `http://<machine-address>:3000`. In the server edition, the first screen creates the **administrator account** and asks for a **setup code**, printed in the logs:

   ```bash
   docker logs syncine 2>&1 | grep "code pour créer"
   ```

An assistant then walks you through the rest (country, TMDB key, media server, Trakt, streaming services, cinemas, family accounts…). For the phone app and access away from home, switch to **HTTPS** (see [HTTPS access](#https-access-and-mobile-app)).

> 📦 **Guides per system**: [Unraid](docs/guides/en/installation.md#unraid) · [TrueNAS](docs/guides/en/installation.md#truenas) · [Proxmox](docs/guides/en/installation.md#proxmox) · [OpenMediaVault](docs/guides/en/installation.md#openmediavault) · [Docker Compose](docs/guides/en/installation.md#docker-compose).

<details>
<summary>Build from source</summary>

```bash
git clone https://github.com/GauffrePierre/syncine.git
cd syncine
cp .env.example .env     # then adjust: edition, data folder, port, PUID/PGID, PUBLIC_URL
docker compose up -d --build
```

The container is then called `cinesync` (`docker logs cinesync` for the setup code).

</details>

### On Unraid

**From the Apps store** (Community Applications), the easiest way: **Apps** tab, search for **SynCine**, then **Install**. Check the port (3000 by default) and the edition (`server` or `personal`), then **Apply**. Updates are then applied from the **Docker** tab.

**Without the store, with the template**: download [`unraid/syncine.xml`](unraid/syncine.xml) to `/boot/config/plugins/dockerMan/templates-user/` (command in the [installation guide](docs/guides/en/installation.md#unraid)), then **Docker → Add Container** and pick **SynCine** from the template list. Data goes to `/mnt/user/appdata/syncine`, and the container runs as `nobody:users`.

<details>
<summary>With Docker Compose on Unraid (no plugin)</summary>

Unraid doesn't ship Docker Compose. The official binary can live next to the app, without installing anything on the system:

```bash
mkdir -p /mnt/user/appdata/cinesync/bin && cd /mnt/user/appdata/cinesync
V=v5.7.0; B=https://github.com/docker/compose/releases/download/$V
cd bin && curl -fLO $B/docker-compose-linux-x86_64 && curl -fLO $B/docker-compose-linux-x86_64.sha256 \
  && sha256sum -c docker-compose-linux-x86_64.sha256 && mv docker-compose-linux-x86_64 docker-compose && chmod +x docker-compose
cd .. && git clone https://github.com/GauffrePierre/syncine.git app && cd app
cp .env.example .env     # DATA_PATH=/mnt/user/appdata/cinesync/data, PUID=99, PGID=100, a free CINESYNC_PORT, PUBLIC_URL
../bin/docker-compose -p cinesync up -d --build
```

If port 3000 is already taken (Nginx Proxy Manager…), change `CINESYNC_PORT` in `.env`.

</details>

## Getting started

> 📘 **Step-by-step guides** for each situation: [personal edition](docs/guides/en/personal-edition.md) · [server, administrator](docs/guides/en/server-admin.md) · [family member, with or without Plex](docs/guides/en/server-member.md).

The first-run assistant covers the essentials. In short, everything is then set up in **Profile**, in this order:

1. **TMDB**: create a free key at [themoviedb.org](https://www.themoviedb.org/settings/api) (Settings → API). Without it, SynCiné shows demo data.
2. **Region and services**: pick your country and tick your subscriptions. This drives badges, filters, the "Watch on…" button and notifications.
3. **Cinemas**: search for the cinemas you usually go to.
4. **Trakt**:
   1. Create an app at [trakt.tv](https://trakt.tv/oauth/applications/new). The redirect URI can stay `urn:ietf:wg:oauth:2.0:oob`.
   2. Enter its **Client ID**. No secret is needed.
   3. Click **Sign in with Trakt** and enter the code shown at trakt.tv/activate.
5. **Optional**:
   - **JustWatch**: one checkbox, for direct links and new arrivals.
   - **Letterboxd**: your username.
   - **Plex**: **Sign in with Plex**, then enter the code at plex.tv/link. SynCiné then finds the best connection to your server on its own.
   - **Jellyfin / Emby**: the server address as seen from SynCiné (local IP, not `localhost` under Docker) and an API key (Jellyfin: Dashboard → API Keys; Emby: Settings → API Keys).
   - **Radarr / Sonarr**: their address as seen from SynCiné (local IP, not `localhost` in Docker) and their API key (Settings → General). Then create your categories, each with its folder and default quality (a button adds the usual ones), and tick the qualities offered when sending if you want.
   - **Seerr**: its address and API key (used for movies or series when Radarr or Sonarr is not set up).

**Automatic sync** (the same watchlist everywhere, watched titles and ratings copied where they're missing) is in Profile → Sync. A preview shows what will change before you turn it on.

<details>
<summary>Family accounts (server edition)</summary>

In **Profile → Admin** (or the **Admin area** menu entry):

- **Local accounts**: you choose a username and a temporary password, which the person changes when they first sign in.
- **Plex accounts**: SynCiné lists the people your Plex server is shared with. Once allowed, they use "Sign in with Plex". SynCiné checks it really is that account, and everyone gets their own watched titles and progress.
- **Jellyfin / Emby accounts**: SynCiné lists the accounts on your server. Once allowed, they use "Sign in with Jellyfin" (or Emby) with their usual password, checked by your server.
- **Requests accepted without approval**: enabled per account. Otherwise requests land in the administrator's Requests tab, with a notification, to accept (sent to Radarr, Sonarr or Seerr) or decline.

The TMDB key, media server (Plex, Jellyfin or Emby), Radarr, Sonarr, Seerr and JustWatch are set once by the administrator and shared by everyone. Trakt, Letterboxd, streaming services and cinemas are set per account.

</details>

## HTTPS access and mobile app

To install SynCiné as an app (PWA), browsers require **HTTPS**. Two options:

<details>
<summary><b>Tailscale</b>: private access, no open ports</summary>

With Tailscale installed on the server:

```bash
tailscale serve --bg --https=8443 http://127.0.0.1:3000
```

SynCiné is then at `https://<machine>.<tailnet>.ts.net:8443`, with a valid certificate, and only from your tailnet. In `.env`:

```ini
PUBLIC_URL=https://<machine>.<tailnet>.ts.net:8443
CINESYNC_BIND=127.0.0.1    # the HTTP port is no longer open on the network
```

On Unraid, avoid port 443: the Unraid web interface already uses it on the Tailscale address.

</details>

<details>
<summary><b>Your own domain</b>: behind a reverse proxy (Caddy, Nginx Proxy Manager, SWAG…)</summary>

Example with Caddy, which gets the certificate by itself:

```
cinesync.example.com {
    reverse_proxy 127.0.0.1:3000
}
```

In `.env`:

```ini
PUBLIC_URL=https://cinesync.example.com
CINESYNC_BIND=127.0.0.1
HSTS_SECONDS=31536000      # browsers will only use HTTPS for this domain
```

If the proxy runs in another container (Nginx Proxy Manager…), `127.0.0.1` can't be reached from it. Add a `docker-compose.override.yml`, specific to your server, to open SynCiné to the internal Docker network only:

```yaml
services:
  cinesync:
    ports:
      - "172.17.0.1:3000:8000"   # default Docker network gateway: not visible from your LAN
```

The proxy then forwards to `http://172.17.0.1:3000`. Its address must be in `FORWARDED_ALLOW_IPS`, which covers Docker networks by default. HSTS is only sent on the `PUBLIC_URL` domain.

</details>

**Installing the app:**
- **iPhone / iPad**: open SynCiné in Safari, then **Share → Add to Home Screen**.
- **Android**: Chrome offers to install it.
- **Desktop**: use the install icon in the address bar.

## Updates and backups

```bash
docker compose pull && docker compose up -d          # published image
git pull && docker compose up -d --build             # built from source
```

On Unraid: **Docker tab → Check for Updates**, then **Apply Update**.

The database (`cinesync.db` in the data folder) is migrated automatically at startup. Next to it, `cache.db` keeps the TMDB answers already seen to speed up pages: it is not backed up and can be deleted at any time, SynCiné recreates it.

**Backups**: SynCiné backs up its database every day into `backups/` (in the data folder) and keeps the last 7. In **Profile → Admin → Backups** you can change that number, turn automatic backups off, back up right away or download a copy. The tokens of your connected services are encrypted in it with the server key (`secret.key`, in the data folder, never copied into a backup): a backup alone does not give access to your services. Still keep copies somewhere safe (history, password hashes), ideally off the server too.

**Before every update that changes the database**, SynCiné also makes a copy of it at startup ("before the update to X.Y.Z"); the last 3 are kept apart.

**Restore** a backup, for example after an update that causes trouble:

```bash
docker exec syncine python -m app.cli backups                # list the backups
docker exec syncine python -m app.cli restore --pre-update   # the database from before the last update
docker exec syncine python -m app.cli restore <name>         # or a given backup
docker restart syncine
```

The restore happens at restart, after a copy of the current database ("before a restore"), so it can be undone the same way. To also go back to the older version, replace `latest` with its number in the image (`ghcr.io/gauffrepierre/syncine:1.7.0` for example). On Unraid, type the commands in the container's **Console**, without `docker exec syncine`.

On another installation (without the original `secret.key` file), the restored database starts with the services disconnected: reconnect them in **Profile → Connections** and turn two-factor sign-in back on. To keep everything in one go, copy the whole data folder.

## Settings

In the `.env` file (see [`.env.example`](.env.example)). Service keys are entered in the interface, not here.

| Variable | Default | Purpose |
|---|---|---|
| `CINESYNC_MODE` | `server` | `server` (accounts, sign-in) or `personal` (one person, no sign-in) |
| `DATA_PATH` | `./data` | Database folder on the host |
| `CINESYNC_PORT` | `3000` | Interface port on the host |
| `CINESYNC_BIND` | `0.0.0.0` | `127.0.0.1` to allow access only through an HTTPS proxy on the server |
| `PUBLIC_URL` | — | Public address (`https://…`): Trakt sign-in, secure cookies, origin check |
| `TZ` | `Europe/Paris` | Time zone |
| `PUID` / `PGID` | `99` / `100` | Owner of the data files (Unraid 99/100, most Linux 1000/1000, TrueNAS 568/568) |
| `HSTS_SECONDS` | `0` | Turns on HSTS (dedicated HTTPS-only domain) |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1,172.16.0.0/12` | Proxies whose visitor address is trusted |
| `NOTIFICATION_INTERVAL_HOURS` | `24` | How often availability is checked |
| `API_DOCS` | `false` | Interactive API docs at `/api/docs` |
| `LOG_LEVEL` | `INFO` | Log level |

## Security

- **Server edition**:
  - sign-in is required, passwords are hashed (scrypt) and the session lives in an HttpOnly cookie;
  - push notifications encrypted for each device, no third-party service;
  - optional two-factor authentication (6-digit codes from an app such as Aegis or Google Authenticator, recovery codes);
  - sign-in attempts are limited, and requests from other sites are refused;
  - every account only sees its own data.
- Service keys and tokens are never sent to the browser. The administrator only sees a masked preview.
- Radarr and Sonarr only receive requests accepted by the administrator. Their settings, and changing a title's quality, are for the main administrator only; members never see them.
- The container runs without root privileges, read-only (only the data can be changed), and the database is readable only by its owner.
- The **personal edition** has no sign-in: never expose it directly to the Internet.

To report a vulnerability, see [SECURITY.md](SECURITY.md).

## Development

> 🛠️ **Developer wiki**: [docs/wiki](docs/wiki/README.md) — architecture, backend, frontend, data, security, sync, testing, releases. For AI coding assistants: [AGENTS.md](AGENTS.md).

```bash
# Server (Python 3.12)
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:app --reload --port 8000     # database in backend/data/
pytest

# Interface (Node 22)
cd frontend
npm install
npm run dev                                   # http://localhost:5173, /api proxied to :8000
```

<details>
<summary>Code layout</summary>

```
backend/app/
  main.py          FastAPI app: routes, security, built interface
  database.py      SQLite, migrations, per-account data scoping
  scheduler.py     periodic jobs (sync, availability, episodes, health, prepared pages)
  models/          accounts, settings, title state, history, notifications, requests
  routers/         API: auth, admin, media, library, tmdb, trakt, plex, cinema…
  services/        TMDB, Trakt, Plex, Jellyfin, JustWatch, AlloCiné, Radarr, Sonarr, Seerr,
                   Letterboxd clients; disk cache, sync, history, suggestions, file quality,
                   sessions
frontend/src/
  pages/           Discover, Upcoming, Tonight, Watchlist, title page, Profile, Statistics, Admin…
  components/      layout, posters, title page, admin, profile, swipe, notifications
  i18n/            translations (French text is the key; English, Italian, German, Spanish dictionaries)
  hooks/ services/ store/
```

The code comments are in French.

</details>

## Contributors

- **Pierre Gauffre**: project creator and development.
- **Claude** ([Anthropic](https://www.anthropic.com)): development. Claude wrote much of the code and documentation, under Pierre's direction. Its contributions appear as co-author on the commits.

Contributions are welcome: report a bug or suggest an idea in the issues, or open a pull request.

## Credits and license

<img src="https://www.themoviedb.org/assets/2/v4/logos/v2/blue_short-8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c.svg" height="14" alt="TMDB" /> &nbsp;This product uses the TMDB API but is not endorsed or certified by TMDB.

Streaming availability comes from [JustWatch](https://www.justwatch.com). Cinema showtimes come from Webedia's sites (AlloCiné, Filmstarts, SensaCine, Beyazperde). SynCiné is not affiliated with any of these services, nor with Trakt, Letterboxd, Plex, Jellyfin, Emby, Radarr, Sonarr or Seerr.

SynCiné is free software, released under the [GNU AGPL-3.0](LICENSE): you may use, study, modify and share it. Any modified version, including one offered as an online service, must remain free under the same license.
