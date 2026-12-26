"""Dataset des paires pour les modèles de matching (F2 logement, F4 colocation).

Chaque ligne = une paire (locataire, annonce) ou (locataire, locataire).
Les features sont les écarts bruts entre les deux côtés ; la cible `score`
est le score 0–100 du moteur expert explicable (règles pondérées), utilisé
comme étiquette d'apprentissage : le modèle apprend la fonction de
compatibilité à partir des critères, sans jamais recevoir le score lui-même
en entrée (pas de fuite de la cible).
"""
from __future__ import annotations

import pandas as pd

CIBLE = 'score'

# ---------------------------------------------------------------------------
# Schéma des features
# ---------------------------------------------------------------------------
FEATURES_LOGEMENT_NUM = [
    'budget_renseigne',
    'ratio_prix_budget',
    'depassement_budget',
    'dans_fourchette',
    'ville_imposee',
    'ville_correspond',
    'ecart_chambres',
    'chambres_ok',
    'ecart_surface',
    'ratio_surface',
    'taux_equipements',
    'nb_equipements_voulus',
    'nb_equipements_offerts',
    'delai_dispo_jours',
    'dispo_contrainte',
    'meuble_correspond',
    'pres_metro_satisfait',
    'calme_satisfait',
    'meme_quartier',
]
FEATURES_LOGEMENT_CAT = ['type_logement', 'etat']

FEATURES_COLOC_NUM = [
    'budgets_renseignes',
    'ecart_budget_rel',
    'villes_imposees',
    'meme_ville',
    'dispo_renseignee',
    'ecart_dispo_jours',
    'meme_fumeur',
    'meme_animaux',
    'ecart_proprete',
    'ecart_bruit',
    'meme_horaires',
    'jaccard_visiteurs',
    'jaccard_habitudes',
]
FEATURES_COLOC_CAT: list[str] = []


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def equipements_logement(logement) -> set[str]:
    """Noms d'équipements en minuscules (utilise le prefetch s'il existe)."""
    return {e.nom.lower() for e in logement.equipements.all()}


def equipements_desires(profil) -> set[str]:
    brut = getattr(profil, 'equipements_desires', '') or ''
    return {m.strip().lower() for m in brut.split(',') if m.strip()}


def _jetons(texte: str | None) -> set[str]:
    if not texte:
        return set()
    return {m.strip().lower() for m in texte.replace('.', ',').split(',') if m.strip()}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


# ---------------------------------------------------------------------------
# Paire locataire ↔ annonce
# ---------------------------------------------------------------------------
def paire_logement(profil, logement, equips_logement: set[str] | None = None) -> dict:
    """Features d'une paire (profil, logement) — aucune ne contient le score."""
    desires = equipements_desires(profil)
    possedes = equips_logement if equips_logement is not None else equipements_logement(logement)

    bmin = getattr(profil, 'budget_min', None)
    bmax = getattr(profil, 'budget_max', None)
    budget = bmax or bmin
    prix = float(logement.prix)

    if bmin and bmax:
        dans = bmin <= prix <= bmax
    elif bmax:
        dans = prix <= bmax
    elif bmin:
        dans = prix >= bmin
    else:
        dans = True
    reference = float(bmax or bmin or 0)
    depassement = max(0.0, prix - reference) / reference if reference else 0.0

    ville_profil = (getattr(profil, 'ville', '') or '').strip().lower()
    quartier_profil = (getattr(profil, 'quartier', '') or '').strip().lower()

    chambres_req = getattr(profil, 'chambres_souhaitees', None) or 0
    surface_min = getattr(profil, 'surface_min', None) or 0

    dispo_profil = getattr(profil, 'disponibilite', None)
    dispo_logement = getattr(logement, 'disponible_de', None)
    delai = (dispo_logement - dispo_profil).days if (dispo_logement and dispo_profil) else 0

    return {
        'budget_renseigne': int(bool(budget)),
        'ratio_prix_budget': prix / reference if reference else 0.0,
        'depassement_budget': depassement,
        'dans_fourchette': int(bool(dans)),
        'ville_imposee': int(bool(ville_profil)),
        'ville_correspond': int(bool(ville_profil) and ville_profil == (logement.ville or '').lower()),
        'ecart_chambres': int(logement.chambres) - int(chambres_req),
        'chambres_ok': int(not chambres_req or logement.chambres >= chambres_req),
        'ecart_surface': int(logement.surface) - int(surface_min),
        'ratio_surface': float(logement.surface) / surface_min if surface_min else 0.0,
        'taux_equipements': len(desires & possedes) / len(desires) if desires else 1.0,
        'nb_equipements_voulus': len(desires),
        'nb_equipements_offerts': len(possedes),
        'delai_dispo_jours': max(-365, min(365, delai)),
        'dispo_contrainte': int(bool(dispo_profil)),
        'meuble_correspond': int(bool(getattr(profil, 'meuble', False)) == bool(logement.meuble)),
        'pres_metro_satisfait': int(not getattr(profil, 'pres_metro', False) or logement.near_metro),
        'calme_satisfait': int(not getattr(profil, 'calme', False) or logement.quiet),
        'meme_quartier': int(bool(quartier_profil) and quartier_profil == (logement.quartier or '').lower()),
        'type_logement': logement.type,
        'etat': logement.etat,
    }


