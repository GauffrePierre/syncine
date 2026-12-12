"""Parcours principaux dans un vrai navigateur : pages, Profil et administration, compte membre, téléphone."""

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from playwright.sync_api import expect

from conftest import ADMIN, open_page

# Page -> titre principal attendu, ou (pour les pages sans titre) un texte qui lui est propre
PAGES = [("/", "text", "Données de démonstration"), ("/upcoming", "h1", "À venir"), ("/news", "h1", "Actu Ciné"),
         ("/tonight", "h1", "Pour ce soir"), ("/watchlist", "h1", "Watchlist"), ("/stats", "h1", "Statistiques"),
         ("/swipe", "text", "Raccourcis"), ("/profile", "h1", "Profil et paramètres")]


def test_main_pages_load_without_errors(admin_page):
    for path, how, text in PAGES:
        admin_page.goto(path)
        if how == "h1":
            expect(admin_page.get_by_role("heading", level=1).first).to_contain_text(text)
        else:
            expect(admin_page.get_by_text(text).first).to_be_visible()
        assert admin_page.errors == [], f"{path} : {admin_page.errors}"


def test_back_from_a_title_returns_to_the_same_place_in_the_list(admin_page):
    """Fiche ouverte depuis Découvrir puis retour arrière : la liste revient là où on l'avait laissée ; une page
    ouverte depuis le menu commence en haut."""
    page = admin_page
    page.goto("/")
    expect(page.get_by_text("Données de démonstration").first).to_be_visible()
    page.wait_for_timeout(1000)
    page.mouse.wheel(0, 900)
    page.wait_for_timeout(600)
    before = page.evaluate("window.scrollY")
    assert before > 300
    links = page.locator('a[href^="/movie/"], a[href^="/tv/"]')
    title = next(links.nth(i) for i in range(links.count()) if (b := links.nth(i).bounding_box()) and 100 < b["y"] < 700)
    title.click()
    expect(page).to_have_url(re.compile(r"/(movie|tv)/\d+"))
    page.wait_for_timeout(500)
    assert page.evaluate("window.scrollY") == 0
    page.go_back()
    page.wait_for_function(f"Math.abs(window.scrollY - {before}) < 5", timeout=5000)
    page.get_by_role("link", name="Watchlist").first.click()
    expect(page.get_by_role("heading", level=1).first).to_contain_text("Watchlist")
    page.wait_for_function("window.scrollY === 0", timeout=5000)
    assert page.errors == []


def test_profile_tabs_search_backup_and_language(admin_page, server):
    page = admin_page
    page.goto("/profile")
    tabs = page.get_by_role("tablist").first
    for name in ("Compte", "Connexions", "Préférences", "Admin"):
        expect(tabs.get_by_role("tab", name=name)).to_be_visible()
    # Onglet Admin : sous-onglets, sauvegarde immédiate
    tabs.get_by_role("tab", name="Admin").click()
    expect(page).to_have_url(re.compile(r"tab=admin"))
    page.get_by_role("tab", name="Sauvegardes").click()
    page.get_by_role("button", name="Sauvegarder maintenant").click()
    expect(page.get_by_text(re.compile(r"syncine-\d{8}-\d{6}\.db\.gz"))).to_be_visible()
    # L'ancienne adresse de l'espace admin mène au même endroit
    page.goto("/admin?tab=users")
    expect(page).to_have_url(re.compile(r"tab=admin&section=users"))
    # La recherche parcourt tous les onglets
    page.goto("/profile")
    page.get_by_placeholder("Rechercher un réglage…").fill("cinémas")
    expect(page.get_by_role("heading", name="Cinémas")).to_be_visible()
    # Langue de l'interface : anglais puis retour au français
    page.goto("/profile?tab=prefs")
    # Chaque choix est attendu jusqu'à son enregistrement côté serveur : sinon les deux envois peuvent se croiser,
    # ou la page se fermer avant le second, et le compte reste en anglais pour les tests suivants
    def saved(lang):
        return page.expect_response(lambda r: r.request.method == "PUT" and r.url.endswith("/api/settings")
                                    and f'"{lang}"' in (r.request.post_data or ""))

    with saved("en") as en:
        page.get_by_label("Langue de l'interface").select_option("en")
    assert en.value.ok
    expect(page.get_by_role("heading", level=1)).to_have_text("Profile & settings")
    with saved("fr") as fr:
        page.get_by_label("Interface language").select_option("fr")
    assert fr.value.ok
    expect(page.get_by_role("heading", level=1)).to_have_text("Profil et paramètres")
    assert page.errors == []


