from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import serializers

from .models import Boost, Equipement, Logement, ModerationDecision, Photo

User = get_user_model()


class OwnerBriefSerializer(serializers.ModelSerializer):
    """Informations publiques du propriétaire affichées sur la fiche logement."""

    name = serializers.SerializerMethodField()
    verified = serializers.SerializerMethodField()
    pro = serializers.SerializerMethodField()
    since = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'name', 'telephone',
                  'ville', 'bio', 'avatar', 'role', 'since', 'verified', 'pro']

    def get_name(self, obj):
        return f'{obj.first_name} {obj.last_name}'.strip() or obj.username

    def get_verified(self, obj):
        profile = getattr(obj, 'profil_proprietaire', None)
        return bool(profile and profile.verifie)

    def get_pro(self, obj):
        """Badge « Pro » : abonnement propriétaire actif et non expiré."""
        profile = getattr(obj, 'profil_proprietaire', None)
        return bool(profile and profile.est_pro)

    def get_since(self, obj):
        return obj.date_joined.year


class EquipementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Equipement
        fields = ['id', 'nom']


class PhotoSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(use_url=True)

    class Meta:
        model = Photo
        fields = ['id', 'image', 'ordre']


class LogementSerializer(serializers.ModelSerializer):
    equipements = serializers.SlugRelatedField(
        slug_field='nom', many=True, queryset=Equipement.objects.all(), required=False
    )
    photos = PhotoSerializer(many=True, read_only=True)
    prix_par_m2 = serializers.SerializerMethodField()
    proprietaire_nom = serializers.CharField(source='proprietaire.username', read_only=True)
    proprietaire_detail = OwnerBriefSerializer(source='proprietaire', read_only=True)
    saves_count = serializers.IntegerField(read_only=True)
    interested_count = serializers.IntegerField(read_only=True)
    quality_score = serializers.SerializerMethodField()
    boost_actif = serializers.SerializerMethodField()
    boost_expire_le = serializers.SerializerMethodField()

    class Meta:
        model = Logement
        fields = [
            'id', 'type', 'titre', 'description', 'ville', 'quartier',
            'latitude', 'longitude', 'surface', 'chambres', 'sdb', 'prix',
            'prix_par_m2', 'meuble', 'near_metro', 'quiet', 'deposit', 'deposit_mois', 'reference',
            'vues', 'note', 'nb_avis', 'etat', 'disponible_de', 'disponible_jusqua',
            'statut', 'equipements', 'photos', 'proprietaire', 'proprietaire_nom',
            'proprietaire_detail', 'saves_count', 'interested_count', 'quality_score',
            'boost_actif', 'boost_expire_le',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['proprietaire', 'created_at', 'updated_at']

    def _boost_actif(self, obj):
        """Boost visible (déclaré ou payé) et non expiré pour ce logement."""
        if hasattr(obj, 'boost_actif'):
            return obj.boost_actif
        return Boost.objects.filter(
            logement=obj, statut__in=Boost.STATUTS_VISIBLES,
            expire_le__gt=timezone.now(),
        ).exists()

    def get_boost_actif(self, obj):
        return bool(self._boost_actif(obj))

    def get_boost_expire_le(self, obj):
        if hasattr(obj, 'boost_expire_le'):
            return obj.boost_expire_le
        boost = Boost.objects.filter(
            logement=obj, statut__in=Boost.STATUTS_VISIBLES,
            expire_le__gt=timezone.now(),
        ).order_by('-expire_le').first()
        return boost.expire_le if boost else None

    def get_prix_par_m2(self, obj):
        return round(obj.prix / obj.surface, 1) if obj.surface else None

    def get_quality_score(self, obj):
        analyse = getattr(obj, 'analyse', None)
        return analyse.score_qualite if analyse else 0


class LogementCreateSerializer(serializers.ModelSerializer):
    """Validation côté client (F6) : champs minimaux pour publier."""

    equipements = serializers.SlugRelatedField(
        slug_field='nom', many=True, queryset=Equipement.objects.all(), required=False
    )

    class Meta:
        model = Logement
        fields = [
            'id', 'type', 'titre', 'description', 'ville', 'quartier',
            'latitude', 'longitude', 'surface', 'chambres', 'sdb', 'prix',
            'meuble', 'near_metro', 'quiet', 'deposit', 'deposit_mois', 'reference',
            'etat', 'disponible_de', 'disponible_jusqua',
            'statut', 'equipements',
        ]

    def validate(self, attrs):
        if attrs.get('prix', 1) <= 0:
            raise serializers.ValidationError({'prix': 'Le prix doit être positif.'})
        if attrs.get('surface', 1) <= 0:
            raise serializers.ValidationError({'surface': 'La surface doit être positive.'})
        # En mise à jour partielle, on complète avec les valeurs déjà en base
        # pour que changer le loyer recalcule toujours le dépôt.
        deposit_mois = attrs.get('deposit_mois', getattr(self.instance, 'deposit_mois', 1))
        prix = attrs.get('prix', getattr(self.instance, 'prix', None))
        if deposit_mois is not None:
            if deposit_mois < 0 or deposit_mois > 12:
                raise serializers.ValidationError(
                    {'deposit_mois': 'Le cautionnement doit être entre 0 et 12 mois.'}
                )
            # Le montant du dépôt suit le nombre de mois de cautionnement
            # (sauf si le client envoie explicitement un montant).
            if 'deposit' not in attrs and prix:
                attrs['deposit'] = prix * deposit_mois
        return attrs


class BoostSerializer(serializers.ModelSerializer):
    """Boost d'annonce : demande de paiement, validation admin et activation."""

    logement_titre = serializers.CharField(source='logement.titre', read_only=True)
    logement_ville = serializers.CharField(source='logement.ville', read_only=True)
    proprietaire_nom = serializers.SerializerMethodField()
    actif = serializers.BooleanField(read_only=True)

    class Meta:
        model = Boost
        fields = [
            'id', 'logement', 'logement_titre', 'logement_ville', 'proprietaire',
            'proprietaire_nom', 'montant', 'duree_jours', 'methode',
            'reference_paiement', 'statut', 'actif', 'created_at', 'paye_le',
            'expire_le',
        ]
        read_only_fields = fields

    def get_proprietaire_nom(self, obj):
        user = obj.proprietaire
        return f'{user.first_name} {user.last_name}'.strip() or user.username


class ModerationDecisionSerializer(serializers.ModelSerializer):
    """Décision d'admin : accepté/refusé + justification (US4.4)."""

    admin_nom = serializers.CharField(source='admin.username', read_only=True)

    class Meta:
        model = ModerationDecision
        fields = ['id', 'logement', 'admin', 'admin_nom', 'decision', 'justification', 'created_at']
        read_only_fields = ['admin', 'created_at']
