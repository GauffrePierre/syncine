"""Client Plex : bibliothèque, index par id TMDB, images (relayées pour ne pas exposer le token)."""

import asyncio
import hashlib
import re
import time
from datetime import datetime, timezone
from urllib.parse import quote

import httpx

from app.services.cache import MISS, cache
from app.services.errors import ServiceError
from app.services.http import http

IMAGE_PATH = re.compile(r"/library/[A-Za-z0-9_/-]{1,200}")  # /library/metadata/123/thumb/456
THEME_PATH = re.compile(r"/library/metadata/\d{1,12}/theme/\d{1,12}")  # thème musical d'une série (ou d'un film)
THEME_MAX = 8 * 1024 * 1024
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")

_index_lock = asyncio.Lock()
LIBRARY_FRESH = 600  # secondes : au-delà, la bibliothèque est relue en arrière-plan
LIBRARY_KEEP = 6 * 3600  # et resservie en attendant, jusqu'à 6 h (plus que l'intervalle de préparation des pages, 3 h)
BIG_RESPONSE = 1024 * 1024  # au-delà, la réponse JSON est décodée hors de la boucle (ne bloque pas les autres requêtes)
_reloading: set[tuple] = set()
_tasks: set[asyncio.Task] = set()


def _tmdb_id(m: dict) -> int | None:
    for g in m.get("Guid", []) or []:
        gid = g.get("id", "")
        if gid.startswith("tmdb://"):
            try:
                return int(gid[7:])
            except ValueError:
                return None
    guid = m.get("guid", "")  # ancien agent
    if "themoviedb://" in guid:
        try:
            return int(guid.split("themoviedb://")[1].split("?")[0])
        except ValueError:
            return None
    return None


def _image(path: str | None, width: int = 300) -> str | None:
    if not path:
        return None
    return f"/api/plex/image?path={quote(path, safe='')}&width={width}"


def _plex_path(locations: list[str], path: str | None, root: str | None) -> str | None:
    """Dossier `path` (vu par Radarr / Sonarr) tel que Plex le voit, s'il est dans l'un de ses dossiers."""
    if not path:
        return None
    path = path.rstrip("/")
    for loc in locations:
        if path.startswith(loc.rstrip("/") + "/"):
            return path  # mêmes chemins des deux côtés
    root = (root or "").rstrip("/")
    if root and path.startswith(root + "/"):
        rel = path[len(root) + 1 :]
        for loc in locations:
            if loc.rstrip("/").rsplit("/", 1)[-1] == root.rsplit("/", 1)[-1]:
                return f"{loc.rstrip('/')}/{rel}"
    return None


