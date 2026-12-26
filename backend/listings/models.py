from django.conf import settings
from django.db import models
from django.db.models import Exists, OuterRef, Subquery
from django.utils import timezone


class Equipement(models.Model):
    """Équipements filtrables (wifi, clim, parking…)."""

    nom = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name_plural = 'équipements'
        ordering = ['nom']

    def __str__(self):
        return self.nom


class Logement(models.Model):
    """Annonce de logement (EPIC 2, F1)."""

    class Type(models.TextChoices):
        APPARTEMENT = 'appartement', 'Appartement'
        MAISON = 'maison', 'Maison'
        CHAMBRE = 'chambre', 'Chambre'
        STUDIO = 'studio', 'Studio'

    class Etat(models.TextChoices):
        NEUF = 'neuf', 'Neuf'
        BON = 'bon', 'Bon état'
        A_RENOVER = 'a_renover', 'À rénover'

    class Statut(models.TextChoices):
        BROUILLON = 'brouillon', 'Brouillon'
        EN_ATTENTE = 'en_attente', 'En attente de validation'
        ACTIF = 'actif', 'Actif'
        REFUSE = 'refuse', 'Refusé'
        LOUE = 'loue', 'Loué'
        ARCHIVE = 'archive', 'Archivé'

    proprietaire = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='logements'
    )
    type = models.CharField(max_length=20, choices=Type.choices, default=Type.APPARTEMENT)
    titre = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    ville = models.CharField(max_length=100)
    quartier = models.CharField(max_length=100, blank=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    surface = models.PositiveIntegerField()  # m²
    chambres = models.PositiveSmallIntegerField(default=1)
    sdb = models.PositiveSmallIntegerField(default=1)
    prix = models.PositiveIntegerField()  # DT/mois
    meuble = models.BooleanField(default=False)
    near_metro = models.BooleanField(default=False)
    quiet = models.BooleanField(default=True)
    deposit = models.PositiveIntegerField(null=True, blank=True)
    deposit_mois = models.PositiveSmallIntegerField(default=1)  # cautionnement en mois de loyer
    reference = models.CharField(max_length=20, blank=True)
    vues = models.PositiveIntegerField(default=0)
    note = models.FloatField(default=0)
    nb_avis = models.PositiveSmallIntegerField(default=0)
    etat = models.CharField(max_length=20, choices=Etat.choices, default=Etat.BON)
    disponible_de = models.DateField(null=True, blank=True)
    disponible_jusqua = models.DateField(null=True, blank=True)
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.ACTIF)
    equipements = models.ManyToManyField(Equipement, blank=True, related_name='logements')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['ville', 'prix']),
            models.Index(fields=['chambres', 'surface']),
        ]

    def __str__(self):
        return f'{self.titre} — {self.ville} ({self.prix} DT)'


class ModerationDecision(models.Model):
    """Décision d'administration sur une annonce (US4.4) : accepté/refusé + justification."""

    class Decision(models.TextChoices):
        ACCEPTE = 'accepte', 'Accepté'
        REFUSE = 'refuse', 'Refusé'

    logement = models.ForeignKey(
        Logement, on_delete=models.CASCADE, related_name='decisions_moderation'
    )
    admin = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name='decisions_moderation'
    )
    decision = models.CharField(max_length=10, choices=Decision.choices)
    justification = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_decision_display()} — logement {self.logement_id}'


class Photo(models.Model):
    """Photos du logement (US2.2)."""

    logement = models.ForeignKey(Logement, on_delete=models.CASCADE, related_name='photos')
    image = models.ImageField(upload_to='logements/%Y/%m/')
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['ordre']

    def __str__(self):
        return f'Photo {self.pk} de {self.logement_id}'


class Boost(models.Model):
    """Mise en avant payante d'une annonce : 20 DT pour 7 jours.

    Cycle de vie : le propriétaire déclare son paiement (D17, Flouci ou
    virement + référence de transaction) → `en_attente` avec
    `expire_le = maintenant + duree_jours`. La mise en avant est immédiate :
    l'annonce apparaît en tête de la recherche des locataires dès la
    déclaration. Un administrateur vérifie ensuite le paiement : valider →
    `paye` (recette encaissée, le boost continue jusqu'à `expire_le`) ;
    refuser → `refuse` (la mise en avant s'arrête). Un boost est actif tant
    que `statut` est `en_attente` ou `paye` et `expire_le > maintenant` :
    aucune tâche planifiée n'est nécessaire.
    """

    PRIX_DT = 20
    DUREE_JOURS = 7

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'Paiement à vérifier'
        PAYE = 'paye', 'Payé'
        REFUSE = 'refuse', 'Refusé'

    class Methode(models.TextChoices):
        D17 = 'd17', 'D17'
        FLOUCI = 'flouci', 'Flouci'
        VIREMENT = 'virement', 'Virement bancaire'

    # Statuts pendant lesquels la mise en avant est visible dans la recherche.
    STATUTS_VISIBLES = (Statut.EN_ATTENTE, Statut.PAYE)

    logement = models.ForeignKey(
        Logement, on_delete=models.CASCADE, related_name='boosts'
    )
    proprietaire = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='boosts'
    )
    montant = models.PositiveIntegerField(default=PRIX_DT)  # DT
    duree_jours = models.PositiveSmallIntegerField(default=DUREE_JOURS)
    methode = models.CharField(max_length=12, choices=Methode.choices)
    reference_paiement = models.CharField(max_length=60)
    statut = models.CharField(
        max_length=12, choices=Statut.choices, default=Statut.EN_ATTENTE
    )
    created_at = models.DateTimeField(auto_now_add=True)
    paye_le = models.DateTimeField(null=True, blank=True)
    expire_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Boost {self.logement_id} — {self.get_statut_display()}'

    @property
    def actif(self):
        return bool(
            self.statut in self.STATUTS_VISIBLES
            and self.expire_le is not None
            and self.expire_le > timezone.now()
        )

    @classmethod
    def _actifs(cls):
        """Sous-requête : boosts visibles et non expirés (déclarés ou payés)."""
        return cls.objects.filter(
            logement=OuterRef('pk'),
            statut__in=cls.STATUTS_VISIBLES,
            expire_le__gt=timezone.now(),
        )

    @classmethod
    def annoter(cls, queryset):
        """Ajoute `boost_actif` (bool) et `boost_expire_le` aux logements du queryset."""
        return queryset.annotate(
            boost_actif=Exists(cls._actifs()),
            boost_expire_le=Subquery(
                cls._actifs().order_by('-expire_le').values('expire_le')[:1]
            ),
        )
