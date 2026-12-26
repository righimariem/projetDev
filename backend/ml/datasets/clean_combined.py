"""Nettoyage du dataset externe `homey_f6_combined.csv` (annonces + synthétique).

Étapes :
  1. contrôles de cohérence (location mensuelle, résidentiel, devise, prix) ;
  2. récupération de la surface (colonne, sinon texte de l'annonce) ;
  3. normalisation des villes vers les villes du marché suivies par Homey ;
  4. déduction de l'état, du meublé et du nombre d'équipements depuis le texte ;
  5. suppression des doublons stricts et des annonces quasi identiques ;
  6. export des lignes propres (`homey_f6_clean.csv`) et enrichissement de
     `dataset_F6.csv` avec les seules annonces réelles.

Le synthétique du fichier n'est pas fusionné dans le dataset d'entraînement :
il suit une autre loi de génération que notre générateur et ne constitue pas
une observation du marché. Il reste présent, nettoyé, dans l'export complet.

Usage :
    python ml/datasets/clean_combined.py
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

DOSSIER = Path(__file__).resolve().parent
SOURCE = DOSSIER / 'homey_f6_combined.csv'
SORTIE_PROPRE = DOSSIER / 'homey_f6_clean.csv'
SORTIE_COMPLETE = DOSSIER / 'homey_f6_clean_all.csv'
DATASET = DOSSIER / 'dataset_F6.csv'
BACKUP = DOSSIER / 'dataset_F6_avant_enrichissement.csv'
RAPPORT = DOSSIER.parent / 'reports' / 'nettoyage_homey_f6_combined.md'

COLONNES = [
    'origine', 'ville', 'type', 'etat', 'meuble', 'surface', 'chambres',
    'sdb', 'nb_equipements', 'age_annonces_ville', 'prix',
]

# Villes du marché suivies par Homey (celles du générateur synthétique),
# plus Mahdia, absente du générateur mais suffisamment représentée ici.
VILLES_CIBLES = {
    'Tunis', 'Ariana', 'La Marsa', 'Sfax', 'Sousse', 'Monastir',
    'Bizerte', 'Gabès', 'Nabeul', 'Djerba', 'Mahdia',
}

VILLE_PAR_QUARTIER = {
    # Grand Tunis
    'tunis': 'Tunis', 'bab el bhar': 'Tunis', 'el menzah': 'Tunis',
    'le bardo': 'Tunis', 'lac de tunis': 'Tunis', 'le kram': 'Tunis',
    'la goulette': 'Tunis', 'la medina': 'Tunis', 'el omrane': 'Tunis',
    'el omrane superieur': 'Tunis', 'sidi el bechir': 'Tunis',
    'bab souika': 'Tunis', 'el ouardia': 'Tunis', 'el kabaria': 'Tunis',
    'essouassi': 'Tunis', 'el mourouj': 'Tunis', 'ezzahra': 'Tunis',
    'cite el khadhra': 'Tunis', 'la nouvelle medina': 'Tunis',
    'megrine': 'Tunis', 'mornag': 'Tunis', 'mornaguia': 'Tunis',
    'fouchana': 'Tunis', 'el hamma': 'Tunis',
    # Ariana
    'ariana ville': 'Ariana', 'el mnihla': 'Ariana', 'soukra': 'Ariana',
    'raoued': 'Ariana', 'sidi thabet': 'Ariana', 'kalaat el andalous': 'Ariana',
    'borj louzir': 'Ariana', 'la soukra': 'Ariana',
    # La Marsa / Carthage
    'carthage': 'La Marsa', 'la marsa': 'La Marsa', 'gammarth': 'La Marsa',
    'sidi bou said': 'La Marsa', 'sidi bou saïd': 'La Marsa',
    # Nabeul / Cap Bon
    'nabeul': 'Nabeul', 'hammamet': 'Nabeul', 'hammam chatt': 'Nabeul',
    'kelibia': 'Nabeul', 'korba': 'Nabeul', 'menzel bouzelfa': 'Nabeul',
    'dar chaabane el fehri': 'Nabeul', 'beni khiar': 'Nabeul',
    'hergla': 'Nabeul', 'bou argoub': 'Nabeul', 'el mida': 'Nabeul',
    # Sousse
    'sousse': 'Sousse', 'sousse jawhara': 'Sousse', 'sousse medina': 'Sousse',
    'hammam sousse': 'Sousse', 'akouda': 'Sousse', 'kalaa kebira': 'Sousse',
    'kalaa sghira': 'Sousse', 'bouficha': 'Sousse', 'msaken': 'Sousse',
    'sidi bou ali': 'Sousse', 'enfidha': 'Sousse',
    # Monastir
    'monastir': 'Monastir', 'ksar helal': 'Monastir', 'sahline': 'Monastir',
    'jemmal': 'Monastir', 'bani hassen': 'Monastir', 'teboulba': 'Monastir',
    'zeramdine': 'Monastir',
    # Mahdia
    'mahdia': 'Mahdia', 'bekalta': 'Mahdia', 'ksour essef': 'Mahdia',
    'chebba': 'Mahdia', 'el jem': 'Mahdia', 'rejiche': 'Mahdia',
    'bou merdes': 'Mahdia', 'chorbane': 'Mahdia',
    # Sfax
    'sfax': 'Sfax', 'sfax ville': 'Sfax', 'sfax sud': 'Sfax',
    'sakiet ezzit': 'Sfax', 'agareb': 'Sfax', 'jebeniana': 'Sfax',
    'sakiet eddaier': 'Sfax', 'thyna': 'Sfax',
    # Bizerte
    'bizerte': 'Bizerte', 'bizerte nord': 'Bizerte',
    'menzel bourguiba': 'Bizerte', 'ras djebel': 'Bizerte',
    'ras jebel': 'Bizerte', 'metline': 'Bizerte',
    # Gabès
    'gabes': 'Gabès', 'gabes sud': 'Gabès', 'gabes ouest': 'Gabès',
    'mareth': 'Gabès', 'matmata': 'Gabès', 'el hamma gabes': 'Gabès',
    # Djerba
    'djerba': 'Djerba', 'djerba houmet souk': 'Djerba',
    'houmt souk': 'Djerba', 'midoun': 'Djerba', 'ajim': 'Djerba',
}

VILLE_PAR_GOUVERNORAT = {
    'tunis': 'Tunis', 'ariana': 'Ariana', 'ben arous': 'Tunis',
    'manouba': 'Tunis', 'nabeul': 'Nabeul', 'sousse': 'Sousse',
    'monastir': 'Monastir', 'mahdia': 'Mahdia', 'sfax': 'Sfax',
    'bizerte': 'Bizerte', 'gabès': 'Gabès', 'gabes': 'Gabès',
    'médenine': 'Djerba', 'mednine': 'Djerba', 'medenine': 'Djerba',
}

MOTIF_SURFACE = re.compile(r'(\d{1,3})\s*(?:m2|m²|mètres? carrés?|metres? carres?)', re.I)
MOTIF_PRIX = re.compile(r'\d[\d\s.]{2,}\s*(?:dt|dinars?)', re.I)

EQUIPEMENTS = {
    'wifi': 'wifi',
    'climatis': 'climatisation',
    'parking': 'parking',
    'ascenseur': 'ascenseur',
    'machine': 'machine à laver',
    'balcon': 'balcon',
    'chauffage': 'chauffage',
    'gardien': 'gardiennage',
}

PRIX_MIN, PRIX_MAX = 100, 6000
SURFACE_MIN, SURFACE_MAX = 15, 400
PPM_MIN, PPM_MAX = 2, 40


def _texte(ligne: pd.Series) -> str:
    return f"{ligne.get('title', '')} {ligne.get('description', '')}".lower()


def _surface(ligne: pd.Series) -> float | None:
    valeur = ligne.get('surface_m2')
    if pd.notna(valeur) and SURFACE_MIN <= float(valeur) <= SURFACE_MAX:
        return float(valeur)
    for texte in (str(ligne.get('title', '')), str(ligne.get('description', ''))):
        for trouvaille in MOTIF_SURFACE.finditer(texte):
            candidate = int(trouvaille.group(1))
            if SURFACE_MIN <= candidate <= SURFACE_MAX:
                return float(candidate)
    return None


def _ville(ligne: pd.Series) -> str | None:
    quartier = str(ligne.get('city', '')).strip().lower()
    if quartier in VILLE_PAR_QUARTIER:
        return VILLE_PAR_QUARTIER[quartier]
    gouvernorat = str(ligne.get('governorate', '')).strip().lower()
    return VILLE_PAR_GOUVERNORAT.get(gouvernorat)


def _etat(texte: str) -> str:
    if 'neuf' in texte or 'jamais habité' in texte or 'jamais habite' in texte:
        return 'neuf'
    if any(mot in texte for mot in ('rénover', 'renover', 'à refaire', 'a refaire', 'travaux')):
        return 'a_renover'
    return 'bon'


def _meuble(ligne: pd.Series, texte: str) -> bool:
    valeur = ligne.get('furnished')
    if pd.notna(valeur):
        return bool(valeur)
    if any(mot in texte for mot in ('non meubl', 'sans meuble', 'non-meubl')):
        return False
    return 'meubl' in texte


def _equipements(texte: str, meuble: bool) -> int:
    trouves = {nom for motif, nom in EQUIPEMENTS.items() if motif in texte}
    if meuble:
        trouves.add('meublé')
    return min(len(trouves), 10)


def _normaliser(df: pd.DataFrame) -> pd.DataFrame:
    lignes = []
    for _, ligne in df.iterrows():
        texte = _texte(ligne)
        surface = _surface(ligne)
        ville = _ville(ligne)
        meuble = _meuble(ligne, texte)
        lignes.append({
            'ville': ville,
            'type': 'chambre' if ligne.get('room_or_shared') == 1 else 'appartement',
            'etat': _etat(texte),
            'meuble': meuble,
            'surface': surface,
            'chambres': ligne.get('bedrooms'),
            'sdb': ligne.get('bathrooms'),
            'nb_equipements': _equipements(texte, meuble),
            'age_annonces_ville': 30.0,
            'prix': ligne.get('price'),
            'url': ligne.get('url'),
            'source': ligne.get('source'),
        })
    return pd.DataFrame(lignes)


def nettoyer(df: pd.DataFrame) -> tuple[pd.DataFrame, list[tuple[str, int]]]:
    """Retourne les lignes propres et le journal des suppressions."""
    journal: list[tuple[str, int]] = []

    def filtrer(masque: pd.Series, raison: str) -> pd.DataFrame:
        nonlocal df
        avant = len(df)
        df = df[masque].copy()
        journal.append((raison, avant - len(df)))
        return df

    filtrer(df['currency'].str.lower() == 'tnd', 'devise autre que TND')
    filtrer(df['rental_period'].str.lower() == 'monthly', 'location non mensuelle')
    filtrer(df['property_type'].str.lower().isin(['appartement', 'studio', 'chambre']),
            'type non résidentiel')

    for drapeau in ('commercial_or_office', 'looking_for_rental', 'seasonal_or_school',
                    'exclude_from_residential_model'):
        if drapeau in df.columns:
            filtrer(~df[drapeau].fillna(0).astype(float).eq(1), f'drapeau {drapeau}')

    normale = _normaliser(df)
    normale['url'] = df['url'].values
    normale['source'] = df['source'].values
    df = normale

    filtrer(df['prix'].between(PRIX_MIN, PRIX_MAX), 'prix hors bornes (100–6000 DT)')
    filtrer(df['surface'].notna(), 'surface absente ou illisible')

    df['ppm'] = df['prix'] / df['surface']
    filtrer(df['ppm'].between(PPM_MIN, PPM_MAX), 'prix/m² aberrant')
    filtrer(df['ville'].isin(VILLES_CIBLES), 'ville hors marché suivi')

    df['chambres'] = df['chambres'].fillna(
        (df['surface'] / 35).round().clip(lower=1)
    ).clip(1, 8).astype(int)
    df['sdb'] = df['sdb'].fillna(1).clip(1, 5).astype(int)
    df['nb_equipements'] = df['nb_equipements'].clip(0, 10).astype(int)
    df['meuble'] = df['meuble'].astype(bool)
    df['surface'] = df['surface'].round().astype(int)
    df['prix'] = df['prix'].round().astype(int)

    avant = len(df)
    df = df.drop_duplicates(subset=['url', 'prix', 'surface', 'chambres'])
    journal.append(('doublons stricts (URL + caractéristiques)', avant - len(df)))

    avant = len(df)
    df = df.drop_duplicates(subset=['ville', 'surface', 'chambres', 'sdb', 'prix'])
    journal.append(('annonces quasi identiques (ville, surface, pièces, prix)', avant - len(df)))

    df = df.sort_values(['source', 'ville', 'prix']).reset_index(drop=True)
    return df, journal


def main() -> None:
    brut = pd.read_csv(SOURCE)
    propre, journal = nettoyer(brut)

    reel = propre[propre['source'] == 'real'].copy()
    reel['origine'] = 'dataset externe (reelle)'
    synthetique = propre[propre['source'] == 'synthetic'].copy()
    synthetique['origine'] = 'synthetique (dataset externe)'

    reel[COLONNES + ['url']].to_csv(SORTIE_PROPRE, index=False, encoding='utf-8-sig')
    pd.concat([reel, synthetique], ignore_index=True)[COLONNES + ['url']].to_csv(
        SORTIE_COMPLETE, index=False, encoding='utf-8-sig'
    )

    base = pd.read_csv(DATASET)
    if not BACKUP.exists():
        base.to_csv(BACKUP, index=False, encoding='utf-8-sig')
    enrichi = pd.concat([base, reel[COLONNES]], ignore_index=True)
    avant = len(enrichi)
    enrichi = enrichi.drop_duplicates(
        subset=['ville', 'type', 'etat', 'meuble', 'surface', 'chambres', 'sdb',
                'nb_equipements', 'prix']
    )
    doublons = avant - len(enrichi)
    enrichi.to_csv(DATASET, index=False, encoding='utf-8-sig')

    horodatage = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    lignes = [
        '# Nettoyage du dataset `homey_f6_combined`',
        '',
        f'- Généré le : {horodatage}',
        f'- Fichier source : `{SOURCE.name}` — **{len(brut)}** lignes',
        f'- Lignes conservées (réel + synthétique) : **{len(propre)}**',
        f'- Annonces réelles conservées : **{len(reel)}**',
        f'- Synthétiques conservés : **{len(synthetique)}**',
        '',
        '## Lignes écartées',
        '',
        '| Raison | Lignes |',
        '|---|---:|',
        *[f'| {raison} | {nombre} |' for raison, nombre in journal],
        '',
        '## Traitements appliqués',
        '',
        '- Surface reprise de `surface_m2`, sinon extraite du titre ou de la description '
        '(motif `m²` / `m2`) ; les annonces sans surface exploitable sont écartées.',
        '- Villes ramenées aux villes du marché Homey (quartier puis gouvernorat) ; '
        'les localités hors marché suivi sont écartées.',
        '- État déduit du texte : `neuf`, `a_renover` ou `bon` par défaut.',
        '- Meublé : colonne `furnished` si renseignée, sinon mention « meublé » du texte.',
        '- Nombre d’équipements : comptage des équipements cités dans le texte '
        '(climatisation, parking, ascenseur, wifi, chauffage, balcon, gardiennage, machine).',
        '- `age_annonces_ville` fixé à 30 jours, valeur par défaut déjà utilisée pour les '
        'annonces de la base.',
        f'- Prix/m² conservé entre {PPM_MIN} et {PPM_MAX} DT/m², prix entre {PRIX_MIN} et {PRIX_MAX} DT.',
        '- Doublons stricts puis annonces quasi identiques supprimés.',
        '',
        '## Enrichissement',
        '',
        f'- `dataset_F6.csv` : **{len(base)} → {len(enrichi)}** lignes '
        f'({doublons} doublon(s) supplémentaire(s) supprimé(s)).',
        '- Seules les annonces réelles enrichissent le dataset d’entraînement. '
        'Le synthétique du fichier suit une autre loi de génération que notre générateur : '
        'il est nettoyé et conservé dans `homey_f6_clean_all.csv`, mais pas fusionné '
        '(mélanger deux générateurs synthétiques fausserait l’évaluation).',
        '- Sauvegarde de l’ancien dataset : `dataset_F6_avant_enrichissement.csv`.',
        '',
    ]
    RAPPORT.parent.mkdir(parents=True, exist_ok=True)
    RAPPORT.write_text('\n'.join(lignes), encoding='utf-8')

    print(f'Brut {len(brut)} → propre {len(propre)} (réel {len(reel)}, synth {len(synthetique)})')
    for raison, nombre in journal:
        print(f'  - {raison}: {nombre}')
    print(f'dataset_F6.csv : {len(base)} → {len(enrichi)} lignes')
    print(f'Rapport : {RAPPORT}')


if __name__ == '__main__':
    main()