def test_admin_setup_assistant_prepares_the_server(admin_page):
    """Parcours administrateur : bibliothèque, comptes de la famille, puis l'état du serveur."""
    page = admin_page
    page.goto("/welcome")
    expect(page.get_by_text(re.compile(r"Étape 1 sur \d"))).to_be_visible()
    headings = []
    while page.get_by_role("button", name="Suivant").count():
        headings.append(page.get_by_role("heading", level=1).inner_text())
        page.get_by_role("button", name="Suivant").click()
    for title in ("Ta bibliothèque", "Ta famille"):
        assert title in headings
    assert "Déjà prêt pour toi" not in headings
    expect(page.get_by_text("Ton serveur")).to_be_visible()
    page.get_by_role("button", name="Découvrir").click()
    expect(page).to_have_url(re.compile(r"/$"))
    assert page.errors == []


def test_member_signs_in_and_has_no_admin_access(admin_page, browser, server):
    temp, final = "temp-pass-4567", "member-pass-8910"
    r = admin_page.request.post("/api/admin/users", data={"username": "alice", "password": temp, "display_name": "Alice"},
                                headers={"Origin": server["base"]})
    assert r.ok, r.text()
    page = open_page(browser, server)
    page.goto("/")
    page.get_by_label("Identifiant").fill("alice")
    page.locator("input[type=password]").fill(temp)
    page.get_by_role("button", name="Se connecter").click()
    # Mot de passe provisoire : à changer dès la première connexion
    expect(page.get_by_text("Choisis ton mot de passe")).to_be_visible()
    if page.locator("input[autocomplete=current-password]").count():
        page.locator("input[autocomplete=current-password]").fill(temp)
    page.locator("input[autocomplete=new-password]").nth(0).fill(final)
    page.locator("input[autocomplete=new-password]").nth(1).fill(final)
    page.get_by_role("button", name="Continuer").click()
    # Parcours membre : rien à installer, les services du serveur sont déjà prêts
    expect(page.get_by_text("Étape 1 sur 7")).to_be_visible()
    page.get_by_role("button", name="Suivant").click()
    expect(page.get_by_role("heading", name="Déjà prêt pour toi")).to_be_visible()
    page.get_by_role("button", name="Passer l’assistant").click()
    page.goto("/profile")
    tabs = page.get_by_role("tablist").first
    expect(tabs.get_by_role("tab", name="Préférences")).to_be_visible()
    expect(tabs.get_by_role("tab", name="Admin")).to_have_count(0)
    assert page.request.get("/api/admin/users").status == 403
    # Le membre partage sa watchlist ; l'administrateur la retrouve dans Demandes → Watchlists
    page.goto("/profile?tab=prefs")
    page.get_by_label("Montrer ma watchlist à l’administrateur").click()
    expect(page.get_by_label("Montrer ma watchlist à l’administrateur")).to_be_checked()
    admin_page.goto("/profile?tab=admin&section=requests")
    admin_page.get_by_role("tab", name="Watchlists").click()
    expect(admin_page.get_by_role("heading", name="Alice")).to_be_visible()
    assert page.errors == [] and admin_page.errors == []
    page.context.close()


def test_phone_layout(pw, browser, server, admin_state):
    page = open_page(browser, server, state=str(admin_state), device=pw.devices["iPhone 13"])
    for path in ("/", "/tonight", "/watchlist", "/profile", "/profile?tab=admin"):
        page.goto(path)
        expect(page.locator("nav").last.get_by_text("Découvrir")).to_be_visible()  # barre du bas
        page.wait_for_timeout(300)
        overflow = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert overflow <= 1, f"{path} : la page déborde de {overflow} px en largeur"
    # Les quatre onglets du Profil tiennent sur la largeur
    page.goto("/profile")
    admin_tab = page.get_by_role("tablist").first.get_by_role("tab", name="Admin")
    box = admin_tab.bounding_box()
    assert box and box["x"] + box["width"] <= page.viewport_size["width"]
    assert page.errors == []
    page.context.close()