# ---------------------------------------------------------------------------
# Paire locataire ↔ locataire
# ---------------------------------------------------------------------------
def paire_coloc(pa, pb) -> dict:
    """Features d'une paire de profils de colocation (symétriques)."""
    ba = pa.budget_max or 0
    bb = pb.budget_max or 0
    if ba and bb:
        ecart_budget = abs(ba - bb) / max(ba, bb)
        budgets_renseignes = 1
    else:
        ecart_budget = 0.0
        budgets_renseignes = 0

    va = (pa.ville or '').strip().lower()
    vb = (pb.ville or '').strip().lower()

    da, db = pa.disponibilite, pb.disponibilite
    ecart_dispo = abs((da - db).days) if (da and db) else 0

    return {
        'budgets_renseignes': budgets_renseignes,
        'ecart_budget_rel': ecart_budget,
        'villes_imposees': int(bool(va and vb)),
        'meme_ville': int(bool(va) and va == vb),
        'dispo_renseignee': int(bool(da and db)),
        'ecart_dispo_jours': min(365, ecart_dispo),
        'meme_fumeur': int(bool(pa.fumeur) == bool(pb.fumeur)),
        'meme_animaux': int(bool(pa.animaux) == bool(pb.animaux)),
        'ecart_proprete': abs(int(pa.niveau_proprete) - int(pb.niveau_proprete)),
        'ecart_bruit': abs(int(pa.niveau_bruit) - int(pb.niveau_bruit)),
        'meme_horaires': int(pa.horaires == pb.horaires),
        'jaccard_visiteurs': _jaccard(_jetons(pa.visiteurs), _jetons(pb.visiteurs)),
        'jaccard_habitudes': _jaccard(_jetons(pa.habitudes), _jetons(pb.habitudes)),
    }


# ---------------------------------------------------------------------------
# Datasets labellisés depuis la base
# ---------------------------------------------------------------------------
def dataset_logements() -> pd.DataFrame:
    """Toutes les paires (profil, annonce active) avec le score expert en cible."""
    from accounts.models import ProfilLocataire
    from listings.models import Logement
    from ml.services.reco import score_logement

    logements = list(
        Logement.objects.filter(statut=Logement.Statut.ACTIF).prefetch_related('equipements')
    )
    profils = list(ProfilLocataire.objects.select_related('user'))
    lignes = []
    for profil in profils:
        for logement in logements:
            ligne = {
                'profil_id': profil.user_id,
                'logement_id': logement.id,
            }
            ligne.update(paire_logement(profil, logement))
            ligne[CIBLE] = score_logement(profil, logement)[0]
            lignes.append(ligne)
    colonnes = (['profil_id', 'logement_id'] + FEATURES_LOGEMENT_CAT
                + FEATURES_LOGEMENT_NUM + [CIBLE])
    return pd.DataFrame(lignes, columns=colonnes)


def dataset_coloc() -> pd.DataFrame:
    """Toutes les paires de profils de colocation, score expert F4 en cible."""
    from accounts.models import ProfilLocataire
    from matching.services import compatibilite

    profils = list(ProfilLocataire.objects.select_related('user'))
    lignes = []
    for i, pa in enumerate(profils):
        for pb in profils[i + 1:]:
            ligne = {'profil_a': pa.user_id, 'profil_b': pb.user_id}
            ligne.update(paire_coloc(pa, pb))
            ligne[CIBLE] = compatibilite(pa, pb).score
            lignes.append(ligne)
    colonnes = ['profil_a', 'profil_b'] + FEATURES_COLOC_CAT + FEATURES_COLOC_NUM + [CIBLE]
    return pd.DataFrame(lignes, columns=colonnes)
