import json
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.services.crypto import EncryptedString


class UserSettings(Base):
    """Réglages d'un compte (id = id du compte).

    Les réglages du serveur (TMDB, serveur Plex, Seerr, JustWatch, application Trakt) ne sont lus que
    sur la ligne de l'administrateur principal (id=1) : voir GLOBAL_FIELDS dans services/context.py.
    """

    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)

    # TMDB (clé v3 ou jeton de lecture v4)
    tmdb_api_key: Mapped[str] = mapped_column(EncryptedString, default="")
    language: Mapped[str] = mapped_column(String, default="fr-FR")

    # Plex : URL + token du serveur choisi (saisis à la main, ou obtenus via le compte plex.tv)
    # Jellyfin / Emby : serveur (ligne de l'admin) et compte relié (ligne de chaque compte)
    jellyfin_url: Mapped[str] = mapped_column(String, default="")  # adresse vue depuis SynCiné
    jellyfin_public_url: Mapped[str] = mapped_column(String, default="")  # adresse des liens « Lire » (vue des utilisateurs)
    jellyfin_api_key: Mapped[str] = mapped_column(EncryptedString, default="")
    jellyfin_server_id: Mapped[str] = mapped_column(String, default="")
    jellyfin_server_name: Mapped[str] = mapped_column(String, default="")
    jellyfin_kind: Mapped[str] = mapped_column(String(8), default="jellyfin")  # jellyfin | emby
    jellyfin_user_id: Mapped[str] = mapped_column(String, default="")
    jellyfin_username: Mapped[str] = mapped_column(String, default="")
    jellyfin_token: Mapped[str] = mapped_column(EncryptedString, default="")
    plex_url: Mapped[str] = mapped_column(String, default="")
    plex_token: Mapped[str] = mapped_column(EncryptedString, default="")
    plex_client_id: Mapped[str] = mapped_column(String, default="")  # identifiant de SynCiné auprès de plex.tv
    plex_account_token: Mapped[str] = mapped_column(EncryptedString, default="")  # jeton du compte plex.tv
    plex_server_name: Mapped[str] = mapped_column(String, default="")
    plex_machine_id: Mapped[str] = mapped_column(String, default="")

    # Trakt (application à créer sur trakt.tv/oauth/applications)
    trakt_client_id: Mapped[str] = mapped_column(String, default="")
    trakt_client_secret: Mapped[str] = mapped_column(EncryptedString, default="")  # obsolète chez Trakt, facultatif
    trakt_code_verifier: Mapped[str] = mapped_column(EncryptedString, default="")  # PKCE, le temps de la connexion
    trakt_access_token: Mapped[str] = mapped_column(EncryptedString, default="")
    trakt_refresh_token: Mapped[str] = mapped_column(EncryptedString, default="")
    trakt_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    trakt_username: Mapped[str] = mapped_column(String, default="")
    trakt_oauth_state: Mapped[str] = mapped_column(String, default="")
    trakt_redirect_uri: Mapped[str] = mapped_column(String, default="")  # celle utilisée à la connexion

    # Seerr
    seerr_url: Mapped[str] = mapped_column(String, default="")
    seerr_api_key: Mapped[str] = mapped_column(EncryptedString, default="")

    # Radarr (films) et Sonarr (séries) : téléchargement des demandes acceptées.
    # *_root_folder / *_quality_profile : premier réglage (avant les catégories), lu par arr_categories.load
    radarr_url: Mapped[str] = mapped_column(String, default="")
    radarr_api_key: Mapped[str] = mapped_column(EncryptedString, default="")
    radarr_root_folder: Mapped[str] = mapped_column(String, default="")
    radarr_quality_profile: Mapped[int] = mapped_column(Integer, default=0)
    sonarr_url: Mapped[str] = mapped_column(String, default="")
    sonarr_api_key: Mapped[str] = mapped_column(EncryptedString, default="")
    sonarr_root_folder: Mapped[str] = mapped_column(String, default="")
    sonarr_quality_profile: Mapped[int] = mapped_column(Integer, default=0)
    # Catégories (JSON : id, name, rule, root_folder, quality_profile) ; remplacent le dossier et la qualité uniques
    radarr_categories: Mapped[str] = mapped_column(Text, default="[]")
    sonarr_categories: Mapped[str] = mapped_column(Text, default="[]")
    # Qualités proposées en acceptant une demande (JSON : ids de profils) ; vide = toutes
    radarr_qualities: Mapped[str] = mapped_column(Text, default="[]")
    sonarr_qualities: Mapped[str] = mapped_column(Text, default="[]")
    # Recherche nocturne des manquants (JSON : enabled, start, end, max, days ; voir services/arr_night.py)
    radarr_night: Mapped[str] = mapped_column(Text, default="{}")
    sonarr_night: Mapped[str] = mapped_column(Text, default="{}")

    # Letterboxd (RSS public)
    letterboxd_username: Mapped[str] = mapped_column(String, default="")

    # JustWatch (API non officielle, désactivable)
    justwatch_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    # Cinémas suivis (séances via AlloCiné) : JSON [{id, name, city}]
    cinemas: Mapped[str] = mapped_column(Text, default="[]")
    cinema_films_only: Mapped[bool] = mapped_column(Boolean, default=True)  # masque opéras, ballets, concerts…

    # Notifications (cloche) : chaque type peut être coupé
    notify_availability: Mapped[bool] = mapped_column(Boolean, default=True)  # watchlist dispo sur tes plateformes
    notify_new_episodes: Mapped[bool] = mapped_column(Boolean, default=True)  # nouvel épisode d'une série suivie
    notify_services: Mapped[bool] = mapped_column(Boolean, default=True)  # service en panne
    # Quand prévenir (listes JSON, plusieurs choix possibles) :
    # nouvel épisode -> "air" (dès la diffusion), "platforms" (sur mes plateformes), "plex" (ajouté sur Plex) ;
    # titre de la watchlist -> "platforms" (arrivé sur mes plateformes), "plex" (ajouté sur Plex)
    notify_episode_via: Mapped[str] = mapped_column(Text, default='["air"]')
    # Quels épisodes : each (chacun), first (premier de la saison), last (dernier), season (saison complète)
    notify_episode_when: Mapped[str] = mapped_column(Text, default='["each"]')
    notify_movie_via: Mapped[str] = mapped_column(Text, default='["platforms"]')

    # Synchronisation automatique des watchlists / vus / notes entre services
    auto_sync: Mapped[bool] = mapped_column(Boolean, default=True)
    # Sauvegardes automatiques de la base (réglage du serveur : ligne 1 seulement)
    backup_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    backup_keep: Mapped[int] = mapped_column(Integer, default=7)
    # Découverte : ne plus proposer les films vus ni les séries vues sans nouvel épisode depuis
    hide_seen: Mapped[bool] = mapped_column(Boolean, default=False)
    # Watchlist visible par les administrateurs (Profil → Admin → Demandes → Watchlists) : choix du compte, désactivé par défaut
    share_watchlist: Mapped[bool] = mapped_column(Boolean, default=False)
    # Réglage du serveur (ligne 1) : les autres administrateurs voient le serveur multimédia (tableau de bord,
    # bibliothèque sans compte relié) ; sinon ils n'y ont pas plus accès qu'un membre
    admins_full_access: Mapped[bool] = mapped_column(Boolean, default=True)
    # Goûts (coups de cœur, bonnes notes) utilisés par « La famille a aimé » et « À deux » des membres qui partagent aussi
    share_taste: Mapped[bool] = mapped_column(Boolean, default=False)
    # Bandes-annonces qui se lancent seules (survol des tuiles, fond de la fiche) et thème musical Plex de la fiche
    autoplay_trailers: Mapped[bool] = mapped_column(Boolean, default=True)
    play_themes: Mapped[bool] = mapped_column(Boolean, default=True)
    # Enfants du foyer : tranches d'âge (petits 3-6 ans, enfants 7-10, ados 11-14), pour « Pour ce soir » avec les enfants
    family_kids: Mapped[str] = mapped_column(Text, default="[]")
    # Ordre des onglets du menu (version ordinateur) : liste JSON de clés, vide = ordre par défaut
    nav_order: Mapped[str] = mapped_column(Text, default="")
    # Assistant de premier démarrage : "pending" pour un nouveau compte (les comptes existants : "done")
    onboarding: Mapped[str] = mapped_column(String(8), default="done")
    # Sorties récentes de la watchlist mises en avant pendant N jours (0 = désactivé)
    recent_days: Mapped[int] = mapped_column(Integer, default=30)

    # Préférences
    country_code: Mapped[str] = mapped_column(String, default="CH")
    active_platforms: Mapped[str] = mapped_column(Text, default="[]")  # JSON : ids fournisseurs TMDB
    theme: Mapped[str] = mapped_column(String, default="auto")
    ui_language: Mapped[str] = mapped_column(String, default="fr")  # langue de l'interface (fr | en)

    # Actu Ciné : sources choisies, JSON [{id, name, url, kind, home}] (vide = sélection par défaut selon la langue)
    news_sources: Mapped[str] = mapped_column(Text, default="")
    # Clé API YouTube (réglage du serveur, facultatif) : secours quand le flux public d'une chaîne ne répond pas
    youtube_api_key: Mapped[str] = mapped_column(EncryptedString, default="")

    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    @property
    def cinema_list(self) -> list[dict]:
        try:
            return json.loads(self.cinemas or "[]")
        except (ValueError, TypeError):
            return []

    @property
    def platforms(self) -> list[int]:
        try:
            return [int(p) for p in json.loads(self.active_platforms or "[]")]
        except (ValueError, TypeError):
            return []

    @platforms.setter
    def platforms(self, value: list[int]) -> None:
        self.active_platforms = json.dumps(sorted({int(v) for v in value}))

    def _via(self, raw: str, default: list[str]) -> list[str]:
        try:
            value = json.loads(raw or "null")
        except ValueError:
            value = None
        return [v for v in value if isinstance(v, str)] if isinstance(value, list) else default

    @property
    def episode_via(self) -> list[str]:
        return self._via(self.notify_episode_via, ["air"])

    @property
    def kids(self) -> list[str]:
        return [k for k in self._via(self.family_kids, []) if k in ("petits", "enfants", "ados")]

    @property
    def episode_when(self) -> list[str]:
        return self._via(self.notify_episode_when, ["each"])

    @property
    def movie_via(self) -> list[str]:
        return self._via(self.notify_movie_via, ["platforms"])
