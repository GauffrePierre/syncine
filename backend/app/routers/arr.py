"""Radarr / Sonarr (administrateur principal) : réglages (dossiers, qualités), et qualité d'un titre déjà présent
(changer de profil et relancer le téléchargement). Les demandes acceptées y sont envoyées par /requests.
"""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.services import arr_categories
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


class QualityChange(BaseModel):
    quality_profile: int = Field(gt=0)
    replace: bool = True  # supprimer les fichiers actuels pour qu'ils soient remplacés
    seasons: list[int] | None = Field(None, max_length=100)  # séries : saisons concernées (toutes si absent)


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


@router.get("/title/{media_type}/{tmdb_id}")
async def title_quality(media_type: Literal["movie", "tv"], tmdb_id: int, ctx: Ctx = Depends(require_server_admin)):
    """Titre dans Radarr / Sonarr : qualité actuelle, fichiers ou saisons, et qualités possibles."""
    arr = _arr(ctx, media_type)
    state = await (arr.movie_state(tmdb_id) if media_type == "movie" else arr.series_state(await _tvdb(ctx, tmdb_id)))
    profiles = (await arr.options())["quality_profiles"]
    current = next((p for p in profiles if p["id"] == state.get("quality_profile")), None)
    return {"service": arr.kind, **state, "current": current,
            "quality_profiles": arr_categories.offered(profiles, arr_categories.qualities(ctx.settings, arr.kind))}


@router.post("/title/{media_type}/{tmdb_id}/quality")
async def change_quality(media_type: Literal["movie", "tv"], tmdb_id: int, body: QualityChange, ctx: Ctx = Depends(require_server_admin)):
    """Change le profil de qualité du titre et relance sa recherche (fichiers actuels supprimés si replace)."""
    arr = _arr(ctx, media_type)
    if media_type == "movie":
        return await arr.change_movie_quality(tmdb_id, body.quality_profile, body.replace)
    return await arr.change_series_quality(await _tvdb(ctx, tmdb_id), body.quality_profile, body.replace, body.seasons)