def test_personal_edition_is_protected_with_the_code_from_the_logs(browser, personal_server):
    """Version personnelle : le premier mot de passe demande le code écrit dans les journaux du serveur ;
    ensuite, un autre appareil doit se connecter."""
    page = open_page(browser, personal_server)
    page.goto("/")
    page.get_by_role("button", name="Passer l’assistant").click()
    page.goto("/profile?tab=account")
    page.get_by_role("button", name="Protéger par un mot de passe").click()
    expect(page.get_by_text("Code de sécurité")).to_be_visible()
    page.locator("input[autocomplete=username]").fill("alex")
    passwords = page.locator("input[autocomplete=new-password]")
    passwords.nth(0).fill("mot-de-passe-solide")
    passwords.nth(1).fill("mot-de-passe-solide")
    code = page.locator("input[autocomplete=one-time-code]")
    code.fill("AAAA-BBBB-CCCC")
    page.get_by_role("button", name="Enregistrer le mot de passe").click()
    expect(page.get_by_text("Code incorrect ou expiré")).to_be_visible()
    # Le refus affiché prouve que le serveur a déjà écrit le code dans ses journaux
    code.fill(re.findall(r"définir le mot de passe -> (\S+)", personal_server["log"].read_text())[-1])
    page.get_by_role("button", name="Enregistrer le mot de passe").click()
    expect(page.get_by_text("Mot de passe enregistré")).to_be_visible()
    assert page.errors == []
    page.context.close()
    other = open_page(browser, personal_server)
    other.goto("/")
    expect(other.get_by_role("button", name="Se connecter")).to_be_visible()
    other.context.close()


