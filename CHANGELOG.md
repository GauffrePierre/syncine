# Changelog

Notable changes in each SynCiné version (named CinéSync up to 1.0.2). Each section also becomes the version's page in
[GitHub Releases](https://github.com/GauffrePierre/syncine/releases). Docker image: `ghcr.io/gauffrepierre/syncine`
(from 1.1.0). The database is migrated automatically when a new version starts.

## 1.7.5 - 2026-12-12

For everyone:

- Setup assistant in two journeys. The administrator of a family server sets the server up: country and language (also
  used for the accounts they create), TMDB key, library (Plex, or Jellyfin / Emby), Trakt app and their own accounts,
  platforms, cinemas, family accounts (the real Accounts panel, to create accounts or allow Plex / Jellyfin ones),
  notifications, then a summary of the server: what is active, what can wait. A member has nothing to install: the
  services already provided by the server, platforms, cinemas, their own accounts, notifications, then a short
  getting-started tour (Discover, clips, search, watchlist, requests when the server takes them, swipe mode). The
  personal edition keeps the administrator journey without the family step.
- Trailers that play on their own, like Plex: hovering the middle of a poster on a computer opens a preview of its
  trailer (not the top, with the logos and the request button, nor the bottom, with the four buttons); clicking the
  preview opens the title page, it stays open while the mouse is near it, and a button turns the sound on or off
  (the choice is remembered, also for title pages); hovering the Discover banner plays the trailer of the title shown
  in its background, and the slideshow resumes when the mouse leaves; on a title page, only the theme music plays at first; moving the mouse over the top of the page (computer)
  stops it and the trailer replaces the backdrop, then keeps playing while you read on, until it ends or you stop it
  (best-definition trailer preferred; if the browser refuses the sound, it carries on muted instead of freezing); the trailer to start by hand further down stays, now as a smaller thumbnail that grows to the full width when
  clicked. Theme music: on the page of
  a series in your Plex library that has one (Plex has no themes for movies), its theme plays at low volume, relayed by SynCiné (your
  Plex token never reaches the browser). Both can be turned off per account in Preferences → Clips and music.
- Trailers on phones and tablets: a small ▶ at the top right of posters opens the same clip preview as hovering on a
  computer (tap elsewhere or ✕ to close, tap the clip to open the title page), and a ▶ at the top right of a title
  page plays the clip in place of the picture. On a computer, the ▶ of the title page also restarts a stopped clip,
  or plays it when automatic clips are turned off.
- Synopsis and trailers in your language when possible: a synopsis TMDB has not translated shows in English instead
  of « no synopsis », and a VO / VF button next to it switches to the original language. The trailer section offers
  the trailer in your language and, next to it, the one in the original version (also for Korean, Japanese… titles).
- Sharper, better framed large images: the home banner and the top of title pages now use TMDB's best textless image
  in high definition, at the size the screen needs (no more blurry upscaling on large or high-density screens). On a
  phone, the banner shows a textless vertical poster instead of a cropped landscape image, and title pages show the
  whole image (16:9) instead of a crop that cut faces off.
- Search easier to reach: a wide search field at the left of the top bar on a computer, and a real "Search…" field
  between the logo and the bell on a phone (instead of a small magnifier).
- Requests followed live: once a request is sent to Radarr / Sonarr, it shows where it stands, updated every minute:
  release to come, searching, downloading (percent and time left, also as a bar at the bottom of the poster),
  arriving on Plex, available. SynCiné asks Plex to scan the title's folder as soon as it is imported, marks the
  request available when it is in the library and notifies whoever asked for it; before, a request sent to Radarr /
  Sonarr was never marked available on its own. A series is available from its first episode, with "8/10 episodes"
  until it is complete. Members see the stage and the percent, not the category or the quality.
- Requests list more compact, in two folding groups: in progress (open) and done (available or declined, folded).
- Faster pages: Film News images are fetched ahead in the background, so the page no longer waits for each news
  site; Discover suggestions no longer wait for Trakt's list of watched titles (already in SynCiné's database), Trakt
  recommendations and the Plex library stay ready longer, and large Plex responses no longer hold up other requests.

Radarr / Sonarr, for the administrator:

