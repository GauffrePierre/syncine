import json
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

from app.models import UserSettings
from app.services import arr_categories, arr_night

SECRET_FIELDS = (
    "tmdb_api_key", "plex_token", "trakt_client_secret", "seerr_api_key", "youtube_api_key", "jellyfin_api_key", "radarr_api_key",
    "sonarr_api_key",
)


def _nav_order(raw: str) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except ValueError:
        return []
    return [k for k in value if isinstance(k, str)] if isinstance(value, list) else []


def mask(value: str) -> str | None:
    if not value:
        return None
    return "••••" + value[-4:] if len(value) > 8 else "••••"


class SettingsOut(BaseModel):
    language: str
    plex_url: str
    plex_server_name: str
    plex_machine_id: str
    plex_account_connected: bool
    trakt_client_id: str
    trakt_username: str
    trakt_connected: bool
    seerr_url: str
    radarr_url: str
    radarr_categories: list[dict]
    radarr_qualities: list[int]
    radarr_night: dict
    sonarr_url: str
    sonarr_categories: list[dict]
    sonarr_qualities: list[int]
    sonarr_night: dict
    letterboxd_username: str
    justwatch_enabled: bool
    cinemas: list[dict]
    cinema_films_only: bool
    auto_sync: bool
    hide_seen: bool
    share_watchlist: bool
    admins_full_access: bool
    share_taste: bool
    autoplay_trailers: bool
    play_themes: bool
    family_kids: list[str]
    recent_days: int
    onboarding: str
    nav_order: list[str]
    notify_availability: bool
    notify_new_episodes: bool
    notify_services: bool
    notify_episode_via: list[str]
    notify_episode_when: list[str]
    notify_movie_via: list[str]
    country_code: str
    active_platforms: list[int]
    theme: str
    ui_language: str
    # Les secrets ne sont jamais renvoyés en clair : seulement un aperçu masqué (ou null)
    secrets: dict[str, str | None]

    @classmethod
    def from_model(cls, s: UserSettings, admin: bool = True, has_plex: bool = True) -> "SettingsOut":
        return cls(
            language=s.language,
            plex_url=s.plex_url if admin else "",
            # Serveur Plex de l'admin : invisible pour un membre sans Plex
            plex_server_name=s.plex_server_name if has_plex else "",
            plex_machine_id=s.plex_machine_id if has_plex else "",
            plex_account_connected=bool(s.plex_account_token),
            trakt_client_id=s.trakt_client_id,
            trakt_username=s.trakt_username,
            trakt_connected=bool(s.trakt_access_token),
            seerr_url=s.seerr_url if admin else "",
            radarr_url=s.radarr_url if admin else "",
            radarr_categories=arr_categories.load(s, "radarr") if admin else [],
            radarr_qualities=arr_categories.qualities(s, "radarr") if admin else [],
            radarr_night=arr_night.config_of(s, "radarr") if admin else {},
            sonarr_url=s.sonarr_url if admin else "",
            sonarr_categories=arr_categories.load(s, "sonarr") if admin else [],
            sonarr_qualities=arr_categories.qualities(s, "sonarr") if admin else [],
            sonarr_night=arr_night.config_of(s, "sonarr") if admin else {},
            letterboxd_username=s.letterboxd_username,
            justwatch_enabled=s.justwatch_enabled,
            cinemas=s.cinema_list,
            cinema_films_only=s.cinema_films_only,
            auto_sync=s.auto_sync,
            hide_seen=s.hide_seen,
            share_watchlist=s.share_watchlist,
            admins_full_access=bool(s.admins_full_access),
            share_taste=s.share_taste,
            autoplay_trailers=s.autoplay_trailers,
            play_themes=s.play_themes,
            family_kids=s.kids,
            recent_days=s.recent_days,
            onboarding=s.onboarding or "done",
            nav_order=_nav_order(s.nav_order),
            notify_availability=s.notify_availability,
            notify_new_episodes=s.notify_new_episodes,
            notify_services=s.notify_services,
            notify_episode_via=s.episode_via,
            notify_episode_when=s.episode_when,
            notify_movie_via=s.movie_via,
            country_code=s.country_code,
            active_platforms=s.platforms,
            theme=s.theme,
            ui_language=s.ui_language or "fr",
            # Un membre voit seulement si les clés du serveur existent, jamais leur aperçu
            secrets={f: mask(getattr(s, f)) if admin else ("••••" if getattr(s, f) else None) for f in SECRET_FIELDS},
        )


