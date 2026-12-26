"""Service de scoring ML du matching (F2 logement, F4 colocation).

Charge les modèles entraînés par `manage.py train_matching`. En leur absence,
les appelants retombent sur le moteur expert explicable : l'application
fonctionne toujours, avec ou sans modèles.
"""
from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd

from ml.datasets import pairs
from ml.training.train_f6 import dossier_modele

MODELES = {
    'logement': 'matching_logement',
    'coloc': 'matching_coloc',
}


class ModeleMatchingAbsent(Exception):
    """Le modèle de matching n'est pas encore entraîné."""


def _features(kind: str) -> tuple[list[str], list[str]]:
    if kind == 'logement':
        return pairs.FEATURES_LOGEMENT_CAT, pairs.FEATURES_LOGEMENT_NUM
    return pairs.FEATURES_COLOC_CAT, pairs.FEATURES_COLOC_NUM


@lru_cache(maxsize=2)
def _charger(kind: str):
    chemin = dossier_modele() / f'{MODELES[kind]}.joblib'
    if not chemin.exists():
        raise ModeleMatchingAbsent(
            f"Modèle de matching '{kind}' absent : lancez `manage.py train_matching`."
        )
    import joblib

    return joblib.load(chemin)


def invalider_cache():
    """À appeler après un ré-entraînement."""
    _charger.cache_clear()


def meta(kind: str) -> dict:
    chemin = dossier_modele() / f'{MODELES[kind]}_meta.json'
    if not chemin.exists():
        return {}
    return json.loads(chemin.read_text(encoding='utf-8'))


def _predire(kind: str, lignes: list[dict]) -> list[int] | None:
    if not lignes:
        return []
    try:
        modele = _charger(kind)
    except ModeleMatchingAbsent:
        return None

    cat, num = _features(kind)
    cadre = pd.DataFrame(lignes)
    cadre = cadre.reindex(columns=cat + num)
    predictions = modele.predict(cadre)
    return [int(min(100, max(0, round(float(v))))) for v in predictions]


def scorer_logements(profil, logements) -> dict[int, int] | None:
    """Score ML 0–100 pour chaque annonce ; None si le modèle est absent."""
    logements = list(logements)
    lignes = []
    for logement in logements:
        ligne = pairs.paire_logement(profil, logement)
        ligne['_id'] = logement.id
        lignes.append(ligne)
    scores = _predire('logement', lignes)
    if scores is None:
        return None
    return {ligne['_id']: score for ligne, score in zip(lignes, scores)}


def scorer_coloc(pa, pb) -> int | None:
    """Score ML 0–100 entre deux profils ; None si le modèle est absent."""
    scores = _predire('coloc', [pairs.paire_coloc(pa, pb)])
    if scores is None:
        return None
    return scores[0]
