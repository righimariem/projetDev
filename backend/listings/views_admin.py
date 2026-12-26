from datetime import timedelta

from django.db.models import Avg, Count, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin

from .models import Boost, Logement, ModerationDecision
from .serializers import BoostSerializer, LogementSerializer, ModerationDecisionSerializer


class FileModerationView(APIView):
    """GET /admin/annonces/en-attente/ — annonces soumises par les propriétaires (US4.3)."""

    permission_classes = [IsAdmin]

    def get(self, request):
        logements = (
            Logement.objects
            .filter(statut=Logement.Statut.EN_ATTENTE)
            .select_related('proprietaire')
            .prefetch_related('equipements', 'photos')
        )
        return Response(LogementSerializer(logements, many=True).data)


class DecisionModerationView(APIView):
    """POST /admin/annonces/{id}/decision/ — accepter ou refuser avec justification (US4.4)."""

    permission_classes = [IsAdmin]

    def post(self, request, logement_id):
        logement = Logement.objects.filter(pk=logement_id).first()
        if not logement:
            return Response({'detail': 'Annonce introuvable.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = ModerationDecisionSerializer(data={
            'logement': logement.pk,
            'decision': request.data.get('decision'),
            'justification': request.data.get('justification', '').strip(),
        })
        serializer.is_valid(raise_exception=True)

        decision = request.data.get('decision')
        if not serializer.validated_data['justification']:
            return Response(
                {'justification': 'La justification est obligatoire.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if decision == ModerationDecision.Decision.ACCEPTE:
            logement.statut = Logement.Statut.ACTIF
        else:
            logement.statut = Logement.Statut.REFUSE
        logement.save(update_fields=['statut'])

        instance = serializer.save(admin=request.user)
        return Response(ModerationDecisionSerializer(instance).data, status=status.HTTP_201_CREATED)


class AdminBoostsView(APIView):
    """GET /admin/boosts/?statut= — paiements de boost et recettes encaissées."""

    permission_classes = [IsAdmin]

    def get(self, request):
        boosts = Boost.objects.select_related('logement', 'proprietaire')
        statut = request.query_params.get('statut')
        if statut:
            boosts = boosts.filter(statut=statut)
        maintenant = timezone.now()
        payes = Boost.objects.filter(statut=Boost.Statut.PAYE)
        return Response({
            'boosts': BoostSerializer(boosts, many=True).data,
            'stats': {
                'revenus': payes.aggregate(total=Sum('montant'))['total'] or 0,
                'actifs': payes.filter(expire_le__gt=maintenant).count(),
                'en_attente': Boost.objects.filter(
                    statut=Boost.Statut.EN_ATTENTE
                ).count(),
            },
        })


class AdminBoostDecisionView(APIView):
    """POST /admin/boosts/{id}/decision/ — valider ou refuser un paiement de boost.

    La mise en avant court déjà depuis la déclaration de paiement
    (`expire_le = created_at + duree_jours`). Valider confirme l'encaissement
    (le boost reste actif jusqu'à `expire_le`) ; refuser arrête la mise en
    avant. Le propriétaire est prévenu par notification.
    """

    permission_classes = [IsAdmin]

    def post(self, request, boost_id):
        boost = Boost.objects.select_related('logement', 'proprietaire').filter(
            pk=boost_id
        ).first()
        if not boost:
            return Response(
                {'detail': 'Demande de boost introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        action = request.data.get('action')
        if action not in ('valider', 'refuser'):
            return Response(
                {'detail': "Action invalide ('valider' ou 'refuser')."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if boost.statut != Boost.Statut.EN_ATTENTE:
            return Response(
                {'detail': 'Cette demande a déjà été traitée.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from messaging.models import Notification
        if action == 'refuser':
            boost.statut = Boost.Statut.REFUSE
            boost.save(update_fields=['statut'])
            Notification.objects.create(
                user=boost.proprietaire, type=Notification.Type.ANNONCE,
                titre='Paiement de boost non validé',
                corps=(
                    f"Le paiement pour « {boost.logement.titre} » n'a pas été retrouvé "
                    f'(réf. {boost.reference_paiement}).'
                ),
                lien='/owner/listings',
            )
            return Response(BoostSerializer(boost).data)

        maintenant = timezone.now()
        deja_actif = Boost.objects.filter(
            logement=boost.logement, statut__in=Boost.STATUTS_VISIBLES,
            expire_le__gt=maintenant,
        ).exclude(pk=boost.pk).order_by('-expire_le').first()
        if deja_actif:
            fin = timezone.localtime(deja_actif.expire_le).strftime('%d/%m/%Y')
            return Response(
                {'detail': f'Un boost est déjà actif sur cette annonce jusqu au {fin}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        boost.statut = Boost.Statut.PAYE
        boost.paye_le = maintenant
        if not boost.expire_le:
            boost.expire_le = boost.created_at + timedelta(days=boost.duree_jours)
        boost.save(update_fields=['statut', 'paye_le', 'expire_le'])
        fin = timezone.localtime(boost.expire_le).strftime('%d/%m/%Y')
        Notification.objects.create(
            user=boost.proprietaire, type=Notification.Type.ANNONCE,
            titre='Boost activé',
            corps=(
                f'Paiement vérifié. « {boost.logement.titre} » est mise en avant '
                f"jusqu'au {fin}."
            ),
            lien='/owner/listings',
        )
        return Response(BoostSerializer(boost).data)


class AnnoncesStatutView(APIView):
    """GET /admin/annonces/stats/ — répartition des statuts pour le dashboard (US4.7)."""

    permission_classes = [IsAdmin]

    def get(self, request):
        data = Logement.objects.values('statut').annotate(n=Count('id'))
        prix = Logement.objects.filter(statut=Logement.Statut.ACTIF).aggregate(moyen=Avg('prix'))
        return Response({'par_statut': {d['statut']: d['n'] for d in data}, 'prix_moyen': prix['moyen']})
