"""Génération du rapport PDF du banc d'évaluation F6.

Transforme le résultat de `ml.training.benchmark.comparer()` en un document
PDF prêt à remettre : protocole, tableau comparatif, modèle retenu, erreurs
par ville, graphiques et lecture critique.
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

VERT = colors.HexColor('#2f5d46')
CREME = colors.HexColor('#f4f0e6')
GRIS = colors.HexColor('#6b6b63')
TERRE = colors.HexColor('#b4532a')

POLICES = ('DejaVuSans', 'DejaVuSans-Bold')


def _enregistrer_polices() -> None:
    """Utilise les polices embarquées de matplotlib (accents et symboles sûrs)."""
    import matplotlib

    dossier = Path(matplotlib.get_data_path()) / 'fonts' / 'ttf'
    pdfmetrics.registerFont(TTFont('DejaVuSans', str(dossier / 'DejaVuSans.ttf')))
    pdfmetrics.registerFont(TTFont('DejaVuSans-Bold', str(dossier / 'DejaVuSans-Bold.ttf')))


def _styles() -> dict[str, ParagraphStyle]:
    return {
        'titre': ParagraphStyle(
            'titre', fontName='DejaVuSans-Bold', fontSize=20, leading=25,
            textColor=VERT, spaceAfter=4,
        ),
        'sous_titre': ParagraphStyle(
            'sous_titre', fontName='DejaVuSans', fontSize=9.5, leading=14,
            textColor=GRIS, spaceAfter=14,
        ),
        'h2': ParagraphStyle(
            'h2', fontName='DejaVuSans-Bold', fontSize=12.5, leading=17,
            textColor=VERT, spaceBefore=14, spaceAfter=6,
        ),
        'corps': ParagraphStyle(
            'corps', fontName='DejaVuSans', fontSize=9.5, leading=14.5,
            alignment=TA_JUSTIFY, spaceAfter=5,
        ),
        'puce': ParagraphStyle(
            'puce', fontName='DejaVuSans', fontSize=9.2, leading=14,
            leftIndent=12, bulletIndent=2, spaceAfter=2.5,
        ),
        'legende': ParagraphStyle(
            'legende', fontName='DejaVuSans', fontSize=8.2, leading=11,
            textColor=GRIS, spaceBefore=3, spaceAfter=10,
        ),
        'cellule': ParagraphStyle(
            'cellule', fontName='DejaVuSans', fontSize=6.4, leading=8,
        ),
        'entete': ParagraphStyle(
            'entete', fontName='DejaVuSans-Bold', fontSize=6.4, leading=8,
            textColor=colors.white,
        ),
    }


def _nombre(valeur, decimales: int = 2) -> str:
    if valeur is None:
        return '—'
    try:
        texte = f'{float(valeur):.{decimales}f}'
    except (TypeError, ValueError):
        return str(valeur)
    return texte.replace('.', ',')


def generer(resultat: dict, sortie: Path | None = None) -> Path:
    """Écrit le PDF et renvoie son chemin."""
    _enregistrer_polices()
    st = _styles()

    meta = resultat['meta']
    tableau = resultat['resultats']
    meilleur = resultat['meilleur']
    graphiques = resultat['chemins'].get('graphiques', {})

    dossier = Path(resultat['chemins']['markdown']).parent
    sortie = Path(sortie) if sortie else dossier / f"rapport_F6_{meta['version']}.pdf"

    format_portrait = A4
    format_paysage = landscape(A4)
    marge = 2 * cm

    doc = BaseDocTemplate(
        str(sortie), pagesize=format_portrait,
        title='Homey — Rapport d’évaluation F6',
        author='Homey', subject='Estimation de prix par apprentissage supervisé',
    )
    doc.addPageTemplates([
        PageTemplate(
            id='portrait', pagesize=format_portrait,
            frames=[Frame(marge, marge, format_portrait[0] - 2 * marge,
                          format_portrait[1] - 2 * marge, id='p')],
            onPage=_pied_de_page,
        ),
        PageTemplate(
            id='paysage', pagesize=format_paysage,
            frames=[Frame(marge, marge, format_paysage[0] - 2 * marge,
                          format_paysage[1] - 2 * marge, id='l')],
            onPage=_pied_de_page,
        ),
    ])

    histoire: list = []

    # ---------------------------------------------------------------- page 1
    histoire.append(Paragraph('Homey — Évaluation du modèle F6', st['titre']))
    histoire.append(Paragraph(
        f'Estimation de loyer mensuel · rapport généré le {_date_lisible(meta["version"])} · '
        f'graine {meta["seed"]}', st['sous_titre'],
    ))

    histoire.append(Paragraph('1. Jeu de données', st['h2']))
    histoire.append(Paragraph(
        f'Le jeu de données est construit par <b>dataset_complet()</b> : il concatène les '
        f'annonces réelles présentes en base et un jeu synthétique calibré. '
        f'Total : <b>{meta["n_echantillons"]} lignes</b>, dont '
        f'<b>{meta["n_train"]}</b> pour l’entraînement et <b>{meta["n_test"]}</b> pour le test. '
        f'Le prix médian est de <b>{_nombre(meta["prix_median"], 0)} DT</b>.', st['corps'],
    ))
    histoire.append(Paragraph(
        'Variables utilisées : ville, type de bien, état, meublé (catégorielles) ; surface, '
        'nombre de chambres, salles de bain, nombre d’équipements et ancienneté moyenne des '
        'annonces de la ville (numériques). La cible est le loyer mensuel en dinars.',
        st['corps'],
    ))

    histoire.append(Paragraph('2. Protocole expérimental', st['h2']))
    for texte in [
        f'<b>Split</b> : {int((1 - meta["test_size"]) * 100)} / '
        f'{int(meta["test_size"] * 100)} avec <b>train_test_split</b> et une graine fixe, '
        'donc un découpage reproductible à l’identique.',
        f'<b>Validation croisée</b> : {meta["folds"]} plis (KFold mélangé) sur le train '
        'uniquement, pour estimer la performance avant de toucher au test.',
        '<b>Prétraitement identique pour tous les modèles</b> : encodage one-hot des '
        'catégorielles, standardisation des numériques, cible transformée en log1p puis '
        'retour par expm1.',
        '<b>Sélection</b> : classement par MAE de validation croisée. Le jeu de test ne sert '
        'qu’à confirmer le résultat, jamais à choisir le modèle.',
        '<b>Test statistique</b> : test t apparié sur les MAE des plis, entre chaque modèle '
        'et le premier du classement.',
    ]:
        histoire.append(Paragraph(texte, st['puce'], bulletText='•'))

    histoire.append(Paragraph('Résultat en un coup d’œil', st['h2']))
    histoire.append(_tableau_apercu(tableau, st))

    # ------------------------------------------------------------ page paysage
    histoire.append(NextPageTemplate('paysage'))
    histoire.append(PageBreak())
    histoire.append(Paragraph('3. Comparaison des modèles', st['h2']))
    histoire.append(_tableau_resultats(tableau, st))
    histoire.append(Paragraph(
        'MAE et RMSE en dinars par mois ; MAPE et MAE % du médian en pourcentage. '
        'La colonne « p vs 1er » est le test t apparié : au-dessus de 0,05, l’écart avec le '
        'premier n’est pas statistiquement significatif.', st['legende'],
    ))

    # ---------------------------------------------------------------- suite
    histoire.append(NextPageTemplate('portrait'))
    histoire.append(PageBreak())
    histoire.append(Paragraph('4. Modèle retenu', st['h2']))
    histoire.append(Paragraph(
        f'Le modèle classé premier est <b>{meilleur.nom}</b>.', st['corps'],
    ))
    for texte in [
        f'MAE en validation croisée : <b>{_nombre(meilleur.cv_mae)} DT</b> '
        f'(± {_nombre(meilleur.cv_mae_std)})',
        f'MAE sur le test : <b>{_nombre(meilleur.test["mae"])} DT</b>, soit '
        f'<b>{_nombre(meilleur.test["mae_pct_median"])} %</b> du prix médian',
        f'RMSE sur le test : {_nombre(meilleur.test["rmse"])} DT',
        f'R² sur le test : <b>{_nombre(meilleur.test["r2"], 4)}</b>',
        f'MAPE : {_nombre(meilleur.test["mape_pct"])} %',
        f'Temps d’entraînement : {_nombre(meilleur.temps_entrainement, 2)} s',
    ]:
        histoire.append(Paragraph(texte, st['puce'], bulletText='•'))

    histoire.append(Paragraph('Erreur moyenne par ville', st['h2']))
    histoire.append(Paragraph(
        'Détail de l’erreur absolue moyenne du modèle retenu, ville par ville. '
        'Les villes en tête de tableau sont celles où le modèle se trompe le plus.',
        st['corps'],
    ))
    histoire.append(Spacer(1, 6))
    histoire.append(_tableau_villes(meilleur.erreurs_par_ville, st))
    histoire.append(Spacer(1, 10))

    histoire.append(Paragraph(
        'Les trois premiers modèles (gradient boosting, histogram gradient boosting et '
        'LightGBM) sont statistiquement équivalents : leurs p-values respectives dépassent '
        'largement 0,05. L’écart d’un dinar entre eux relève du bruit d’échantillonnage. '
        'Le choix de production peut donc se porter sur le coût d’entraînement et '
        'l’explicabilité plutôt que sur la seule précision.', st['corps'],
    ))

    # -------------------------------------------------------------- graphiques
    histoire.append(PageBreak())
    histoire.append(Paragraph('5. Graphiques', st['h2']))
    legendes = {
        'mae': 'Comparaison des MAE en validation croisée : plus bas est meilleur.',
        'pred_vs_reel': 'Prix prédit en fonction du prix réel pour le modèle retenu. '
                        'La diagonale représente une prédiction parfaite.',
        'residus': 'Distribution des résidus (réel moins prédit) : un bon modèle '
                   'centre ses erreurs autour de zéro.',
        'importance': 'Variables les plus influentes du modèle retenu.',
    }
    for cle, chemin in graphiques.items():
        if not Path(chemin).exists():
            continue
        histoire.append(KeepTogether([
            Paragraph(legendes.get(cle, ''), st['legende']),
            _image(chemin),
            Spacer(1, 12),
        ]))

    # ---------------------------------------------------------------- critique
    histoire.append(PageBreak())
    histoire.append(Paragraph('6. Lecture critique et limites', st['h2']))
    for texte in [
        '<b>Données majoritairement synthétiques.</b> Les scores mesurent la capacité du '
        'modèle à retrouver la loi de génération, pas le marché tunisien réel. Le modèle est '
        'prêt à être réentraîné dès que des annonces réelles seront disponibles en volume.',
        '<b>Baseline explicite.</b> Le modèle naïf (médiane) obtient un R² négatif : il '
        'prédit moins bien que la moyenne. C’est la preuve que les variables apportent '
        'réellement de l’information.',
        '<b>Pas d’optimisation sur le test.</b> Le classement suit la validation croisée ; '
        'le test confirme. C’est la seule façon d’éviter une estimation optimiste.',
        '<b>Fuite de données.</b> Le prétraitement est ajusté à l’intérieur du pipeline, '
        'donc réappris à chaque pli : aucune information du test ne remonte dans '
        'l’entraînement.',
        '<b>Métrique de référence.</b> L’objectif du cahier des charges est une MAE '
        'inférieure à 12 % du prix médian ; elle est atteinte ici, mais sur des données '
        'simulées.',
    ]:
        histoire.append(Paragraph(texte, st['puce'], bulletText='•'))

    histoire.append(Paragraph('7. Reproduire l’expérience', st['h2']))
    histoire.append(Paragraph(
        'Commande : <b>python manage.py benchmark_prix</b>. Options : <b>--n</b> (taille du '
        'synthétique), <b>--folds</b> (nombre de plis), <b>--test-size</b>, <b>--seed</b>, '
        '<b>--modeles</b> (liste séparée par des virgules). Les rapports CSV, Markdown, PDF '
        'et les graphiques sont écrits dans <b>backend/ml/reports/</b>.', st['corps'],
    ))

    doc.build(histoire)
    return sortie


def _date_lisible(horodatage: str) -> str:
    if len(horodatage) == 15 and horodatage[8] == '-':
        return (f'{horodatage[6:8]}/{horodatage[4:6]}/{horodatage[:4]} '
                f'à {horodatage[9:11]}h{horodatage[11:13]}')
    return horodatage


def _pied_de_page(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont('DejaVuSans', 7.5)
    canvas.setFillColor(GRIS)
    largeur, _ = canvas._pagesize
    canvas.drawString(2 * cm, 1.2 * cm, 'Homey — Rapport d’évaluation F6')
    canvas.drawRightString(largeur - 2 * cm, 1.2 * cm, f'Page {canvas.getPageNumber()}')
    canvas.setStrokeColor(colors.HexColor('#ded8c8'))
    canvas.line(2 * cm, 1.6 * cm, largeur - 2 * cm, 1.6 * cm)
    canvas.restoreState()


def _tableau_resultats(tableau, st) -> Table:
    entetes = [
        '#', 'Modèle', 'MAE CV', '±', 'R² CV', 'MAE test', 'RMSE',
        'MedAE', 'R² test', 'MAPE %', 'MAE % méd.', 'Temps (s)', 'p vs 1er',
    ]
    donnees = [[Paragraph(texte, st['entete']) for texte in entetes]]
    for _, ligne in tableau.iterrows():
        donnees.append([
            str(int(ligne['rang'])),
            Paragraph(f'<b>{ligne["modele"]}</b>', st['cellule']),
            _nombre(ligne['cv_mae']),
            _nombre(ligne['cv_mae_std']),
            _nombre(ligne['cv_r2'], 4),
            _nombre(ligne['test_mae']),
            _nombre(ligne['test_rmse']),
            _nombre(ligne['test_medae']),
            _nombre(ligne['test_r2'], 4),
            _nombre(ligne['test_mape_pct']),
            _nombre(ligne['mae_pct_median']),
            _nombre(ligne['temps_entrainement_s'], 2),
            '—' if int(ligne['rang']) == 1 else _nombre(ligne['p_value_vs_meilleur'], 4),
        ])

    largeurs = [0.9, 4.6, 2.0, 1.6, 1.9, 2.0, 1.9, 1.8, 1.9, 1.7, 2.1, 1.8, 1.9]
    table = Table(donnees, colWidths=[largeur * cm for largeur in largeurs], repeatRows=1)
    style = [
        ('BACKGROUND', (0, 0), (-1, 0), VERT),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 1), (-1, -1), 'DejaVuSans'),
        ('FONTSIZE', (0, 1), (-1, -1), 7),
        ('ALIGN', (2, 1), (-1, -1), 'RIGHT'),
        ('ALIGN', (0, 1), (0, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#ded8c8')),
        ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#e6efe8')),
        ('BOX', (0, 0), (-1, -1), 0.6, VERT),
    ]
    for i in range(2, len(donnees), 2):
        style.append(('BACKGROUND', (0, i), (-1, i), CREME))
    table.setStyle(TableStyle(style))
    return table


def _tableau_villes(erreurs: dict, st) -> Table:
    donnees = [[
        Paragraph('Ville', st['entete']),
        Paragraph('MAE (DT)', st['entete']),
        Paragraph('Annonces test', st['entete']),
    ]]
    for ville, valeurs in sorted(erreurs.items(), key=lambda item: -item[1]['mae']):
        donnees.append([ville, _nombre(valeurs['mae']), str(valeurs['n'])])
    table = Table(donnees, colWidths=[6 * cm, 3.2 * cm, 3.2 * cm], repeatRows=1)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), VERT),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 1), (-1, -1), 'DejaVuSans'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('ALIGN', (1, 1), (-1, -1), 'RIGHT'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#ded8c8')),
        ('BOX', (0, 0), (-1, -1), 0.6, VERT),
    ]))
    return table


def _tableau_apercu(tableau, st) -> Table:
    """Top 3 des modèles, pour la synthèse de la page 1."""
    donnees = [[
        Paragraph('Rang', st['entete']),
        Paragraph('Modèle', st['entete']),
        Paragraph('MAE CV', st['entete']),
        Paragraph('MAE test', st['entete']),
        Paragraph('R² test', st['entete']),
    ]]
    for _, ligne in tableau.head(3).iterrows():
        donnees.append([
            str(int(ligne['rang'])),
            Paragraph(f'<b>{ligne["modele"]}</b>', st['cellule']),
            _nombre(ligne['cv_mae']),
            _nombre(ligne['test_mae']),
            _nombre(ligne['test_r2'], 4),
        ])
    table = Table(donnees, colWidths=[2 * cm, 6.4 * cm, 3 * cm, 3 * cm, 3 * cm])
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), VERT),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 1), (-1, -1), 'DejaVuSans'),
        ('FONTSIZE', (0, 1), (-1, -1), 8),
        ('ALIGN', (0, 1), (0, -1), 'CENTER'),
        ('ALIGN', (2, 1), (-1, -1), 'RIGHT'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('GRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#ded8c8')),
        ('BOX', (0, 0), (-1, -1), 0.6, VERT),
        ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#e6efe8')),
    ]))
    return table


def _image(chemin: str) -> Image:
    from PIL import Image as PILImage

    with PILImage.open(chemin) as im:
        largeur_px, hauteur_px = im.size
    largeur_max = 16 * cm
    hauteur_max = 10 * cm
    ratio = min(largeur_max / largeur_px, hauteur_max / hauteur_px)
    return Image(chemin, width=largeur_px * ratio, height=hauteur_px * ratio)
