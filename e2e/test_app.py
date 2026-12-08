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
    envoi à Radarr, puis horloge « Déjà demandé »."""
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
        assert page.errors == []
    finally:
        page.request.put("/api/settings", headers={"Origin": server["base"]}, data={"radarr_url": "", "radarr_api_key": "", "radarr_categories": []})
        radarr.shutdown()
