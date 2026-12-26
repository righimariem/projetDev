from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import AbonnementPro, ProfilLocataire, ProfilProprietaire

User = get_user_model()


class ProfilLocataireSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfilLocataire
        fields = [
            'budget_min', 'budget_max', 'ville', 'quartier', 'chambres_souhaitees',
            'surface_min', 'disponibilite', 'equipements_desires', 'mode_recherche',
            'veut_colocation', 'fumeur', 'animaux', 'niveau_proprete', 'niveau_bruit',
            'horaires', 'visiteurs', 'habitudes', 'meuble', 'pres_metro', 'calme',
            'age', 'profession', 'bio', 'lifestyle',
        ]


class ProfilProprietaireSerializer(serializers.ModelSerializer):
    """Profil propriétaire + état effectif du plan (Pro seulement si non expiré)."""

    plan = serializers.SerializerMethodField()
    pro_actif = serializers.BooleanField(source='est_pro', read_only=True)

    class Meta:
        model = ProfilProprietaire
        fields = ['agence', 'verifie', 'plan', 'pro_actif', 'pro_depuis', 'pro_jusqu_a']

    def get_plan(self, obj):
        return ProfilProprietaire.PLAN_PRO if obj.est_pro else ProfilProprietaire.PLAN_GRATUIT


class AbonnementProSerializer(serializers.ModelSerializer):
    """Abonnement Pro : déclaration de paiement, validation admin et activation."""

    proprietaire_nom = serializers.SerializerMethodField()
    proprietaire_email = serializers.CharField(source='proprietaire.email', read_only=True)
    actif = serializers.BooleanField(read_only=True)

    class Meta:
        model = AbonnementPro
        fields = [
            'id', 'proprietaire', 'proprietaire_nom', 'proprietaire_email', 'montant',
            'duree_jours', 'methode', 'reference_paiement', 'statut', 'actif',
            'created_at', 'paye_le', 'expire_le',
        ]
        read_only_fields = fields

    def get_proprietaire_nom(self, obj):
        user = obj.proprietaire
        return f'{user.first_name} {user.last_name}'.strip() or user.username


class UserSerializer(serializers.ModelSerializer):
    profil_locataire = ProfilLocataireSerializer(read_only=True)
    profil_proprietaire = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name',
            'role', 'telephone', 'is_suspended', 'ville', 'bio', 'avatar', 'date_joined',
            'profil_locataire', 'profil_proprietaire',
        ]
        read_only_fields = ['id', 'role', 'is_suspended', 'date_joined']

    def get_profil_proprietaire(self, obj):
        # Lecture fraîche : le plan Pro (gratuit / pro) reflète toujours la base.
        profil = ProfilProprietaire.objects.filter(user=obj).first()
        return ProfilProprietaireSerializer(profil).data if profil else None


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(
        choices=[User.Role.LOCATAIRE, User.Role.PROPRIETAIRE], default=User.Role.LOCATAIRE
    )
    # Préférences choisies par le locataire à l'inscription (aucune valeur inventée).
    preferences = ProfilLocataireSerializer(write_only=True, required=False)

    class Meta:
        model = User
        fields = ['username', 'email', 'password', 'first_name', 'last_name', 'role',
                  'telephone', 'ville', 'bio', 'preferences']

    def validate_role(self, value):
        if value == User.Role.ADMIN:
            raise serializers.ValidationError("Inscription admin impossible.")
        return value

    def create(self, validated_data):
        role = validated_data.pop('role', User.Role.LOCATAIRE)
        password = validated_data.pop('password')
        preferences = validated_data.pop('preferences', None)
        user = User(**validated_data, role=role)
        user.set_password(password)
        user.save()
        if role == User.Role.LOCATAIRE:
            # Rien n'est coché par défaut : on part de préférences vides et on
            # applique uniquement ce que le locataire a choisi à l'inscription.
            choix = {
                'ville': user.ville,
                'meuble': False,
                'pres_metro': False,
                'calme': False,
            }
            choix.update(preferences or {})
            ProfilLocataire.objects.create(user=user, **choix)
        else:
            ProfilProprietaire.objects.create(user=user)
        return user
