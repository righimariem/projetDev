"""Commande : compare les modèles F6 et génère le rapport d'évaluation."""
from django.core.management.base import BaseCommand, CommandError

from ml.datasets import synthetic
from ml.training import benchmark


class Command(BaseCommand):
    help = "Compare plusieurs modèles d'estimation de prix (dataset, split, CV, métriques, rapport)."

    def add_arguments(self, parser):
        parser.add_argument('--n', type=int, default=2500, help='Échantillons synthétiques')
        parser.add_argument('--seed', type=int, default=42)
        parser.add_argument('--folds', type=int, default=5, help='Nombre de plis de validation croisée')
        parser.add_argument('--test-size', type=float, default=0.2)
        parser.add_argument(
            '--modeles', type=str, default='',
            help='Liste séparée par des virgules (défaut : tous). '
                 'Voir `benchmark.modeles_disponibles()`.',
        )
        parser.add_argument(
            '--sans-pdf', action='store_true',
            help='Ne pas générer le rapport PDF (CSV, Markdown et graphiques seulement).',
        )

    def handle(self, *args, **options):
        df = synthetic.dataset_complet(n_synth=options['n'], seed=options['seed'])
        if df.empty:
            raise CommandError('Dataset vide : vérifiez les annonces et le générateur.')

        modeles = [m.strip() for m in options['modeles'].split(',') if m.strip()] or None

        self.stdout.write(self.style.MIGRATE_HEADING(
            f'Dataset : {len(df)} lignes | {options["folds"]}-fold | '
            f'test {int(options["test_size"] * 100)} % | graine {options["seed"]}'
        ))
        self.stdout.write('')

        resultat = benchmark.comparer(
            df,
            test_size=options['test_size'],
            folds=options['folds'],
            seed=options['seed'],
            modeles=modeles,
        )

        meta = resultat['meta']
        tableau = resultat['resultats']
        self.stdout.write('')
        self.stdout.write(self.style.MIGRATE_HEADING('Classement (MAE validation croisée)'))
        for _, ligne in tableau.iterrows():
            self.stdout.write(
                f"  {int(ligne['rang']):>2}. {ligne['modele']:<24} "
                f"CV MAE {ligne['cv_mae']:>8.2f} | test MAE {ligne['test_mae']:>8.2f} | "
                f"R² {ligne['test_r2']:>7.4f}"
            )

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f"Meilleur modèle : {meta['meilleur']} — "
            f"MAE {meta['meilleur_test_mae']} DT, R² {meta['meilleur_r2']}"
        ))
        self.stdout.write('Rapports :')
        for nom, chemin in resultat['chemins'].items():
            if isinstance(chemin, dict):
                for sous_nom, sous_chemin in chemin.items():
                    self.stdout.write(f'  - {sous_nom} : {sous_chemin}')
            else:
                self.stdout.write(f'  - {nom} : {chemin}')

        if not options['sans_pdf']:
            from ml.training import rapport_pdf

            chemin_pdf = rapport_pdf.generer(resultat)
            self.stdout.write(self.style.SUCCESS(f'  - PDF : {chemin_pdf}'))