Text = Annotated[str, StringConstraints(max_length=500)]  # clés, jetons, adresses : jamais plus


class ArrCategory(BaseModel):
    """Catégorie Radarr / Sonarr : dossier de destination et qualité par défaut, proposée pour un genre."""

    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,40}$")]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
    rule: Literal[arr_categories.RULES] = "default"
    root_folder: Annotated[str, StringConstraints(max_length=500)] = ""
    quality_profile: int = Field(default=0, ge=0)


class NightSearch(BaseModel):
    """Recherche nocturne des manquants (services/arr_night.py) : plage horaire locale HH:MM, nombre maximal de
    recherches par nuit, jours avant de rechercher à nouveau un même titre, délai avant d'accepter un reportage en
    VOSTFR (arr_vost)."""

    enabled: bool = False
    start: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
    end: Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
    max: int = Field(ge=1, le=500)
    days: int = Field(ge=1, le=90)
    vost: int = Field(default=0, ge=0, le=2160)  # reportages : VOSTFR acceptée passé ce délai (heures), 0 = jamais


class SettingsUpdate(BaseModel):
    """Tous les champs sont optionnels : seuls ceux envoyés sont modifiés. Une chaîne vide efface."""

    tmdb_api_key: Text | None = None
    language: Annotated[str, StringConstraints(max_length=12)] | None = None
    plex_url: Text | None = None
    plex_token: Text | None = None
    trakt_client_id: Text | None = None
    trakt_client_secret: Text | None = None
    seerr_url: Text | None = None
    seerr_api_key: Text | None = None
    radarr_url: Text | None = None
    radarr_api_key: Text | None = None
    radarr_categories: list[ArrCategory] | None = Field(default=None, max_length=20)
    radarr_qualities: list[Annotated[int, Field(gt=0)]] | None = Field(default=None, max_length=50)
    radarr_night: NightSearch | None = None
    sonarr_url: Text | None = None
    sonarr_api_key: Text | None = None
    sonarr_categories: list[ArrCategory] | None = Field(default=None, max_length=20)
    sonarr_qualities: list[Annotated[int, Field(gt=0)]] | None = Field(default=None, max_length=50)
    sonarr_night: NightSearch | None = None
    # Pseudo Letterboxd (placé dans l'adresse du flux) : lettres, chiffres et tirets bas seulement
    letterboxd_username: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^@?[A-Za-z0-9_]{0,40}$")] | None = None
    justwatch_enabled: bool | None = None
    cinemas: list[dict] | None = Field(default=None, max_length=50)
    cinema_films_only: bool | None = None
    auto_sync: bool | None = None
    hide_seen: bool | None = None
    share_watchlist: bool | None = None
    admins_full_access: bool | None = None
    share_taste: bool | None = None
    autoplay_trailers: bool | None = None
    play_themes: bool | None = None
    family_kids: list[Literal["petits", "enfants", "ados"]] | None = Field(default=None, max_length=3)
    recent_days: int | None = Field(default=None, ge=0, le=365)
    onboarding: Literal["pending", "done"] | None = None
    nav_order: list[Annotated[str, StringConstraints(pattern=r"^[a-z]{2,20}$")]] | None = Field(default=None, max_length=30)
    notify_availability: bool | None = None
    notify_new_episodes: bool | None = None
    notify_services: bool | None = None
    notify_episode_via: list[Literal["air", "platforms", "plex"]] | None = Field(default=None, max_length=3)
    notify_episode_when: list[Literal["each", "first", "last", "season"]] | None = Field(default=None, max_length=4)
    notify_movie_via: list[Literal["platforms", "plex"]] | None = Field(default=None, max_length=2)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    active_platforms: list[int] | None = Field(default=None, max_length=300)
    theme: Literal["auto", "light", "dark"] | None = None
    ui_language: Literal["fr", "en", "it", "de", "es"] | None = None
    youtube_api_key: Text | None = None


class TestResult(BaseModel):
    ok: bool
    message: str
    details: dict | None = None
