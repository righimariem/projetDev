"""US6.1 — Recherche en langage naturel.

Extrait des critères structurés F1 depuis une phrase en français
(« un appartement meublé à Ariana moins de 900 DT avec clim »).

Approche : règles + lexiques (pas de LLM payant — cf. ROADMAP risques,
mitigation « LLM optionnel, ou règles »). Chaque critère extrait renvoie
son explication pour que l'utilisateur voie comment sa phrase a été comprise.
"""
from __future__ import annotations

import difflib
import re
import unicodedata

# --- Lexiques ---------------------------------------------------------------

# Villes réellement utilisées dans les annonces (valeurs du champ `ville`) :
# filtrer sur une ville absente de la base ne renverrait jamais rien.
VILLES = [
    'Tunis', 'Ariana', 'La Marsa', 'Sfax', 'Sousse', 'Monastir',
    'Bizerte', 'Gabès', 'Nabeul', 'Djerba', 'Ben Arous', 'Gammarth',
    'Manouba', 'Sidi Bou Said',
]

# Formes écrites dans les phrases (sans accent, minuscules) → ville canonique.
# « marsa » seul doit pointer vers « La Marsa », la valeur stockée en base.
ALIAS_VILLES = {
    'tunis': 'Tunis', 'ariana': 'Ariana',
    'la marsa': 'La Marsa', 'marsa': 'La Marsa', 'marssa': 'La Marsa',
    'la marssa': 'La Marsa', 'el marsa': 'La Marsa',
    'sfax': 'Sfax', 'sousse': 'Sousse', 'monastir': 'Monastir',
    'bizerte': 'Bizerte', 'gabes': 'Gabès', 'nabeul': 'Nabeul',
    'djerba': 'Djerba', 'jerba': 'Djerba', 'houmt souk': 'Djerba',
    'ben arous': 'Ben Arous', 'benarous': 'Ben Arous',
    'gammarth': 'Gammarth', 'manouba': 'Manouba',
    'sidi bou said': 'Sidi Bou Said',
    # Quartiers du Grand Tunis : mêmes correspondances que l'interface.
    'ennasr': 'Ariana', 'menzah': 'Ariana', 'bardo': 'Tunis',
}

# Quartiers → valeur du champ `quartier` (filtre icontains).
QUARTIERS = {
    'carthage': 'Carthage', 'la goulette': 'La Goulette', 'goulette': 'La Goulette',
    'marsa plage': 'Marsa Plage', 'centre urbain nord': 'Centre Urbain Nord',
    'les berges du lac': 'Lac', 'lac 1': 'lac 1', 'lac 2': 'lac 2',
    'lac 3': 'lac 3',
}

# synonyme → nom d'équipement tel que stocké en base
EQUIPEMENTS = {
    'clim': 'Climatisation', 'climatisation': 'Climatisation',
    'wifi': 'Wifi', 'wi-fi': 'Wifi', 'internet': 'Wifi',
    'parking': 'Parking', 'garage': 'Parking',
    'ascenseur': 'Ascenseur',
    'lave-linge': 'Lave-linge', 'lave linge': 'Lave-linge',
    'lave-vaisselle': 'Lave-vaisselle', 'lave vaisselle': 'Lave-vaisselle',
    'balcon': 'Balcon', 'jardin': 'Jardin', 'piscine': 'Piscine',
    'television': 'Television', 'télévision': 'Television', 'tv': 'Television',
}

TYPES = {
    'appartement': 'appartement', 'appart': 'appartement',
    'maison': 'maison', 'villa': 'maison',
    'chambre': 'chambre', 'studio': 'chambre',
}


# --- Utilitaires ------------------------------------------------------------

def _sans_accents(texte: str) -> str:
    return ''.join(
        c for c in unicodedata.normalize('NFD', texte)
        if unicodedata.category(c) != 'Mn'
    ).lower()


def _contient(texte: str, *mots: str) -> bool:
    """Mot entier insensible aux accents/casse (« à Ariana, » ne matche pas…)."""
    return re.search(r'\b(?:' + '|'.join(re.escape(m) for m in mots) + r')\b', texte) is not None


def _mot_entier(texte: str, expression: str) -> bool:
    """Expression entière, sans être collée à une autre lettre/chiffre."""
    return re.search(
        r'(?<![a-z0-9])' + re.escape(expression) + r'(?![a-z0-9])', texte
    ) is not None


def _trouver_ville(texte: str) -> tuple[str | None, str | None]:
    """Ville de la phrase : alias exact, puis tolérance aux fautes de frappe.

    Sans cette tolérance, « marssa » n'était reconnu comme aucune ville : la
    recherche perdait son filtre géographique et renvoyait des annonces
    d'Ariana (les plus récentes), d'où une réponse fausse.
    """
    for alias in sorted(ALIAS_VILLES, key=len, reverse=True):
        if _mot_entier(texte, alias):
            return ALIAS_VILLES[alias], alias
    for mot in re.findall(r'[a-z]{5,}', texte):
        proches = difflib.get_close_matches(mot, list(ALIAS_VILLES), n=1, cutoff=0.87)
        if proches:
            return ALIAS_VILLES[proches[0]], mot
    return None, None


def _trouver_quartier(texte: str) -> tuple[str | None, str | None]:
    """Quartier cité (« Ennasr », « Lac 2 »…) → valeur du filtre `quartier`."""
    for alias in sorted(QUARTIERS, key=len, reverse=True):
        if _mot_entier(texte, alias):
            return QUARTIERS[alias], alias
    m = re.search(r'\blac\s*(\d)\b', texte)
    if m:
        return f'lac {m.group(1)}', m.group(0)
    return None, None


