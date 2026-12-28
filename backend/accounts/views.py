from datetime import timedelta
import logging
import secrets
import string

from django.conf import settings
from django.core.mail import send_mail
from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Count, Sum
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.views import TokenRefreshView as BaseTokenRefreshView

from listings.models import Logement

from .models import AbonnementPro, ProfilLocataire, ProfilProprietaire, profil_proprietaire
from .permissions import IsAdmin
from .serializers import (
    AbonnementProSerializer,
    ProfilLocataireSerializer,
    RegisterSerializer,
    UserSerializer,
)


def tokens_for(user):
    refresh = RefreshToken.for_user(user)
    return {
        'access': str(refresh.access_token),
        'refresh': str(refresh),
    }


class RegisterView(generics.CreateAPIView):
    """Création de compte locataire ou propriétaire (US1.1)."""

    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]  # anti-creation de comptes en rafale
    throttle_scope = 'auth'

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        data = {'user': UserSerializer(user).data, **tokens_for(user)}
        return Response(data, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    """Connexion : renvoie les tokens JWT + le profil utilisateur."""

    throttle_classes = [ScopedRateThrottle]  # anti-force brute
    throttle_scope = 'auth'

    def post(self, request, *args, **kwargs):
        data = request.data.copy()
        # L'interface se connecte par email ; SimpleJWT attend un username.
        if not data.get('username') and data.get('email'):
            email = str(data['email']).strip()
            user = get_user_model().objects.filter(email__iexact=email).first()
            data['username'] = user.username if user else email
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        return Response(
            {**serializer.validated_data, 'user': UserSerializer(serializer.user).data}
        )


class TokenRefreshView(BaseTokenRefreshView):
    """Rafraîchissement JWT — un refresh token dont l'utilisateur a été supprimé
    (ex. `seed --reset`) doit renvoyer 401, pas 500 (User.DoesNotExist non
    traduit par DRF) : le client déconnecte alors proprement la session."""

    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except ObjectDoesNotExist:
            return Response({'detail': 'Session expirée ou compte supprimé.'},
                            status=status.HTTP_401_UNAUTHORIZED)


class ForgotPasswordView(APIView):
    """POST /auth/forgot-password/ — envoie un nouveau mot de passe par email.

    Un mot de passe temporaire est généré, enregistré (haché) et envoyé à
    l'adresse du compte. La réponse est identique que le compte existe ou non,
    pour ne pas révéler quelles adresses sont inscrites.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        email = str(request.data.get('email', '')).strip()
        if not email:
            return Response(
                {'detail': 'Saisissez votre adresse email.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Aucun serveur mail configuré (backend console par défaut) : on le dit
        # clairement au lieu de changer le mot de passe sans prévenir personne.
        backend = getattr(settings, 'EMAIL_BACKEND', '')
        if backend.endswith('console.EmailBackend') or (
            backend.endswith('smtp.EmailBackend') and not settings.EMAIL_HOST
        ):
            return Response(
                {'detail': 'L’envoi d’emails n’est pas configuré sur le serveur. '
                           'Définissez HOMEY_EMAIL_HOST, HOMEY_EMAIL_USER et '
                           'HOMEY_EMAIL_PASSWORD (voir .env.example).'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        user = get_user_model().objects.filter(email__iexact=email).first()
        if user is not None:
            alphabet = string.ascii_letters + string.digits
            nouveau = ''.join(secrets.choice(alphabet) for _ in range(10))
            try:
                # On envoie l'email AVANT d'enregistrer le mot de passe : si
                # l'envoi échoue, le compte garde son ancien mot de passe.
                send_mail(
                    'Homey — nouveau mot de passe',
                    (
                        f'Bonjour {user.first_name or user.username},\n\n'
                        'Vous avez demandé à réinitialiser votre mot de passe Homey.\n'
                        f'Votre nouveau mot de passe temporaire est : {nouveau}\n\n'
                        'Connectez-vous avec ce mot de passe, puis changez-le depuis '
                        'votre profil.\n\n'
                        'Si vous n êtes pas à l origine de cette demande, contactez '
                        'l équipe Homey.'
                    ),
                    getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@homey.tn'),
                    [user.email],
                    fail_silently=False,
                )
            except Exception:
                logging.getLogger(__name__).exception(
                    'Échec de l envoi de l email de mot de passe oublié')
                return Response(
                    {'detail': 'L’email n’a pas pu être envoyé. Réessayez plus tard.'},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            user.set_password(nouveau)
            user.save(update_fields=['password'])
        return Response({
            'detail': (
                'Si un compte existe avec cette adresse, un email contenant un '
                'nouveau mot de passe vient d être envoyé.'
            )
        })


class MeView(generics.RetrieveUpdateAPIView):
    """Profil courant (US1.5) — GET /me, PATCH /me."""

    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class PreferencesView(generics.RetrieveUpdateAPIView):
    """Préférences de logement du locataire (US1.6), utilisées par F2/F3."""

    serializer_class = ProfilLocataireSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        user = self.request.user
        profil, _ = ProfilLocataire.objects.get_or_create(user=user)
        return profil


# ---------- Abonnement Pro propriétaire (49 DT / mois) ----------

class AbonnementProView(APIView):
    """GET/POST /me/abonnement-pro/ — abonnement Pro du propriétaire connecté.

    Avantages Pro : annonces illimitées (3 en gratuit), statistiques
    détaillées, badge « Pro » et réponses prioritaires aux demandes.

    Le propriétaire paie 49 DT par D17, Flouci ou virement, puis déclare la
    référence de sa transaction. Dès cette déclaration, `plan` passe à `pro`
    pour 30 jours (même règle que le Boost) ; un administrateur vérifie le
    paiement ensuite. Un seul paiement en attente et un seul abonnement actif
    à la fois.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if not user.is_proprietaire:
            return Response(
                {'detail': 'Seul un propriétaire peut prendre l abonnement Pro.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        profil = profil_proprietaire(user)
        maintenant = timezone.now()
        en_attente = AbonnementPro.objects.filter(
            proprietaire=user, statut=AbonnementPro.Statut.EN_ATTENTE,
            expire_le__gt=maintenant,
        ).order_by('-created_at').first()
        dernier = AbonnementPro.objects.filter(proprietaire=user).order_by('-created_at').first()
        utilisees = Logement.objects.filter(proprietaire=user).exclude(
            statut=Logement.Statut.ARCHIVE
        ).count()
        return Response({
            'prix': AbonnementPro.PRIX_DT,
            'duree_jours': AbonnementPro.DUREE_JOURS,
            'devise': 'DT',
            'numero_paiement': getattr(settings, 'HOMEY_PAIEMENT_NUMERO', ''),
            'methodes': AbonnementPro.Methode.choices,
            'plan': 'pro' if profil.est_pro else 'gratuit',
            'pro_actif': profil.est_pro,
            'pro_depuis': profil.pro_depuis if profil.est_pro else None,
            'pro_jusqu_a': profil.pro_jusqu_a if profil.est_pro else None,
            'limite_gratuite': ProfilProprietaire.MAX_ANNONCES_GRATUIT,
            'annonces_utilisees': utilisees,
            'demande_en_attente': (
                AbonnementProSerializer(en_attente).data if en_attente else None
            ),
            'dernier_abonnement': (
                AbonnementProSerializer(dernier).data if dernier else None
            ),
        })

    def post(self, request):
        user = request.user
        if not user.is_proprietaire:
            return Response(
                {'detail': 'Seul un propriétaire peut prendre l abonnement Pro.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        profil = profil_proprietaire(user)
        maintenant = timezone.now()
        if AbonnementPro.objects.filter(
            proprietaire=user, statut=AbonnementPro.Statut.EN_ATTENTE,
            expire_le__gt=maintenant,
        ).exists():
            return Response(
                {'detail': 'Un paiement Pro est déjà en attente de vérification.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        actif = AbonnementPro.objects.filter(
            proprietaire=user, statut__in=AbonnementPro.STATUTS_VISIBLES,
            expire_le__gt=maintenant,
        ).order_by('-expire_le').first()
        if actif:
            fin = timezone.localtime(actif.expire_le).strftime('%d/%m/%Y')
            return Response(
                {'detail': f'Votre abonnement Pro est déjà actif jusqu au {fin}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        methode = str(request.data.get('methode', '')).strip().lower()
        if methode not in AbonnementPro.Methode.values:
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
        # Les avantages Pro démarrent tout de suite ; l'admin vérifie ensuite.
        expire_le = maintenant + timedelta(days=AbonnementPro.DUREE_JOURS)
        abonnement = AbonnementPro.objects.create(
            proprietaire=user,
            montant=AbonnementPro.PRIX_DT,
            duree_jours=AbonnementPro.DUREE_JOURS,
            methode=methode,
            reference_paiement=reference[:60],
            expire_le=expire_le,
        )
        profil.activer_pro(expire_le)
        from messaging.models import Notification
        for admin in get_user_model().objects.filter(role='admin'):
            Notification.objects.create(
                user=admin, type=Notification.Type.ANNONCE,
                titre='Paiement Pro à vérifier',
                corps=(
                    f'{user.first_name} {user.last_name}'.strip() or user.username
                ) + (
                    f' — {abonnement.montant} DT '
                    f'({abonnement.get_methode_display()}, réf. {abonnement.reference_paiement})'
                ),
                lien='/admin/pro',
            )
        return Response(AbonnementProSerializer(abonnement).data,
                        status=status.HTTP_201_CREATED)


class OwnerStatsView(APIView):
    """GET /me/statistiques/ — statistiques détaillées, avantage du plan Pro.

    Par annonce : vues, favoris, conversations ouvertes et demandes de visite.
    Réservé aux propriétaires dont l'abonnement Pro est actif (403 sinon),
    avec un code `pro_requis` pour que l'interface propose la mise à niveau.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        if not user.is_proprietaire:
            return Response(
                {'detail': 'Réservé aux propriétaires.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        profil = profil_proprietaire(user)
        if not profil.est_pro:
            return Response(
                {
                    'detail': 'Les statistiques détaillées sont réservées aux propriétaires Pro.',
                    'code': 'pro_requis',
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        logements = (
            Logement.objects.filter(proprietaire=user)
            .annotate(
                favoris=Count('favorises_par', distinct=True),
                interesses=Count('conversations', distinct=True),
                demandes=Count('demandes_visite', distinct=True),
            )
            .order_by('-vues')
        )
        par_annonce = [
            {
                'id': l.id,
                'titre': l.titre,
                'ville': l.ville,
                'statut': l.statut,
                'prix': l.prix,
                'vues': l.vues,
                'favoris': l.favoris,
                'interesses': l.interesses,
                'demandes': l.demandes,
            }
            for l in logements
        ]
        return Response({
            'total': {
                'annonces': len(par_annonce),
                'vues': sum(a['vues'] for a in par_annonce),
                'favoris': sum(a['favoris'] for a in par_annonce),
                'interesses': sum(a['interesses'] for a in par_annonce),
                'demandes': sum(a['demandes'] for a in par_annonce),
            },
            'par_annonce': par_annonce,
            'pro_jusqu_a': profil.pro_jusqu_a,
        })


class AdminAbonnementsProView(APIView):
    """GET /admin/abonnements-pro/?statut= — paiements Pro et recettes (49 DT/mois)."""

    permission_classes = [IsAdmin]

    def get(self, request):
        abonnements = AbonnementPro.objects.select_related('proprietaire')
        statut = request.query_params.get('statut')
        if statut:
            abonnements = abonnements.filter(statut=statut)
        maintenant = timezone.now()
        payes = AbonnementPro.objects.filter(statut=AbonnementPro.Statut.PAYE)
        return Response({
            'abonnements': AbonnementProSerializer(abonnements, many=True).data,
            'stats': {
                'revenus': payes.aggregate(total=Sum('montant'))['total'] or 0,
                'actifs': AbonnementPro.objects.filter(
                    statut__in=AbonnementPro.STATUTS_VISIBLES,
                    expire_le__gt=maintenant,
                ).count(),
                'en_attente': AbonnementPro.objects.filter(
                    statut=AbonnementPro.Statut.EN_ATTENTE,
                    expire_le__gt=maintenant,
                ).count(),
            },
        })


class AdminAbonnementProDecisionView(APIView):
    """POST /admin/abonnements-pro/{id}/decision/ — valider ou refuser un paiement Pro.

    Même règle que le Boost : les avantages Pro courent dès la déclaration
    (`expire_le = created_at + 30 jours`). Valider confirme l'encaissement
    (le plan reste Pro jusqu'à `expire_le`) ; refuser repasse le profil en
    gratuit. Le propriétaire est prévenu par notification.
    """

    permission_classes = [IsAdmin]

    def post(self, request, abonnement_id):
        abonnement = AbonnementPro.objects.select_related('proprietaire').filter(
            pk=abonnement_id
        ).first()
        if not abonnement:
            return Response(
                {'detail': 'Demande d abonnement Pro introuvable.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        action = request.data.get('action')
        if action not in ('valider', 'refuser'):
            return Response(
                {'detail': "Action invalide ('valider' ou 'refuser')."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if abonnement.statut != AbonnementPro.Statut.EN_ATTENTE:
            return Response(
                {'detail': 'Cette demande a déjà été traitée.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from messaging.models import Notification
        profil = profil_proprietaire(abonnement.proprietaire)
        if action == 'refuser':
            abonnement.statut = AbonnementPro.Statut.REFUSE
            abonnement.save(update_fields=['statut'])
            # Le paiement n'est pas retrouvé : les avantages Pro s'arrêtent.
            profil.repasser_gratuit()
            Notification.objects.create(
                user=abonnement.proprietaire, type=Notification.Type.ANNONCE,
                titre='Paiement Pro non validé',
                corps=(
                    "Le paiement de l'abonnement Pro n'a pas été retrouvé "
                    f'(réf. {abonnement.reference_paiement}). Votre compte est repassé '
                    f'au plan gratuit ({ProfilProprietaire.MAX_ANNONCES_GRATUIT} annonces).'
                ),
                lien='/owner/pro',
            )
            return Response(AbonnementProSerializer(abonnement).data)

        maintenant = timezone.now()
        deja_actif = AbonnementPro.objects.filter(
            proprietaire=abonnement.proprietaire,
            statut__in=AbonnementPro.STATUTS_VISIBLES,
            expire_le__gt=maintenant,
        ).exclude(pk=abonnement.pk).order_by('-expire_le').first()
        if deja_actif:
            fin = timezone.localtime(deja_actif.expire_le).strftime('%d/%m/%Y')
            return Response(
                {'detail': f'Un abonnement Pro est déjà actif sur ce compte jusqu au {fin}.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        abonnement.statut = AbonnementPro.Statut.PAYE
        abonnement.paye_le = maintenant
        if not abonnement.expire_le:
            abonnement.expire_le = abonnement.created_at + timedelta(
                days=abonnement.duree_jours
            )
        abonnement.save(update_fields=['statut', 'paye_le', 'expire_le'])
        profil.activer_pro(abonnement.expire_le)
        fin = timezone.localtime(abonnement.expire_le).strftime('%d/%m/%Y')
        Notification.objects.create(
            user=abonnement.proprietaire, type=Notification.Type.ANNONCE,
            titre='Abonnement Pro activé',
            corps=f'Paiement vérifié. Votre plan Pro est actif jusqu au {fin}.',
            lien='/owner/pro',
        )
        return Response(AbonnementProSerializer(abonnement).data)
