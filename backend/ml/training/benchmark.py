"""Banc d'évaluation F6 : comparaison de plusieurs familles de modèles.

Réalise, dans un seul appel, toutes les étapes attendues :
  1. construction du dataset (réel + synthétique) ;
  2. split train/test reproductible ;
  3. validation croisée K-fold sur le train ;
  4. entraînement de chaque modèle candidat ;
  5. prédiction sur le test ;
  6. métriques (MAE, RMSE, MedAE, R², MAPE, MAE % du prix médian) ;
  7. classement et sélection du meilleur ;
  8. rapport Markdown + CSV + graphiques PNG.

Usage :
    python manage.py benchmark_prix
    python manage.py benchmark_prix --n 5000 --folds 10
    python manage.py benchmark_prix --modeles lineaire,ridge,lightgbm
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer, TransformedTargetRegressor
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import (
    ExtraTreesRegressor,
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.linear_model import ElasticNet, Lasso, LinearRegression, Ridge
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    r2_score,
)
from sklearn.model_selection import KFold, cross_val_score, train_test_split
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import SVR
from sklearn.tree import DecisionTreeRegressor

from .train_f6 import CIBLE, FEATURES_CAT, FEATURES_NUM, construire_features

DOSSIER_RAPPORTS = Path(__file__).resolve().parent.parent / 'reports'


def dossier_rapports() -> Path:
    """Dossier des rapports — surchargeable via HOMEY_RAPPORT_DIR (tests)."""
    return Path(os.environ.get('HOMEY_RAPPORT_DIR', DOSSIER_RAPPORTS))


# ---------------------------------------------------------------------------
# Catalogue des modèles candidats
# ---------------------------------------------------------------------------
# Chaque entrée est une fabrique : elle reçoit la graine et renvoie un
# estimateur sklearn « nu ». L'encodage des variables et la transformation
# logarithmique de la cible sont ajoutés uniformément plus bas, afin que la
# comparaison porte uniquement sur le modèle, pas sur le prétraitement.
def _catalogue(seed: int) -> dict[str, Callable[[], object]]:
    modeles: dict[str, Callable[[], object]] = {
        'dummy_median': lambda: DummyRegressor(strategy='median'),
        'lineaire': lambda: LinearRegression(),
        'ridge': lambda: Ridge(alpha=1.0, random_state=seed),
        # Alpha faible : la cible est en log1p, un alpha de 1 écraserait
        # tous les coefficients et ramènerait le modèle à une constante.
        'lasso': lambda: Lasso(alpha=0.01, max_iter=20_000, random_state=seed),
        'elasticnet': lambda: ElasticNet(alpha=0.01, l1_ratio=0.3, max_iter=20_000, random_state=seed),
        'knn_5': lambda: KNeighborsRegressor(n_neighbors=5, weights='distance'),
        'knn_15': lambda: KNeighborsRegressor(n_neighbors=15, weights='distance'),
        'arbre_decision': lambda: DecisionTreeRegressor(max_depth=12, random_state=seed),
        'random_forest': lambda: RandomForestRegressor(
            n_estimators=200, min_samples_leaf=2, n_jobs=-1, random_state=seed
        ),
        'extra_trees': lambda: ExtraTreesRegressor(
            n_estimators=200, min_samples_leaf=2, n_jobs=-1, random_state=seed
        ),
        'gradient_boosting': lambda: GradientBoostingRegressor(
            n_estimators=300, learning_rate=0.05, max_depth=4, random_state=seed
        ),
        'hist_gradient_boosting': lambda: HistGradientBoostingRegressor(
            max_iter=300, learning_rate=0.05, max_depth=None, random_state=seed
        ),
    }

    # SVR RBF : bon compromis biais/variance sur petits jeux, mais coûteux.
    modeles['svr_rbf'] = lambda: SVR(C=100.0, gamma='scale', epsilon=0.1)

    # LightGBM est la dépendance de production : toujours présent.
    from lightgbm import LGBMRegressor

    modeles['lightgbm'] = lambda: LGBMRegressor(
        n_estimators=300, learning_rate=0.05, num_leaves=31,
        random_state=seed, verbose=-1,
    )

    # Modèles optionnels : n'apparaissent que s'ils sont installés.
    try:
        from xgboost import XGBRegressor

        modeles['xgboost'] = lambda: XGBRegressor(
            n_estimators=300, learning_rate=0.05, max_depth=6,
            subsample=0.9, colsample_bytree=0.9, random_state=seed, n_jobs=-1,
        )
    except ImportError:
        pass

    try:
        from catboost import CatBoostRegressor

        modeles['catboost'] = lambda: CatBoostRegressor(
            iterations=300, learning_rate=0.05, depth=6,
            random_seed=seed, verbose=False,
        )
    except ImportError:
        pass

    return modeles


def modeles_disponibles(seed: int = 42) -> list[str]:
    return sorted(_catalogue(seed))


# ---------------------------------------------------------------------------
# Prétraitement commun
# ---------------------------------------------------------------------------
def _preprocesseur() -> ColumnTransformer:
    return ColumnTransformer(
        [
            ('cat', OneHotEncoder(handle_unknown='ignore', sparse_output=False), FEATURES_CAT),
            # Standardisation : indispensable pour KNN, SVR et les modèles
            # linéaires pénalisés ; sans effet sur les arbres.
            ('num', StandardScaler(), FEATURES_NUM),
        ],
        verbose_feature_names_out=False,
    )


def _enveloppe(estimateur) -> TransformedTargetRegressor:
    """Pipeline complet : encodage + modèle + cible logarithmique."""
    return TransformedTargetRegressor(
        regressor=Pipeline([('prep', _preprocesseur()), ('model', estimateur)]),
        func=np.log1p,
        inverse_func=np.expm1,
    )


# ---------------------------------------------------------------------------
# Métriques
# ---------------------------------------------------------------------------
def _metriques(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(mean_squared_error(y_true, y_pred) ** 0.5)
    medae = float(median_absolute_error(y_true, y_pred))
    r2 = float(r2_score(y_true, y_pred))
    positif = y_true > 0
    mape = float(np.mean(np.abs((y_true[positif] - y_pred[positif]) / y_true[positif])) * 100) \
        if positif.any() else None
    mediane = float(np.median(y_true))
    return {
        'mae': round(mae, 2),
        'rmse': round(rmse, 2),
        'medae': round(medae, 2),
        'r2': round(r2, 4),
        'mape_pct': round(mape, 2) if mape is not None else None,
        'mae_pct_median': round(100 * mae / mediane, 2) if mediane else None,
    }


@dataclass
class Resultat:
    nom: str
    cv_mae: float
    cv_mae_std: float
    cv_r2: float
    temps_entrainement: float
    temps_prediction: float
    cv_scores: np.ndarray | None = None
    test: dict = field(default_factory=dict)
    erreurs_par_ville: dict = field(default_factory=dict)
    modele: object | None = None


# ---------------------------------------------------------------------------
# Évaluation
# ---------------------------------------------------------------------------
def comparer(
    df: pd.DataFrame,
    test_size: float = 0.2,
    folds: int = 5,
    seed: int = 42,
    modeles: list[str] | None = None,
) -> dict:
    """Entraîne et compare les modèles, puis écrit les rapports.

    Retourne un dict : {meta, resultats (DataFrame), meilleur, chemins}.
    """
    if df.empty or CIBLE not in df.columns:
        raise ValueError('Dataset vide ou colonne cible absente.')

    X = construire_features(df)
    y = df[CIBLE].astype(float)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=seed
    )

    catalogue = _catalogue(seed)
    noms = modeles or list(catalogue)
    inconnus = [n for n in noms if n not in catalogue]
    if inconnus:
        raise ValueError(
            f'Modèles inconnus : {", ".join(inconnus)}. '
            f'Disponibles : {", ".join(sorted(catalogue))}'
        )

    decoupage = KFold(n_splits=folds, shuffle=True, random_state=seed)
    resultats: list[Resultat] = []

    for nom in noms:
        modele = _enveloppe(catalogue[nom]())

        scores = cross_val_score(
            modele, X_train, y_train, cv=decoupage,
            scoring='neg_mean_absolute_error', n_jobs=-1,
        )
        cv_mae = float(-scores.mean())
        cv_std = float(scores.std())
        cv_r2 = float(cross_val_score(
            modele, X_train, y_train, cv=decoupage, scoring='r2', n_jobs=-1
        ).mean())

        debut_fit = time.perf_counter()
        modele.fit(X_train, y_train)
        temps_fit = time.perf_counter() - debut_fit

        debut_pred = time.perf_counter()
        pred = modele.predict(X_test)
        temps_pred = time.perf_counter() - debut_pred

        test = _metriques(y_test, pred)
        erreurs = _erreurs_par_ville(X_test, y_test, pred)

        resultats.append(Resultat(
            nom=nom,
            cv_mae=cv_mae,
            cv_mae_std=cv_std,
            cv_r2=cv_r2,
            temps_entrainement=temps_fit,
            temps_prediction=temps_pred,
            cv_scores=-scores,
            test=test,
            erreurs_par_ville=erreurs,
            modele=modele,
        ))

        print(
            f'  {nom:<24} CV MAE {cv_mae:7.2f} ± {cv_std:5.2f} | '
            f'test MAE {test["mae"]:7.2f} | R² {test["r2"]:6.4f} | '
            f'{temps_fit:5.2f}s'
        )

    # Sélection par MAE de validation croisée : le test ne sert qu'à
    # confirmer, jamais à choisir (sinon on optimise sur le test).
    resultats.sort(key=lambda r: r.cv_mae)
    meilleur = resultats[0]

    dossier = dossier_rapports()
    dossier.mkdir(parents=True, exist_ok=True)
    horodatage = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')

    tableau = _tableau(resultats)
    chemins = {
        'csv': dossier / f'benchmark_{horodatage}.csv',
        'markdown': dossier / f'benchmark_{horodatage}.md',
        'graphiques': _graphiques(resultats, meilleur, X_test, y_test, horodatage),
    }
    tableau.to_csv(chemins['csv'], index=False, encoding='utf-8-sig')

    meta = {
        'version': horodatage,
        'n_echantillons': int(len(df)),
        'n_train': int(len(X_train)),
        'n_test': int(len(X_test)),
        'test_size': test_size,
        'folds': folds,
        'seed': seed,
        'prix_median': round(float(y.median()), 2),
        'meilleur': meilleur.nom,
        'meilleur_cv_mae': round(meilleur.cv_mae, 2),
        'meilleur_test_mae': meilleur.test['mae'],
        'meilleur_r2': meilleur.test['r2'],
    }
    chemins['markdown'].write_text(
        _rapport_markdown(tableau, meta, meilleur), encoding='utf-8'
    )

    return {
        'meta': meta,
        'resultats': tableau,
        'meilleur': meilleur,
        'chemins': {
            cle: (
                {sous_cle: str(sous_chemin) for sous_cle, sous_chemin in valeur.items()}
                if isinstance(valeur, dict) else str(valeur)
            )
            for cle, valeur in chemins.items()
        },
    }


def _erreurs_par_ville(X_test: pd.DataFrame, y_test, pred) -> dict:
    cadre = pd.DataFrame({'ville': X_test['ville'].values, 'reel': y_test.values, 'pred': pred})
    cadre['erreur_abs'] = (cadre['reel'] - cadre['pred']).abs()
    groupe = cadre.groupby('ville')['erreur_abs'].agg(['mean', 'count'])
    return {
        str(ville): {'mae': round(float(ligne['mean']), 2), 'n': int(ligne['count'])}
        for ville, ligne in groupe.iterrows()
    }


def _p_value_apparie(candidat: Resultat, reference: Resultat) -> float:
    """Test t apparié sur les MAE par pli : H0 = pas de différence."""
    from scipy.stats import ttest_rel

    if candidat is reference or candidat.cv_scores is None:
        return 1.0
    if len(candidat.cv_scores) != len(reference.cv_scores):
        return 1.0
    return float(ttest_rel(candidat.cv_scores, reference.cv_scores).pvalue)


def _tableau(resultats: list[Resultat]) -> pd.DataFrame:
    lignes = []
    for rang, r in enumerate(resultats, start=1):
        lignes.append({
            'rang': rang,
            'modele': r.nom,
            'p_value_vs_meilleur': (
                round(_p_value_apparie(r, resultats[0]), 4)
                if r.cv_scores is not None and resultats[0].cv_scores is not None
                else None
            ),
            'cv_mae': round(r.cv_mae, 2),
            'cv_mae_std': round(r.cv_mae_std, 2),
            'cv_r2': round(r.cv_r2, 4),
            'test_mae': r.test['mae'],
            'test_rmse': r.test['rmse'],
            'test_medae': r.test['medae'],
            'test_r2': r.test['r2'],
            'test_mape_pct': r.test['mape_pct'],
            'mae_pct_median': r.test['mae_pct_median'],
            'temps_entrainement_s': round(r.temps_entrainement, 3),
        })
    return pd.DataFrame(lignes)


# ---------------------------------------------------------------------------
# Graphiques
# ---------------------------------------------------------------------------
def _graphiques(resultats, meilleur, X_test, y_test, horodatage: str) -> dict:
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    dossier = dossier_rapports()
    chemins: dict[str, str] = {}

    # 1. Comparaison des MAE (validation croisée)
    noms = [r.nom for r in resultats][::-1]
    valeurs = [r.cv_mae for r in resultats][::-1]
    fig, ax = plt.subplots(figsize=(8, max(3, 0.42 * len(noms))))
    couleurs = ['#2f5d46' if n == meilleur.nom else '#c9c1ae' for n in noms]
    ax.barh(noms, valeurs, color=couleurs)
    ax.set_xlabel('MAE en validation croisée (DT/mois) — plus bas = meilleur')
    ax.set_title('Comparaison des modèles F6')
    for i, v in enumerate(valeurs):
        ax.text(v, i, f' {v:.0f}', va='center', fontsize=8)
    fig.tight_layout()
    chemin = dossier / f'benchmark_mae_{horodatage}.png'
    fig.savefig(chemin, dpi=150)
    plt.close(fig)
    chemins['mae'] = str(chemin)

    # 2. Prédit vs réel pour le meilleur modèle
    pred = meilleur.modele.predict(X_test)
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(y_test, pred, s=12, alpha=0.5, color='#2f5d46')
    borne = [min(y_test.min(), pred.min()), max(y_test.max(), pred.max())]
    ax.plot(borne, borne, '--', color='#b4532a', linewidth=1)
    ax.set_xlabel('Prix réel (DT)')
    ax.set_ylabel('Prix prédit (DT)')
    ax.set_title(f'Prédit vs réel — {meilleur.nom}')
    fig.tight_layout()
    chemin = dossier / f'benchmark_pred_vs_reel_{horodatage}.png'
    fig.savefig(chemin, dpi=150)
    plt.close(fig)
    chemins['pred_vs_reel'] = str(chemin)

    # 3. Distribution des résidus
    residus = np.asarray(y_test) - np.asarray(pred)
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(residus, bins=40, color='#2f5d46', alpha=0.8)
    ax.axvline(0, color='#b4532a', linestyle='--')
    ax.set_xlabel('Résidu = réel − prédit (DT)')
    ax.set_ylabel('Nombre d’annonces')
    ax.set_title(f'Distribution des erreurs — {meilleur.nom}')
    fig.tight_layout()
    chemin = dossier / f'benchmark_residus_{horodatage}.png'
    fig.savefig(chemin, dpi=150)
    plt.close(fig)
    chemins['residus'] = str(chemin)

    # 4. Importance des variables (si le modèle l'expose)
    importances = _importances(meilleur.modele)
    if importances is not None:
        serie = importances.sort_values(ascending=True).tail(14)
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.barh(serie.index, serie.values, color='#2f5d46')
        ax.set_title(f'Variables les plus influentes — {meilleur.nom}')
        ax.set_xlabel('Importance')
        fig.tight_layout()
        chemin = dossier / f'benchmark_importance_{horodatage}.png'
        fig.savefig(chemin, dpi=150)
        plt.close(fig)
        chemins['importance'] = str(chemin)

    return chemins


def _importances(modele) -> pd.Series | None:
    try:
        pipeline = modele.regressor_
        prep = pipeline.named_steps['prep']
        estimateur = pipeline.named_steps['model']
        noms = prep.get_feature_names_out()
        if hasattr(estimateur, 'feature_importances_'):
            valeurs = estimateur.feature_importances_
        elif hasattr(estimateur, 'coef_'):
            valeurs = np.abs(np.ravel(estimateur.coef_))
        else:
            return None
        return pd.Series(valeurs, index=noms).sort_values()
    except Exception:  # modèle sans attribut exploitable
        return None


# ---------------------------------------------------------------------------
# Rapport
# ---------------------------------------------------------------------------
def _rapport_markdown(tableau: pd.DataFrame, meta: dict, meilleur: Resultat) -> str:
    lignes = [
        '# Banc d’évaluation F6 — estimation de prix',
        '',
        f'- Généré le : {meta["version"]}',
        f'- Échantillons : **{meta["n_echantillons"]}** '
        f'(train {meta["n_train"]} / test {meta["n_test"]})',
        f'- Validation croisée : **{meta["folds"]}-fold**, graine {meta["seed"]}',
        f'- Prix médian : **{meta["prix_median"]} DT**',
        '',
        '## Protocole',
        '',
        '1. Dataset construit par `ml.datasets.synthetic.dataset_complet()` '
        '(annonces réelles en base + synthétique calibré).',
        f'2. Split reproductible {int((1 - meta["test_size"]) * 100)}/{int(meta["test_size"] * 100)} '
        'avec `train_test_split(random_state=seed)`.',
        '3. Prétraitement identique pour tous : one-hot des variables catégorielles, '
        'standardisation des numériques, cible en `log1p` (retour par `expm1`).',
        f'4. Sélection par MAE de validation croisée {meta["folds"]}-fold sur le train ; '
        'le test ne sert qu’à confirmer.',
        '5. Le classement final suit la MAE de validation croisée, pas celle du test.',
        '',
        '## Résultats',
        '',
        _tableau_markdown(tableau),
        '',
        f'## Modèle retenu : `{meilleur.nom}`',
        '',
        f'- MAE validation croisée : **{meilleur.cv_mae:.2f} DT** '
        f'(± {meilleur.cv_mae_std:.2f})',
        f'- MAE test : **{meilleur.test["mae"]} DT**, soit '
        f'{meilleur.test["mae_pct_median"]} % du prix médian',
        f'- RMSE test : {meilleur.test["rmse"]} DT',
        f'- R² test : **{meilleur.test["r2"]}**',
        f'- MAPE test : {meilleur.test["mape_pct"]} %',
        f'- Temps d’entraînement : {meilleur.temps_entrainement:.2f} s',
        '',
        '### Erreur moyenne par ville (meilleur modèle)',
        '',
        '| Ville | MAE (DT) | Annonces test |',
        '|---|---:|---:|',
        *[
            f'| {ville} | {valeurs["mae"]} | {valeurs["n"]} |'
            for ville, valeurs in sorted(
                meilleur.erreurs_par_ville.items(),
                key=lambda item: -item[1]['mae'],
            )
        ],
        '',
        '## Lecture critique',
        '',
        '- Le dataset est majoritairement synthétique : les scores mesurent la capacité '
        'du modèle à retrouver la loi de génération, pas le marché tunisien réel.',
        '- Un `R²` très élevé avec un `dummy_median` très mauvais indique que la relation '
        'prix/features est fortement structurée — attendu sur des données simulées.',
        '- La MAE en pourcentage du prix médian est la métrique à retenir pour comparer '
        'à l’objectif du cahier des charges (< 12 %).',
        '- Les temps sont mesurés sur la machine de développement, à titre indicatif.',
        '- La colonne `p vs meilleur` donne le test t apparié sur les MAE des plis, '
        'contre le modèle classé premier. Une valeur > 0,05 signifie que l’écart n’est '
        'pas statistiquement significatif : les modèles concernés sont équivalents en '
        'pratique et le choix peut alors se faire sur le coût ou l’explicabilité.',
        '',
        '## Fichiers produits',
        '',
        '- `benchmark_*.csv` : tableau complet des métriques.',
        '- `benchmark_mae_*.png` : comparaison graphique des MAE.',
        '- `benchmark_pred_vs_reel_*.png` : nuage prédit/réel du meilleur modèle.',
        '- `benchmark_residus_*.png` : distribution des erreurs.',
        '- `benchmark_importance_*.png` : variables influentes (si disponible).',
        '',
    ]
    return '\n'.join(lignes)


def _tableau_markdown(tableau: pd.DataFrame) -> str:
    entetes = [
        '#', 'Modèle', 'MAE CV', '± écart-type', 'R² CV',
        'MAE test', 'RMSE test', 'MedAE', 'R² test', 'MAPE %', 'MAE % médian', 'Temps (s)',
        'p vs meilleur',
    ]
    lignes = [
        '| ' + ' | '.join(entetes) + ' |',
        '|' + '|'.join(['---'] + ['---:'] * (len(entetes) - 1)) + '|',
    ]
    for _, r in tableau.iterrows():
        lignes.append(
            f'| {r["rang"]} | `{r["modele"]}` | {r["cv_mae"]} | {r["cv_mae_std"]} | '
            f'{r["cv_r2"]} | {r["test_mae"]} | {r["test_rmse"]} | {r["test_medae"]} | '
            f'{r["test_r2"]} | {r["test_mape_pct"]} | {r["mae_pct_median"]} | '
            f'{r["temps_entrainement_s"]} | {r["p_value_vs_meilleur"]} |'
        )
    return '\n'.join(lignes)
