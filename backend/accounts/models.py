from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class CustomUser(AbstractUser):
    """Utilisateur HOMEY avec rôle (US1.1, US1.7)."""

    class Role(models.TextChoices):
        LOCATAIRE = 'locataire', 'Locataire'
        PROPRIETAIRE = 'proprietaire', 'Propriétaire'
        ADMIN = 'admin', 'Administrateur'

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.LOCATAIRE)
    telephone = models.CharField(max_length=30, blank=True)
    ville = models.CharField(max_length=100, blank=True)
    bio = models.TextField(blank=True)
    avatar = models.CharField(max_length=200, blank=True)
    # US4.2 : suspension/blocage par l'administrateur
    is_suspended = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_locataire(self):
        return self.role == self.Role.LOCATAIRE

    @property
    def is_proprietaire(self):
        return self.role == self.Role.PROPRIETAIRE


class ProfilLocataire(models.Model):
    """Préférences du locataire, utilisées par la recommandation (US1.6, F2/F3)."""

    class ModeRecherche(models.TextChoices):
        SEUL = 'seul', 'Seul'
        COLOC = 'coloc', 'Colocation'
        INDEFINI = 'indefini', 'Indécis'

    class Horaires(models.TextChoices):
        MATIN = 'matin', 'Matin'
        SOIR = 'soir', 'Soir'
        NUIT = 'nuit', 'Nuit'

    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='profil_locataire')
    # Critères logement (F2)
    budget_min = models.PositiveIntegerField(null=True, blank=True)
    budget_max = models.PositiveIntegerField(null=True, blank=True)
    ville = models.CharField(max_length=100, blank=True)
    quartier = models.CharField(max_length=100, blank=True)
    chambres_souhaitees = models.PositiveSmallIntegerField(null=True, blank=True)
    surface_min = models.PositiveIntegerField(null=True, blank=True)
    disponibilite = models.DateField(null=True, blank=True)
    # Équipements souhaités (F2) : libre texte séparé par des virgules
    equipements_desires = models.CharField(
        max_length=200, blank=True, help_text='ex. Wifi, Climatisation, Parking'
    )
    meuble = models.BooleanField(default=True)
    pres_metro = models.BooleanField(default=True)
    calme = models.BooleanField(default=True)
    # Critères colocation (F3)
    mode_recherche = models.CharField(
        max_length=20, choices=ModeRecherche.choices, default=ModeRecherche.INDEFINI
    )
    veut_colocation = models.BooleanField(default=False)
    fumeur = models.BooleanField(default=False)
    animaux = models.BooleanField(default=False)
    niveau_proprete = models.PositiveSmallIntegerField(default=3)  # 1–5
    niveau_bruit = models.PositiveSmallIntegerField(default=3)  # 1–5
    horaires = models.CharField(max_length=10, choices=Horaires.choices, default=Horaires.SOIR)
    visiteurs = models.CharField(max_length=100, blank=True)
    habitudes = models.TextField(blank=True)
    # Profil public de colocation (F4)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    profession = models.CharField(max_length=120, blank=True)
    bio = models.TextField(blank=True)
    lifestyle = models.JSONField(default=list, blank=True)

    def __str__(self):
        return f'Préférences de {self.user.username}'


