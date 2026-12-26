"""Serializers Sprint 5 — conversations, messages, notifications."""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Conversation, DemandeVisite, Message, Notification

User = get_user_model()


class ParticipantSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'role', 'ville', 'avatar']


class MessageSerializer(serializers.ModelSerializer):
    expediteur = ParticipantSerializer(read_only=True)

    class Meta:
        model = Message
        fields = ['id', 'conversation', 'expediteur', 'contenu', 'created_at']
        read_only_fields = fields


class ConversationSerializer(serializers.ModelSerializer):
    participants = ParticipantSerializer(many=True, read_only=True)
    messages = MessageSerializer(many=True, read_only=True)
    dernier_message = serializers.SerializerMethodField()
    non_lus = serializers.SerializerMethodField()
    titre_groupe = serializers.CharField(source='groupe.nom', read_only=True, default=None)

    class Meta:
        model = Conversation
        fields = ['id', 'type', 'participants', 'groupe', 'titre_groupe', 'logement',
                  'messages', 'dernier_message', 'non_lus', 'updated_at']
        read_only_fields = fields

    def get_dernier_message(self, obj):
        m = obj.messages.order_by('-created_at').first()
        if m is None:
            return None
        return {'expediteur': m.expediteur.username, 'contenu': m.contenu[:120],
                'created_at': m.created_at}

    def get_non_lus(self, obj):
        request = self.context.get('request')
        if request is None:
            return 0
        return obj.messages.exclude(lu_par=request.user).exclude(
            expediteur=request.user
        ).count()


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'type', 'titre', 'corps', 'lien', 'lue', 'created_at']
        read_only_fields = fields


class DemandeVisiteSerializer(serializers.ModelSerializer):
    locataire_nom = serializers.SerializerMethodField()
    locataire_ville = serializers.CharField(source='locataire.ville', read_only=True)
    locataire_avatar = serializers.CharField(source='locataire.avatar', read_only=True)
    logement_titre = serializers.CharField(source='logement.titre', read_only=True)
    logement_prix = serializers.IntegerField(source='logement.prix', read_only=True)
    proprietaire_nom = serializers.SerializerMethodField()
    reponse_prioritaire = serializers.SerializerMethodField()

    class Meta:
        model = DemandeVisite
        fields = ['id', 'logement', 'logement_titre', 'logement_prix', 'locataire',
                  'locataire_nom', 'locataire_ville', 'locataire_avatar',
                  'proprietaire', 'proprietaire_nom', 'message', 'date_souhaitee',
                  'statut', 'reponse_prioritaire', 'created_at']
        read_only_fields = ['locataire', 'proprietaire', 'statut', 'created_at']

    def get_locataire_nom(self, obj):
        return f'{obj.locataire.first_name} {obj.locataire.last_name}'.strip() or obj.locataire.username

    def get_proprietaire_nom(self, obj):
        return (f'{obj.proprietaire.first_name} {obj.proprietaire.last_name}'.strip()
                or obj.proprietaire.username)

    def get_reponse_prioritaire(self, obj):
        """Réponse prioritaire : le propriétaire est Pro et a déjà répondu."""
        if obj.statut == DemandeVisite.Statut.EN_ATTENTE:
            return False
        profil = getattr(obj.proprietaire, 'profil_proprietaire', None)
        return bool(profil and profil.est_pro)
