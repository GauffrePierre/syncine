"""Clients Radarr (films) et Sonarr (séries) : ajout d'un titre validé par l'administrateur, puis recherche.

API v3, commune à Radarr 3 à 5 et Sonarr 3 et 4. Adresse et clé réglées par l'administrateur (réseau local) :
seule une demande acceptée (par lui, ou par un membre qu'il autorise à demander directement) arrive ici.
"""

import asyncio
import re

import httpx

from app.services import arr_categories, arr_reasons
from app.services.errors import ServiceError
from app.services.http import http

LABELS = {"radarr": "Radarr", "sonarr": "Sonarr"}
SEARCH_TIMEOUT = 150.0  # recherche interactive : tous les indexeurs interrogés, souvent 10 à 60 s


class ArrClient:
    def __init__(self, kind: str, url: str, api_key: str, categories: list[dict] | None = None):
        self.kind = kind
        self.label = LABELS[kind]
        self.url = url.rstrip("/")
        self.api_key = api_key.strip()
        self.categories = categories or []

    @property
    def ready(self) -> bool:
        """Prêt à recevoir des demandes : au moins une catégorie avec son dossier et sa qualité."""
        return bool(arr_categories.complete(self.categories))

    async def _req(self, method: str, path: str, params: dict | None = None, json: dict | None = None, timeout: float | None = None):
        try:
            r = await http().request(
                method, f"{self.url}/api/v3{path}", params=params, json=json,
                headers={"X-Api-Key": self.api_key, "Accept": "application/json"},
                **({"timeout": httpx.Timeout(timeout, connect=5.0)} if timeout else {}),
            )
        except httpx.TimeoutException as e:
            raise ServiceError(self.kind, f"{self.label} ne répond pas à temps", 504) from e
        except httpx.HTTPError as e:
            raise ServiceError(self.kind, f"{self.label} injoignable : {e.__class__.__name__}") from e
        if r.status_code in (401, 403):
            raise ServiceError(self.kind, f"Clé API {self.label} invalide", 401)
        if r.status_code >= 400:
            # 404 gardé tel quel (titre ou source introuvable) ; le reste est une panne du service
            raise ServiceError(self.kind, f"Erreur {self.label} ({r.status_code}){_reason(r)}", 404 if r.status_code == 404 else 502)
        try:
            return r.json() if r.content else None
        except ValueError as e:  # page HTML : mauvaise adresse (ou base d'URL manquante)
            raise ServiceError(self.kind, f"Réponse inattendue : est-ce bien l'adresse de {self.label} ?") from e

    async def test(self) -> dict:
        status = await self._req("GET", "/system/status") or {}
        if status.get("appName", self.label).lower() != self.kind:
            raise ServiceError(self.kind, f"Cette adresse est celle de {status.get('appName')}, pas de {self.label}")
        return {"version": status.get("version"), **await self.options()}

    async def options(self) -> dict:
        """Dossiers de destination et profils de qualité, au choix de l'administrateur."""
        folders = await self._req("GET", "/rootfolder") or []
        profiles = await self._req("GET", "/qualityprofile") or []
        return {
            "root_folders": [{"path": f["path"], "free": f.get("freeSpace")} for f in folders if f.get("path")],
            "quality_profiles": [{"id": p["id"], "name": p.get("name", "")} for p in profiles if p.get("id")],
        }

    async def _command(self, name: str, **body) -> None:
        await self._req("POST", "/command", json={"name": name, **body})

    # --- Radarr ---------------------------------------------------------------------------------

    async def add_movie(self, tmdb_id: int, root_folder: str, quality_profile: int, search: bool = True) -> str:
        """Ajoute le film (surveillé, recherche lancée sauf search=False) ; déjà présent : relance la recherche.
        Renvoie "available" (fichier déjà là), "searching", "listed" (déjà présent, sans recherche) ou "added"."""
        existing = await self._req("GET", "/movie", params={"tmdbId": tmdb_id}) or []
        if existing:
            movie = existing[0]
            if movie.get("hasFile"):
                return "available"
            if not movie.get("monitored"):
                await self._req("PUT", f"/movie/{movie['id']}", json={**movie, "monitored": True})
            if not search:  # choix de la source : pas de recherche automatique
                return "listed"
            await self._command("MoviesSearch", movieIds=[movie["id"]])
            return "searching"
        found = await self._req("GET", "/movie/lookup/tmdb", params={"tmdbId": tmdb_id})
        if not found:
            raise ServiceError(self.kind, "Film introuvable dans Radarr", 404)
        await self._req("POST", "/movie", json={
            **found, "qualityProfileId": quality_profile, "rootFolderPath": root_folder, "monitored": True,
            # Pas avant la sortie (numérique ou physique) : une demande faite pendant le cinéma attend son tour
            "minimumAvailability": "released", "addOptions": {"searchForMovie": search},
        })
        return "added"

    # --- Sonarr ---------------------------------------------------------------------------------

    async def add_series(self, tvdb_id: int, root_folder: str, quality_profile: int, seasons: list[int] | None = None,
                         series_type: str = "standard", search: bool = True) -> str:
        """Ajoute la série avec les saisons demandées (toutes si None, hors épisodes spéciaux), recherche lancée.
        series_type « anime » : numérotation absolue des animes. Déjà présente : surveille aussi ces saisons et relance
        la recherche."""
        def wanted(n: int) -> bool:
            return n > 0 and (seasons is None or n in seasons)

        existing = await self._req("GET", "/series", params={"tvdbId": tvdb_id}) or []
        if existing:
            series = existing[0]
            series["monitored"] = True
            for s in series.get("seasons", []):
                s["monitored"] = s.get("monitored", False) or wanted(s["seasonNumber"])
            await self._req("PUT", f"/series/{series['id']}", json=series)
            if not search:
                return "listed"
            await self._command("SeriesSearch", seriesId=series["id"])
            return "searching"
        found = await self._req("GET", "/series/lookup", params={"term": f"tvdb:{tvdb_id}"}) or []
        if not found:
            raise ServiceError(self.kind, "Série introuvable dans Sonarr", 404)
        series = found[0]
        body = {
            **series, "qualityProfileId": quality_profile, "rootFolderPath": root_folder, "monitored": True,
            "seriesType": series_type, "seasonFolder": True, "seasons": [{**s, "monitored": wanted(s["seasonNumber"])} for s in series.get("seasons", [])],
            "addOptions": {"searchForMissingEpisodes": search, "ignoreEpisodesWithFiles": True},
        }
        status = await self._req("GET", "/system/status") or {}
        if str(status.get("version", "")).startswith("3."):  # Sonarr 3 exige aussi un profil de langue
            langs = await self._req("GET", "/languageprofile") or []
            if langs:
                body["languageProfileId"] = langs[0]["id"]
        await self._req("POST", "/series", json=body)
        return "added"

    # --- Changer la qualité d'un titre déjà présent --------------------------------------------

    async def movie_state(self, tmdb_id: int) -> dict:
        """Film dans Radarr : profil de qualité et fichier actuels."""
        found = await self._req("GET", "/movie", params={"tmdbId": tmdb_id}) or []
        if not found:
            return {"present": False}
        m = found[0]
        f = m.get("movieFile") or {}
        return {"present": True, "quality_profile": m.get("qualityProfileId"), "root_folder": _root(m),
                "files": [_file(f)] if m.get("hasFile") and f else []}

    async def series_state(self, tvdb_id: int) -> dict:
        """Série dans Sonarr : profil de qualité, et saisons avec leur nombre d'épisodes téléchargés."""
        found = await self._req("GET", "/series", params={"tvdbId": tvdb_id}) or []
        if not found:
            return {"present": False}
        sr = found[0]
        seasons = [{"number": x["seasonNumber"], "files": (x.get("statistics") or {}).get("episodeFileCount", 0),
                    "episodes": (x.get("statistics") or {}).get("totalEpisodeCount", 0), "monitored": bool(x.get("monitored"))}
                   for x in sr.get("seasons", []) if x.get("seasonNumber", 0) > 0]
        return {"present": True, "quality_profile": sr.get("qualityProfileId"), "root_folder": _root(sr), "seasons": seasons}

    async def change_movie_quality(self, tmdb_id: int, quality_profile: int, replace: bool, root_folder: str | None = None,
                                   search: bool = True) -> dict:
        """Nouveau profil de qualité (et dossier de destination), puis recherche. replace : le fichier actuel est supprimé
        d'abord, pour qu'un fichier de la nouvelle qualité le remplace même si elle est « moins bonne » (Radarr ne cherche
        sinon que mieux). Autre dossier : Radarr y déplace le fichier existant. search=False (choix de la source) : pas de
        recherche automatique."""
        found = await self._req("GET", "/movie", params={"tmdbId": tmdb_id}) or []
        if not found:
            raise ServiceError(self.kind, "Ce film n'est pas dans Radarr", 404)
        movie = found[0]
        file_id = (movie.get("movieFile") or {}).get("id") if movie.get("hasFile") else None
        deleted = 0
        if replace and file_id:  # avant un éventuel déplacement : Radarr retrouve le fichier à son chemin actuel
            await self._req("DELETE", f"/moviefile/{file_id}")
            deleted = 1
        body = {**movie, "qualityProfileId": quality_profile, "monitored": True}
        path = _moved(movie, root_folder)
        if path:
            body.update(path=path, rootFolderPath=root_folder)
        await self._req("PUT", f"/movie/{movie['id']}", params={"moveFiles": "true"} if path else None, json=body)
        # Simple déplacement, même qualité : rien à chercher
        search = search and (deleted or not file_id or quality_profile != movie.get("qualityProfileId"))
        if search:
            await self._command("MoviesSearch", movieIds=[movie["id"]])
        return {"deleted": deleted, "moved": bool(path), "searching": bool(search)}

    async def change_series_quality(self, tvdb_id: int, quality_profile: int, replace: bool, seasons: list[int] | None = None,
                                    root_folder: str | None = None, series_type: str | None = None, search: bool = True) -> dict:
        """Nouveau profil de qualité (et dossier, type de série) pour la série, puis recherche des saisons choisies
        (toutes si None). replace : leurs fichiers sont supprimés d'abord, pour être remplacés. Autre dossier : Sonarr y
        déplace les fichiers restants. search=False (choix de la source) : pas de recherche automatique."""
        found = await self._req("GET", "/series", params={"tvdbId": tvdb_id}) or []
        if not found:
            raise ServiceError(self.kind, "Cette série n'est pas dans Sonarr", 404)
        series = found[0]
        chosen = {x["seasonNumber"] for x in series.get("seasons", []) if x.get("seasonNumber", 0) > 0 and (seasons is None or x["seasonNumber"] in seasons)}
        deleted = 0
        if replace:
            files = await self._req("GET", "/episodefile", params={"seriesId": series["id"]}) or []
            ids = [f["id"] for f in files if f.get("seasonNumber") in chosen]
            if ids:
                await self._req("DELETE", "/episodefile/bulk", json={"episodeFileIds": ids})
                deleted = len(ids)
        for x in series.get("seasons", []):
            if x.get("seasonNumber") in chosen:
                x["monitored"] = True
        body = {**series, "qualityProfileId": quality_profile, "monitored": True}
        if series_type:
            body["seriesType"] = series_type
        path = _moved(series, root_folder)
        if path:
            body.update(path=path, rootFolderPath=root_folder)
        await self._req("PUT", f"/series/{series['id']}", params={"moveFiles": "true"} if path else None, json=body)
        search = search and (deleted or quality_profile != series.get("qualityProfileId") or not path)
        if search:
            if seasons is None:
                await self._command("SeriesSearch", seriesId=series["id"])
            else:
                for n in sorted(chosen):
                    await self._command("SeasonSearch", seriesId=series["id"], seasonNumber=n)
        return {"deleted": deleted, "moved": bool(path), "searching": bool(search)}

    # --- Recherche interactive ---------------------------------------------------------------

    async def _movie_id(self, tmdb_id: int) -> int:
        found = await self._req("GET", "/movie", params={"tmdbId": tmdb_id}) or []
        if not found:
            raise ServiceError(self.kind, "Ce film n'est pas dans Radarr", 404)
        return found[0]["id"]

    async def _series_id(self, tvdb_id: int) -> int:
        found = await self._req("GET", "/series", params={"tvdbId": tvdb_id}) or []
        if not found:
            raise ServiceError(self.kind, "Cette série n'est pas dans Sonarr", 404)
        return found[0]["id"]

    async def episodes(self, tvdb_id: int, season: int) -> list[dict]:
        """Épisodes d'une saison (pour chercher les sources d'un seul épisode)."""
        series_id = await self._series_id(tvdb_id)
        eps = await self._req("GET", "/episode", params={"seriesId": series_id, "seasonNumber": season}) or []
        return [{"id": e["id"], "number": e.get("episodeNumber"), "title": e.get("title") or "", "has_file": bool(e.get("hasFile"))}
                for e in sorted(eps, key=lambda e: e.get("episodeNumber") or 0) if e.get("seasonNumber") == season]

    async def wait_for_episodes(self, tvdb_id: int, tries: int = 10, delay: float = 1.0) -> bool:
        """Série tout juste ajoutée : Sonarr charge ses épisodes en arrière-plan (quelques secondes). Sans eux, une
        recherche de sources reviendrait vide : on les attend (10 s au plus)."""
        series_id = await self._series_id(tvdb_id)
        for i in range(tries):
            if await self._req("GET", "/episode", params={"seriesId": series_id}):
                return True
            if i < tries - 1:
                await asyncio.sleep(delay)
        return False

    async def releases(self, external_id: int, season: int | None = None, episode_id: int | None = None) -> dict:
        """Sources trouvées par les indexeurs, dans l'ordre de préférence de Radarr / Sonarr. La recommandée est la
        première acceptée : celle que le service prendrait de lui-même. Film : external_id = TMDB ; série : TVDB
        (une saison, ou un épisode)."""
        if self.kind == "radarr":
            params = {"movieId": await self._movie_id(external_id)}
        elif episode_id:
            params = {"episodeId": episode_id}
        else:
            params = {"seriesId": await self._series_id(external_id), "seasonNumber": 1 if season is None else season}
        found = await self._req("GET", "/release", params=params, timeout=SEARCH_TIMEOUT) or []
        if not episode_id:  # raisons des refus, pour l'onglet Demandes (arr_why)
            from app.services import arr_why

            arr_why.record(self.kind, params.get("movieId") or params.get("seriesId"), found)
        results = [_release(r, i) for i, r in enumerate(found) if r.get("guid")]
        best = next((r for r in results if r["approved"]), None)
        return {"results": results, "recommended": best["guid"] if best else None}

    async def files(self, external_id: int, season: int | None = None, episode_id: int | None = None) -> list[dict]:
        """Fichiers déjà là, à comparer aux sources : le film, ou les épisodes de la saison (ou d'un seul épisode)."""
        if self.kind == "radarr":
            found = await self._req("GET", "/movie", params={"tmdbId": external_id}) or []
            m = found[0] if found else {}
            return [_owned(m["movieFile"])] if m.get("hasFile") and m.get("movieFile") else []
        series_id = await self._series_id(external_id)
        eps = await self._req("GET", "/episode", params={"seriesId": series_id, "seasonNumber": 1 if season is None else season}) or []
        numbers: dict[int, list[int]] = {}
        for e in eps:
            if e.get("episodeFileId") and (not episode_id or e.get("id") == episode_id):
                numbers.setdefault(e["episodeFileId"], []).append(e.get("episodeNumber") or 0)
        if not numbers:
            return []
        files = await self._req("GET", "/episodefile", params={"seriesId": series_id}) or []
        owned = [_owned(f, sorted(numbers[f["id"]])) for f in files if f.get("id") in numbers]
        return sorted(owned, key=lambda f: f["episodes"])

    async def withdraw(self, external_id: int) -> str:
        """Demande annulée : téléchargements en cours arrêtés (retirés du client de téléchargement), puis titre retiré
        s'il n'a encore aucun fichier. Avec des fichiers : ils sont gardés, le titre aussi, mais plus surveillé (rien
        d'autre ne se télécharge). Film : TMDB ; série : TVDB. Renvoie "absent", "kept" ou "removed"."""
        if self.kind == "radarr":
            found = await self._req("GET", "/movie", params={"tmdbId": external_id}) or []
            if not found:
                return "absent"
            item = found[0]
            has_files = bool(item.get("hasFile"))
            where, path, exclusion = {"movieId": item["id"]}, f"/movie/{item['id']}", "addImportExclusion"
        else:
            found = await self._req("GET", "/series", params={"tvdbId": external_id}) or []
            if not found:
                return "absent"
            item = found[0]
            has_files = bool(await self._req("GET", "/episodefile", params={"seriesId": item["id"]}))
            where, path, exclusion = {"seriesId": item["id"]}, f"/series/{item['id']}", "addImportListExclusion"
        await self._cancel_downloads(where)
        if has_files:
            await self._req("PUT", path, json={**item, "monitored": False})
            return "kept"
        await self._req("DELETE", path, params={"deleteFiles": "false", exclusion: "false"})
        return "removed"

    async def _cancel_downloads(self, where: dict) -> None:
        """Téléchargements en cours du titre retirés de la file et du client (un pack de saison apparaît une fois par
        épisode : un seul retrait par téléchargement ; déjà parti : rien à faire)."""
        seen = set()
        for q in await self._req("GET", "/queue/details", params=where) or []:
            key = q.get("downloadId") or q.get("id")
            if not q.get("id") or key in seen:
                continue
            seen.add(key)
            try:
                await self._req("DELETE", f"/queue/{q['id']}", params={"removeFromClient": "true", "blocklist": "false"})
            except ServiceError as e:
                if e.status != 404:
                    raise

    async def search(self, external_id: int) -> None:
        """Recherche automatique : Radarr / Sonarr choisissent et téléchargent eux-mêmes (saisons surveillées)."""
        if self.kind == "radarr":
            await self._command("MoviesSearch", movieIds=[await self._movie_id(external_id)])
        else:
            await self._command("SeriesSearch", seriesId=await self._series_id(external_id))

    async def follow_rest(self, tvdb_id: int, season: int, download: bool) -> None:
        """Après la source choisie pour une saison : la suite de la série. download : toutes les saisons surveillées
        (nouvelles comprises) et recherche lancée. Sinon : seules cette saison et celles qui ont déjà des fichiers restent
        surveillées, les nouvelles saisons ne le seront pas (la recherche nocturne et le flux RSS n'y touchent plus)."""
        found = await self._req("GET", "/series", params={"tvdbId": tvdb_id}) or []
        if not found:
            raise ServiceError(self.kind, "Cette série n'est pas dans Sonarr", 404)
        series = found[0]
        series["monitored"] = True
        for s in series.get("seasons", []):
            n, files = s["seasonNumber"], (s.get("statistics") or {}).get("episodeFileCount", 0)
            if n > 0:
                s["monitored"] = download or n == season or files > 0
        series["monitorNewItems"] = "all" if download else "none"  # Sonarr 4 (ignoré par Sonarr 3)
        await self._req("PUT", f"/series/{series['id']}", json=series)
        if download:
            await self._command("SeriesSearch", seriesId=series["id"])

    async def grab(self, guid: str, indexer_id: int, external_id: int | None = None, episode_id: int | None = None) -> None:
        """Télécharge la source choisie (envoyée au client de téléchargement), même refusée par les règles du service.
        Radarr / Sonarr ne la gardent que 30 min après la recherche. Le titre (film, série, ou épisode cherché) part
        avec elle : une source au nom inconnu (titre traduit, « Unknown Series ») est alors rattachée à ce titre au
        lieu d'être refusée ; Radarr / Sonarr l'ignorent quand ils ont reconnu la source eux-mêmes."""
        body: dict = {"guid": guid, "indexerId": indexer_id}
        if external_id:
            if self.kind == "radarr":
                body["movieId"] = await self._movie_id(external_id)
            else:
                body["seriesId"] = await self._series_id(external_id)
                if episode_id:
                    body["episodeId"] = episode_id
        try:
            await self._req("POST", "/release", json=body, timeout=60.0)
        except ServiceError as e:
            if e.status == 404:
                raise _grab_error(self.kind, e) from e
            raise


