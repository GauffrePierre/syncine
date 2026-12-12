"""Reportages en VOSTFR : acceptés quand aucune version française n'est sortie quelques jours après leur disponibilité.

Un documentaire étranger sort souvent des semaines, voire jamais, en version française, alors que la VOSTFR (son
original, sous-titres français) est là dès le premier jour. Les profils de Radarr / Sonarr la refusent d'habitude
(langue du profil, formats « VOSTFR » / « langue insuffisante » au score éliminatoire). Réglage « vost » de la
recherche de nuit (heures, 0 = jamais) : passé ce délai après la disponibilité du titre (ou son ajout, si plus tard),
un titre du genre « Documentary » (genres de Radarr / Sonarr) dont la recherche de nuit n'a rien donné reçoit une
source VOSTFR choisie par SynCiné.

Seules ces raisons de refus sont levées : la langue (« French is wanted, but found English ») et le score des formats,
recalculé sans les formats de langue. Ceux-ci sont trouvés par Radarr / Sonarr eux-mêmes : formats lus par /parse
sur le nom de la source, moins ceux lus sur le même nom en version française (VOSTFR remplacé par MULTi.VFF) ; le
score sans eux doit atteindre le minimum du profil. Toute autre raison (taille, qualité hors profil, liste noire…)
écarte la source, comme d'habitude. Le nom doit annoncer des sous-titres français (VOSTFR, VOST, SUBFRENCH, STFR) :
une VO sans sous-titres n'est jamais prise. Préférence : score recalculé, puis qualité, puis nombre de sources.
"""

import logging
import re
from datetime import datetime, timedelta

from app.services.arr_client import SEARCH_TIMEOUT, ArrClient, _reason_text
from app.services.arr_titles import choose, send, wanted_episodes
from app.services.errors import ServiceError

log = logging.getLogger(__name__)

SUBS = re.compile(r"\b(VOSTFR|VOST|SUBFRENCH|STFR)\b", re.I)
DOC = "documentary"
CHECKED = 12  # sources examinées au plus (deux lectures /parse chacune)


def is_doc(item: dict) -> bool:
    """Film ou série du genre documentaire (genres de Radarr / Sonarr, en anglais)."""
    return any(str(g).lower() == DOC for g in item.get("genres") or [])


def due(since: datetime | None, added: datetime | None, hours: int) -> datetime | None:
    """Moment où la VOSTFR devient acceptable : disponibilité (ou ajout, si plus tard) + délai. None : réglage coupé."""
    start = max((d for d in (since, added) if d), default=None)
    return start + timedelta(hours=hours) if hours and start else None


def _allowed(reason: str) -> bool:
    t = reason.lower()
    return ("custom formats" in t and "below" in t) or "is wanted, but found" in t


async def _profile(client: ArrClient, profile_id: int) -> dict:
    prof = await client._req("GET", f"/qualityprofile/{profile_id}") or {}
    return {"min": prof.get("minFormatScore") or 0, "scores": {f.get("name"): f.get("score") or 0 for f in prof.get("formatItems") or []}}


def _maybe(r: dict) -> bool:
    """Source VOSTFR refusée seulement pour sa langue ou son score (vérifications sans appel)."""
    reasons = [_reason_text(x) for x in r.get("rejections") or []]
    return (bool(r.get("guid")) and not r.get("approved") and bool(reasons) and all(_allowed(x) for x in reasons)
            and bool(SUBS.search(r.get("title") or "")) and not (r.get("protocol") == "torrent" and not r.get("seeders")))


async def score_without_language(client: ArrClient, r: dict, prof: dict) -> int:
    """Score des formats de la source, sans les formats qui la pénalisent parce qu'elle n'est pas en français."""
    title = r.get("title") or ""
    names = [{f.get("name") for f in (await client._req("GET", "/parse", params={"title": t}) or {}).get("customFormats") or []}
             for t in (title, SUBS.sub("MULTi.VFF", title))]
    return (r.get("customFormatScore") or 0) - sum(prof["scores"].get(n, 0) for n in names[0] - names[1])


async def _acceptable(client: ArrClient, found: list[dict], prof: dict) -> list[tuple[int, dict]]:
    out = []
    for r in [r for r in found if _maybe(r)][:CHECKED]:
        score = await score_without_language(client, r, prof)
        if score >= prof["min"]:
            out.append((score, r))
    return out


async def movie(client: ArrClient, m: dict, found: list[dict] | None = None) -> list[str]:
    """Un film : la meilleure source VOSTFR acceptable, envoyée au téléchargement. found : sources d'une recherche
    interactive déjà faite (sinon, nouvelle recherche)."""
    prof = await _profile(client, m["qualityProfileId"])
    if found is None:
        found = await client._req("GET", "/release", params={"movieId": m["id"]}, timeout=SEARCH_TIMEOUT) or []
    ok = await _acceptable(client, found, prof)
    if not ok:
        return []
    _, best = max(ok, key=lambda x: (x[0], x[1].get("qualityWeight") or 0, x[1].get("seeders") or 0))
    try:
        await client._req("POST", "/release", json={"guid": best["guid"], "indexerId": best.get("indexerId"), "movieId": m["id"]}, timeout=60.0)
    except ServiceError as e:
        log.info("Reportage en VOSTFR : « %s » non envoyé (%s)", best.get("title"), e.message)
        return []
    log.info("Reportage en VOSTFR : « %s » envoyé au téléchargement (%s)", best.get("title"), m.get("title"))
    return [best["title"]]


async def season(client: ArrClient, series: dict, number: int, found: list[dict] | None = None) -> list[str]:
    """Une saison : les meilleures sources VOSTFR acceptables (saison complète si toute la saison manque)."""
    eps, wanted = await wanted_episodes(client, series["id"], number)
    if not wanted:
        return []
    prof = await _profile(client, series["qualityProfileId"])
    if found is None:
        found = await client._req("GET", "/release", params={"seriesId": series["id"], "seasonNumber": number}, timeout=SEARCH_TIMEOUT) or []
    found = [r for r in found if (r.get("mappedSeasonNumber") or r.get("seasonNumber")) == number]
    ok = []
    for score, r in await _acceptable(client, found, prof):
        full = bool(r.get("fullSeason"))
        nums = list(wanted) if full else r.get("mappedEpisodeNumbers") or r.get("episodeNumbers") or []
        if nums:
            ok.append(((score, r.get("qualityWeight") or 0, r.get("seeders") or 0), nums, full, r))
    label = f"{series.get('title')} S{number:02d}"
    return [r["title"] for r in choose(ok, wanted, len(wanted) == len(eps))
            if await send(client, r, series["id"], "Reportage en VOSTFR", label)]