class _FakeRadarr(BaseHTTPRequestHandler):
    """Radarr minimal : dossiers, qualités, ajout d'un film (corps reçus dans .received)."""

    received: list[dict] = []

    def _send(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        body = {"/api/v3/system/status": {"appName": "Radarr", "version": "5.0"},
                "/api/v3/rootfolder": [{"path": "/data/films", "freeSpace": 5e11}],
                "/api/v3/qualityprofile": [{"id": 4, "name": "1080p"}, {"id": 5, "name": "4k"}, {"id": 9, "name": "Spectacles"}],
                "/api/v3/movie": [], "/api/v3/movie/lookup/tmdb": {"title": "Film", "tmdbId": 1}}.get(self.path.split("?")[0])
        self._send(200 if body is not None else 404, body)

    def do_POST(self):
        self.received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self._send(201, {"id": 1})

    def log_message(self, *args):
        pass


def test_admin_requests_a_title_from_its_poster(admin_page, server):
    """Icône des affiches (administrateur) : fenêtre de choix sans ouvrir la fiche, qualités cochées seulement,
    envoi à Radarr, puis horloge « Déjà demandé » ; un nouveau clic annule la demande."""
    radarr = HTTPServer(("127.0.0.1", 0), _FakeRadarr)
    threading.Thread(target=radarr.serve_forever, daemon=True).start()
    page = admin_page
    films = {"id": "films", "name": "Films", "rule": "default", "root_folder": "/data/films", "quality_profile": 4}
    r = page.request.put("/api/settings", headers={"Origin": server["base"]}, data={
        "radarr_url": f"http://127.0.0.1:{radarr.server_port}", "radarr_api_key": "cle-de-test-e2e", "radarr_categories": [films],
        "radarr_qualities": [4, 5]})
    assert r.ok, r.text()
    try:
        page.goto("/")
        card = page.locator('a[href^="/movie/"]').filter(has=page.get_by_role("button", name="Demander l'ajout")).first
        card = page.locator(f'a[href="{card.get_attribute("href")}"]').first
        card.hover()
        url = page.url
        card.get_by_role("button", name="Demander l'ajout").click()
        expect(page.get_by_role("heading", name=re.compile("à Radarr"))).to_be_visible()
        assert page.url == url  # la fiche ne s'est pas ouverte
        assert page.locator("select").nth(1).locator("option").all_inner_texts() == ["1080p", "4k"]
        page.locator("select").nth(1).select_option("5")
        page.get_by_role("button", name="Envoyer", exact=True).click()
        expect(card.get_by_role("button", name="Déjà demandé")).to_have_count(1)
        assert page.url == url
        assert [(b["rootFolderPath"], b["qualityProfileId"]) for b in _FakeRadarr.received] == [("/data/films", 5)]
        # Un nouveau clic annule la demande, après confirmation
        page.once("dialog", lambda d: d.accept())
        card.get_by_role("button", name="Déjà demandé").click()
        expect(page.get_by_text("Demande annulée")).to_be_visible()
        expect(card.get_by_role("button", name="Demander l'ajout")).to_have_count(1)
        assert page.url == url
        assert page.errors == []
    finally:
        page.request.put("/api/settings", headers={"Origin": server["base"]}, data={"radarr_url": "", "radarr_api_key": "", "radarr_categories": []})
        radarr.shutdown()


class _RadarrWithMovie(_FakeRadarr):
    """Radarr où le film est déjà présent (fichier 1080p) : recherche interactive et changement de dossier."""

    MOVIE = {"id": 9, "tmdbId": 872585, "title": "Oppenheimer", "hasFile": True, "qualityProfileId": 4, "path": "/data/films/Oppenheimer (2023)",
             "rootFolderPath": "/data/films", "movieFile": {"id": 77, "size": 9e9, "quality": {"quality": {"name": "Bluray-1080p"}},
                                                     "sceneName": "Oppenheimer.2023.1080p.BluRay.x264-OLD", "mediaInfo": {"audioCodec": "DTS", "audioChannels": 5.1}}}
    RELEASES = [
        {"guid": "g-remux", "indexerId": 2, "title": "Oppenheimer.2023.2160p.REMUX", "indexer": "Indexeur B", "approved": False,
         "rejections": ["Not enough seeders: 0. Minimum seeders: 1"], "quality": {"quality": {"name": "Remux-2160p", "resolution": 2160}}, "size": 80e9,
         "ageHours": 20, "protocol": "torrent", "seeders": 0},
        {"guid": "g-bluray", "indexerId": 1, "title": "Oppenheimer.2023.1080p.BluRay", "indexer": "Indexeur A", "approved": True,
         "quality": {"quality": {"name": "Bluray-1080p", "resolution": 1080}}, "size": 14e9, "age": 90, "protocol": "torrent", "seeders": 300,
         "customFormatScore": 25, "customFormats": [{"name": "VFF"}]},
        {"guid": "g-web", "indexerId": 1, "title": "Oppenheimer.2023.720p.WEB", "indexer": "Indexeur A", "approved": True,
         "quality": {"quality": {"name": "WEBDL-720p", "resolution": 720}}, "size": 3e9, "age": 200, "protocol": "usenet"},
    ]
    puts: list[tuple[str, dict]] = []
    searches = 0  # recherches de sources (GET /release)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/v3/movie":
            return self._send(200, [self.MOVIE])
        if path == "/api/v3/release":
            type(self).searches += 1
            return self._send(200, self.RELEASES)
        if path in ("/api/v3/queue/details", "/api/v3/episode"):
            return self._send(200, [])
        return super().do_GET()

    deletes: list[str] = []

    def do_PUT(self):
        self.puts.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        self._send(202, {})

    def do_DELETE(self):
        self.deletes.append(self.path)
        self._send(200, {})


def test_admin_picks_a_source_and_moves_a_title_to_another_folder(admin_page, server):
    """Fiche (administrateur, Radarr) : « Choix de la source » avec le fichier déjà là, la recommandée en tête, motifs
    traduits, tri par taille, filtre 1080p / 2160p, téléchargement confirmé ;
    puis « Qualité et dossier » : autre catégorie, fichier déplacé sans être retéléchargé."""
    _RadarrWithMovie.received, _RadarrWithMovie.puts, _RadarrWithMovie.searches, _RadarrWithMovie.deletes = [], [], 0, []
    radarr = HTTPServer(("127.0.0.1", 0), _RadarrWithMovie)
    threading.Thread(target=radarr.serve_forever, daemon=True).start()
    page = admin_page
    films = {"id": "films", "name": "Films", "rule": "default", "root_folder": "/data/films", "quality_profile": 4}
    docs = {"id": "docs", "name": "Reportages", "rule": "documentary", "root_folder": "/data/docs", "quality_profile": 4}
    r = page.request.put("/api/settings", headers={"Origin": server["base"]}, data={
        "radarr_url": f"http://127.0.0.1:{radarr.server_port}", "radarr_api_key": "cle-de-test-e2e", "radarr_categories": [films, docs],
        "radarr_qualities": [4, 5]})
    assert r.ok, r.text()
    try:
        page.goto("/movie/872585")
        page.get_by_role("button", name="Choix de la source", exact=True).click()
        expect(page.get_by_text("Recommandée par Radarr")).to_be_visible()
        dialog = page.get_by_role("dialog")
        # Fichier déjà là, pour comparer
        expect(dialog.get_by_text("Déjà téléchargé")).to_be_visible()
        expect(dialog.get_by_text("Oppenheimer.2023.1080p.BluRay.x264-OLD")).to_be_visible()
        expect(dialog.get_by_text("DTS 5.1")).to_be_visible()
        rows = dialog.locator("div.max-h-\\[50vh\\] > div")
        # Recommandée à part, puis les autres dans l'ordre de Radarr ; la refusée reste visible avec son motif
        assert [t.split("\n")[0] for t in rows.all_inner_texts()] == ["Oppenheimer.2023.2160p.REMUX", "Oppenheimer.2023.720p.WEB"]
        expect(dialog.get_by_text("Pas assez de seeders : 0 (minimum 1)")).to_be_visible()  # motif de Radarr traduit
        dialog.locator("select").first.select_option("size")
        expect(rows.first).to_contain_text("720p.WEB")  # la plus légère d'abord
        # Ordre inversé, puis autre critère : il repart dans son ordre naturel (la plus récente d'abord)
        dialog.get_by_role("button", name="Inverser l’ordre").click()
        expect(rows.first).to_contain_text("REMUX")
        dialog.locator("select").first.select_option("age")
        expect(rows.first).to_contain_text("REMUX")
        dialog.locator("select").first.select_option("size")
        dialog.locator("select").nth(1).select_option("1080")
        expect(rows).to_have_count(0)  # la 1080p est la recommandée, à part ; la 720p ne passe pas le filtre
        dialog.locator("select").nth(1).select_option("2160")
        expect(rows).to_have_count(1)
        dialog.locator("select").nth(1).select_option("0")
        dialog.get_by_label("Masquer les refusées (1)").check()
        expect(rows).to_have_count(1)
        dialog.get_by_role("button", name="Télécharger").first.click()
        dialog.get_by_role("button", name="Confirmer").click()
        expect(dialog.get_by_text("Envoyé")).to_be_visible()
        assert _RadarrWithMovie.received == [{"guid": "g-bluray", "indexerId": 1, "movieId": 9}]
        # Passer en 4k depuis cette fenêtre : fichier gardé, rien de lancé, sources cherchées de nouveau
        dialog.get_by_role("button", name=re.compile("^Qualité et dossier")).click()
        dialog.locator("select").nth(1).select_option("5")
        assert not dialog.get_by_label("Remplacer les fichiers actuels").is_checked()
        expect(dialog.get_by_text("Rien n’est téléchargé automatiquement")).to_be_visible()
        dialog.get_by_role("button", name="Enregistrer").click()
        expect(page.get_by_text("Qualité changée : sources recherchées de nouveau")).to_be_visible()
        for _ in range(50):  # la liste est relancée en arrière-plan
            if _RadarrWithMovie.searches == 2:
                break
            page.wait_for_timeout(100)
        assert _RadarrWithMovie.searches == 2
        expect(dialog.get_by_text("Recommandée par Radarr")).to_be_visible()
        [(url, body)] = _RadarrWithMovie.puts
        assert url == "/api/v3/movie/9" and body["qualityProfileId"] == 5
        assert _RadarrWithMovie.received == [{"guid": "g-bluray", "indexerId": 1, "movieId": 9}]  # ni recherche automatique ni suppression
        _RadarrWithMovie.puts.clear()
        # « Remplacer » coché : le volet propose la recherche selon les critères, chaque source « Supprimer et retélécharger »
        dialog.get_by_role("button", name=re.compile("^Qualité et dossier")).click()
        dialog.locator("select").nth(1).select_option("5")
        dialog.get_by_label("Remplacer les fichiers actuels").check()
        expect(dialog.get_by_role("button", name="Supprimer et retélécharger selon vos critères")).to_be_visible()
        row = rows.first
        expect(row).to_contain_text("720p.WEB")
        row.get_by_role("button", name="Supprimer et retélécharger", exact=True).click()
        row.get_by_role("button", name="Confirmer").click()
        expect(page.get_by_text("Anciens fichiers supprimés : Radarr télécharge la source choisie")).to_be_visible()
        assert _RadarrWithMovie.received[-1] == {"guid": "g-web", "indexerId": 1, "movieId": 9}  # la source d'abord
        [(url, body)] = _RadarrWithMovie.puts
        assert url == "/api/v3/movie/9" and body["qualityProfileId"] == 5
        assert _RadarrWithMovie.deletes == ["/api/v3/moviefile/77"]
        assert not [b for b in _RadarrWithMovie.received if b.get("name") == "MoviesSearch"]  # pas de recherche automatique
        dialog.get_by_label("Masquer les refusées (1)").uncheck()
        expect(rows.filter(has_text="REMUX").get_by_role("button", name="Télécharger")).to_be_visible()  # volet refermé : boutons habituels
        expect(dialog.get_by_role("button", name="Supprimer et retélécharger", exact=True)).to_have_count(0)
        _RadarrWithMovie.puts.clear()
        page.keyboard.press("Escape")

        page.get_by_role("button", name="Qualité et dossier").click()
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_text("Qualité actuelle : 1080p")).to_be_visible()
        dialog.locator("select").first.select_option("docs")
        expect(dialog.get_by_text("seront déplacés dans /data/docs")).to_be_visible()
        assert not dialog.get_by_label("Remplacer les fichiers actuels").is_checked()  # même qualité : pas de suppression
        dialog.get_by_role("button", name="Enregistrer").click()
        expect(page.get_by_text("Déplacé dans « Reportages »")).to_be_visible()
        [(url, body)] = _RadarrWithMovie.puts
        assert url == "/api/v3/movie/9?moveFiles=true" and body["path"] == "/data/docs/Oppenheimer (2023)"
        assert page.errors == []
    finally:
        page.request.put("/api/settings", headers={"Origin": server["base"]}, data={"radarr_url": "", "radarr_api_key": "", "radarr_categories": []})
        radarr.shutdown()


