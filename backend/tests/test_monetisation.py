"""Monétisation — boost payant d'une annonce (20 DT / 7 jours)."""
from datetime import timedelta

import pytest
from django.utils import timezone

from listings.models import Boost, Logement

pytestmark = pytest.mark.django_db


def _proprio(django_user_model, username='boost_prop'):
    return django_user_model.objects.create_user(
        username=username, password='x', email=f'{username}@tn.tn',
        role='proprietaire', first_name='Nadia', last_name='Gharbi',
    )


def _admin(django_user_model):
    return django_user_model.objects.create_user(
        username='boost_admin', password='x', email='boost_admin@tn.tn',
        role='admin', first_name='Sofia',
    )


def _annonce(proprio, **kwargs):
    base = dict(
        proprietaire=proprio, type='appartement', titre='App boost',
        ville='Ariana', surface=70, chambres=2, sdb=1, prix=800,
        statut=Logement.Statut.ACTIF,
    )
    base.update(kwargs)
    return Logement.objects.create(**base)


def _demander(client, logement, methode='d17', reference='TX-2026-0001'):
    return client.post(f'/api/v1/logements/{logement.id}/boost/', {
        'methode': methode, 'reference_paiement': reference,
    }, format='json')


def test_boost_infos_et_demande_de_paiement(client, django_user_model):
    """Le propriétaire voit le prix (20 DT / 7 jours) et déclare son paiement."""
    proprio = _proprio(django_user_model)
    logement = _annonce(proprio)
    client.force_authenticate(user=proprio)

    infos = client.get(f'/api/v1/logements/{logement.id}/boost/')
    assert infos.status_code == 200
    data = infos.json()
    assert data['prix'] == 20 and data['duree_jours'] == 7
    assert data['boost_actif'] is False
    assert [m[0] for m in data['methodes']] == ['d17', 'flouci', 'virement']

    reponse = _demander(client, logement)
    assert reponse.status_code == 201, reponse.content
    boost = Boost.objects.get(logement=logement)
    assert boost.statut == Boost.Statut.EN_ATTENTE
    assert boost.montant == 20 and boost.duree_jours == 7
    assert boost.reference_paiement == 'TX-2026-0001'

    # Dès la déclaration de paiement, l'annonce est mise en avant ; l'admin vérifie ensuite.
    detail = client.get(f'/api/v1/logements/{logement.id}/').json()
    assert detail['boost_actif'] is True
    assert detail['boost_expire_le'] is not None

    # Une deuxième demande pendant la vérification est refusée.
    encore = _demander(client, logement, reference='TX-2026-0002')
    assert encore.status_code == 400


def test_boost_reserve_au_proprietaire_et_aux_annonces_publiees(client, django_user_model):
    """Un autre propriétaire (403), un brouillon (400), une référence vide (400)."""
    proprio = _proprio(django_user_model)
    autre = _proprio(django_user_model, 'boost_autre')
    logement = _annonce(proprio)

    client.force_authenticate(user=None)
    assert client.get(f'/api/v1/logements/{logement.id}/boost/').status_code == 401

    client.force_authenticate(user=autre)
    assert _demander(client, logement).status_code == 403

    brouillon = _annonce(proprio, titre='App brouillon', statut=Logement.Statut.BROUILLON)
    client.force_authenticate(user=proprio)
    assert _demander(client, brouillon).status_code == 400
    assert _demander(client, logement, methode='bitcoin').status_code == 400
    assert _demander(client, logement, reference='ab').status_code == 400
    assert not Boost.objects.exists()