class ProfilProprietaire(models.Model):
    """Profil du propriétaire (US2.x) et abonnement Pro (49 DT / mois).

    Le champ `plan` décide des avantages :
    - `gratuit` : 3 annonces maximum ;
    - `pro` : annonces illimitées, statistiques détaillées, badge « Pro » et
      réponses prioritaires aux demandes de visite.

    Le passage à Pro suit la même logique que le Boost : le propriétaire
    déclare son paiement (D17, Flouci ou virement + référence) → `plan` passe
    à `pro` et `pro_jusqu_a = maintenant + 30 jours` ; la mise à niveau est
    immédiate, puis un administrateur vérifie le paiement (valider ou
    refuser). `est_pro` vérifie aussi la date : à `pro_jusqu_a`, les
    avantages s'arrêtent seuls, sans tâche planifiée.
    """

    PLAN_GRATUIT = 'gratuit'
    PLAN_PRO = 'pro'
    MAX_ANNONCES_GRATUIT = 3

    class Plan(models.TextChoices):
        GRATUIT = 'gratuit', 'Gratuit'
        PRO = 'pro', 'Pro'

    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE, related_name='profil_proprietaire')
    agence = models.CharField(max_length=150, blank=True)
    verifie = models.BooleanField(default=False)
    plan = models.CharField(max_length=10, choices=Plan.choices, default=Plan.GRATUIT)
    pro_depuis = models.DateTimeField(null=True, blank=True)
    pro_jusqu_a = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'profil propriétaire'
        verbose_name_plural = 'profils propriétaires'

    def __str__(self):
        return f'Propriétaire {self.user.username}'

    @property
    def est_pro(self):
        """Vrai si le plan est Pro et que la période payée n'est pas finie."""
        return bool(
            self.plan == self.Plan.PRO
            and self.pro_jusqu_a is not None
            and self.pro_jusqu_a > timezone.now()
        )

    def activer_pro(self, jusqu_a):
        """Active les avantages Pro jusqu'à `jusqu_a`."""
        self.plan = self.Plan.PRO
        self.pro_depuis = self.pro_depuis or timezone.now()
        self.pro_jusqu_a = jusqu_a
        self.save(update_fields=['plan', 'pro_depuis', 'pro_jusqu_a'])

    def repasser_gratuit(self):
        """Retire les avantages Pro (paiement refusé)."""
        self.plan = self.Plan.GRATUIT
        self.pro_depuis = None
        self.pro_jusqu_a = None
        self.save(update_fields=['plan', 'pro_depuis', 'pro_jusqu_a'])


def profil_proprietaire(user):
    """Renvoie (et crée au besoin) le profil propriétaire d'un compte.

    Lecture fraîche en base à chaque appel : le plan Pro est toujours lu à
    jour (une modification faite par un admin est vue immédiatement).
    """
    profil, _ = ProfilProprietaire.objects.get_or_create(user=user)
    return profil


class AbonnementPro(models.Model):
    """Abonnement Pro d'un propriétaire : 49 DT pour 30 jours.

    Même cycle de vie que le Boost :
    - le propriétaire paie par D17, Flouci ou virement puis déclare la
      référence de sa transaction → `en_attente`, `expire_le = maintenant +
      30 jours` et les avantages Pro sont actifs tout de suite ;
    - un administrateur vérifie ensuite : valider → `paye` (recette encaissée,
      l'abonnement court jusqu'à `expire_le`) ; refuser → `refuse` (retour au
      plan gratuit et le propriétaire est prévenu).
    Un abonnement est actif tant que `statut` est `en_attente` ou `paye` et
    `expire_le > maintenant` : aucune tâche planifiée n'est nécessaire.
    """

    PRIX_DT = 49
    DUREE_JOURS = 30

    class Statut(models.TextChoices):
        EN_ATTENTE = 'en_attente', 'Paiement à vérifier'
        PAYE = 'paye', 'Payé'
        REFUSE = 'refuse', 'Refusé'

    class Methode(models.TextChoices):
        D17 = 'd17', 'D17'
        FLOUCI = 'flouci', 'Flouci'
        VIREMENT = 'virement', 'Virement bancaire'

    # Statuts pendant lesquels l'abonnement Pro est actif.
    STATUTS_VISIBLES = (Statut.EN_ATTENTE, Statut.PAYE)

    proprietaire = models.ForeignKey(
        CustomUser, on_delete=models.CASCADE, related_name='abonnements_pro'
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
        verbose_name = 'abonnement Pro'
        verbose_name_plural = 'abonnements Pro'

    def __str__(self):
        return f'Pro {self.proprietaire.username} — {self.get_statut_display()}'

    @property
    def actif(self):
        return bool(
            self.statut in self.STATUTS_VISIBLES
            and self.expire_le is not None
            and self.expire_le > timezone.now()
        )