class _RadarrToAdd(_RadarrWithMovie):
    """Radarr où le film n'est pas encore : il apparaît une fois ajouté (POST /movie)."""

    added = False

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/v3/movie" and not type(self).added:
            return self._send(200, [])
        if path == "/api/v3/movie/lookup/tmdb":
            return self._send(200, {"title": "Oppenheimer", "tmdbId": 872585})
        return super().do_GET()

    def do_POST(self):
        if self.path.split("?")[0] == "/api/v3/movie":
            type(self).added = True
        super().do_POST()


def test_admin_accepts_and_searches_for_sources(admin_page, server):
    """« Demander l'ajout » (icône d'affiche) puis « Accepter et chercher les sources » : « Choix de la source », sans ouvrir la fiche ; titre absent ajouté dans la catégorie
    choisie sans recherche automatique, demande enregistrée ; « Qualité et dossier » dans la même fenêtre."""
    _RadarrToAdd.received, _RadarrToAdd.added = [], False
    radarr = HTTPServer(("127.0.0.1", 0), _RadarrToAdd)
    threading.Thread(target=radarr.serve_forever, daemon=True).start()
    page = admin_page
    films = {"id": "films", "name": "Films", "rule": "default", "root_folder": "/data/films", "quality_profile": 4}
    docs = {"id": "docs", "name": "Reportages", "rule": "documentary", "root_folder": "/data/docs", "quality_profile": 4}
    r = page.request.put("/api/settings", headers={"Origin": server["base"]}, data={
        "radarr_url": f"http://127.0.0.1:{radarr.server_port}", "radarr_api_key": "cle-de-test-e2e", "radarr_categories": [films, docs],
        "radarr_qualities": [4, 5]})
    assert r.ok, r.text()
    try:
        page.goto("/")
        card = page.locator('a[href^="/movie/"]').filter(has=page.get_by_role("button", name="Demander l'ajout")).first
        card = page.locator(f'a[href="{card.get_attribute("href")}"]').first
        card.hover()
        url = page.url
        card.get_by_role("button", name="Demander l'ajout").click()
        dialog = page.get_by_role("dialog")
        expect(dialog.get_by_role("heading", name=re.compile("à Radarr"))).to_be_visible()  # catégorie et qualité d'abord
        dialog.locator("select").first.select_option("docs")
        dialog.get_by_role("button", name="Accepter et chercher les sources").click()
        expect(dialog.get_by_role("heading", name=re.compile("Choix de la source"))).to_be_visible()
        expect(dialog.get_by_text("Recommandée par Radarr")).to_be_visible()
        [added] = [b for b in _RadarrToAdd.received if "rootFolderPath" in b]
        assert added["rootFolderPath"] == "/data/docs" and added["addOptions"] == {"searchForMovie": False}
        dialog.get_by_role("button", name=re.compile("^Qualité et dossier")).click()
        expect(dialog.get_by_text("Qualité actuelle : 1080p")).to_be_visible()
        dialog.get_by_role("button", name="Annuler", exact=True).click()
        expect(dialog.get_by_text("Qualité actuelle : 1080p")).to_have_count(0)
        # Aucune source choisie : pas de croix, Échap ne ferme pas ; « Laisser en recherche automatique »
        expect(dialog.get_by_role("button", name="Fermer")).to_have_count(0)
        page.keyboard.press("Escape")
        expect(dialog).to_be_visible()
        dialog.get_by_role("button", name="Laisser en recherche automatique").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        assert {"name": "MoviesSearch", "movieIds": [9]} in _RadarrToAdd.received
        assert page.url == url  # la fiche ne s'est pas ouverte
        expect(card.get_by_role("button", name="Déjà demandé")).to_have_count(1)  # demande enregistrée
        assert page.errors == []
    finally:
        page.request.put("/api/settings", headers={"Origin": server["base"]}, data={"radarr_url": "", "radarr_api_key": "", "radarr_categories": []})
        radarr.shutdown()