def _grab_error(kind: str, e: ServiceError) -> ServiceError:
    """404 au téléchargement : source sortie du cache (recherche trop ancienne), ou source que le service ne sait
    pas rattacher au titre (« Unable to find matching series / parse episodes »)."""
    if "unable to" in e.message.lower():
        text = "Radarr ne sait pas à quel film rattacher cette source" if kind == "radarr" else \
            "Sonarr ne sait pas à quels épisodes rattacher cette source"
        return ServiceError(kind, text, 422)
    return ServiceError(kind, "Source expirée : relance la recherche", 410)


def _file(f: dict) -> dict:
    return {"quality": ((f.get("quality") or {}).get("quality") or {}).get("name"), "size_gb": round((f.get("size") or 0) / 1e9, 1) or None}


def _root(item: dict) -> str | None:
    """Dossier racine du titre (celui de sa catégorie)."""
    if item.get("rootFolderPath"):
        return item["rootFolderPath"]
    path = (item.get("path") or "").rstrip("/\\")
    return re.split(r"[\\/](?=[^\\/]*$)", path)[0] if path else None


def _same(a: str | None, b: str | None) -> bool:
    return (a or "").rstrip("/\\") == (b or "").rstrip("/\\")


def _moved(item: dict, root_folder: str | None) -> str | None:
    """Nouveau chemin du titre (même nom de dossier) s'il change de dossier racine ; None sinon."""
    if not root_folder or _same(_root(item), root_folder) or not item.get("path"):
        return None
    name = re.split(r"[\\/]", item["path"].rstrip("/\\"))[-1]
    sep = "\\" if "\\" in root_folder and "/" not in root_folder else "/"
    return f"{root_folder.rstrip('/\\')}{sep}{name}"