def test_admin_valide_le_boost_et_annonce_passe_en_tete(client, django_user_model):
    """Validation admin → boost actif 7 jours, annonce en tête, revenu +20 DT."""
    from messaging.models import Notification

    proprio = _proprio(django_user_model)
    admin = _admin(django_user_model)
    ancienne = _annonce(proprio, titre='App boostée (ancienne)')
    recente = _annonce(proprio, titre='App normale (récente)')
    client.force_authenticate(user=proprio)
    assert _demander(client, ancienne).status_code == 201
    boost = Boost.objects.get(logement=ancienne)

    # Même avant la validation admin, l'annonce est déjà en tête et « Featured ».
    client.force_authenticate(user=None)
    liste_avant = client.get('/api/v1/logements/', {'ville': 'Ariana'}).json()['results']
    assert liste_avant[0]['id'] == ancienne.id
    assert liste_avant[0]['boost_actif'] is True

    client.force_authenticate(user=admin)
    r = client.post(f'/api/v1/admin/boosts/{boost.id}/decision/', {'action': 'valider'},
                    format='json')
    assert r.status_code == 200, r.content
    boost.refresh_from_db()
    assert boost.statut == Boost.Statut.PAYE
    assert boost.actif is True
    assert boost.expire_le is not None
    delta = boost.expire_le - timezone.now()
    assert timedelta(days=6, hours=23) < delta <= timedelta(days=7, minutes=1)

    # Le propriétaire est notifié.
    assert Notification.objects.filter(
        user=proprio, titre='Boost activé'
    ).exists()

    # L'ancienne annonce passe devant la plus récente dans la liste publique.
    client.force_authenticate(user=None)
    liste = client.get('/api/v1/logements/', {'ville': 'Ariana'}).json()['results']
    assert liste[0]['id'] == ancienne.id
    assert liste[0]['boost_actif'] is True
    assert liste[0]['boost_expire_le'] is not None
    assert liste[1]['id'] == recente.id
    assert liste[1]['boost_actif'] is False

    # Même ordre dans la recherche en langage naturel.
    naturel = client.get('/api/v1/search-natural/', {
        'q': 'appartement à Ariana moins de 1500 DT',
    }).json()['resultats']
    assert naturel[0]['id'] == ancienne.id

    # Recettes de l'admin : 20 DT encaissés, 1 boost actif.
    client.force_authenticate(user=admin)
    stats = client.get('/api/v1/admin/boosts/').json()
    assert stats['stats'] == {'revenus': 20, 'actifs': 1, 'en_attente': 0}

    # Une annonce déjà boostée ne peut plus être boostée à nouveau.
    client.force_authenticate(user=proprio)
    assert _demander(client, ancienne, reference='TX-AUTRE').status_code == 400


def test_boost_expire_redevient_normal_et_redemandable(client, django_user_model):
    """Boost expiré → plus en tête, plus de badge, nouvelle demande possible."""
    proprio = _proprio(django_user_model)
    ancienne = _annonce(proprio, titre='App boost expiré')
    recente = _annonce(proprio, titre='App normale')
    passe = timezone.now() - timedelta(days=1)
    Boost.objects.create(
        logement=ancienne, proprietaire=proprio, methode=Boost.Methode.D17,
        reference_paiement='TX-OLD', statut=Boost.Statut.PAYE,
        paye_le=passe - timedelta(days=7), expire_le=passe,
    )

    liste = client.get('/api/v1/logements/', {'ville': 'Ariana'}).json()['results']
    assert liste[0]['id'] == recente.id
    assert [l['id'] for l in liste if l['boost_actif']] == []

    client.force_authenticate(user=proprio)
    assert _demander(client, ancienne, reference='TX-NEW').status_code == 201


