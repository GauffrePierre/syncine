# Getting started: server edition, administrator

> On first start, an **assistant** helps you set the server up: language and country (also used for the accounts you create), TMDB key, library (Plex, Jellyfin or Emby), Trakt and your accounts, platforms, cinemas, family accounts, notifications, then the state of the server (what is active, what can wait). Every member you add gets their own, shorter one: they have nothing to install. You can run it again later (Profile → Preferences → Appearance → Run the setup assistant again).

You're installing SynCiné for your family: you set up the services once for everyone, then add the accounts. About 20 minutes.

> Requirements: SynCiné installed with `CINESYNC_MODE=server` (the default) and, if your family uses it outside your home, an **HTTPS** address set in `PUBLIC_URL` (see the [README](../../README.en.md#https-access-and-mobile-app)).

## 1. Create the administrator account

On first launch, the **Welcome to SynCiné** screen asks for a **setup code**. It is printed in the container logs:

```bash
docker logs cinesync 2>&1 | grep "code pour créer"
```

On Unraid: container icon → **Logs**. Enter the code, choose your **username** and **password** (12+ characters if SynCiné is on the Internet).

## 2. Server services (shared by everyone)

These are set **once, by you**, in **Profile → Connections**. Members don't see them and can't change them.

| Service | Why | How |
|---|---|---|
| **TMDB** (required) | Title pages, trending, releases, availability | Free key: [themoviedb.org](https://www.themoviedb.org/settings/api) → Settings → API, then **Test connection** |
| **Plex** | Library, "Play on Plex", members signing in with Plex | **Sign in with Plex** → code at plex.tv/link → pick your server |
| **Jellyfin / Emby** | Library, "Play", watched titles, members signing in with their Jellyfin or Emby account | **Connections → + → Jellyfin / Emby**: server address as seen from SynCiné (local IP, not `localhost` under Docker), API key (Jellyfin: Dashboard → API Keys; Emby: Settings → API Keys), then **Link the server**. The optional public address is used by "Play" links opened away from home |
| **Trakt** (app) | Lets everyone link **their own** Trakt account | Create an app at [trakt.tv/oauth/applications](https://trakt.tv/oauth/applications/new) (redirect URI `urn:ietf:wg:oauth:2.0:oob`) and paste its **Client ID**. Each member then connects their own account |
| **Radarr / Sonarr** | Requested titles added directly (movies / series), quality, source choice, night search for missing titles | **Connections → + → Radarr** (or Sonarr): address as seen from SynCiné (local IP, not `localhost` in Docker) + API key (Settings → General → API Key). Then create the **categories** (movies, stand-up, documentaries…; series, cartoons, anime…) with their folder and default quality, and tick the **qualities offered** when sending |
| **Seerr** | Requests, if Radarr / Sonarr are not linked | Address + API key (Seerr → Settings → General) |
| **JustWatch** | Direct links, new arrivals, charts | **Enable JustWatch** |

Your **personal** settings (country, services, cinemas, your Trakt account, Letterboxd, sync) work as in the [personal edition](personal-edition.md#4-your-country-services-and-cinemas): every member has their own.

## 3. Add family members

**Profile → Admin → Accounts** (the **Admin area** menu entry leads there too).

### With their Plex account
For people your Plex server is already shared with:

1. The **Plex accounts on the server** section lists them automatically.
2. Click **Allow** next to the person. Optional:
   - **Requests accepted without approval**: their requests go straight to Radarr / Sonarr (or Seerr), skipping your queue;
   - **Also allow signing in with a username and password**: a temporary password to pass on.
3. Send them SynCiné's address: they sign in with **Sign in with Plex**. Everyone gets their own watched titles and Plex progress.

### With their Jellyfin or Emby account
For people who have an account on your Jellyfin or Emby server:

1. The **Jellyfin accounts on the server** section (or Emby) lists them automatically.
2. **Allow** next to the person.
3. Send them SynCiné's address: they sign in with **Sign in with Jellyfin** (or Emby).

**Quick Connect (recommended, Jellyfin)**: when Quick Connect is enabled on your server (Jellyfin: Dashboard → General → Quick Connect), SynCiné shows a 6-digit code that the person approves in their Jellyfin app (profile → Quick Connect). Their Jellyfin password is then never typed into SynCiné, and SynCiné refuses password sign-in. Without Quick Connect (and with Emby), they enter their Jellyfin username and password, checked by your server; SynCiné does not keep them.

A member who already has a SynCiné account can also link their Jellyfin account themselves (**Profile → Connections → + → Jellyfin / Emby → Link my account**, with their SynCiné password) to get their library and watched titles. **Signing in** to SynCiné with that account still needs your approval: tick **Can sign in with their Jellyfin account** on their account, in **Profile → Admin → Accounts**.

**Too many wrong Jellyfin passwords**: after 2 wrong passwords for a Jellyfin account, SynCiné stops passing them to the server (otherwise it could be used to get that account locked by the server itself). The person can still sign in from a device they already used, or with their SynCiné password. To lift the block: untick then tick **Can sign in with their Jellyfin account** on their account.

### Without a Plex account
These accounts see nothing of your Plex server (library, server name, watched titles) and can't make add requests.

1. **SynCiné accounts → Add**.
2. Choose a **username** and a **temporary password** (**Generate** button), tick the options you need.
3. Pass on the address, username and password: they change the password when they first sign in. A temporary password is valid for **7 days**; after that, set a new one (account menu → **New temporary password**).

Later, an account's **⋯** menu lets you give or renew a password, make someone administrator, disable or delete the account.

## 4. Family requests

When a member requests a title:
- with **Requests accepted without approval**, it goes straight to Radarr (movies) / Sonarr (series), or Seerr if they are not linked, in the category suggested from the genre;
- otherwise it lands in **Profile → Admin → Requests** and you get a notification. You can **accept** it, **mark it as added** or **decline** it: the member is notified.

### Accepting (or requesting yourself) with Radarr / Sonarr
**Accept** (or **Request it** on a title page or a poster, for yourself) opens a window: the **category** (suggested from the genre: documentary, concert, stand-up, anime…) and the **quality**. Then:
- **Send** (or **Accept**): Radarr / Sonarr search and download by themselves;
- **Accept and search for sources**: the title is added without automatic search, then the **Choose the source** window opens. If you download nothing there: **Cancel the request** (the title is removed from Radarr / Sonarr) or **Leave it to automatic search**.

**Live progress**: once sent to Radarr / Sonarr, the request shows its stage, updated every minute: *Release to come*, *Searching*, *Downloading* (percent and time left, also as a bar at the bottom of the poster), *Arriving on Plex* (file imported: SynCiné asks Plex to scan its folder), then *Available* as soon as the title is in the library, and the member is notified. A series is available from its first episode, with "8/10 episodes" until it is complete. Members see the stage and percent, not the category or quality. The **Requests** tab sorts requests by state: *To approve*, *Downloading* (including *Searching*, the first hour after sending), *Needs a look* (download stalled or import refused, with the Radarr / Sonarr message), *No suitable version* (released, but nothing matches the settings: release date, last search, and whether the night search will try again), *Not released yet* (by date) and *Done*. Requests without a suitable version are searched every night with an interactive search (same number of indexer requests): you see why the versions found were rejected, for example "12 versions found: 8 not in French, 4 too big".

**Cancelling**: clicking an open request again (chip on the title page, clock on a poster) cancels it, after confirmation. Downloads in progress are stopped; the title is removed from Radarr / Sonarr if it has no file yet, otherwise the files are kept and nothing else is downloaded. A member can cancel their request while it is pending.

### On a title page (you only)
- **Quality and folder**: change the quality or the category, even right after the request. Another category moves the files already downloaded; another quality starts a new download, with **Replace the current files** to delete the old version first.
- **Choose the source**: the sources the indexers found (movie, season or episode), next to what you already have, with the one Radarr / Sonarr recommend at the top; sort by quality, size, age or seeders, 1080p / 2160p filter; rejected sources stay visible with their reason and can be forced. The **Quality and folder** panel is there too: changing the quality starts nothing and searches the list again, so you pick the new version (Radarr / Sonarr replace the old one on import); with **Replace the current files**, **Delete and download again by your criteria** lets Radarr / Sonarr choose, or **Delete and download again** on a source picks it.

### Night search for missing titles
Radarr and Sonarr only search a title when it is added, then only through their RSS feed: a release out before the expected date, or a missed episode, is never looked at again. **Profile → Connections → Radarr / Sonarr → Night search** (off by default): every night, within the chosen window (suggested: 0:00–0:55 for movies, 1:00–3:50 for episodes, not overlapping), SynCiné runs the searches for what is missing one by one, with a one-minute pause between two, at most N per night, and stops if an indexer is cut off (too many requests). When Sonarr finds nothing for a season because the sources carry the series' French or original title (« Unknown Series »), SynCiné takes them itself with Sonarr's rules (profile quality, sizes, formats, blocklist); it also does so for a series request still searching 20 minutes after it was sent. **Documentaries: VOSTFR accepted after (hours)**: a documentary still without a French version that long after its release (or after it was added) is searched the next night and, if no French version is found, gets the best source with French subtitles under your other rules (quality, size, formats); 0 = never. If the profile does not allow upgrades, the subtitled file stays when the French version comes out. **Preview of the next night** shows what would be searched without starting anything; the journal of the last nights is right below, and a notification arrives when releases are sent to download. If SynCiné restarts during the window (update, server reboot), the night resumes where it stopped, without going over the maximum; after the end of the window, it shows in the journal as "interrupted by a restart".

**Stuck downloads**: a finished download that Radarr / Sonarr have not imported for more than 24 hours sends a notification with the reason they give.

### What the family would like to watch
**Profile → Admin → Requests → Watchlists**: for members who chose to share it (Profile → Preferences → Sharing), the titles in their watchlist that they can watch neither on their services nor in the server's library. Titles wanted by several people come first. Nothing else from their account is visible.

## 5. Media server dashboard

**Profile → Admin → Server** (the tab is named after your server: Plex, Jellyfin or Emby): what's playing (who, bandwidth, transcoding), libraries with **Scan**, statistics for the last 30 days.

When Plex **and** Jellyfin (or Emby) are both linked, a switcher at the top moves from one to the other; each server shows how many streams are playing on it. For Jellyfin and Emby, statistics count the last play of each title per account (these servers do not keep a full history).

**Several administrators**: by default, the other administrators have the same access as you: this dashboard, the server's library without linking their own account (so with your watched titles), the server settings and the backups (which contain the services' tokens). To have them manage accounts and requests only, untick **Profile → Preferences → Sharing → Give the other administrators full access** (only the main administrator account sees this box).

## 6. Backups

**Profile → Admin → Backups**: one automatic backup a day (on by default), how many to keep, back up now, download. The files are in the `backups` folder of the data.

**Before each update that changes the database**, SynCiné also makes a copy at startup, labelled "before the update to X.Y.Z". These copies are kept apart (the last 3) and do not count towards the number of daily backups.

**Going back** (after an update that causes trouble, or to any backup), in a terminal on the server:

```bash
docker exec syncine python -m app.cli backups                # list the backups
docker exec syncine python -m app.cli restore --pre-update   # the database from before the last update
docker exec syncine python -m app.cli restore <name>         # or a given backup
docker restart syncine
```

The restore happens at the restart; the current database is backed up first ("before a restore"), so it can be undone the same way. To also go back to the previous SynCiné version, then replace `latest` with that version in the image (`ghcr.io/gauffrepierre/syncine:1.7.0` for example). On Unraid: container icon → **Console** for the commands (without `docker exec syncine`), then container icon → **Restart**.

## 7. Security checklist

- [ ] Long, unique administrator password.
- [ ] **Two-factor authentication** on (Profile → My account → Enable), recovery codes kept somewhere safe. If a member loses their phone: their account's **⋯** menu → **Reset two-factor authentication**.
- [ ] Internet access only over **HTTPS** (reverse proxy or Tailscale), `PUBLIC_URL` set.
- [ ] Automatic backups on (**Profile → Admin → Backups**, on by default), and now and then a downloaded copy kept off the server. The services' tokens are encrypted in it with the server key (`secret.key`, not part of backups): restored on another installation, it will ask you to reconnect the services.
- [ ] Updates: `git pull && docker compose up -d --build`, or the published image.

---
Members have their own guide: [Family member](server-member.md).