- Requests tab sorted by state, in folding groups: to approve, downloading, needs a look (download stalled or import
  refused, with the reason for the admin), no suitable version yet, not released yet (by date, unknown dates last),
  done. « Searching » now only lasts the first hour: after that, a released title that nothing matches is shown as
  « No suitable version », with its release date, its last search and whether the night search will try again. The
  admin also sees why: requests in that state are searched every night (interactive search instead of the usual
  command, same number of indexer requests), and the rejected versions are summed up, e.g. « 12 versions found: 8 not
  in French, 4 too big ». On a phone, the buttons of a request go under its title when space is short.
- Night search: documentaries can be accepted with French subtitles (VOSTFR) when no French version is out after a
  delay you choose (hours after the release, or after the title was added; 0 = never, the default). A documentary
  that becomes eligible is searched again that night; if Radarr / Sonarr take nothing, SynCiné picks the best
  VOSTFR source with your other rules (quality, size, custom formats without the language penalties). A version
  without French subtitles is never taken.
- Series released under their French (or original) title are no longer stuck. Sonarr only knows a series by its
  title (often English) and rejects a season published as « Le.Meurtre.de.JonBenet.Ramsey.S01… » as « Unknown
  Series », so the episodes stayed missing. When Sonarr takes nothing (night search, or 20 minutes after a series
  request), SynCiné now takes such a source itself if its title is the series' original title or its translation in
  your language, and applies Sonarr's rules for it: quality profile, size limits, custom format scores, blocklist.
  The night journal says how many came this way.
- Choose the source: a source Sonarr does not recognise (« Unknown Series ») can be picked by hand. It used to fail
  with a misleading « source expired » message.
- Series and the source chosen by hand: after downloading a season (Choose the source), SynCiné asks about the other
  seasons not downloaded yet: download the rest automatically, or stop at this season for now (the other seasons are
  no longer monitored, so neither the night search nor new episodes add them). The window also says whether they are
  followed, and the choice can be changed later.

Reliability and safety:

- More resilient night search and sync: if Radarr or Sonarr cannot be reached during the night window (restart,
  automatic container update), the night search tries again every 10 minutes until the window ends instead of losing
  the night; a sync no longer gets cancelled as a whole when the Plex server cannot be reached (watched titles and
  ratings go through plex.tv, the rest is kept).
