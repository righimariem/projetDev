# Nettoyage du dataset `homey_f6_combined`

- Généré le : 2026-12-04 09:25 UTC
- Fichier source : `homey_f6_combined.csv` — **3327** lignes
- Lignes conservées (réel + synthétique) : **2315**
- Annonces réelles conservées : **545**
- Synthétiques conservés : **1770**

## Lignes écartées

| Raison | Lignes |
|---|---:|
| devise autre que TND | 0 |
| location non mensuelle | 0 |
| type non résidentiel | 0 |
| drapeau commercial_or_office | 0 |
| drapeau looking_for_rental | 0 |
| drapeau seasonal_or_school | 0 |
| drapeau exclude_from_residential_model | 0 |
| prix hors bornes (100–6000 DT) | 7 |
| surface absente ou illisible | 728 |
| prix/m² aberrant | 34 |
| ville hors marché suivi | 24 |
| doublons stricts (URL + caractéristiques) | 46 |
| annonces quasi identiques (ville, surface, pièces, prix) | 173 |

## Traitements appliqués

- Surface reprise de `surface_m2`, sinon extraite du titre ou de la description (motif `m²` / `m2`) ; les annonces sans surface exploitable sont écartées.
- Villes ramenées aux villes du marché Homey (quartier puis gouvernorat) ; les localités hors marché suivi sont écartées.
- État déduit du texte : `neuf`, `a_renover` ou `bon` par défaut.
- Meublé : colonne `furnished` si renseignée, sinon mention « meublé » du texte.
- Nombre d’équipements : comptage des équipements cités dans le texte (climatisation, parking, ascenseur, wifi, chauffage, balcon, gardiennage, machine).
- `age_annonces_ville` fixé à 30 jours, valeur par défaut déjà utilisée pour les annonces de la base.
- Prix/m² conservé entre 2 et 40 DT/m², prix entre 100 et 6000 DT.
- Doublons stricts puis annonces quasi identiques supprimés.

## Enrichissement

- `dataset_F6.csv` : **2558 → 3103** lignes (0 doublon(s) supplémentaire(s) supprimé(s)).
- Seules les annonces réelles enrichissent le dataset d’entraînement. Le synthétique du fichier suit une autre loi de génération que notre générateur : il est nettoyé et conservé dans `homey_f6_clean_all.csv`, mais pas fusionné (mélanger deux générateurs synthétiques fausserait l’évaluation).
- Sauvegarde de l’ancien dataset : `dataset_F6_avant_enrichissement.csv`.
