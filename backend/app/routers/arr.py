"""Radarr / Sonarr (administrateur principal) : réglages (dossiers, qualités) ; pour un titre, qualité et dossier
(changer de profil ou de catégorie, relancer le téléchargement), recherche interactive des sources et téléchargement
de celle choisie. Les demandes acceptées y sont envoyées par /requests.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.models import MediaRequest
from app.routers.requests import _TMDB_POSTER, _notify, _tmdb_raw, find_open
from app.services import arr_categories, arr_night
from app.services.arr_client import ArrClient
from app.services.context import Ctx, require_server_admin
from app.services.errors import NotConfigured, ServiceError

router = APIRouter(prefix="/arr", tags=["arr"])


@router.get("/{kind}/options")
async def options(kind: Literal["radarr", "sonarr"], ctx: Ctx = Depends(require_server_admin)):
    s = ctx.settings
    url, key = getattr(s, f"{kind}_url"), getattr(s, f"{kind}_api_key")
    if not (url and key):
        raise NotConfigured(kind, "Enregistre d'abord l'adresse et la clé API")
    return await ArrClient(kind, url, key).options()


@router.get("/{kind}/night")
async def night_journal(kind: Literal["radarr", "sonarr"], ctx: Ctx = Depends(require_server_admin)):
    """Recherche nocturne des manquants : passe en cours et dernières nuits."""
    return arr_night.journal(kind)


@router.get("/{kind}/night/preview")
async def night_preview(kind: Literal["radarr", "sonarr"], ctx: Ctx = Depends(require_server_admin)):
    """Ce que la prochaine nuit chercherait, dans l'ordre (rien n'est lancé)."""
    arr = getattr(ctx, kind)
    if arr is None:
        raise NotConfigured(kind, "Enregistre d'abord l'adresse et la clé API")
    cfg = arr_night.config_of(ctx.settings, kind)
    items = await arr_night.candidates(arr, cfg["days"], cfg["vost"])
    return {"count": len(items), "max": cfg["max"],
            "items": [{"label": i["label"], "missing": i.get("missing"), "last": i["last"], "since": i["since"], "vost": i.get("vost", False)}
                      for i in items[:cfg["max"]]]}


class QualityChange(BaseModel):
    quality_profile: int = Field(gt=0)
    replace: bool = True  # supprimer les fichiers actuels pour qu'ils soient remplacés
    seasons: list[int] | None = Field(None, max_length=100)  # séries : saisons concernées (toutes si absent)
    category: str | None = Field(None, max_length=40)  # autre catégorie : son dossier (fichiers déplacés)
    search: bool = True  # False depuis « Choix de la source » : l'administrateur choisit ensuite la source lui-même


class AddIn(BaseModel):
    """Ajout sans recherche automatique, pour choisir soi-même la source. Titre, année et affiche : pour la demande
    enregistrée en même temps (liste des demandes, « Déjà demandé »)."""

    category: str | None = Field(None, max_length=40)
    quality_profile: int | None = Field(None, gt=0)
    title: str = Field("", max_length=300)
    year: int | None = Field(None, ge=1870, le=2200)
    poster: str | None = Field(None, max_length=300)

    @field_validator("poster")
    @classmethod
    def tmdb_poster_only(cls, v: str | None) -> str | None:
        return v if v and _TMDB_POSTER.fullmatch(v) else None


class UndoIn(BaseModel):
    """Annuler l'ajout fait pour choisir la source, quand aucune n'a été choisie."""

    request_id: int = Field(gt=0)
    remove: bool = True  # le titre venait d'être ajouté (pas déjà présent avant) : le retirer


class GrabIn(BaseModel):
    guid: str = Field(min_length=1, max_length=2000)
    indexer_id: int = Field(ge=0)
    episode: int | None = Field(None, gt=0)  # épisode Sonarr cherché seul (sinon : saison)


def _arr(ctx: Ctx, media_type: str) -> ArrClient:
    kind = "radarr" if media_type == "movie" else "sonarr"
    arr = getattr(ctx, kind)
    if arr is None:
        raise NotConfigured(kind, f"{'Radarr' if kind == 'radarr' else 'Sonarr'} n'est pas configuré — voir la page Profil")
    return arr


async def _tvdb(ctx: Ctx, tmdb_id: int) -> int:
    raw = {} if ctx.tmdb.is_mock else await ctx.tmdb.detail_raw("tv", tmdb_id)
    tvdb = (raw.get("external_ids") or {}).get("tvdb_id")
    if not tvdb:
        raise ServiceError("sonarr", "Série sans identifiant TVDB : Sonarr ne peut pas l'ajouter", 422)
    return int(tvdb)


def _norm(path: str | None) -> str:
    return (path or "").rstrip("/\\")


def _category(arr: ArrClient, cat_id: str | None) -> dict:
    cat = arr_categories.find(arr.categories, cat_id)
    if cat is None:
        raise ServiceError(arr.kind, "Catégorie inconnue", 422)
    return cat


@router.get("/title/{media_type}/{tmdb_id}")
async def title_quality(media_type: Literal["movie", "tv"], tmdb_id: int, ctx: Ctx = Depends(require_server_admin)):
    """Titre dans Radarr / Sonarr : qualité et catégorie (dossier) actuelles, fichiers ou saisons, et choix possibles.
    Absent : catégorie proposée pour l'ajouter."""
    arr = _arr(ctx, media_type)
    state = await (arr.movie_state(tmdb_id) if media_type == "movie" else arr.series_state(await _tvdb(ctx, tmdb_id)))
    profiles = (await arr.options())["quality_profiles"]
    current = next((p for p in profiles if p["id"] == state.get("quality_profile")), None)
    cats = arr_categories.complete(arr.categories)
    names = {p["id"]: p["name"] for p in profiles}
    if state.get("present"):
        category = next((c["id"] for c in cats if _norm(c["root_folder"]) == _norm(state.get("root_folder"))), None)
    else:
        suggested = arr_categories.suggest(cats, await _tmdb_raw(ctx, media_type, tmdb_id))
        category = suggested["id"] if suggested else None
    return {"service": arr.kind, **state, "current": current, "category": category,
            "categories": [{"id": c["id"], "name": c["name"], "root_folder": c["root_folder"], "quality_profile": c["quality_profile"],
                            "quality_name": names.get(c["quality_profile"], "")} for c in cats],
            "quality_profiles": arr_categories.offered(profiles, arr_categories.qualities(ctx.settings, arr.kind))}


