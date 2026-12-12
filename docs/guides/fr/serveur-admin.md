# Démarrer avec la version serveur : administrateur

> Au premier démarrage, un **assistant** t’aide à préparer le serveur : langue et pays (repris pour les comptes que tu crées), clé TMDB, bibliothèque (Plex, Jellyfin ou Emby), Trakt et tes comptes, plateformes, cinémas, comptes de la famille, notifications, puis l’état du serveur (ce qui est actif, ce qui peut attendre). Chaque membre que tu ajoutes a le sien, plus court : il n’a rien à installer. Tu peux le relancer plus tard (Profil → Préférences → Apparence → Revoir l’assistant de démarrage).

Tu installes SynCiné pour ta famille : tu configures les services une fois pour tous, puis tu ajoutes les comptes. Compte 20 minutes.

> Prérequis : SynCiné installé avec `CINESYNC_MODE=server` (par défaut) et, si tes proches l'utilisent hors de chez toi, une adresse **HTTPS** renseignée dans `PUBLIC_URL` (voir le [README](../../README.md#accès-https-et-application-mobile)).

## 1. Créer le compte administrateur

Au premier lancement, l'écran **Bienvenue sur SynCiné** demande un **code d'installation**. Il est affiché dans les journaux du conteneur :

```bash
docker logs cinesync 2>&1 | grep "code pour créer"
```

Sur Unraid : icône du conteneur → **Logs**. Saisis le code, choisis ton **identifiant** et ton **mot de passe** (12 caractères ou plus si SynCiné est sur Internet).

## 2. Les services du serveur (partagés par tous)

Ces réglages sont faits **une seule fois, par toi**, dans **Profil → Connexions**. Les membres ne les voient pas et ne peuvent pas les modifier.

