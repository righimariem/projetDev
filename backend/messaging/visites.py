"""Demandes de visite (persistées) — locataire ↔ propriétaire."""
from django.contrib.auth import get_user_model
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from listings.models import Logement

from .models import DemandeVisite, Notification
from .serializers import DemandeVisiteSerializer

User = get_user_model()


class DemandesVisiteView(APIView):
    """GET : demandes visibles selon le rôle. POST : créer une demande (locataire)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        qs = (DemandeVisite.objects
              .select_related('logement', 'locataire', 'proprietaire',
                              'proprietaire__profil_proprietaire'))
        if request.user.role == User.Role.ADMIN:
            pass
        elif request.user.role == User.Role.PROPRIETAIRE:
            qs = qs.filter(proprietaire=request.user)
        else:
            qs = qs.filter(locataire=request.user)
        return Response(DemandeVisiteSerializer(qs[:200], many=True).data)

    def post(self, request):
        if request.user.role != User.Role.LOCATAIRE:
            return Response({'detail': 'Seul un locataire peut demander une visite.'},
                            status=status.HTTP_403_FORBIDDEN)
        logement_id = request.data.get('logement')
        logement = Logement.objects.filter(pk=logement_id).first()
        if not logement:
            return Response({'detail': 'Annonce introuvable.'},
                            status=status.HTTP_404_NOT_FOUND)
        if logement.statut != Logement.Statut.ACTIF:
            return Response({'detail': 'Cette annonce n’est plus disponible.'},
                            status=status.HTTP_400_BAD_REQUEST)
        message = (request.data.get('message') or '').strip()
        if not message:
            return Response({'detail': 'Message obligatoire.'},
                            status=status.HTTP_400_BAD_REQUEST)
        demande = DemandeVisite.objects.create(
            logement=logement,
            locataire=request.user,
            proprietaire=logement.proprietaire,
            message=message,
            date_souhaitee=request.data.get('date_souhaitee') or None,
        )
        Notification.objects.create(
            user=logement.proprietaire,
            type=Notification.Type.ANNONCE,
            titre=f'Nouvelle demande de visite — {logement.titre}',
            corps=message[:200],
            lien='/owner/requests',
        )
        return Response(DemandeVisiteSerializer(demande).data,
                        status=status.HTTP_201_CREATED)


class RepondreDemandeView(APIView):
    """POST /demandes-visite/{id}/repondre — accepter | refuser (propriétaire)."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        demande = generics.get_object_or_404(DemandeVisite, pk=pk)
        if demande.proprietaire_id != request.user.pk and request.user.role != User.Role.ADMIN:
            return Response({'detail': 'Seul le propriétaire peut répondre.'},
                            status=status.HTTP_403_FORBIDDEN)
        action = request.data.get('action')
        if action == 'accepter':
            demande.statut = DemandeVisite.Statut.ACCEPTEE
        elif action == 'refuser':
            demande.statut = DemandeVisite.Statut.REFUSEE
        else:
            return Response({'detail': 'action doit valoir accepter ou refuser.'},
                            status=status.HTTP_400_BAD_REQUEST)
        demande.save(update_fields=['statut'])
        # Avantage Pro : la réponse d'un propriétaire Pro est signalée comme
        # prioritaire au locataire (notification et demande marquée).
        profil = getattr(demande.proprietaire, 'profil_proprietaire', None)
        prioritaire = bool(profil and profil.est_pro)
        Notification.objects.create(
            user=demande.locataire,
            type=Notification.Type.ANNONCE,
            titre=('Réponse prioritaire — ' if prioritaire else '') + (
                'Votre demande de visite est acceptée'
                if action == 'accepter' else 'Votre demande de visite est refusée'
            ),
            corps=f'{demande.logement.titre} — {demande.logement.ville}',
            lien='/messages',
        )
        return Response(DemandeVisiteSerializer(demande).data)
