"""Motifs de refus des sources (recherche interactive Radarr / Sonarr), en anglais côté Radarr / Sonarr : traduits en
modèles français avec leurs valeurs, que l'interface traduit ensuite dans la langue du profil. Un motif inconnu est
gardé tel quel (en anglais). Phrases relevées dans Radarr 7 et Sonarr 4.
"""

import re

# (expression, modèle français, noms des valeurs capturées) — la première qui correspond l'emporte
_RULES: list[tuple[str, str, tuple[str, ...]]] = [
    (r"Not enough seeders: (\d+)\. Minimum seeders: (\d+)", "Pas assez de seeders : {n} (minimum {min})", ("n", "min")),
    (r"(?:Quality )?(.+?) is not wanted in profile", "Qualité {quality} non voulue par le profil", ("quality",)),
    (r"(.+?) is smaller than minimum allowed (.+?)(?: \(for .+\))?", "Trop petite : {size} (minimum {min})", ("size", "min")),
    (r"(.+?) is larger than maximum allowed (.+?)(?: \(for .+\))?", "Trop grosse : {size} (maximum {max})", ("size", "max")),
    (r"Existing file on disk is of equal or higher preference: (.+)", "Le fichier actuel est équivalent ou meilleur : {quality}", ("quality",)),
    (r"Existing file on disk is of equal or higher revision: (.+)", "Le fichier actuel est d'une version égale ou plus récente : {quality}", ("quality",)),
    (r"Existing file (?:on disk )?meets (?:quality )?cutoff: (.+?)(?: \[.*\])?", "Le fichier actuel atteint déjà la qualité visée : {quality}", ("quality",)),
    (r"Existing file on disk meets Custom Format cutoff: (.+)", "Le fichier actuel atteint déjà le score de formats visé : {score}", ("score",)),
    (r"Existing file on disk has a equal or higher Custom Format score: (.+)", "Le fichier actuel a un score de formats égal ou supérieur : {score}", ("score",)),
    (r"Existing file on disk has Custom Format score within Custom Format score increment: (.+)",
     "Score de formats pas assez supérieur à celui du fichier actuel : {score}", ("score",)),
    (r"Existing file (?:on disk )?and (?:the )?Quality [Pp]rofile(?: '.*')? does not allow upgrades",
     "Le profil de qualité n'autorise pas à remplacer le fichier actuel", ()),
    (r"Not an upgrade for existing (?:movie|episode) file(?:\(s\))?\. Existing quality: (.+?)\. New Quality (.+?)\.?",
     "Pas mieux que le fichier actuel ({existing}) : {new}", ("existing", "new")),
    (r"Custom Formats (.*) have score (-?\d+) below (?:Movie's|Series) profile minimum (-?\d+)",
     "Score de formats {score} sous le minimum du profil ({min})", ("formats", "score", "min")),
    (r"(?:Quality for )?[Rr]elease in queue (?:already meets cutoff|meets quality cutoff|is of equal or higher preference|is of equal or higher revision"
     r"|meets Custom Format cutoff|has an equal or higher Custom Format score|has Custom Format score within Custom Format score increment): (.+)",
     "Un téléchargement en cours est déjà aussi bon : {quality}", ("quality",)),
    (r"Release in queue and Quality Profile '.*' does not allow upgrades", "Un téléchargement est déjà en cours et le profil n'autorise pas mieux", ()),
    (r".*grab event in history.*", "Une source aussi bonne a déjà été récupérée récemment", ()),
    (r"Only ([\d.,]+) minutes old, minimum age is (\d+) minutes", "Trop récente : {age} min (âge minimum {min} min)", ("age", "min")),
    (r"Older than configured retention|Report age: .* rejected by user's retention limit", "Plus ancienne que la rétention configurée", ()),
    (r".*blocklist.*", "Source sur la liste de blocage", ()),
    (r"Has same (?:release name|torrent hash) as a grabbed and imported release", "Déjà récupérée et importée", ()),
    (r"Movie is not monitored", "Film non surveillé", ()),
    (r"Episode is not monitored(?:\. Rejecting)?|No episodes in the release are monitored(?:\. Rejecting)?", "Épisode non surveillé", ()),
    (r"Movie has already been imported", "Film déjà importé", ()),
    (r"Episode has already been imported", "Épisode déjà importé", ()),
    (r"Movie .* will only be considered available .*", "Film pas encore considéré comme disponible", ()),
    (r"(?:\[.*\] )?[Cc]ontains these ignored terms: (.+)", "Contient des termes exclus : {terms}", ("terms",)),
    (r"(?:\[.*\] )?[Dd]oes not contain one of the required terms: (.+)", "Ne contient aucun des termes requis : {terms}", ("terms",)),
    (r"(?:\[.*\] )?(Torrent|Usenet) is not enabled for this (?:movie|series)", "{protocol} n'est pas activé pour ce titre", ("protocol",)),
    (r"Original Language ?\((.+)\) is wanted, but found (.+)", "Langue originale voulue ({wanted}), trouvée : {found}", ("wanted", "found")),
    (r"Report Language: (.+) rejected because it is not wanted, wanted (.+)", "Langue {found} non voulue (voulue : {wanted})", ("found", "wanted")),
    (r"(.+) is wanted, but found (.+)", "Langue voulue : {wanted}, trouvée : {found}", ("wanted", "found")),
    (r"Full season (?:release .*)?rejected\. All episodes haven't aired yet\.?", "Saison complète refusée : tous les épisodes ne sont pas encore diffusés", ()),
    (r"Multi-season release.*", "Les sources de plusieurs saisons ne sont pas acceptées", ()),
    (r"(?:Release rejected since the )?[Ee]pisode wasn't requested.*", "Ne contient pas l'épisode demandé", ()),
    (r"Delay Profile requires a waiting period of (\d+) minutes for .+", "Le profil de délai impose d'attendre {n} min", ("n",)),
    (r"Indexer .* has tags\. None of these are present on (?:movie|series) .*", "Les étiquettes de l'indexeur ne correspondent pas à ce titre", ()),
    (r"Movie runtime is 0, unable to validate size.*", "Durée du film inconnue : taille impossible à vérifier", ()),
    (r"(?:\[.*\] )?appears to be a sample.*|Sample", "Semble n'être qu'un extrait (sample)", ()),
    (r"Air date is missing", "Date de diffusion manquante", ()),
]
_COMPILED = [(re.compile(rf"^{pattern}$"), text, names) for pattern, text, names in _RULES]


def translate(reason: str) -> dict:
    """{"text": modèle français (ou motif d'origine si inconnu), "params": valeurs à placer}."""
    reason = reason.strip()[:500]  # texte venu de Radarr / Sonarr : borné avant les expressions
    for pattern, text, names in _COMPILED:
        m = pattern.match(reason)
        if m:
            return {"text": text, "params": {k: (v or "").strip() for k, v in zip(names, m.groups())}}
    return {"text": reason, "params": {}}