| Service | Pourquoi | Comment |
|---|---|---|
| **TMDB** (indispensable) | Fiches, tendances, sorties, disponibilités | Clé gratuite : [themoviedb.org](https://www.themoviedb.org/settings/api) → Paramètres → API, puis **Tester la connexion** |
| **Plex** | Bibliothèque, « Lire sur Plex », connexion des membres avec Plex | **Se connecter avec Plex** → code sur plex.tv/link → choisis ton serveur |
| **Jellyfin / Emby** | Bibliothèque, « Lire », titres vus, connexion des membres avec leur compte Jellyfin ou Emby | **Connexions → + → Jellyfin / Emby** : adresse du serveur vue depuis SynCiné (IP locale, pas `localhost` en Docker), clé API (Jellyfin : Tableau de bord → Clés API ; Emby : Paramètres → Clés API), puis **Relier le serveur**. L'adresse publique (facultative) sert aux liens « Lire » ouverts hors de chez toi |
| **Trakt** (application) | Permet à chacun de relier **son** compte Trakt | Crée une application sur [trakt.tv/oauth/applications](https://trakt.tv/oauth/applications/new) (URL de retour `urn:ietf:wg:oauth:2.0:oob`) et colle son **Client ID**. Chaque membre connecte ensuite son propre compte |
| **Radarr / Sonarr** | Ajout direct des titres demandés (films / séries), qualité, choix de la source, recherche nocturne des manquants | **Connexions → + → Radarr** (ou Sonarr) : adresse vue depuis SynCiné (IP locale, pas `localhost` en Docker) + clé API (Settings → General → API Key). Crée ensuite les **catégories** (films, spectacles, reportages… ; séries, dessins animés, animes…) avec leur dossier et leur qualité par défaut, et coche les **qualités proposées** à l'envoi |
| **Seerr** | Demandes d'ajout, si Radarr / Sonarr ne sont pas reliés | Adresse + clé API (Seerr → Paramètres → Général) |
| **JustWatch** | Liens directs, nouveautés, classements | **Activer JustWatch** |

Tes réglages **personnels** (pays, plateformes, cinémas, ton compte Trakt, Letterboxd, synchronisation) se font comme dans la [version personnelle](version-personnelle.md#4-ton-pays-tes-plateformes-tes-cinémas) : chaque membre a les siens.

## 3. Ajouter les membres de la famille

**Profil → Admin → Comptes** (le menu **Espace admin** y mène aussi).

### Avec leur compte Plex
Pour les personnes avec qui ton serveur Plex est déjà partagé :

1. Section **Comptes Plex du serveur** : la liste s'affiche toute seule.
2. **Autoriser** à côté de la personne. Tu peux cocher :
   - **Demandes acceptées sans validation** : ses demandes partent directement vers Radarr / Sonarr (ou Seerr), sans passer par toi ;
   - **Permettre aussi la connexion par identifiant et mot de passe** : un mot de passe provisoire à lui transmettre.
3. Envoie-lui l'adresse de SynCiné : elle se connectera avec **Se connecter avec Plex**. Chacun retrouve ses propres vus et sa progression Plex.

### Avec leur compte Jellyfin ou Emby
Pour les personnes qui ont un compte sur ton serveur Jellyfin ou Emby :

1. Section **Comptes Jellyfin du serveur** (ou Emby) : la liste s'affiche toute seule.
2. **Autoriser** à côté de la personne.
3. Envoie-lui l'adresse de SynCiné : elle se connectera avec **Se connecter avec Jellyfin** (ou Emby).

**Quick Connect (conseillé, Jellyfin)** : si Quick Connect est activé sur ton serveur (Jellyfin : Tableau de bord → Général → Quick Connect), SynCiné affiche un code à 6 chiffres que la personne valide dans son application Jellyfin (profil → Quick Connect). Son mot de passe Jellyfin n'est alors jamais saisi dans SynCiné, et SynCiné refuse la connexion par mot de passe. Sans Quick Connect (et avec Emby), elle saisit son identifiant et son mot de passe Jellyfin, vérifiés par ton serveur ; SynCiné ne les garde pas.

Un membre qui a déjà un compte SynCiné peut aussi relier son compte Jellyfin lui-même (**Profil → Connexions → + → Jellyfin / Emby → Relier mon compte**, avec son mot de passe SynCiné) : il retrouve sa bibliothèque et ses vus. Se **connecter** à SynCiné avec ce compte reste à autoriser par toi : case **Peut se connecter avec son compte Jellyfin** sur son compte, dans **Profil → Admin → Comptes**.

**Trop de mots de passe Jellyfin faux** : après 2 mots de passe incorrects pour un compte Jellyfin, SynCiné n'en transmet plus au serveur (sinon il pourrait servir à faire bloquer ce compte par le serveur lui-même). La personne peut toujours se connecter depuis un appareil déjà utilisé, ou avec son mot de passe SynCiné. Pour lever le blocage : décoche puis recoche **Peut se connecter avec son compte Jellyfin** sur son compte.

### Sans compte Plex
Ces comptes ne voient rien de ton serveur Plex (bibliothèque, nom du serveur, titres vus) et ne peuvent pas faire de demandes d'ajout.

1. Section **Comptes SynCiné → Ajouter**.
2. Choisis un **identifiant** et un **mot de passe provisoire** (bouton **Générer**), coche les options si besoin.
3. Transmets l'adresse, l'identifiant et le mot de passe : il sera changé à la première connexion. Un mot de passe provisoire est valable **7 jours** ; passé ce délai, donnes-en un nouveau (menu du compte → **Nouveau mot de passe provisoire**).

Plus tard, le menu **⋯** d'un compte permet de donner ou renouveler un mot de passe, de rendre administrateur, de désactiver ou de supprimer le compte.

## 4. Les demandes de la famille

Quand un membre demande l'ajout d'un titre :
- s'il a le droit **Demandes acceptées sans validation**, la demande part directement vers Radarr (films) / Sonarr (séries), ou Seerr s'ils ne sont pas reliés, dans la catégorie proposée d'après le genre ;
- sinon elle arrive dans **Profil → Admin → Demandes** et tu reçois une notification. Tu peux l'**accepter**, la **marquer disponible** ou la **refuser** : le membre est prévenu.

### Accepter (ou demander soi-même) avec Radarr / Sonarr
**Accepter** (ou **Demander l'ajout** sur une fiche ou une affiche, pour toi) ouvre une fenêtre : la **catégorie** (proposée d'après le genre : documentaire, concert, stand-up, anime…) et la **qualité**. Ensuite :
- **Envoyer** (ou **Accepter**) : Radarr / Sonarr cherchent et téléchargent eux-mêmes ;
- **Accepter et chercher les sources** : le titre est ajouté sans recherche automatique, puis la fenêtre **Choix de la source** s'ouvre. Si tu n'y télécharges rien : **Annuler la demande** (le titre est retiré de Radarr / Sonarr) ou **Laisser en recherche automatique**.

**Suivi en direct** : une fois envoyée à Radarr / Sonarr, la demande montre son étape, mise à jour chaque minute : *Sortie à venir*, *En recherche*, *En téléchargement* (pourcentage et temps restant, aussi en barre au bas de l'affiche), *Arrive sur Plex* (fichier importé : SynCiné demande à Plex d'analyser son dossier), puis *Disponible* dès que le titre est dans la bibliothèque, et le membre est prévenu. Une série est disponible dès son premier épisode, avec « 8/10 épisodes » jusqu'à la fin. Les membres voient l'étape et le pourcentage, pas la catégorie ni la qualité. L'onglet **Demandes** range les demandes par état : *À valider*, *En téléchargement* (dont *En recherche*, la première heure après l'envoi), *À regarder* (téléchargement à l'arrêt ou import refusé, avec le message de Radarr / Sonarr), *Pas de version qui convient* (sorti, mais rien ne correspond aux réglages : date de sortie, dernière recherche, et si la recherche de nuit réessaiera), *Pas encore sortis* (par date) et *Terminées*. Les demandes sans version qui convient sont cherchées chaque nuit en recherche interactive (même nombre de requêtes aux indexeurs) : tu vois pourquoi les versions trouvées sont refusées, par exemple « 12 versions trouvées : 8 pas en français, 4 trop grosses ».

**Annuler** : un nouveau clic sur une demande en cours (pastille de la fiche, horloge d'une affiche) l'annule, après confirmation. Les téléchargements en cours sont arrêtés ; le titre est retiré de Radarr / Sonarr s'il n'a encore aucun fichier, sinon les fichiers sont gardés et plus rien n'est téléchargé. Un membre peut annuler sa demande tant qu'elle est en attente.

### Sur la fiche d'un titre (toi seulement)
- **Qualité et dossier** : changer la qualité ou la catégorie, même juste après la demande. Une autre catégorie déplace les fichiers déjà téléchargés ; une autre qualité relance le téléchargement, avec **Remplacer les fichiers actuels** pour supprimer d'abord l'ancienne version.
- **Choix de la source** : les sources trouvées par les indexeurs (film, saison ou épisode), à côté de ce que tu as déjà, avec celle que Radarr / Sonarr recommandent en tête ; tri par qualité, taille, âge ou seeders, filtre 1080p / 2160p ; les sources refusées restent visibles avec leur motif et peuvent être forcées. Le volet **Qualité et dossier** y est aussi : changer la qualité ne lance rien et relance la liste, pour choisir la nouvelle version (Radarr / Sonarr remplacent l'ancienne à l'import) ; avec **Remplacer les fichiers actuels**, **Supprimer et retélécharger selon vos critères** laisse Radarr / Sonarr choisir, ou **Supprimer et retélécharger** sur une source la choisit.

### Recherche nocturne des manquants
Radarr et Sonarr ne cherchent un titre qu'à son ajout, puis seulement dans leur flux RSS : une sortie parue avant la date prévue, ou un épisode manqué, n'est jamais revue. **Profil → Connexions → Radarr / Sonarr → Recherche nocturne** (désactivée par défaut) : chaque nuit, dans la plage choisie (proposé : 0 h – 0 h 55 pour les films, 1 h – 3 h 50 pour les épisodes, sans chevauchement), SynCiné relance une à une les recherches de ce qui manque, avec une pause d'une minute entre deux, au plus N par nuit, et s'arrête si un indexeur est coupé (trop de requêtes). Quand Sonarr ne trouve rien pour une saison parce que les sources portent le titre français ou original de la série (« Unknown Series »), SynCiné les reprend lui-même en appliquant les règles de Sonarr (qualité du profil, tailles, formats, liste noire) ; il le fait aussi pour une demande de série toujours en recherche 20 min après l'envoi. **Reportages : VOSTFR acceptée après (heures)** : un documentaire toujours sans version française passé ce délai après sa sortie (ou son ajout) est cherché la nuit suivante et, à défaut de VF, reçoit la meilleure source VOSTFR selon tes autres règles (qualité, taille, formats) ; 0 = jamais. Sans mise à niveau permise dans le profil, la VOSTFR reste quand la VF sort. **Aperçu de la prochaine nuit** montre ce qui serait cherché, sans rien lancer ; le journal des dernières nuits est juste en dessous, et une notification arrive quand des sorties sont envoyées au téléchargement. Si SynCiné redémarre pendant la plage (mise à jour, redémarrage du serveur), la nuit reprend là où elle s'était arrêtée, sans dépasser le maximum ; après la fin de la plage, elle apparaît au journal comme « interrompue par un redémarrage ».

**Téléchargements bloqués** : un téléchargement terminé que Radarr / Sonarr n'importent pas depuis plus de 24 h déclenche une notification, avec la raison qu'ils donnent.

### Ce que la famille aimerait voir
**Profil → Admin → Demandes → Watchlists** : pour les membres qui l'ont choisi (Profil → Préférences → Partage), les titres de leur watchlist qu'ils ne peuvent regarder ni sur leurs plateformes, ni dans la bibliothèque du serveur. Les titres voulus par plusieurs personnes sont en tête. Rien d'autre de leur compte n'est visible.

## 5. Le tableau de bord du serveur multimédia

**Profil → Admin → Serveur** (l'onglet porte le nom de ton serveur : Plex, Jellyfin ou Emby) : lectures en cours (qui regarde quoi, débit, transcodage), bibliothèques avec **Analyser**, statistiques des 30 derniers jours.

Si Plex **et** Jellyfin (ou Emby) sont reliés, un sélecteur en haut permet de passer de l'un à l'autre ; chaque serveur y affiche son nombre de lectures en cours. Pour Jellyfin et Emby, les statistiques comptent la dernière lecture de chaque titre par compte (ces serveurs ne gardent pas d'historique complet).

**Plusieurs administrateurs** : par défaut, les autres administrateurs ont les mêmes accès que toi : ce tableau de bord, la bibliothèque du serveur sans y relier leur propre compte (donc avec tes titres vus), les réglages du serveur et les sauvegardes (qui contiennent les jetons des services). Pour qu'ils gèrent seulement les comptes et les demandes, décoche **Profil → Préférences → Partage → Donner l'accès complet aux autres administrateurs** (seul le compte administrateur principal voit cette case).

## 6. Sauvegardes

**Profil → Admin → Sauvegardes** : une sauvegarde automatique par jour (active par défaut), le nombre à garder, une sauvegarde immédiate, le téléchargement. Les fichiers sont dans le dossier `backups` des données.

**Avant chaque mise à jour qui modifie la base**, SynCiné en fait aussi une copie au démarrage, notée « avant la mise à jour vers X.Y.Z ». Ces copies sont gardées à part (les 3 dernières) et ne comptent pas dans le nombre de sauvegardes quotidiennes.

**Revenir en arrière** (après une mise à jour qui pose problème, ou vers n'importe quelle sauvegarde), dans un terminal du serveur :

```bash
docker exec syncine python -m app.cli backups                # liste des sauvegardes
docker exec syncine python -m app.cli restore --pre-update   # la base d'avant la dernière mise à jour
docker exec syncine python -m app.cli restore <nom>          # ou une sauvegarde précise
docker restart syncine
```

La restauration a lieu au redémarrage ; la base actuelle est d'abord sauvegardée (« avant une restauration »), on peut donc l'annuler de la même façon. Pour revenir aussi à l'ancienne version de SynCiné, remplace ensuite `latest` par cette version dans l'image (`ghcr.io/gauffrepierre/syncine:1.7.0` par exemple). Sur Unraid : icône du conteneur → **Console** pour les commandes (sans `docker exec syncine`), puis icône du conteneur → **Restart**.

## 7. Check-list sécurité

- [ ] Mot de passe administrateur long et unique.
- [ ] **Double authentification** activée (Profil → Mon compte → Activer), codes de secours rangés en lieu sûr. Si un membre perd son téléphone : menu **⋯** de son compte → **Réinitialiser la double authentification**.
- [ ] Accès depuis Internet uniquement en **HTTPS** (proxy inverse ou Tailscale), `PUBLIC_URL` renseigné.
- [ ] Sauvegarde automatique activée (**Profil → Admin → Sauvegardes**, active par défaut), et de temps en temps une copie téléchargée rangée hors du serveur. Les jetons des services y sont chiffrés avec la clé du serveur (`secret.key`, absente des sauvegardes) : restaurée sur une autre installation, elle demandera de reconnecter les services.
- [ ] Mises à jour : `git pull && docker compose up -d --build`, ou l'image publiée.

---
Les membres trouveront leur propre guide ici : [Membre de la famille](serveur-membre.md).