class _RadarrToAddEmpty(_RadarrToAdd):
    """Comme _RadarrToAdd, mais le film ajouté n'a encore aucun fichier."""

    MOVIE = {**_RadarrWithMovie.MOVIE, "hasFile": False, "movieFile": None}


def test_no_source_chosen_cancels_the_request(admin_page, server):
    """« Accepter et chercher les sources » puis « Annuler la demande » sans rien télécharger : le film, tout juste
    ajouté et sans fichier, est retiré de Radarr ; la demande disparaît."""
    _RadarrToAddEmpty.received, _RadarrToAddEmpty.deletes, _RadarrToAddEmpty.added = [], [], False
    radarr = HTTPServer(("127.0.0.1", 0), _RadarrToAddEmpty)
    threading.Thread(target=radarr.serve_forever, daemon=True).start()
    page = admin_page
    films = {"id": "films", "name": "Films", "rule": "default", "root_folder": "/data/films", "quality_profile": 4}
    r = page.request.put("/api/settings", headers={"Origin": server["base"]}, data={
        "radarr_url": f"http://127.0.0.1:{radarr.server_port}", "radarr_api_key": "cle-de-test-e2e", "radarr_categories": [films], "radarr_qualities": [4, 5]})
    assert r.ok, r.text()
    try:
        page.goto("/")
        card = page.locator('a[href^="/movie/"]').filter(has=page.get_by_role("button", name="Demander l'ajout")).first
        card = page.locator(f'a[href="{card.get_attribute("href")}"]').first
        card.hover()
        card.get_by_role("button", name="Demander l'ajout").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_role("button", name="Accepter et chercher les sources").click()
        expect(dialog.get_by_text("Recommandée par Radarr")).to_be_visible()
        dialog.get_by_role("button", name="Annuler la demande").click()
        expect(page.get_by_text("Demande annulée : retirée de Radarr")).to_be_visible()
        expect(page.get_by_role("dialog")).to_have_count(0)
        assert _RadarrToAddEmpty.deletes == ["/api/v3/movie/9?deleteFiles=false&addImportExclusion=false"]
        expect(card.get_by_role("button", name="Demander l'ajout")).to_have_count(1)
        assert page.errors == []
    finally:
        page.request.put("/api/settings", headers={"Origin": server["base"]}, data={"radarr_url": "", "radarr_api_key": "", "radarr_categories": []})
        radarr.shutdown()