def _reason_text(x) -> str:
    return x if isinstance(x, str) else str((x or {}).get("message") or (x or {}).get("reason") or "")


def _release(r: dict, rank: int) -> dict:
    """Source d'un indexeur, réduite à ce que la liste affiche."""
    q = (r.get("quality") or {}).get("quality") or {}
    return {
        "guid": str(r["guid"]), "indexer_id": r.get("indexerId"), "title": r.get("title") or "", "indexer": r.get("indexer") or "",
        "quality": q.get("name") or "", "resolution": q.get("resolution") or 0, "size": r.get("size") or 0,
        "age_hours": r.get("ageHours") if r.get("ageHours") is not None else (r.get("age") or 0) * 24,
        "protocol": r.get("protocol") or "", "seeders": r.get("seeders"), "leechers": r.get("leechers"),
        "languages": [x.get("name") for x in r.get("languages") or [] if isinstance(x, dict) and x.get("name")],
        "score": r.get("customFormatScore") or 0, "formats": [x.get("name") for x in r.get("customFormats") or [] if isinstance(x, dict) and x.get("name")],
        "approved": bool(r.get("approved")),
        "rejections": [arr_reasons.translate(t) for t in (_reason_text(x) for x in r.get("rejections") or []) if t][:6],
        "full_season": bool(r.get("fullSeason")), "episodes": r.get("episodeNumbers") or [], "rank": rank,
    }