# Mots capitalisés qui suivent « à » sans être des villes (faux positifs).
_MOTS_NON_VILLES = {
    'un', 'une', 'des', 'les', 'mon', 'ma', 'mes', 'son', 'sa', 'ses',
    'budget', 'dt', 'dinars', 'mois', 'chambres', 'pieces', 'surface',
    'partir', 'proximite', 'cote', 'louer', 'vendre', 'deux', 'trois',
}


def _ville_inconnue(brut: str) -> str | None:
    """Ville nommée mais absente de la base (« à Zarzis »).

    On garde le filtre plutôt que de l'ignorer : sans filtre, la recherche
    afficherait des annonces d'autres villes comme si elles correspondaient.
    """
    m = re.search(
        r"\b[àÀaA]\s+(?:(?:la|le|les|el)\s+)?"
        r"([A-ZÀ-ÖØ-Þ][\wÀ-ÿ'’-]{2,})",
        brut,
    )
    if not m:
        return None
    candidat = m.group(1).strip("'’- ")
    if _sans_accents(candidat) in _MOTS_NON_VILLES:
        return None
    return candidat


# --- Extraction -------------------------------------------------------------

def extraire_criteres(question: str) -> dict:
    """Retourne {filtres: dict, explications: [{critere, valeur, source}]}.

    `filtres` est directement utilisable par LogementFilter (F1).
    """
    brut = question or ''
    texte = _sans_accents(brut)
    filtres: dict = {}
    explications: list[dict] = []

    def ajouter(critere, valeur, source):
        filtres.setdefault(critere, valeur)
        explications.append({'critere': critere, 'valeur': valeur, 'source': source})

    # Ville — alias exact puis tolérance aux fautes (« marssa » → La Marsa)
    ville, forme_ville = _trouver_ville(texte)
    if ville:
        ajouter('ville', ville, f'« {forme_ville} » identifiée comme {ville}')
    else:
        quartier, forme_quartier = _trouver_quartier(texte)
        if quartier:
            ajouter('quartier', quartier,
                    f'« {forme_quartier} » identifié comme quartier')
        else:
            inconnue = _ville_inconnue(brut)
            if inconnue:
                ajouter('ville', inconnue,
                        f'« {inconnue} » : aucune annonce Homey dans cette ville')

    # Type de logement
    for mot, valeur in TYPES.items():
        if _contient(texte, mot):
            ajouter('type', valeur, f'« {mot} » identifié comme type de logement')
            break

    # Budget : « moins de 900 DT », « max 900 », « budget 900 », « 900 DT »
    m = re.search(
        r'(?:moins de|maximum|max|budget de|budget|max\.?)\s*(\d{2,5})\s*(?:dt|dinars?)?',
        texte,
    )
    if not m:
        m = re.search(r'(\d{2,5})\s*(?:dt|dinars?)\b', texte)
    if m:
        ajouter('prix_max', int(m.group(1)), f'« {m.group(0).strip()} » → budget maximal')

    # Surface : « 60 m2 », « surface de 60 »
    m = re.search(r'(\d{2,3})\s*m(?:2|²|carres?)', texte)
    if m:
        ajouter('surface_min', int(m.group(1)), f'« {m.group(0)} » → surface minimale')

    # Chambres : « 2 chambres », « 3 pièces »
    m = re.search(r'(\d)\s*(?:chambres?|pieces?)', texte)
    if m:
        ajouter('chambres_min', int(m.group(1)), f'« {m.group(0)} » → nombre de chambres')

    # Meublé / non meublé
    if _contient(texte, 'non meuble', 'sans meuble'):
        ajouter('meuble', False, '« non meublé » → annonce non meublée')
    elif _contient(texte, 'meuble', 'meubles'):
        ajouter('meuble', True, '« meublé » → annonce meublée')

    # Équipements (tous exigés, comme le filtre F1)
    trouves = [
        nom for syn, nom in EQUIPEMENTS.items() if _contient(texte, syn)
    ]
    if trouves:
        uniques = sorted(set(trouves), key=str.lower)
        ajouter('equipements', ','.join(uniques),
                f'Équipements détectés : {", ".join(uniques)}')

    # Disponibilité : « disponible en septembre », « dès septembre »
    m = re.search(
        r'(?:disponible|disponibilite|des|a partir de)\s*(?:en|le)?\s*'
        r'(janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre)'
        r'(?:\s+(\d{4}))?',
        texte,
    )
    if m:
        mois = {
            'janvier': 1, 'fevrier': 2, 'mars': 3, 'avril': 4, 'mai': 5,
            'juin': 6, 'juillet': 7, 'aout': 8, 'septembre': 9,
            'octobre': 10, 'novembre': 11, 'decembre': 12,
        }[m.group(1)]
        annee = int(m.group(2)) if m.group(2) else 2026
        ajouter('disponible_a', f'{annee}-{mois:02d}-01',
                f'« {m.group(0)} » → disponible à partir du {mois:02d}/{annee}')

    # quartier si mentionné (« Lac 2 », « Centre Urbain Nord »…)
    m = re.search(r'\b(lac\s*\d|centre urbain nord|etten\d?)\b', texte)
    if m and 'quartier' not in filtres:
        ajouter('quartier', m.group(1).strip(), f'« {m.group(0)} » → quartier')

    return {'filtres': filtres, 'explications': explications}