class _RadarrNight(_RadarrWithMovie):
    """Radarr avec un film surveillé, disponible et sans fichier : à chercher la nuit."""

    MOVIE = {**_RadarrWithMovie.MOVIE, "hasFile": False, "movieFile": None, "monitored": True, "isAvailable": True,
             "minimumAvailability": "released", "digitalRelease": "2026-01-02T00:00:00Z", "year": 2023}

    def do_GET(self):
        if self.path.split("?")[0] == "/api/v3/queue":
            return self._send(200, {"records": []})
        return super().do_GET()


def test_night_search_settings_and_preview(admin_page, server):
    """Profil → Connexions → Radarr : activer la recherche nocturne, l'enregistrer, et voir l'aperçu (rien n'est lancé)."""
    _RadarrNight.received = []
    radarr = HTTPServer(("127.0.0.1", 0), _RadarrNight)
    threading.Thread(target=radarr.serve_forever, daemon=True).start()
    page = admin_page
    films = {"id": "films", "name": "Films", "rule": "default", "root_folder": "/data/films", "quality_profile": 4}
    r = page.request.put("/api/settings", headers={"Origin": server["base"]}, data={
        "radarr_url": f"http://127.0.0.1:{radarr.server_port}", "radarr_api_key": "cle-de-test-e2e", "radarr_categories": [films]})
    assert r.ok, r.text()
    try:
        page.goto("/profile?tab=connections")
        box = page.locator("div.rounded-xl", has=page.get_by_text("Recherche nocturne des films manquants")).last
        box.get_by_label("Recherche nocturne des films manquants").check()
        box.get_by_label("Au plus, par nuit").fill("12")
        box.get_by_label("Reportages : VOSTFR acceptée après (heures, 0 = jamais)").fill("72")
        box.get_by_role("button", name="Enregistrer").click()
        expect(page.get_by_text("Recherche nocturne enregistrée")).to_be_visible()
        saved = page.request.get("/api/settings").json()["radarr_night"]
        assert saved == {"enabled": True, "start": "00:00", "end": "00:55", "max": 12, "days": 7, "vost": 72}
        box.get_by_role("button", name="Aperçu de la prochaine nuit").click()
        expect(box.get_by_text("1 film à chercher ; au plus 12 par nuit :")).to_be_visible()
        expect(box.get_by_text(re.compile(r"Oppenheimer \(2023\) · jamais cherché"))).to_be_visible()
        assert not [b for b in _RadarrNight.received if b.get("name") == "MoviesSearch"]  # l'aperçu ne lance rien
        assert page.errors == []
    finally:
        page.request.put("/api/settings", headers={"Origin": server["base"]}, data={
            "radarr_url": "", "radarr_api_key": "", "radarr_categories": [], "radarr_night": {"enabled": False, "start": "00:00", "end": "00:55", "max": 30, "days": 7}})
        radarr.shutdown()