def _owned(f: dict, episodes: list[int] | None = None) -> dict:
    """Fichier déjà téléchargé, présenté comme une source pour la comparaison."""
    mi = f.get("mediaInfo") or {}
    q = (f.get("quality") or {}).get("quality") or {}
    channels = mi.get("audioChannels")
    return {
        "name": f.get("sceneName") or re.split(r"[\\/]", f.get("relativePath") or f.get("path") or "")[-1],
        "quality": q.get("name") or "", "resolution": q.get("resolution") or 0, "size": f.get("size") or 0,
        "languages": [x.get("name") for x in f.get("languages") or [] if isinstance(x, dict) and x.get("name")],
        "score": f.get("customFormatScore") or 0, "formats": [x.get("name") for x in f.get("customFormats") or [] if isinstance(x, dict) and x.get("name")],
        "video": " ".join(x for x in (mi.get("videoCodec"), mi.get("videoDynamicRangeType")) if x),
        "audio": " ".join(x for x in (mi.get("audioCodec"), f"{channels:g}" if isinstance(channels, (int, float)) and channels else None) if x),
        "episodes": episodes or [],
    }


def _reason(r: httpx.Response) -> str:
    """Motif renvoyé par Radarr / Sonarr (liste d'erreurs de validation ou message), court."""
    try:
        data = r.json()
    except ValueError:
        return ""
    if isinstance(data, list) and data and isinstance(data[0], dict):
        msg = data[0].get("errorMessage")
    elif isinstance(data, dict):
        msg = data.get("message")
    else:
        msg = None
    return f" : {str(msg)[:200]}" if msg else ""