@router.post("/title/{media_type}/{tmdb_id}/quality")
async def change_quality(media_type: Literal["movie", "tv"], tmdb_id: int, body: QualityChange, ctx: Ctx = Depends(require_server_admin)):
    """Change le profil de qualité du titre, et sa catégorie (dossier, fichiers déplacés), puis relance sa recherche
    (fichiers actuels supprimés si replace)."""
    arr = _arr(ctx, media_type)
    cat = _category(arr, body.category) if body.category else None
    folder = cat["root_folder"] if cat else None
    if media_type == "movie":
        res = await arr.change_movie_quality(tmdb_id, body.quality_profile, body.replace, folder, search=body.search)
    else:
        series_type = ("anime" if cat.get("rule") == "anime" else "standard") if cat else None
        res = await arr.change_series_quality(await _tvdb(ctx, tmdb_id), body.quality_profile, body.replace, body.seasons, folder, series_type,
                                              search=body.search)
    if cat:  # demandes envoyées de ce titre : nouvelle catégorie affichée (tous les comptes : code d'administration)
        q = select(MediaRequest).where(MediaRequest.tmdb_id == tmdb_id, MediaRequest.media_type == media_type,
                                       MediaRequest.sent_to == arr.kind).execution_options(all_users=True)
        for req in ctx.db.execute(q).scalars():
            req.sent_category = cat["name"]
        ctx.db.commit()
    return res


@router.post("/title/{media_type}/{tmdb_id}/add")
async def add_title(media_type: Literal["movie", "tv"], tmdb_id: int, body: AddIn, ctx: Ctx = Depends(require_server_admin)):
    """Ajoute le titre sans lancer de recherche automatique, pour en choisir la source (recherche interactive)."""
    arr = _arr(ctx, media_type)
    cat = _category(arr, body.category) if body.category else arr_categories.suggest(
        arr_categories.complete(arr.categories), await _tmdb_raw(ctx, media_type, tmdb_id))
    if cat is None:
        raise NotConfigured(arr.kind, "Aucune catégorie complète : règle-les dans Profil → Connexions")
    profile = body.quality_profile or cat["quality_profile"]
    if media_type == "movie":
        state = await arr.add_movie(tmdb_id, cat["root_folder"], profile, search=False)
    else:
        series_type = "anime" if cat.get("rule") == "anime" else "standard"
        tvdb = await _tvdb(ctx, tmdb_id)
        state = await arr.add_series(tvdb, cat["root_folder"], profile, None, series_type, search=False)
        if state == "added":
            await arr.wait_for_episodes(tvdb)  # sources cherchées juste après : épisodes nécessaires
    # Demande enregistrée comme envoyée ; celle d'un membre en attente est acceptée (et il est prévenu)
    req = find_open(ctx, media_type, tmdb_id)
    if req is None:
        req = MediaRequest(tmdb_id=tmdb_id, media_type=media_type, title=body.title, year=body.year, poster=body.poster,
                           requested_by=ctx.user.username, status="sent")
        ctx.db.add(req)
    elif req.status == "pending" and req.user_id != ctx.user.id:
        _notify(ctx, req.user_id, req, "Ta demande « {title} » a été acceptée")
    req.status = "available" if state == "available" else "sent"
    req.sent_to, req.sent_category = arr.kind, cat["name"]
    ctx.db.commit()
    return {"state": state, "request_id": req.id}


