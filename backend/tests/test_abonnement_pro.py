"""Monétisation — abonnement Pro propriétaire (49 DT / 30 jours).

Avantages Pro testés : annonces illimitées (3 en gratuit), statistiques
détaillées, badge Pro, réponses prioritaires aux demandes de visite.
"""
from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import AbonnementPro, ProfilProprietaire
from listings.models import Logement

pytestmark = pytest.mark.django_db


def _proprio(django_user_model, username='pro_prop'):
    return django_user_model.objects.create_user(
        username=username, password='x', email=f'{username}@tn.tn',
        role='proprietaire', first_name='Nadia', last_name='Gharbi',
    )


def _admin(django_user_model):
    return django_user_model.objects.create_user(
        username='pro_admin', password='x', email='pro_admin@tn.tn',
        role='admin', first_name='Sofia',
    )


def _annonce(proprio, titre='App', **kwargs):
    base = dict(
        proprietaire=proprio, type='appartement', titre=titre,
        ville='Ariana', surface=70, chambres=2, sdb=1, prix=800,
        statut=Logement.Statut.ACTIF,
    )
    base.update(kwargs)
    return Logement.objects.create(**base)


def _declarer(client, methode='d17', reference='TX-PRO-0001'):
    return client.post('/api/v1/me/abonnement-pro/', {
        'methode': methode, 'reference_paiement': reference,
    }, format='json')


def _payload_annonce(titre):
    return {
        'type': 'appartement', 'titre': titre, 'ville': 'Ariana',
        'surface': 70, 'chambres': 2, 'sdb': 1, 'prix': 700,
    }


def test_plan_gratuit_limite_a_trois_annonces(client, django_user_model):
    """Plan gratuit : 3 annonces maximum ; la 4e est refusée avec un code clair."""
    proprio = _proprio(django_user_model)
    client.force_authenticate(user=proprio)

    for i in range(3):
        r = client.post('/api/v1/logements/', _payload_annonce(f'App {i}'), format='json')
        assert r.status_code == 201, r.content

    r = client.post('/api/v1/logements/', _payload_annonce('App 3'), format='json')
    assert r.status_code == 400
    data = r.json()
    assert data['code'] == 'limite_annonces_gratuites'
    assert data['limite'] == 3
    assert 'Pro' in data['detail']
    assert Logement.objects.filter(proprietaire=proprio).count() == 3

    # Infos de l'abonnement : prix 49 DT, durée 30 jours, 3 annonces utilisées.
    infos = client.get('/api/v1/me/abonnement-pro/').json()
    assert infos['prix'] == 49 and infos['duree_jours'] == 30
    assert infos['plan'] == 'gratuit' and infos['pro_actif'] is False
    assert infos['limite_gratuite'] == 3 and infos['annonces_utilisees'] == 3


def test_declaration_paiement_pro_active_tout_de_suite(client, django_user_model):
    """Paiement déclaré → plan Pro immédiat 30 jours, annonces illimitées."""
    proprio = _proprio(django_user_model)
    for i in range(3):
        _annonce(proprio, f'App {i}')
    client.force_authenticate(user=proprio)
    assert client.post('/api/v1/logements/', _payload_annonce('App bloquée'),
                       format='json').status_code == 400

    r = _declarer(client)
    assert r.status_code == 201, r.content
    abonnement = AbonnementPro.objects.get(proprietaire=proprio)
    assert abonnement.statut == AbonnementPro.Statut.EN_ATTENTE
    assert abonnement.montant == 49 and abonnement.duree_jours == 30
    delta = abonnement.expire_le - timezone.now()
    assert timedelta(days=29, hours=23) < delta <= timedelta(days=30, minutes=1)

    profil = ProfilProprietaire.objects.get(user=proprio)
    assert profil.plan == ProfilProprietaire.PLAN_PRO and profil.est_pro is True

    # La 4e annonce passe maintenant, et le profil exposé porte le plan Pro.
    r = client.post('/api/v1/logements/', _payload_annonce('App Pro'), format='json')
    assert r.status_code == 201, r.content
    assert client.get('/api/v1/me/').json()['profil_proprietaire']['plan'] == 'pro'

    # Une deuxième demande pendant la vérification est refusée.
    assert _declarer(client, reference='TX-PRO-0002').status_code == 400


