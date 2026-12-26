"""Entraînement des modèles de matching (F2 logement, F4 colocation).

Protocole complet, identique aux deux cibles :
  1. dataset de paires labellisé depuis la base ;
  2. split reproductible (groupé par profil pour le logement) ;
  3. validation croisée K-fold sur le train ;
  4. entraînement de plusieurs familles de modèles ;
  5. prédiction sur le test ;
  6. métriques MAE / RMSE / R² / Spearman ;
  7. sélection par MAE de validation croisée, test en confirmation ;
  8. sauvegarde du meilleur pipeline + rapport Markdown.

Usage : `python manage.py train_matching`.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import (
    ExtraTreesRegressor,
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold, GroupShuffleSplit, KFold, cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeRegressor

from ml.datasets import pairs
from ml.training.train_f6 import dossier_modele

DOSSIER_RAPPORTS = Path(__file__).resolve().parent.parent / 'reports'
DOSSIER_DATASETS = Path(__file__).resolve().parent.parent / 'datasets'


def dossier_rapports() -> Path:
    return Path(os.environ.get('HOMEY_RAPPORT_DIR', DOSSIER_RAPPORTS))


def dossier_datasets() -> Path:
    return Path(os.environ.get('HOMEY_DATASET_DIR', DOSSIER_DATASETS))


# ---------------------------------------------------------------------------
# Catalogue des modèles candidats
# ---------------------------------------------------------------------------
def _catalogue(seed: int) -> dict[str, Callable[[], object]]:
    from lightgbm import LGBMRegressor

    return {
        'dummy_moyenne': lambda: DummyRegressor(strategy='mean'),
        'ridge': lambda: Ridge(alpha=1.0, random_state=seed),
        'knn_7': lambda: KNeighborsRegressor(n_neighbors=7, weights='distance'),
        'arbre_decision': lambda: DecisionTreeRegressor(max_depth=10, random_state=seed),
        'random_forest': lambda: RandomForestRegressor(
            n_estimators=150, min_samples_leaf=2, n_jobs=-1, random_state=seed
        ),
        'extra_trees': lambda: ExtraTreesRegressor(
            n_estimators=150, min_samples_leaf=2, n_jobs=-1, random_state=seed
        ),
        'gradient_boosting': lambda: GradientBoostingRegressor(
            n_estimators=200, learning_rate=0.05, max_depth=4, random_state=seed
        ),
        'hist_gradient_boosting': lambda: HistGradientBoostingRegressor(
            max_iter=200, learning_rate=0.05, random_state=seed
        ),
        'lightgbm': lambda: LGBMRegressor(
            n_estimators=200, learning_rate=0.05, num_leaves=31,
            random_state=seed, verbose=-1,
        ),
    }


def _pipeline(estimateur, cat: list[str], num: list[str]) -> Pipeline:
    prep = ColumnTransformer(
        [
            ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), cat),
            ('num', StandardScaler(), num),
        ],
        verbose_feature_names_out=False,
    )
    return Pipeline([('prep', prep), ('model', estimateur)])


def _spearman(y_true, y_pred) -> float:
    from scipy.stats import spearmanr

    valeur = spearmanr(y_true, y_pred).correlation
    return float(valeur) if valeur == valeur else 0.0


@dataclass
class Resultat:
    nom: str
    cv_mae: float
    cv_mae_std: float
    cv_r2: float
    temps: float
    test: dict = field(default_factory=dict)
    modele: object | None = None


# ---------------------------------------------------------------------------
# Comparaison + sélection
# ---------------------------------------------------------------------------
def comparer(
    df: pd.DataFrame,
    cat: list[str],
    num: list[str],
    groupe: str | None = None,
    folds: int = 5,
    test_size: float = 0.25,
    seed: int = 42,
) -> dict:
    """Compare les modèles candidats et retourne le tableau + le meilleur."""
    if df.empty:
        raise ValueError('Dataset de paires vide.')

    X = df[cat + num].copy()
    y = df[pairs.CIBLE].astype(float)
    groupes = df[groupe].values if groupe else None

    if groupe:
        decoupage = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
        idx_train, idx_test = next(decoupage.split(X, y, groupes))
        X_train, X_test = X.iloc[idx_train], X.iloc[idx_test]
        y_train, y_test = y.iloc[idx_train], y.iloc[idx_test]
        groupes_train = groupes[idx_train]
        cv = GroupKFold(n_splits=folds)
        cv_groups = groupes_train
    else:
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=test_size, random_state=seed
        )
        cv = KFold(n_splits=folds, shuffle=True, random_state=seed)
        cv_groups = None

    resultats: list[Resultat] = []
    for nom, fabrique in _catalogue(seed).items():
        modele = _pipeline(fabrique(), cat, num)

        scores = cross_val_score(
            modele, X_train, y_train, cv=cv, groups=cv_groups,
            scoring='neg_mean_absolute_error', n_jobs=-1,
        )
        cv_mae = float(-scores.mean())
        cv_std = float(scores.std())
        cv_r2 = float(cross_val_score(
            modele, X_train, y_train, cv=cv, groups=cv_groups,
            scoring='r2', n_jobs=-1,
        ).mean())

        debut = time.perf_counter()
        modele.fit(X_train, y_train)
        duree = time.perf_counter() - debut

        pred = modele.predict(X_test)
        test = {
            'mae': round(float(mean_absolute_error(y_test, pred)), 2),
            'rmse': round(float(mean_squared_error(y_test, pred) ** 0.5), 2),
            'r2': round(float(r2_score(y_test, pred)), 4),
            'spearman': round(_spearman(y_test, pred), 4),
            'n_test': int(len(y_test)),
        }
        resultats.append(Resultat(nom, cv_mae, cv_std, cv_r2, duree, test, modele))

    # Sélection par MAE de validation croisée ; le test ne sert qu'à confirmer.
    resultats.sort(key=lambda r: r.cv_mae)
    meilleur = resultats[0]

    tableau = pd.DataFrame([
        {
            'rang': rang,
            'modele': r.nom,
            'cv_mae': round(r.cv_mae, 2),
            'cv_mae_std': round(r.cv_mae_std, 2),
            'cv_r2': round(r.cv_r2, 4),
            'test_mae': r.test['mae'],
            'test_rmse': r.test['rmse'],
            'test_r2': r.test['r2'],
            'test_spearman': r.test['spearman'],
            'temps_s': round(r.temps, 3),
        }
        for rang, r in enumerate(resultats, start=1)
    ])

    return {
        'resultats': tableau,
        'meilleur': meilleur,
        'n_train': int(len(X_train)),
        'n_test': int(len(X_test)),
    }


def _metriques(bloc: dict) -> dict:
    meilleur = bloc['meilleur']
    return {
        'meilleur_modele': meilleur.nom,
        'meilleur_cv_mae': round(meilleur.cv_mae, 2),
        'meilleur_test_mae': meilleur.test['mae'],
        'meilleur_test_r2': meilleur.test['r2'],
        'meilleur_test_spearman': meilleur.test['spearman'],
    }


def _sauver(bloc: dict, kind: str, df: pd.DataFrame, cat: list[str], num: list[str],
            tests: dict, seed: int, folds: int) -> dict:
    version = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    dossier_modele().mkdir(parents=True, exist_ok=True)
    import joblib

    chemin = dossier_modele() / f'matching_{kind}.joblib'
    joblib.dump(bloc['meilleur'].modele, chemin)

    meta = {
        'version': version,
        'entraine_le': datetime.now(timezone.utc).isoformat(),
        'cible': f'compatibilite {kind} 0-100',
        'source_etiquettes': 'moteur expert explicable (regles ponderees)',
        'n_echantillons': int(len(df)),
        'n_train': bloc['n_train'],
        'n_test': bloc['n_test'],
        'folds': folds,
        'seed': seed,
        'features_cat': cat,
        'features_num': num,
        'meilleur_modele': bloc['meilleur'].nom,
        'cv_mae': round(bloc['meilleur'].cv_mae, 2),
        'cv_mae_std': round(bloc['meilleur'].cv_mae_std, 2),
        'test': bloc['meilleur'].test,
        'comparaison': tests,
    }
    (dossier_modele() / f'matching_{kind}_meta.json').write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding='utf-8'
    )
    return meta


def entrainer_logements(df: pd.DataFrame, folds: int = 5, seed: int = 42) -> dict:
    bloc = comparer(
        df, pairs.FEATURES_LOGEMENT_CAT, pairs.FEATURES_LOGEMENT_NUM,
        groupe='profil_id', folds=folds, seed=seed,
    )
    meta = _sauver(
        bloc, 'logement', df, pairs.FEATURES_LOGEMENT_CAT, pairs.FEATURES_LOGEMENT_NUM,
        folds=folds, seed=seed, tests=bloc['resultats'].to_dict('records'),
    )
    return {**bloc, 'meta': meta}


def entrainer_coloc(df: pd.DataFrame, folds: int = 5, seed: int = 42) -> dict:
    bloc = comparer(
        df, pairs.FEATURES_COLOC_CAT, pairs.FEATURES_COLOC_NUM,
        groupe=None, folds=folds, seed=seed,
    )
    meta = _sauver(
        bloc, 'coloc', df, pairs.FEATURES_COLOC_CAT, pairs.FEATURES_COLOC_NUM,
        folds=folds, seed=seed, tests=bloc['resultats'].to_dict('records'),
    )
    return {**bloc, 'meta': meta}


# ---------------------------------------------------------------------------
# Rapport
# ---------------------------------------------------------------------------
def _tableau_markdown(tableau: pd.DataFrame) -> str:
    entetes = ['#', 'Modèle', 'MAE CV', '± écart-type', 'R² CV',
               'MAE test', 'RMSE test', 'R² test', 'Spearman test', 'Temps (s)']
    lignes = [
        '| ' + ' | '.join(entetes) + ' |',
        '|' + '|'.join(['---'] + ['---:'] * (len(entetes) - 1)) + '|',
    ]
    for _, r in tableau.iterrows():
        lignes.append(
            f"| {r['rang']} | `{r['modele']}` | {r['cv_mae']} | {r['cv_mae_std']} | "
            f"{r['cv_r2']} | {r['test_mae']} | {r['test_rmse']} | {r['test_r2']} | "
            f"{r['test_spearman']} | {r['temps_s']} |"
        )
    return '\n'.join(lignes)


def ecrire_rapport(logement: dict, coloc: dict, meta_l: dict, meta_c: dict) -> Path:
    dossier = dossier_rapports()
    dossier.mkdir(parents=True, exist_ok=True)
    horodatage = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    chemin = dossier / f'matching_{horodatage}.md'

    def bloc(titre: str, resultat: dict, meta: dict) -> list[str]:
        return [
            f'## {titre}',
            '',
            f'- Paires : **{meta["n_echantillons"]}** '
            f'(train {meta["n_train"]} / test {meta["n_test"]})',
            f'- Validation croisée : **{meta["folds"]}-fold**, graine {meta["seed"]}',
            f'- Modèle retenu : **`{meta["meilleur_modele"]}`**',
            f'- MAE CV : **{meta["cv_mae"]}** points (± {meta["cv_mae_std"]}), '
            f'MAE test : **{meta["test"]["mae"]}** points',
            f'- R² test : **{meta["test"]["r2"]}**, '
            f'Spearman test : **{meta["test"]["spearman"]}**',
            '',
            _tableau_markdown(resultat['resultats']),
            '',
        ]

    lignes = [
        '# Matching par apprentissage supervisé — F2 (logement) et F4 (colocation)',
        '',
        f'- Généré le : {datetime.now(timezone.utc).isoformat()}',
        '- Modèles : `ml/models/matching_logement.joblib`, `ml/models/matching_coloc.joblib`',
        '',
        '## Protocole',
        '',
        '1. Dataset de paires construit depuis la base : '
        'locataires × annonces actives (F2), locataires × locataires (F4).',
        '2. Features = écarts bruts (budget, ville, chambres, surface, équipements, '
        'disponibilité, mode de vie…) ; **le score expert n\'est jamais une entrée**.',
        '3. Cible = score de compatibilité 0–100 du moteur expert explicable '
        '(étiquette d\'apprentissage).',
        '4. Split reproductible ; pour F2, découpage **groupé par profil** afin '
        'qu\'un même locataire ne soit pas des deux côtés.',
        '5. Prétraitement commun : one-hot des catégorielles, standardisation des numériques.',
        '6. Validation croisée K-fold sur le train, sélection par MAE de validation croisée.',
        '7. Le test ne sert qu\'à confirmer ; Spearman mesure la qualité du classement.',
        '',
        '## Lecture critique',
        '',
        '- Les étiquettes proviennent du moteur expert : le modèle apprend et généralise '
        'la fonction de compatibilité, il ne découvre pas un comportement utilisateur réel '
        '(aucun historique de clics ou d\'acceptations suffisant à ce stade).',
        '- Les scores sont donc cohérents avec les règles, mais non linéaires : '
        'les arbres capturent les interactions entre critères (budget × ville, '
        'surface × chambres…).',
        '- Dès que les propositions acceptées/refusées seront assez nombreuses, '
        'la cible pourra être remplacée par le retour réel sans changer le pipeline.',
        '',
        *bloc('F2 — locataire ↔ annonce', logement, meta_l),
        *bloc('F4 — locataire ↔ locataire', coloc, meta_c),
    ]
    chemin.write_text('\n'.join(lignes), encoding='utf-8')
    return chemin