- Safer updates: before an update that changes the database, SynCiné first saves a copy of it ("before the update to
  X.Y.Z" in Profile → Admin → Backups, the last 3 kept apart from the daily backups). If the update goes wrong,
  `docker exec syncine python -m app.cli restore --pre-update` then a restart brings the database back; any other
  backup can be restored the same way (`python -m app.cli backups` lists them). The current database is saved before
  a restore, so a restore can be undone too. See the administrator guide, "Backups".
- Night search survives a restart: if SynCiné restarts during the night window (update, server reboot), the night
  resumes where it stopped, within the nightly maximum, and titles already searched are not searched again. A restart
  after the window shows the night as "interrupted by a restart" in the journal, with what was searched and sent;
  before, that night was lost without a trace.
- Hardened container: the `docker-compose.yml` and the Unraid template now run SynCiné read-only (only `/app/data`
  and an in-memory `/tmp` can be written), without the right to gain privileges, and with every Linux capability
  removed but the few needed at startup to hand the data folder to `PUID:PGID`. The server itself runs with none. An
  existing Unraid install keeps its settings: to opt in, copy the new Extra Parameters from the template (see the
  installation guide). Remove these lines if your system does not accept them.

## 1.7.0 - 2026-12-08

Radarr / Sonarr, for the administrator:

- Choose the source: from a title page, see the releases your indexers found for a movie, a season or an episode,
  next to the file you already have, with the one Radarr / Sonarr would pick on top. Sort by quality, size, age or
  seeders, filter 1080p / 2160p. Rejected releases stay visible, greyed, with Radarr / Sonarr's reason translated into
  your language, and can still be downloaded. A download always asks for a confirmation.
- Quality and folder: change a title's quality or category, even right after its request. Another category moves the
  files already downloaded to its folder. From the source choice, changing the quality starts nothing on its own: the
  list is searched again so you pick the new version, which replaces the old one when it is imported.
- The request window offers "Send" (Radarr / Sonarr search by themselves) or "Accept and search for sources". If no
  source is downloaded afterwards: "Cancel the request" or "Leave it to automatic search".
- Cancel a request by clicking it again (title page or poster). Members can cancel their own request while it is
  pending. Downloads in progress are stopped; the title is removed from Radarr / Sonarr if it has no file yet,
  otherwise the files are kept and nothing more is downloaded.
- Night search for missing movies and episodes: Radarr and Sonarr only search a title when it is added, then only
  through their RSS feed, so a release published before the expected date, or a missed episode, is never picked up.
  Within the window you choose, SynCiné runs those searches one at a time each night, with a pause between two, a
  maximum per night, and a stop if an indexer is cut off for too many requests. Off by default: Profile → Connections
  → Radarr / Sonarr, with a preview of the next night and a journal of the last ones.
- Fixes: the watchlist button keeps its width when "Remove" shows; a series just added to Sonarr waits for its
  episodes before the source search; Dependabot no longer proposes a new Python version for the Docker image.

## 1.6.4 - 2026-12-08

- Upcoming: titles you marked "Not interested" no longer show in "New on your platforms" or in the calendar view.
  They used to come back there, and clicking "Not interested" again seemed to do nothing.
- Watchlist alerts: one notification when a title becomes available on your platforms (or your Plex server), instead
  of a new one each time it reaches another platform. A title that leaves all of them and comes back is announced
  again.
- Updated server and interface components (FastAPI, SQLAlchemy 2.1, httpx, Pydantic, Uvicorn, React Query, React
  Router, Vite). Nothing to change on your side: settings and data are kept, and the database is migrated
  automatically as usual.

## 1.6.3 - 2026-12-08

- Administrators with Radarr / Sonarr: a notification (bell and push) when a finished download has been waiting for
  more than 24 hours because Radarr or Sonarr cannot import it, for example a release with the wrong season, a movie
  posted as a series, or a manual import required. The alert gives the title and the reason Radarr / Sonarr shows. The
  queues are checked every hour, and each download is reported once. It follows the "Service outages" notification
  setting.

## 1.6.2 - 2026-12-03

- File quality on title pages: for a title in your Plex library, the page shows its resolution (4K, 1080p…), HDR or
  Dolby Vision, video codec, main audio (format, channels, Atmos), audio and subtitle languages and size, just under
  the year and runtime. Movies list each version; series are grouped by quality, with episode counts and seasons.
- Administrators with Radarr / Sonarr: "Change quality" on a title page shows the current quality profile and file,
  and lets you pick another quality (and the seasons, for a series). With "Replace the current files" (on by
  default), the files are deleted and downloaded again in the new quality; without it, Radarr / Sonarr only replace a
  file with a better one. Specials and unticked seasons are never touched.

## 1.6.1 - 2026-12-02

- Faster pages: TMDB answers are now kept on disk (`data/cache.db`, a separate file, not part of backups, safe to
  delete). They survive restarts, and an outdated answer is shown at once and refreshed in the background. Tonight
  needed more than 800 TMDB calls when its data had left the memory cache; it now needs almost none.
- The server prepares the heavy pages ahead of time (Tonight, Discover's highlights and suggestions) for each active
  account: 2 minutes after start-up, then every 3 hours.
- TMDB limits respected: at most 35 requests per second (TMDB allows about 50), 8 per second for background work, and
  a pause then one retry if TMDB answers "too many requests".
- The Plex library list is shown at once and reloaded in the background (it used to be reloaded every 10 minutes
  while the page waited).
- Going back from a title page returns to the same place in the list. A tab you left keeps its data for 30 minutes.
- Administrators: a small "Request" icon on posters (under the platform logos) for titles that are not in the
  library. It opens the category and quality window without leaving the list; a clock shows titles already requested.
- Radarr / Sonarr: choose which qualities are offered when sending (none ticked: all of them). A new category gets a
  folder and quality at once, each incomplete category shows a warning, and the button for the usual categories says
  which ones it adds.
- Slow server requests (over 1 second) are written to the logs, to find what to speed up next.

## 1.6.0 - 2026-11-20

- Radarr and Sonarr: SynCiné can now send accepted requests straight to Radarr (movies) and Sonarr (series), which
  add the title and search for it. Set them up in Profile → Connections (address and API key). Nothing is
  downloaded before a request is accepted.
- Categories: create your own categories for each one (for example movies, shows, documentaries and concerts;
  series, cartoons, anime and documentaries), each with its destination folder and default quality. One click
  adds the usual ones.
- When you accept a request, SynCiné suggests the category from the title's genre (documentary, concert film,
  stand-up show, animation, Japanese anime…). You can pick another category or another quality (1080p, 4K…). Anime
  series are added to Sonarr as anime, with absolute episode numbering.
- Your own requests from a title page open the same window, already filled in: just click Send.
- Members allowed to skip approval go straight through with the suggested category. Radarr and Sonarr settings
  are for the main administrator only, and members never see them.
- If Radarr or Sonarr does not answer, the request stays pending instead of being lost. Seerr is still used when
  Radarr or Sonarr is not set up.
- Account option renamed "Requests accepted without approval" (previously "sent directly to Seerr").
- iPhone: list and text fields in these settings no longer make the page zoom in.

## 1.5.1 - 2026-11-13

- "Sign in with Plex" (sign-in page and Profile): a QR code is shown next to the code. Scan it with your phone:
  plex.tv/link opens with the code already filled in. The "Open plex.tv/link" link also fills in the code.
- iPhone: the top bar is now opaque, so content scrolling under the status bar no longer shows a blurred band.

## 1.5.0 - 2026-11-11

- Logo centred at the top of the sidebar.
- README and Unraid store screenshots updated with the new logo and the current pages.
- Security: when an account is deleted, everything it owned is removed, including its notification devices (a new
  account created afterwards could otherwise have its notifications sent to the old account's device).
- Security: changing a password, turning on two-factor sign-in or deactivating an account also stops push
  notifications on the account's devices; the device you are using re-subscribes by itself.
- Privacy: "Together" suggestions now use only another member's favourites and good ratings, as the sharing option
  says, and no longer their watch history or watchlist.
- Security: add requests accept only TMDB posters and bounded text, with at most 50 pending requests per member.
- Security: a signed-in member can no longer use up the shared sign-in attempt limit and lock out new devices; with
  that limit reached, signed-in accounts can still change their password. Simultaneous two-factor attempts are all
  counted, and expired Plex sign-in codes no longer block "Sign in with Plex" until a restart.
- Members without access to the media server no longer see Seerr's status.
- Personal edition: setting the first password now asks for a security code written to the server logs, so a
  visitor cannot set it before you do. You can still remove the password later to go back to open access.
- Several administrators: the main administrator can withdraw full access from the other administrators (Profile →
  Preferences → Sharing): no media server dashboard or library through the server's access, no server settings, no
  backups; they then manage accounts and requests only.
- Jellyfin / Emby sign-in: after 2 wrong passwords for an account, SynCiné stops forwarding passwords to the server
  until a successful sign-in, so it cannot be used to lock the account on the server. A device already used by that
  account can still sign in, and the administrator can lift the block.
- The taste-sharing option now says that "Together" also shows the titles present in both watchlists.
- Suggestions are much closer to what actually gets watched: more of your tastes are used as starting points (40
  titles instead of 12), recent, well-known and well-rated titles now come first instead of obscure ones, and a few
  notable releases of the year join the list. Measured on real watch histories, titles watched afterwards appear
  about six times more often among the suggestions.
- Faster, lighter suggestions: the first load of the day is almost twice as fast and uses far less memory.
- Security: the tokens and API keys of connected services (Plex, Jellyfin, Trakt, TMDB, Seerr, YouTube) and the
  two-factor secrets are now encrypted in the database with the server key (`secret.key` in the data folder, never
  part of a backup). Existing values are encrypted at the first start. A backup restored on another installation
  starts with the services disconnected; going back to an older version also requires reconnecting them.
- A temporary password set by the administrator now expires after 7 days if it was never used.
- Security: two-factor recovery codes are stored with a server key, and the "known device" marker expires after a year.
- Fixed: the copy buttons (Plex and Trakt codes, recovery codes) now work on a plain-HTTP address too, and only say
  "copied" when the text really was copied. The first-run assistant now shows confirmation and error messages.
- Development: tests, translation check and build now run automatically on every push and pull request.
- Signing out also clears the library images kept by the app on that device.
- Security: another administrator can no longer reset the main administrator's password or two-factor sign-in, nor
  attach the server owner's Plex account to their own account; server-wide watch statistics need full access.
- Security: oversized requests are refused before being read, the Plex image relay only accepts library image
  paths, and settings fields have length limits.

## 1.4.2 - 2026-11-10

- The new logo images are sent with the right file type (WebP), so all browsers display them reliably.

## 1.4.1 - 2026-11-10

- New SynCiné logo (popcorn and sync arrows): app icon on the home screen and in the browser tab, sign-in screens,
  sidebar and top bar, notifications and README. The name follows the light or dark theme.

## 1.4.0 - 2026-11-10

**Recommendations**
- Suggestions now use every signal you leave, whatever the service: ratings, favourites, watchlist, titles watched on
  Trakt, Plex, Jellyfin, Emby or Letterboxd, swipe choices. Recent tastes weigh more; titles you rated low or dismissed
  push similar ones down.
- Taste profile: directors, series creators, actors and genres that keep appearing in your favourites bring their other
  titles forward, with the reason shown ("Directed by …, whom you like").
- "More like this / Less like this" buttons on every suggestion.
- More variety: at most three suggestions from the same reference, one title per franchise, films and series mixed,
  references that change every day; titles shown again and again without interest make way for others.
- What you can watch on your services or in your library comes first, but at least a third of the list stays discovery;
  poorly rated or obscure titles are left out. Discover gets an "Only what I can watch" filter.
- Tonight learns your habits by day of the week (series or film first) and gets a "Finish up" row for series you have
  almost completed.

**Family (server edition)**
- Members can share their tastes (Profile → Preferences → Sharing, both sides must agree): "The family loved" in
  Discover, filterable by member, shows the favourites of relatives whose tastes are close to yours.
- Tonight with chosen members: pick one or several people; SynCiné shows your common watchlists, then what everyone
  will like and nobody has seen or rejected.
- "With the kids" in Tonight: set the ages of the household's children in Preferences (3-6, 7-10, 11-14); only family
  titles for the youngest child's age are kept, also in group evenings and themed moods.

**Other changes**
- Ratings by half star (4.5 stars).
- New episode notifications: choose each episode, the first or last of the season, or the full season.
- A running series shows its next episode with the day and time in your local time, and the service it comes out on.
- Profile overview counts from SynCiné's own history (all sources); service status dots use the same colours everywhere.

## 1.3.6 - 2026-11-09

- Unraid app store: SynCiné's page now shows six screenshots.

## 1.3.5 - 2026-11-09

- SynCiné is now in the Unraid app store (Community Applications): **Apps** tab, search for **SynCine**.
- Family members can share their watchlist with the administrator (Profile → Preferences). Admin → Requests gets two
  tabs: add requests and watchlists. Only the titles each person can watch neither on their streaming services nor in
  the library they have access to are shown, titles wanted by several people first; nothing else from their account.
- Request notifications ("your request is available on …") and the Seerr description name your media server (Plex,
  Jellyfin or Emby).

## 1.3.4 - 2026-11-09

- Unraid: the template is now named `SynCine` (no accent), because Unraid uses it as the Docker container name. SynCiné
  can then appear in the Community Applications store (Apps tab, search for SynCine).
- Install guide and README: the Apps store comes first on Unraid.

## 1.3.3 - 2026-11-09

**Security (Jellyfin and Emby)**
- Sign in with **Jellyfin Quick Connect**: SynCiné shows a 6-digit code that you approve in your Jellyfin app, so your
  Jellyfin password is never typed into SynCiné. When the server offers Quick Connect, password sign-in is refused. Linking
  your account works the same way. (Emby has no Quick Connect: it keeps the password form.)
- Linking a Jellyfin or Emby account no longer lets anyone sign in with it: signing in to SynCiné with a Jellyfin account
  must be allowed by the administrator (Admin → Accounts). Accounts that were already allowed must be allowed again.
- Linking an account asks for your SynCiné password and sends you a notification.
- Signing in with Jellyfin only contacts the server for allowed accounts, refuses empty passwords and allows at most two
  failures per account per day, so SynCiné cannot be used to test passwords or lock accounts on your server.
- Unlinking revokes the token on the server; changing or removing the server forgets every linked account. Jellyfin
  requests never follow redirects, and the image relay only passes real images.

**Other changes**
- "Added to the server" notifications also work with Jellyfin and Emby (new episodes and watchlist titles).
- Faster first load: pages are loaded on demand; the Resume row loads faster.
- The Docker image installs exact, hash-checked Python dependencies.
- Browser tests run before every image is published; no more warnings in the test suite.


- Every version now has a release page on GitHub with its notes, created automatically; earlier versions got theirs too.
- This changelog.

## 1.3.1 - 2026-11-09

- Jellyfin and Emby: plays of your linked account are imported into the viewing history and show in Statistics. These
  servers keep only the last play of each title: from now on SynCiné also keeps the earlier ones.
- Tonight: the Resume row works with Jellyfin and Emby (started titles with their progress, then the next episode of
  the series you are watching).

## 1.3.0 - 2026-11-09

**Jellyfin and Emby**
- Link a Jellyfin or Emby server: library, "Play" links, badges, watched titles synced both ways.
- Family members sign in with their Jellyfin or Emby account (allowed by the administrator) or link it from their
  profile, and can request titles.
- Server dashboard for Plex, Jellyfin and Emby (current playback, libraries and scans, 30-day statistics), with a
  switcher when several servers are linked.

**Interface**
- Italian, German and Spanish, push notifications included.
- The profile is split into four tabs: Account, Connections, Preferences and Admin. The admin area is now the Admin tab.
- Phone and tablet layout pass; tablets in portrait use the bottom bar.

**Discovery and notifications**
- Film pages show the cinema release date in your country and the first streaming release worldwide.
- Seen / Not seen filter per tab; with the "hide what I've seen" setting on, Discover starts on Not seen.
- Choose when to be told about new episodes and films: when they air, when they reach your platforms, or when they are
  added to Plex. Plex episode notifications are grouped per show.
- Tonight: moods for young children, kids and teens (by age rating), Christmas and Halloween.

**Installation**
- Install guides for Docker Compose, Unraid, TrueNAS, Proxmox and OpenMediaVault; the README installs from the
  published image.
- Unraid template renamed `unraid/syncine.xml` (new installs use `/mnt/user/appdata/syncine`), with the files needed
  for Community Applications.

## 1.2.0 - 2026-11-08

- Push notifications on phones and computers, in each account's language.
- First-run assistant for every new account: language and country, TMDB key, platforms, cinemas, accounts,
  notifications.
- Discover highlights recent releases from your watchlist (film in cinemas or streaming, new season, new episode) over
  a period you choose.
- Seen / Not seen filter on Discover, Watchlist and the library.
- More sort options (release date, date added, overall, critics, audience, year, title, your rating) and more Tonight
  moods; Tonight gets the seen filter and a "Watch again" row.
- Settings search in the profile; the desktop menu can be reordered by drag and drop, with a Requests tab for the
  administrator.

## 1.1.0 - 2026-11-08

- The app is now called SynCiné; the repository and the Docker image are now `syncine`.
- Optional two-factor authentication (authenticator app codes, recovery codes, reset by the administrator).
- Automatic daily database backups, managed from the admin area.
- Discovery setting to stop suggesting titles you have already seen.
- Plex links open the title in the Plex app on iPhone and Android.
- Fixes from an in-depth security review; dependency updates.
- Sync: account-level Plex writes outside the library are no longer repeated.

## 1.0.2 - 2026-11-08

- Accounts without Plex no longer see anything of the administrator's Plex server.

## 1.0.1 - 2026-11-08

- Fixed an app-wide outage: requests waiting on external services held database connections.
- Members see which services the server provides for them.
- Password sign-in everywhere; the app checks for a new version when opened and every hour.
- Custom feeds: protection against DNS rebinding.

## 1.0.0 - 2026-11-08

First public version, as CinéSync.

- Streaming availability (TMDB, JustWatch), local cinema showtimes, releases calendar, film news.
- Watchlist, watched titles, ratings and likes synced with Trakt, Plex and Letterboxd; series tracker by season and
  episode.
- Personal suggestions, swipe mode, Tonight, detailed viewing statistics.
- Server edition with family accounts, an admin area and requests sent to Seerr; personal edition for one person.
- Installable app (PWA) in French and English, with watch links that open the installed apps.