def test_declaration_pro_controles_et_droits(client, django_user_model):
    """Locataire (403), méthode invalide (400), référence vide (400)."""
    proprio = _proprio(django_user_model)
    locataire = django_user_model.objects.create_user(username='pro_loc', password='x')

    client.force_authenticate(user=locataire)
    assert client.get('/api/v1/me/abonnement-pro/').status_code == 403
    assert _declarer(client).status_code == 403

    client.force_authenticate(user=proprio)
    assert _declarer(client, methode='bitcoin').status_code == 400
    assert _declarer(client, reference='ab').status_code == 400
    assert not AbonnementPro.objects.exists()
    assert not ProfilProprietaire.objects.filter(
        user=proprio, plan=ProfilProprietaire.PLAN_PRO
    ).exists()


def test_admin_valide_abonnement_pro_et_recettes(client, django_user_model):
    """Validation admin → payé, recette 49 DT, notification, badge Pro public."""
    from messaging.models import Notification

    proprio = _proprio(django_user_model)
    admin = _admin(django_user_model)
    logement = _annonce(proprio, 'App badge Pro')
    client.force_authenticate(user=proprio)
    assert _declarer(client).status_code == 201
    abonnement = AbonnementPro.objects.get(proprietaire=proprio)

    # Un propriétaire ne peut pas valider lui-même son paiement.
    assert client.post(
        f'/api/v1/admin/abonnements-pro/{abonnement.id}/decision/',
        {'action': 'valider'}, format='json',
    ).status_code == 403

    # Badge Pro visible côté public dès la déclaration (owner Pro).
    detail = client.get(f'/api/v1/logements/{logement.id}/').json()
    assert detail['proprietaire_detail']['pro'] is True

    client.force_authenticate(user=admin)
    r = client.post(
        f'/api/v1/admin/abonnements-pro/{abonnement.id}/decision/',
        {'action': 'valider'}, format='json',
    )
    assert r.status_code == 200, r.content
    abonnement.refresh_from_db()
    assert abonnement.statut == AbonnementPro.Statut.PAYE
    assert abonnement.paye_le is not None and abonnement.actif is True
    assert Notification.objects.filter(user=proprio, titre='Abonnement Pro activé').exists()

    stats = client.get('/api/v1/admin/abonnements-pro/').json()
    assert stats['stats'] == {'revenus': 49, 'actifs': 1, 'en_attente': 0}

    # Une demande déjà traitée ne peut pas être rejouée.
    assert client.post(
        f'/api/v1/admin/abonnements-pro/{abonnement.id}/decision/',
        {'action': 'refuser'}, format='json',
    ).status_code == 400


def test_admin_refuse_abonnement_pro_retour_gratuit(client, django_user_model):
    """Refus admin → plan gratuit, avantages coupés, 4e annonce bloquée."""
    from messaging.models import Notification

    proprio = _proprio(django_user_model)
    admin = _admin(django_user_model)
    for i in range(3):
        _annonce(proprio, f'App {i}')
    client.force_authenticate(user=proprio)
    assert _declarer(client).status_code == 201
    abonnement = AbonnementPro.objects.get(proprietaire=proprio)

    client.force_authenticate(user=admin)
    r = client.post(
        f'/api/v1/admin/abonnements-pro/{abonnement.id}/decision/',
        {'action': 'refuser'}, format='json',
    )
    assert r.status_code == 200
    abonnement.refresh_from_db()
    assert abonnement.statut == AbonnementPro.Statut.REFUSE and abonnement.actif is False
    assert ProfilProprietaire.objects.get(user=proprio).est_pro is False
    assert Notification.objects.filter(user=proprio, titre='Paiement Pro non validé').exists()

    client.force_authenticate(user=proprio)
    assert client.post('/api/v1/logements/', _payload_annonce('App 4'),
                       format='json').status_code == 400
    # Après refus, une nouvelle déclaration est possible.
    assert _declarer(client, reference='TX-PRO-NEW').status_code == 201