class PlexClient:
    is_mock = False

    def __init__(self, url: str, token: str):
        self.url = url.rstrip("/")
        self.token = token.strip()
        # Les réponses dépendent du compte (vus, notes) : le cache est propre à chaque jeton
        self._ns = hashlib.sha256(self.token.encode()).hexdigest()[:12]

    async def _get(self, path: str, ttl: int = 0, **params) -> dict:
        key = ("plex", self.url, self._ns, path, tuple(sorted(params.items())))
        if ttl and (hit := cache.get(key)) is not MISS:
            return hit
        try:
            r = await http().get(
                self.url + path,
                params=params,
                headers={"X-Plex-Token": self.token, "Accept": "application/json"},
                timeout=30.0,
            )
        except httpx.HTTPError as e:
            raise ServiceError("plex", f"Serveur Plex injoignable : {e.__class__.__name__}") from e
        if r.status_code == 401:
            raise ServiceError("plex", "Token Plex invalide", 401)
        if r.status_code >= 400:
            raise ServiceError("plex", f"Erreur Plex ({r.status_code})")
        body = await asyncio.to_thread(r.json) if len(r.content) > BIG_RESPONSE else r.json()
        data = body.get("MediaContainer", {})
        if ttl:
            cache.set(key, data, ttl)
        return data

    async def identity(self) -> dict:
        data = await self._get("/identity", ttl=86400)
        return {"machine_id": data.get("machineIdentifier"), "version": data.get("version")}

    def web_url(self, machine_id: str | None, rating_key: str) -> str | None:
        if not machine_id:
            return None
        key = quote(f"/library/metadata/{rating_key}", safe="")
        return f"https://app.plex.tv/desktop/#!/server/{machine_id}/details?key={key}"

    async def sections(self) -> list[dict]:
        data = await self._get("/library/sections", ttl=600)
        return [
            {"id": d["key"], "title": d.get("title"), "type": "movie" if d.get("type") == "movie" else "tv",
             "locations": [loc["path"] for loc in d.get("Location") or [] if loc.get("path")]}
            for d in data.get("Directory", [])
            if d.get("type") in ("movie", "show")
        ]

    async def scan(self, media_type: str, path: str | None = None, root: str | None = None) -> int:
        """Demande à Plex d'analyser le dossier d'un titre que Radarr / Sonarr viennent d'importer (path : son dossier,
        root : leur dossier racine). Les chemins de Radarr / Sonarr et de Plex diffèrent souvent (/movies et
        /data/films) : le dossier est retrouvé par le nom du dossier racine ; sinon, toutes les sections du type sont
        analysées (Plex ne relit que les dossiers modifiés). Renvoie le nombre de sections analysées."""
        sections = [s for s in await self.sections() if s["type"] == media_type]
        targets = [(s, p) for s in sections if (p := _plex_path(s["locations"], path, root))]
        for s, p in targets or [(s, None) for s in sections]:
            try:
                r = await http().get(f"{self.url}/library/sections/{s['id']}/refresh", params={"path": p} if p else None,
                                     headers={"X-Plex-Token": self.token}, timeout=15.0)
            except httpx.HTTPError as e:
                raise ServiceError("plex", f"Serveur Plex injoignable : {e.__class__.__name__}") from e
            if r.status_code >= 400:
                raise ServiceError("plex", f"Erreur Plex ({r.status_code})")
        return len(targets or sections)

    async def refresh_library(self) -> list[dict]:
        """Bibliothèque relue tout de suite (un titre vient d'être ajouté)."""
        return await self._load_library(("plex", "library", self.url, self._ns), force=True)

    def _normalize(self, m: dict, section: dict, machine_id: str | None) -> dict:
        added = m.get("addedAt")
        return {
            "rating_key": m.get("ratingKey"),
            "media_type": section["type"],
            "id": _tmdb_id(m),  # id TMDB (peut être None si non apparié)
            "title": m.get("title"),
            "original_title": m.get("originalTitle"),
            "year": m.get("year"),
            "overview": m.get("summary") or "",
            "poster": _image(m.get("thumb"), 342),
            "backdrop": _image(m.get("art"), 1280),
            "added_at": datetime.fromtimestamp(added, timezone.utc).isoformat() if added else None,
            "vote_average": round(float(m.get("audienceRating") or m.get("rating") or 0), 1),
            # Notes Plex (agent Rotten Tomatoes / IMDb) : rating = critique, audienceRating = public, sur 10
            "critic_score": round(float(m["rating"]) * 10) if m.get("rating") else None,
            "audience_score": round(float(m["audienceRating"]) * 10) if m.get("audienceRating") else None,
            "release_date": m.get("originallyAvailableAt"),
            "content_rating": m.get("contentRating"),
            "duration_min": round(m["duration"] / 60000) if m.get("duration") else None,
            "view_count": m.get("viewCount", 0),
            "user_rating": round(m["userRating"]) if m.get("userRating") is not None else None,  # sur 10
            "last_viewed_at": datetime.fromtimestamp(m["lastViewedAt"], timezone.utc).isoformat() if m.get("lastViewedAt") else None,
            "episodes": m.get("leafCount"),
            "viewed_episodes": m.get("viewedLeafCount"),
            "section": section["title"],
            "section_id": section["id"],
            "plex_url": self.web_url(machine_id, m.get("ratingKey")),
            "in_plex": True,
            "theme": m.get("theme") if THEME_PATH.fullmatch(m.get("theme") or "") else None,
            "providers": [],
        }

    async def library(self) -> list[dict]:
        """Tous les films et séries, normalisés. Relus toutes les 10 min ; entre-temps, et jusqu'à 6 h, la liste
        gardée est servie aussitôt et relue en arrière-plan (la page n'attend pas Plex)."""
        key = ("plex", "library", self.url, self._ns)
        if (hit := cache.get(key)) is not MISS:
            fetched, items = hit
            if time.monotonic() - fetched > LIBRARY_FRESH:
                self._reload_later(key)
            return items
        return await self._load_library(key)

    def _reload_later(self, key: tuple) -> None:
        if key in _reloading:
            return
        _reloading.add(key)

        async def reload():
            try:
                await self._load_library(key, force=True)
            except ServiceError:
                pass  # Plex injoignable : l'ancienne liste reste servie
            finally:
                _reloading.discard(key)

        task = asyncio.get_running_loop().create_task(reload())
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)

    async def _load_library(self, key: tuple, force: bool = False) -> list[dict]:
        async with _index_lock:
            if not force and (hit := cache.get(key)) is not MISS:
                return hit[1]
            sections, ident = await asyncio.gather(self.sections(), self.identity())
            results = await asyncio.gather(
                *(self._get(f"/library/sections/{s['id']}/all", includeGuids=1) for s in sections)
            )
            items = [
                self._normalize(m, s, ident["machine_id"])
                for s, data in zip(sections, results)
                for m in data.get("Metadata", [])
            ]
            cache.set(key, (time.monotonic(), items), LIBRARY_KEEP)
            return items

    async def recent_episodes(self, days: int = 2, limit: int = 100) -> list[dict]:
        """Épisodes ajoutés sur le serveur ces derniers jours : {show_key, season, episode, added_at}."""
        since = datetime.now(timezone.utc).timestamp() - days * 86400
        out = []
        for s in await self.sections():
            if s.get("type") != "tv":
                continue
            data = await self._get(
                f"/library/sections/{s['id']}/all", type=4, sort="addedAt:desc",
                **{"X-Plex-Container-Start": 0, "X-Plex-Container-Size": limit},
            )
            for m in data.get("Metadata", []) or []:
                if (m.get("addedAt") or 0) < since:
                    break  # triés du plus récent au plus ancien
                out.append({
                    "show_key": str(m.get("grandparentRatingKey") or ""), "season": m.get("parentIndex"),
                    "episode": m.get("index"), "added_at": m.get("addedAt"),
                })
        return out

    async def quality(self, rating_key: str, media_type: str) -> dict:
        """Qualité des fichiers d'un titre (voir media_quality) : versions d'un film, groupes d'épisodes d'une série."""
        from app.services import media_quality

        if not str(rating_key).isdigit():
            raise ServiceError("plex", "Titre introuvable dans Plex", 404)
        if media_type == "movie":
            data = await self._get(f"/library/metadata/{rating_key}", ttl=3600)
            return media_quality.movie((data.get("Metadata") or [{}])[0])
        leaves = (await self._get(f"/library/metadata/{rating_key}/allLeaves", ttl=3600)).get("Metadata") or []
        keys = media_quality.samples(leaves)
        found = await asyncio.gather(*(self._get(f"/library/metadata/{k}", ttl=3600) for k in keys), return_exceptions=True)
        details = {k: (d.get("Metadata") or [{}])[0] for k, d in zip(keys, found) if isinstance(d, dict)}
        return media_quality.series(leaves, details)

    async def index(self) -> dict[tuple[str, int], dict]:
        return {(i["media_type"], i["id"]): i for i in await self.library() if i["id"]}

    async def search(self, query: str, limit: int = 20) -> list[dict]:
        q = query.lower().strip()
        items = await self.library()
        hits = [i for i in items if q in (i["title"] or "").lower() or q in (i["original_title"] or "").lower()]
        hits.sort(key=lambda i: (not (i["title"] or "").lower().startswith(q), i["title"] or ""))
        return hits[:limit]

    async def image(self, path: str, width: int) -> tuple[bytes, str]:
        # Chemin d'une image de la bibliothèque, tel que Plex le donne (/library/metadata/123/thumb/456) : rien
        # qui permette de viser une autre ressource du serveur (« .. », adresse complète, paramètres)
        if not IMAGE_PATH.fullmatch(path):
            raise ServiceError("plex", "Chemin d'image invalide", 400)
        height = int(width * 1.5)
        try:
            r = await http().get(
                f"{self.url}/photo/:/transcode",
                params={"url": path, "width": width, "height": height, "minSize": 1, "upscale": 1},
                headers={"X-Plex-Token": self.token},
                timeout=20.0,
            )
        except httpx.HTTPError as e:
            raise ServiceError("plex", "Image Plex indisponible") from e
        ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
        if r.status_code >= 400 or ctype not in IMAGE_TYPES:  # rien d'autre qu'une image n'est relayé
            raise ServiceError("plex", "Image Plex indisponible", r.status_code if r.status_code >= 400 else 404)
        return r.content, ctype

    async def theme(self, path: str) -> tuple[bytes, str]:
        """Thème musical d'un titre (MP3 de Plex), relayé : le jeton Plex ne va jamais au navigateur."""
        if not THEME_PATH.fullmatch(path or ""):
            raise ServiceError("plex", "Chemin de thème invalide", 400)
        try:
            r = await http().get(self.url + path, headers={"X-Plex-Token": self.token}, timeout=20.0)
        except httpx.HTTPError as e:
            raise ServiceError("plex", "Thème Plex indisponible") from e
        ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
        if r.status_code >= 400 or not ctype.startswith("audio/") or len(r.content) > THEME_MAX:
            raise ServiceError("plex", "Thème Plex indisponible", r.status_code if r.status_code >= 400 else 404)
        # Plex annonce ses MP3 en « audio/mpeg3 » (non standard) : Firefox refuserait de les lire
        return r.content, "audio/mpeg" if ctype in ("audio/mpeg3", "audio/x-mpeg-3", "audio/mp3") else ctype

    async def _action(self, path: str, **params) -> None:
        try:
            r = await http().get(self.url + path, params=params, headers={"X-Plex-Token": self.token}, timeout=15.0)
        except httpx.HTTPError as e:
            raise ServiceError("plex", f"Serveur Plex injoignable : {e.__class__.__name__}") from e
        if r.status_code >= 400:
            raise ServiceError("plex", f"Le serveur Plex a refusé l'action ({r.status_code})")
        cache.clear("plex")

    async def scrobble(self, rating_key: str) -> None:
        """Marque un élément de la bibliothèque comme vu."""
        await self._action("/:/scrobble", key=rating_key, identifier="com.plexapp.plugins.library")

    async def unscrobble(self, rating_key: str) -> None:
        """Marque un élément de la bibliothèque comme non vu."""
        await self._action("/:/unscrobble", key=rating_key, identifier="com.plexapp.plugins.library")

    async def rate(self, rating_key: str, rating10: int) -> None:
        await self._action("/:/rate", key=rating_key, identifier="com.plexapp.plugins.library", rating=rating10)

    async def test(self) -> dict:
        ident = await self.identity()
        sections = await self.sections()
        return {**ident, "sections": len(sections)}
