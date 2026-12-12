# Getting started as a family member

> On your first sign-in, an **assistant** walks you through a few screens: language and country, the services the administrator has already set up for you (nothing to install), platforms, cinemas, your accounts (Trakt, Letterboxd, Jellyfin) and notifications, then a short tour of the app. You can run it again later (Profile → Preferences → Appearance → Run the setup assistant again).

Someone opened an account for you on their SynCiné. You have your own watchlist, ratings, services and settings: nobody else sees them. About 5 minutes.

Open the address you were given (it starts with `https://`), then follow your case.

## With a Plex account

The administrator allowed your Plex account.

1. On the **Sign in** screen, choose **Sign in with Plex**.
2. A 4-character code appears: go to [plex.tv/link](https://plex.tv/link), sign in with your usual Plex account and enter the code. (Or use "open the Plex sign-in window".)
3. Back in SynCiné, you're signed in. Your Plex watched titles and progress are your own.

If you were also given a temporary password, or want to sign in without Plex: **Profile → My account → Create a password**.

## With a Jellyfin or Emby account

The administrator allowed your Jellyfin (or Emby) account.

1. On the **Sign in** screen, choose **Sign in with Jellyfin** (or Emby).
2. If a 6-digit code appears (**Quick Connect**): in your Jellyfin app or website, open your profile → **Quick Connect** and enter the code. SynCiné signs you in as soon as you approve it, without your Jellyfin password. Otherwise, enter your Jellyfin username and password: they are checked by the server, SynCiné does not keep them.
3. Your watched titles on Jellyfin are your own, and "Play" opens the title in Jellyfin.

Already have a SynCiné account? Link your Jellyfin account in **Profile → Connections → + → Jellyfin / Emby → Link my account** (your SynCiné password is asked; with Quick Connect, you then approve a code in Jellyfin). To sign in with it afterwards, ask the administrator.

## Without a Plex account

The administrator gave you a **username** and a **temporary password**. You get all of SynCiné (discovery, cinemas, streaming, watchlist, Trakt, Letterboxd…) except what concerns the media server (Plex, Jellyfin or Emby): its library and add requests.

1. On the **Sign in** screen, enter them and choose **Sign in**.
2. Choose your own password (at least 8 characters): you're asked on first sign-in.

## Then, for everyone

In **Profile**:

1. **Region & Language**: your country, content language and interface language.
2. **Platforms**: tick your subscriptions (badges, filters, "Watch on…", notifications).
3. **Cinemas**: the cinemas you go to.
4. **Connections → +**: link **your** Trakt account (**Sign in with Trakt**, code at trakt.tv/activate) and/or your Letterboxd, if you have them.
5. **Sync**: **Sync now** gathers your watchlist, watched titles and ratings.
6. **Notifications**: choose what shows under the bell.
7. **Preferences → Sharing** (optional): the administrator sees the titles in your watchlist that you can't watch anywhere, to know what to add to the library. Nothing else is shared, and you can stop at any time.
   **Preferences → Clips and music**: the trailer that plays without sound (hovering a poster, top of title pages) and the theme music of series pages (Plex has none for movies) are on; you can turn either off, for instance to save data. On a phone or tablet nothing starts by itself: tap the small ▶ at the top right of a poster to watch the clip (tap elsewhere to close it, or on the clip to open the title page), or the ▶ at the top right of a title page.
8. **My account → Two-factor authentication** (recommended): scan the QR code with an authenticator app (Aegis, Google Authenticator, Bitwarden…) and keep the recovery codes. Lost phone? Use a recovery code, or ask the administrator to reset it.

### Request a film or series (Plex, Jellyfin or Emby accounts)
Requests add a title to the server, so they are offered to accounts linked to the media server. On the page of a title that isn't in the library: **Request it**. Depending on the administrator's settings, the request goes straight through, or they receive and handle it; you're notified either way. Track your requests in **Profile → My requests**: requests are grouped by state there (awaiting approval, downloading, stuck, no suitable version, not released yet, done); once accepted, a request shows where it stands (searching, downloading with the percent, arriving on Plex, available; or, if the title is out but no version suits yet, its release date and last search), also on the title page and as a bar at the bottom of the poster. You're notified as soon as it is available. While it is pending, clicking the request again (on the title page) cancels it.

### Install the app on your phone
- **iPhone / iPad**: Safari → **Share → Add to Home Screen**. "Play on Plex" will offer to open the Plex app.
- **Android**: Chrome offers to install it; "Watch on…" links open the installed apps directly.

---
Can't sign in? Ask the administrator to check your account (Profile → Admin → Accounts).