def test_abonnement_pro_expire_seul(client, django_user_model):
    """À pro_jusqu_a, les avantages s'arrêtent : plan gratuit, 4e annonce bloquée."""
    proprio = _proprio(django_user_model)
    for i in range(3):
        _annonce(proprio, f'App {i}')
    passe = timezone.now() - timedelta(hours=1)
    AbonnementPro.objects.create(
        proprietaire=proprio, methode=AbonnementPro.Methode.D17,
        reference_paiement='TX-OLD', statut=AbonnementPro.Statut.PAYE,
        paye_le=passe - timedelta(days=30), expire_le=passe,
    )
    ProfilProprietaire.objects.create(
        user=proprio, plan=ProfilProprietaire.PLAN_PRO,
        pro_depuis=passe - timedelta(days=30), pro_jusqu_a=passe,
    )

    client.force_authenticate(user=proprio)
    infos = client.get('/api/v1/me/abonnement-pro/').json()
    assert infos['plan'] == 'gratuit' and infos['pro_actif'] is False
    assert client.get('/api/v1/me/statistiques/').status_code == 403
    assert client.post('/api/v1/logements/', _payload_annonce('App 4'),
                       format='json').status_code == 400
    # Un nouvel abonnement est possible.
    assert _declarer(client, reference='TX-RENEW').status_code == 201


def test_statistiques_detaillees_reservees_a_pro(client, django_user_model):
    """Stats réelles par annonce : 403 en gratuit, 200 et compteurs justes en Pro."""
    from core.models import Favori
    from messaging.models import Conversation, DemandeVisite

    proprio = _proprio(django_user_model)
    locataire = django_user_model.objects.create_user(
        username='pro_tenant', password='x', role='locataire', first_name='Amira',
    )
    logement = _annonce(proprio, 'App stats', vues=12)
    Favori.objects.create(user=locataire, logement=logement)
    conv = Conversation.objects.create(type='direct', logement=logement)
    conv.participants.set([proprio, locataire])
    DemandeVisite.objects.create(
        logement=logement, locataire=locataire, proprietaire=proprio, message='Visite ?',
    )

    client.force_authenticate(user=proprio)
    refuse = client.get('/api/v1/me/statistiques/')
    assert refuse.status_code == 403
    assert refuse.json()['code'] == 'pro_requis'

    assert _declarer(client).status_code == 201
    r = client.get('/api/v1/me/statistiques/')
    assert r.status_code == 200, r.content
    data = r.json()
    assert data['total'] == {'annonces': 1, 'vues': 12, 'favoris': 1,
                             'interesses': 1, 'demandes': 1}
    assert data['par_annonce'][0]['titre'] == 'App stats'
    assert data['pro_jusqu_a'] is not None


def test_reponse_prioritaire_des_proprietaires_pro(client, django_user_model):
    """Réponse d'un propriétaire Pro → notification et demande marquées prioritaires."""
    from messaging.models import DemandeVisite, Notification

    pro = _proprio(django_user_model, 'pro_reponse')
    gratuit = _proprio(django_user_model, 'gratuit_reponse')
    locataire = django_user_model.objects.create_user(
        username='pro_visiteur', password='x', role='locataire', first_name='Amira',
    )
    app_pro = _annonce(pro, 'App pro')
    app_gratuit = _annonce(gratuit, 'App gratuite')

    client.force_authenticate(user=pro)
    assert _declarer(client).status_code == 201

    d_pro = DemandeVisite.objects.create(
        logement=app_pro, locataire=locataire, proprietaire=pro, message='Visite ?',
    )
    d_gratuit = DemandeVisite.objects.create(
        logement=app_gratuit, locataire=locataire, proprietaire=gratuit, message='Visite ?',
    )

    client.force_authenticate(user=pro)
    r = client.post(f'/api/v1/demandes-visite/{d_pro.id}/repondre/',
                    {'action': 'accepter'}, format='json')
    assert r.status_code == 200 and r.json()['reponse_prioritaire'] is True
    assert Notification.objects.filter(
        user=locataire, titre__startswith='Réponse prioritaire — '
    ).exists()

    client.force_authenticate(user=gratuit)
    r = client.post(f'/api/v1/demandes-visite/{d_gratuit.id}/repondre/',
                    {'action': 'accepter'}, format='json')
    assert r.status_code == 200 and r.json()['reponse_prioritaire'] is False
    assert not Notification.objects.filter(
        user=locataire, titre__startswith='Réponse prioritaire — ',
        corps__contains='App gratuite',
    ).exists()