def test_decision_admin_droits_refus_et_double_boost(client, django_user_model):
    """Seul l'admin décide ; refuser notifie ; deux boosts actifs simultanés refusés."""
    from messaging.models import Notification

    proprio = _proprio(django_user_model)
    admin = _admin(django_user_model)
    a = _annonce(proprio, titre='App A')
    b = _annonce(proprio, titre='App B')
    client.force_authenticate(user=proprio)
    _demander(client, a, reference='TX-A')
    _demander(client, b, reference='TX-B')
    boost_a = Boost.objects.get(logement=a)
    boost_b = Boost.objects.get(logement=b)

    # Un propriétaire ne peut pas valider lui-même son paiement.
    assert client.post(f'/api/v1/admin/boosts/{boost_a.id}/decision/',
                       {'action': 'valider'}, format='json').status_code == 403

    client.force_authenticate(user=admin)
    # Refus → statut refusé + notification, le boost n'est pas actif.
    r = client.post(f'/api/v1/admin/boosts/{boost_b.id}/decision/', {'action': 'refuser'},
                    format='json')
    assert r.status_code == 200
    boost_b.refresh_from_db()
    assert boost_b.statut == Boost.Statut.REFUSE and boost_b.actif is False
    assert Notification.objects.filter(user=proprio, titre='Paiement de boost non validé').exists()
    # Une demande déjà traitée ne peut pas être rejouée.
    assert client.post(f'/api/v1/admin/boosts/{boost_b.id}/decision/', {'action': 'valider'},
                       format='json').status_code == 400
    assert client.post(f'/api/v1/admin/boosts/{boost_a.id}/decision/', {'action': 'autre'},
                       format='json').status_code == 400

    # Un boost actif existant (créé en base) empêche d'en activer un second.
    Boost.objects.create(
        logement=a, proprietaire=proprio, methode=Boost.Methode.D17,
        reference_paiement='TX-ACTIF', statut=Boost.Statut.PAYE,
        paye_le=timezone.now(), expire_le=timezone.now() + timedelta(days=7),
    )
    r = client.post(f'/api/v1/admin/boosts/{boost_a.id}/decision/', {'action': 'valider'},
                    format='json')
    assert r.status_code == 400
    boost_a.refresh_from_db()
    assert boost_a.statut == Boost.Statut.EN_ATTENTE


def test_boost_refuse_retire_l_annonce_de_la_mise_en_avant(client, django_user_model):
    """Paiement déclaré → en tête ; l'admin refuse → l'annonce redevient normale."""
    proprio = _proprio(django_user_model)
    admin = _admin(django_user_model)
    ancienne = _annonce(proprio, titre='App boost refusé')
    recente = _annonce(proprio, titre='App normale')
    client.force_authenticate(user=proprio)
    assert _demander(client, ancienne).status_code == 201
    boost = Boost.objects.get(logement=ancienne)

    client.force_authenticate(user=None)
    liste = client.get('/api/v1/logements/', {'ville': 'Ariana'}).json()['results']
    assert liste[0]['id'] == ancienne.id and liste[0]['boost_actif'] is True

    client.force_authenticate(user=admin)
    r = client.post(f'/api/v1/admin/boosts/{boost.id}/decision/', {'action': 'refuser'},
                    format='json')
    assert r.status_code == 200

    client.force_authenticate(user=None)
    liste = client.get('/api/v1/logements/', {'ville': 'Ariana'}).json()['results']
    assert liste[0]['id'] == recente.id
    assert all(l['boost_actif'] is False for l in liste)


def test_recettes_admin_somme_des_boosts_payes(client, django_user_model):
    """Deux boosts validés → 40 DT de revenus et 2 boosts actifs."""
    proprio = _proprio(django_user_model)
    admin = _admin(django_user_model)
    for i in range(2):
        logement = _annonce(proprio, titre=f'App {i}')
        client.force_authenticate(user=proprio)
        assert _demander(client, logement, reference=f'TX-{i}').status_code == 201
    client.force_authenticate(user=admin)
    for boost in Boost.objects.all():
        r = client.post(f'/api/v1/admin/boosts/{boost.id}/decision/', {'action': 'valider'},
                        format='json')
        assert r.status_code == 200, r.content
    stats = client.get('/api/v1/admin/boosts/').json()['stats']
    assert stats == {'revenus': 40, 'actifs': 2, 'en_attente': 0}
    # Un locataire n'accède pas aux recettes.
    locataire = django_user_model.objects.create_user(username='boost_loc', password='x')
    client.force_authenticate(user=locataire)
    assert client.get('/api/v1/admin/boosts/').status_code == 403
