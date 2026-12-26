"""Commande : entraîne et compare les modèles de matching (F2/F4)."""
from django.core.management.base import BaseCommand, CommandError

from ml.datasets import pairs
from ml.services import matching as service
from ml.training import train_matching


class Command(BaseCommand):
    help = "Entraîne les modèles de matching logement et colocation (dataset, CV, métriques)."

    def add_arguments(self, parser):
        parser.add_argument('--folds', type=int, default=5, help='Plis de validation croisée')
        parser.add_argument('--seed', type=int, default=42)
        parser.add_argument('--sans-csv', action='store_true',
                            help='Ne pas exporter les datasets de paires en CSV')

    def handle(self, *args, **options):
        df_logement = pairs.dataset_logements()
        df_coloc = pairs.dataset_coloc()
        if df_logement.empty and df_coloc.empty:
            raise CommandError('Aucune paire : vérifiez les profils et annonces en base.')

        self.stdout.write(self.style.MIGRATE_HEADING(
            f'Paires logement : {len(df_logement)} | paires colocation : {len(df_coloc)} | '
            f'{options["folds"]}-fold | graine {options["seed"]}'
        ))

        resultats = {}
        for kind, df, entrainer in (
            ('logement', df_logement, train_matching.entrainer_logements),
            ('coloc', df_coloc, train_matching.entrainer_coloc),
        ):
            if df.empty:
                self.stdout.write(self.style.WARNING(f'Aucune paire {kind} — modèle ignoré.'))
                continue
            self.stdout.write('')
            self.stdout.write(self.style.MIGRATE_HEADING(f'Comparaison — {kind}'))
            resultat = entrainer(df, folds=options['folds'], seed=options['seed'])
            resultats[kind] = resultat
            for _, ligne in resultat['resultats'].iterrows():
                self.stdout.write(
                    f"  {int(ligne['rang']):>2}. {ligne['modele']:<24} "
                    f"CV MAE {ligne['cv_mae']:>7.2f} | test MAE {ligne['test_mae']:>7.2f} | "
                    f"R2 {ligne['test_r2']:>7.3f} | rho {ligne['test_spearman']:>6.3f}"
                )
            meta = resultat['meta']
            self.stdout.write(self.style.SUCCESS(
                f"Meilleur : {meta['meilleur_modele']} — MAE {meta['test']['mae']} points, "
                f"R² {meta['test']['r2']}"
            ))

        # Datasets exportés pour la soutenance (données réelles de la base)
        if not options['sans_csv']:
            dossier = train_matching.dossier_datasets()
            dossier.mkdir(parents=True, exist_ok=True)
            for nom, df in (('logement', df_logement), ('coloc', df_coloc)):
                if df.empty:
                    continue
                chemin = dossier / f'dataset_matching_{nom}.csv'
                df.to_csv(chemin, index=False, encoding='utf-8-sig')
                self.stdout.write(f'  - dataset : {chemin}')

        if len(resultats) == 2:
            chemin = train_matching.ecrire_rapport(
                resultats['logement'], resultats['coloc'],
                resultats['logement']['meta'], resultats['coloc']['meta'],
            )
            self.stdout.write(self.style.SUCCESS(f'  - rapport : {chemin}'))

        service.invalider_cache()
        self.stdout.write(self.style.SUCCESS('Modèles de matching enregistrés.'))
