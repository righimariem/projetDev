from datetime import timedelta

from django.conf import settings
from django.db.models import Count, F, Q
from django.utils import timezone
from rest_framework import decorators, permissions, status, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .filters import LogementFilter
from .models import Boost, Logement, Photo
from .serializers import (
    BoostSerializer, LogementCreateSerializer, LogementSerializer, PhotoSerializer,
)
from .services_nl import extraire_criteres


class IsOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.proprietaire == request.user


class LogementViewSet(viewsets.ModelViewSet):
    """API F1 : consultation publique + gestion propriétaire (EPIC 2, EPIC 3)."""

    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    filterset_class = LogementFilter
    ordering_fields = ['prix', 'surface', 'chambres', 'created_at']
    # Les annonces boostées (payées) passent avant les autres, puis les plus récentes.
    ordering = ['-boost_actif', '-created_at']

    def get_queryset(self):
        queryset = Boost.annoter(Logement.objects.select_related(
            'proprietaire', 'proprietaire__profil_proprietaire', 'analyse'
        ).prefetch_related('equipements', 'photos').annotate(
            saves_count=Count('favorises_par', distinct=True),
            interested_count=Count('conversations', distinct=True),
        ))
        user = self.request.user
        # ?mes=1 : mes propres annonces, quel que soit le statut (US2.5)
        if self.request.query_params.get('mes') == '1' and user.is_authenticated:
            return queryset.filter(proprietaire=user)
        # L'administrateur voit toutes les annonces (modération, US4.3)
        if user.is_authenticated and user.role == 'admin':
            return queryset
        # Visiteur : annonces actives uniquement ; connecté : actives + les siennes
        if user.is_authenticated and user.is_proprietaire:
            return queryset.filter(Q(statut=Logement.Statut.ACTIF) | Q(proprietaire=user))
        return queryset.filter(statut=Logement.Statut.ACTIF)

    def get_serializer_class(self):
        if self.action in ('create', 'update', 'partial_update'):
            return LogementCreateSerializer
        return LogementSerializer

    def _controle_limite_plan(self):
        """Plan gratuit : 3 annonces maximum (archivées exclues).

        Le plan Pro (49 DT / mois) lève la limite : annonces illimitées.
        Renvoie le corps d'erreur 400 si la limite est atteinte, sinon None.
        """
        from accounts.models import AbonnementPro, ProfilProprietaire, profil_proprietaire
        user = self.request.user
        if not user.is_proprietaire:
            return None
        if profil_proprietaire(user).est_pro:
            return None
        limite = ProfilProprietaire.MAX_ANNONCES_GRATUIT
        utilisees = Logement.objects.filter(proprietaire=user).exclude(
            statut=Logement.Statut.ARCHIVE
        ).count()
        if utilisees < limite:
            return None
        return {
            'detail': (
                f'Le plan gratuit est limité à {limite} annonces. Passez au plan Pro '
                f'({AbonnementPro.PRIX_DT} DT/mois) pour publier des annonces illimitées.'
            ),
            'code': 'limite_annonces_gratuites',
            'limite': limite,
            'utilisees': utilisees,
        }

    def create(self, request, *args, **kwargs):
        erreur = self._controle_limite_plan()
        if erreur:
            return Response(erreur, status=status.HTTP_400_BAD_REQUEST)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        if not self.request.user.is_proprietaire:
            raise PermissionDenied('Seul un propriétaire peut publier une annonce.')
        brouillon = self.request.data.get('statut') == Logement.Statut.BROUILLON
        logement = serializer.save(
            proprietaire=self.request.user,
            statut=Logement.Statut.BROUILLON if brouillon else Logement.Statut.EN_ATTENTE,
        )
        if not brouillon:
            # Même analyse automatique que `submit` : l'admin reçoit le dossier complet.
            from ai.views import _lancer_analyse
            _lancer_analyse(logement)
            from messaging.models import Notification
            for admin in self.request.user.__class__.objects.filter(role='admin'):
                Notification.objects.create(
                    user=admin, type=Notification.Type.ANNONCE,
                    titre='Nouvelle annonce à vérifier',
                    corps=f'{logement.titre} — {logement.ville}',
                    lien='/admin/pending',
                )

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        # Compteur de vues réel (une écriture ciblée, pas de save complet).
        Logement.objects.filter(pk=instance.pk).update(vues=F('vues') + 1)
        instance.vues += 1
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    @decorators.action(detail=True, methods=['post'])
    def submit(self, request, pk=None):
        """Soumettre l'annonce à la validation admin (US2.6).

        US5.4 (MUST) : l'analyse IA (F6/F7, incohérences, qualité) est lancée
        automatiquement pour que l'admin dispose des résultats au moment de la
        vérification.
        """
        logement = self.get_object()
        if logement.proprietaire != request.user:
            raise PermissionDenied("Vous n'êtes pas propriétaire de cette annonce.")
        logement.statut = Logement.Statut.EN_ATTENTE
        logement.save(update_fields=['statut'])

        # Analyse auto à la soumission (US5.4) — import tardif : évite un
        # import circulaire listings ↔ ai.
        from ai.views import _lancer_analyse
        _lancer_analyse(logement)

        return Response({'statut': logement.statut}, status=status.HTTP_200_OK)


