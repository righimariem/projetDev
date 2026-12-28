"""Serializers Sprint 5 — colocation (profils, propositions, groupes)."""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from accounts.models import ProfilLocataire

from .models import GroupeColoc, MembreGroupe, PropositionMatching

User = get_user_model()


class ResumeLocataireSerializer(serializers.ModelSerializer):
    """Affichage léger d'un profil pour les suggestions F4."""

    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'ville', 'bio', 'avatar',
                  'date_joined']


class ColocProfilSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProfilLocataire
        fields = [
            'mode_recherche', 'veut_colocation', 'budget_min', 'budget_max',
            'ville', 'disponibilite', 'fumeur', 'animaux', 'niveau_proprete',
            'niveau_bruit', 'horaires', 'visiteurs', 'habitudes',
            'meuble', 'pres_metro', 'calme', 'age', 'profession', 'bio', 'lifestyle',
        ]


class PropositionSerializer(serializers.ModelSerializer):
    expediteur = ResumeLocataireSerializer(read_only=True)
    destinataire = ResumeLocataireSerializer(read_only=True)
    groupe_id = serializers.IntegerField(source='groupe.pk', read_only=True)
    conversation_id = serializers.SerializerMethodField()

    class Meta:
        model = PropositionMatching
        fields = [
            'id', 'expediteur', 'destinataire', 'score', 'explications',
            'statut', 'groupe_id', 'conversation_id', 'created_at', 'repondu_at',
        ]
        read_only_fields = fields

    def get_conversation_id(self, obj):
        """Conversation de groupe (binôme + propriétaire) liée au groupe accepté."""
        if not obj.groupe_id:
            return None
        conv = obj.groupe.conversations.order_by('-updated_at').first()
        return conv.pk if conv else None


class MembreGroupeSerializer(serializers.ModelSerializer):
    user = ResumeLocataireSerializer(read_only=True)
    profil = ColocProfilSerializer(source='user.profil_locataire', read_only=True)

    class Meta:
        model = MembreGroupe
        fields = ['id', 'user', 'profil', 'statut', 'invite_par', 'created_at']
        read_only_fields = fields


class GroupeColocSerializer(serializers.ModelSerializer):
    membres = MembreGroupeSerializer(many=True, read_only=True)
    cree_par = ResumeLocataireSerializer(read_only=True)

    class Meta:
        model = GroupeColoc
        fields = ['id', 'nom', 'cree_par', 'membres', 'groupe_origine', 'proprietaire',
                  'created_at']
        read_only_fields = fields