@router.post("/title/{media_type}/{tmdb_id}/search")
async def auto_search(media_type: Literal["movie", "tv"], tmdb_id: int, ctx: Ctx = Depends(require_server_admin)):
    """Sans source choisie : laisser Radarr / Sonarr chercher et télécharger eux-mêmes."""
    arr = _arr(ctx, media_type)
    await arr.search(tmdb_id if media_type == "movie" else await _tvdb(ctx, tmdb_id))
    return {"ok": True}


@router.post("/title/{media_type}/{tmdb_id}/undo")
async def undo_add(media_type: Literal["movie", "tv"], tmdb_id: int, body: UndoIn, ctx: Ctx = Depends(require_server_admin)):
    """Aucune source choisie, ajout annulé : titre retiré de Radarr / Sonarr s'il venait d'y être ajouté (et sans
    fichier) ; la demande de l'administrateur est supprimée, celle d'un membre revient en attente."""
    req = ctx.db.get(MediaRequest, body.request_id, execution_options={"all_users": True})
    if req is None or req.tmdb_id != tmdb_id or req.media_type != media_type:
        raise HTTPException(404, "Demande introuvable")
    arr = _arr(ctx, media_type)
    state = None
    if body.remove:
        state = await arr.withdraw(tmdb_id if media_type == "movie" else await _tvdb(ctx, tmdb_id))
    if req.user_id == ctx.user.id:
        ctx.db.delete(req)
    else:
        req.status, req.sent_to, req.sent_category = "pending", "", ""
    ctx.db.commit()
    return {"ok": True, "arr": state}


class RestIn(BaseModel):
    season: int = Field(ge=0, le=500)  # saison dont la source vient d'être choisie
    download: bool  # le reste automatiquement, ou s'arrêter à cette saison pour le moment


@router.post("/title/tv/{tmdb_id}/rest")
async def series_rest(tmdb_id: int, body: RestIn, ctx: Ctx = Depends(require_server_admin)):
    """La suite d'une série après une source choisie à la main : télécharger le reste, ou s'arrêter là."""
    await _arr(ctx, "tv").follow_rest(await _tvdb(ctx, tmdb_id), body.season, body.download)
    return {"ok": True}


@router.get("/title/tv/{tmdb_id}/episodes")
async def episodes(tmdb_id: int, season: int = Query(ge=0, le=500), ctx: Ctx = Depends(require_server_admin)):
    """Épisodes d'une saison dans Sonarr (pour chercher les sources d'un seul épisode)."""
    return await _arr(ctx, "tv").episodes(await _tvdb(ctx, tmdb_id), season)


@router.get("/title/{media_type}/{tmdb_id}/releases")
async def releases(media_type: Literal["movie", "tv"], tmdb_id: int, season: int | None = Query(None, ge=0, le=500),
                   episode: int | None = Query(None, gt=0), ctx: Ctx = Depends(require_server_admin)):
    """Recherche interactive : sources trouvées par les indexeurs (film, saison ou épisode), la recommandée en premier."""
    arr = _arr(ctx, media_type)
    if media_type == "movie":
        return await arr.releases(tmdb_id)
    return await arr.releases(await _tvdb(ctx, tmdb_id), season, episode)


@router.get("/title/{media_type}/{tmdb_id}/files")
async def files(media_type: Literal["movie", "tv"], tmdb_id: int, season: int | None = Query(None, ge=0, le=500),
                episode: int | None = Query(None, gt=0), ctx: Ctx = Depends(require_server_admin)):
    """Fichiers déjà téléchargés (film, saison ou épisode), pour les comparer aux sources."""
    arr = _arr(ctx, media_type)
    if media_type == "movie":
        return await arr.files(tmdb_id)
    return await arr.files(await _tvdb(ctx, tmdb_id), season, episode)


@router.post("/title/{media_type}/{tmdb_id}/grab")
async def grab(media_type: Literal["movie", "tv"], tmdb_id: int, body: GrabIn, ctx: Ctx = Depends(require_server_admin)):
    """Télécharge la source choisie dans la recherche interactive."""
    external = tmdb_id if media_type == "movie" else await _tvdb(ctx, tmdb_id)
    await _arr(ctx, media_type).grab(body.guid, body.indexer_id, external, body.episode)
    return {"ok": True}