class SearchNaturalView(APIView):
    """GET /search-natural/?q=… — US6.1 : phrase en langage naturel → critères F1 + résultats.

    Retourne les critères interprétés (avec explication) ET les logements
    correspondants, afin que l'écran montre comment la phrase a comprise.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'ai'  # appelée aussi par visiteurs (Sprint 6 — perf)

    def get(self, request):
        question = (request.query_params.get('q') or '').strip()
        if len(question) < 3:
            return Response(
                {'detail': 'Décrivez votre recherche en une phrase (3 caractères minimum).'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        extraction = extraire_criteres(question)
        filtres = extraction['filtres']

        # Recherche à deux ou à plusieurs : le(s) budget(s) des binômes
        # s'ajoute(nt) au budget saisi. `budget_binome` accepte une valeur
        # unique, plusieurs paramètres répétés ou une liste séparée par des
        # virgules (ex. budget_binome=300,250). Sans ce paramètre, le budget
        # tapé reste strictement appliqué.
        valeurs = (
            request.query_params.getlist('budget_binome')
            + request.query_params.getlist('budget_binomes')
        )
        budgets_binomes: list[int] = []
        for valeur in valeurs:
            for morceau in str(valeur).split(','):
                try:
                    montant = int(float(morceau.strip()))
                except (TypeError, ValueError):
                    continue
                if montant > 0:
                    budgets_binomes.append(montant)
        budget_binome = sum(budgets_binomes)
        budget_total = None
        if budget_binome > 0:
            # Avec un budget personnel : les deux s'additionnent.
            # Sans budget personnel dans la phrase : le total du groupe sert
            # de plafond (sinon le budget des colocataires serait ignoré).
            budget_personnel = filtres.get('prix_max')
            if budget_personnel:
                budget_total = budget_personnel + budget_binome
                detail = ' + '.join(
                    f'{montant} DT' for montant in [budget_personnel, *budgets_binomes]
                )
            else:
                budget_total = budget_binome
                detail = ' + '.join(f'{montant} DT' for montant in budgets_binomes)
            filtres['prix_max'] = budget_total
            extraction['explications'].append({
                'critere': 'prix_max',
                'valeur': budget_total,
                'source': f'Budget binôme : {detail} = {budget_total} DT',
            })

        # Cautionnement pris en compte dans le budget : le filtre F1 applique
        # loyer + caution (mois de caution × loyer) ≤ plafond.
        inclure_caution = str(
            request.query_params.get('inclure_caution', '')
        ).lower() in ('1', 'true', 'oui', 'yes')
        plafond = filtres.get('prix_max')
        donnees_filtre = dict(filtres)
        if inclure_caution and plafond:
            donnees_filtre['inclure_caution'] = '1'

        # Réutilisation exacte du filtre F1 (mêmes règles que /logements/)
        queryset = LogementFilter(
            data=donnees_filtre,
            queryset=Logement.objects.select_related('proprietaire').prefetch_related(
                'equipements', 'photos'
            ).filter(statut=Logement.Statut.ACTIF),
        ).qs

        if inclure_caution and plafond:
            extraction['explications'].append({
                'critere': 'prix_max',
                'valeur': plafond,
                'source': f'Cautionnement compris : loyer + caution ≤ {plafond} DT',
            })
        # Les annonces boostées passent devant, puis la plus récente.
        logements = list(Boost.annoter(queryset).order_by('-boost_actif', '-created_at')[:20])

        return Response({
            'requete': question,
            'criteres': extraction['explications'],
            'filtres': filtres,
            'budget_total': budget_total,
            'budget_binome': budget_binome or None,
            'budget_binomes': budgets_binomes or None,
            'caution_incluse': bool(inclure_caution and plafond),
            'interpretation_reussie': bool(filtres),
            'count': len(logements),
            'resultats': LogementSerializer(logements, many=True,
                                            context={'request': request}).data,
        })


class BoostView(APIView):
    """GET/POST /logements/{id}/boost/ — mise en avant payante (20 DT, 7 jours).

    Le propriétaire paie par D17, Flouci ou virement puis déclare la référence
    de sa transaction. Dès cette déclaration, l'annonce passe en tête des
    résultats avec un badge « Featured » ; un administrateur vérifie le
    paiement ensuite (valider ou refuser).
    """

    permission_classes = [permissions.IsAuthenticated]

    def _logement(self, request, logement_id):
        logement = Logement.objects.filter(pk=logement_id).first()
        if not logement:
            raise NotFound('Annonce introuvable.')
        if logement.proprietaire != request.user:
            raise PermissionDenied("Vous n'êtes pas propriétaire de cette annonce.")
        return logement

    def get(self, request, logement_id):
        logement = self._logement(request, logement_id)
        maintenant = timezone.now()
        actif = Boost.objects.filter(
            logement=logement, statut__in=Boost.STATUTS_VISIBLES,
            expire_le__gt=maintenant,
        ).order_by('-expire_le').first()
        en_attente = Boost.objects.filter(
            logement=logement, statut=Boost.Statut.EN_ATTENTE,
            expire_le__gt=maintenant,
        ).order_by('-created_at').first()
        dernier = Boost.objects.filter(logement=logement).order_by('-created_at').first()
        return Response({
            'prix': Boost.PRIX_DT,
            'duree_jours': Boost.DUREE_JOURS,
            'devise': 'DT',
            'numero_paiement': getattr(settings, 'HOMEY_PAIEMENT_NUMERO', ''),
            'methodes': Boost.Methode.choices,
            'boost_actif': bool(actif),
            'expire_le': actif.expire_le if actif else None,
            'demande_en_attente': (
                BoostSerializer(en_attente).data if en_attente else None
            ),
            'dernier_boost': BoostSerializer(dernier).data if dernier else None,
        })

    def post(self, request, logement_id):
        logement = self._logement(request, logement_id)
        if logement.statut != Logement.Statut.ACTIF:
            return Response(
                {'detail': 'Seule une annonce publiée peut être mise en avant.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        maintenant = timezone.now()
        if Boost.objects.filter(
            logement=logement, statut=Boost.Statut.EN_ATTENTE,
            expire_le__gt=maintenant,
        ).exists():
            return Response(
                {'detail': 'Un paiement est déjà en attente de vérification pour cette annonce.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        actif = Boost.objects.filter(
            logement=logement, statut__in=Boost.STATUTS_VISIBLES,
            expire_le__gt=maintenant,
        ).order_by('-expire_le').first()
        if actif:
            fin = timezone.localtime(actif.expire_le).strftime('%d/%m/%Y')
            return Response(
                {'detail': f'Cette annonce est déjà mise en avant jusqu au {fin}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        methode = str(request.data.get('methode', '')).strip().lower()
        if methode not in Boost.Methode.values:
            return Response(
                {'detail': 'Choisissez un moyen de paiement : D17, Flouci ou virement.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        reference = str(request.data.get('reference_paiement', '')).strip()
        if len(reference) < 4:
            return Response(
                {'reference_paiement': 'Saisissez la référence de la transaction (4 caractères minimum).'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # La mise en avant démarre tout de suite ; l'admin vérifie ensuite.
        boost = Boost.objects.create(
            logement=logement,
            proprietaire=request.user,
            montant=Boost.PRIX_DT,
            duree_jours=Boost.DUREE_JOURS,
            methode=methode,
            reference_paiement=reference[:60],
            expire_le=maintenant + timedelta(days=Boost.DUREE_JOURS),
        )
        # L'administrateur reçoit la demande dans sa file de vérification.
        from messaging.models import Notification
        for admin in request.user.__class__.objects.filter(role='admin'):
            Notification.objects.create(
                user=admin, type=Notification.Type.ANNONCE,
                titre='Paiement de boost à vérifier',
                corps=(
                    f'{logement.titre} — {boost.montant} DT '
                    f'({boost.get_methode_display()}, réf. {boost.reference_paiement})'
                ),
                lien='/admin/boosts',
            )
        return Response(BoostSerializer(boost).data, status=status.HTTP_201_CREATED)


class PhotoViewSet(viewsets.ModelViewSet):
    """Upload/suppression des photos d'un logement (US2.2)."""

    serializer_class = PhotoSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Photo.objects.filter(logement__proprietaire=self.request.user)

    def perform_create(self, serializer):
        logement_id = self.request.data.get('logement')
        logement = Logement.objects.filter(pk=logement_id).first()
        if not logement or logement.proprietaire != self.request.user:
            raise PermissionDenied('Ce logement ne vous appartient pas.')
        serializer.save(logement=logement)
