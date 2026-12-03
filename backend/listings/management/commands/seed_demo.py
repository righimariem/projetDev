"""Données de démonstration complètes, persistées en base.

Crée les comptes de la démo (mot de passe `homey2026`), les annonces avec
photos, les conversations, les demandes de visite, les notifications, les
alertes IA et les profils de colocation. Idempotent : les comptes
`@example.com` et leurs données sont recréés à chaque exécution.
"""
import shutil
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import CustomUser, ProfilLocataire, ProfilProprietaire
from ai.models import AnomalyFlag
from ai.views import _lancer_analyse
from core.models import Favori
from listings.models import Equipement, Logement, Photo
from matching.models import PropositionMatching
from messaging.models import Conversation, DemandeVisite, Message, Notification

PASSWORD = 'homey2026'
PHOTO_SRC = Path(settings.BASE_DIR).parent / 'frontend' / 'public' / 'photos'
MEDIA_SEED = Path(settings.MEDIA_ROOT) / 'logements' / 'seed'

USERS = [
    ('amira', 'Amira', 'Khelifi', 'amira.khelifi@example.com', 'locataire', 'Ariana',
     "Master's student in data science, looking for a calm place with good light and a short commute to the metro.",
     'avatar-amira.jpg', True),
    ('youssef', 'Youssef', 'Ben Ali', 'youssef.benali@example.com', 'proprietaire', 'Ariana',
     'Owner of a small set of well-kept flats in Ariana and La Marsa. I answer requests within the hour.',
     'avatar-youssef.jpg', True),
    ('sofia', 'Sofia', 'Naceur', 'sofia.naceur@example.com', 'admin', 'Tunis',
     'Trust & safety lead at Homey. I review listings and AI alerts before anything is published.',
     'avatar-sofia.jpg', True),
    ('sarah', 'Sarah', 'Ben Romdhane', 'sarah.benromdhane@example.com', 'locataire', 'Ariana',
     'Primary school teacher, calm and tidy. Looking to share a bright flat in Menzah.',
     'avatar-sarah.jpg', True),
    ('hatem', 'Hatem', 'Belhaj', 'hatem.belhaj@example.com', 'proprietaire', 'Ariana',
     'Landlord in Menzah 6. I rent flats I would live in myself.',
     'avatar-hatem.jpg', True),
    ('ines', 'Ines', 'Mansour', 'ines.mansour@example.com', 'proprietaire', 'Tunis',
     'Family-owned apartments in Tunis Centre and La Marsa.',
     'avatar-ines.jpg', True),
    ('karim', 'Karim', 'Jaziri', 'karim.jaziri@example.com', 'proprietaire', 'Ben Arous',
     'I rent modern flats in Ben Arous, close to the train station.',
     'avatar-karim.jpg', False),
    ('salma', 'Salma', 'Bouaziz', 'salma.bouaziz@example.com', 'proprietaire', 'Manouba',
     'I manage a few family properties around Manouba and Menzah.',
     'avatar-salma.jpg', True),
    ('rania', 'Rania', 'Mejri', 'rania.mejri@example.com', 'locataire', 'Tunis',
     'Junior accountant, Tunis Centre. Organised, quiet and out early for work.',
     'avatar-rania.jpg', True),
    ('yosra', 'Yosra', 'Chaabane', 'yosra.chaabane@example.com', 'locataire', 'Tunis',
     'Pharmacy student in Monastir, looking for a calm flat close to the metro.',
     'avatar-yosra.jpg', False),
    ('amine', 'Amine', 'Trabelsi', 'amine.trabelsi@example.com', 'locataire', 'Ariana',
     'Software engineer at a startup in Lac 2. Early bird, tidy, non-smoker.',
     'avatar-amine.jpg', True),
    ('nour', 'Nour', 'Sassi', 'nour.sassi@example.com', 'locataire', 'La Marsa',
     'Graphic designer, freelance. I like plants, natural light and a quiet building.',
     'avatar-nour.jpg', True),
]

AMENITIES = {
    'base': ['Air conditioning', 'Elevator', 'Balcony', 'Fiber internet',
             'Equipped kitchen', 'Security'],
    'house': ['Garden', 'Parking', 'Air conditioning', 'Fiber internet',
              'Equipped kitchen', 'Security'],
    'room': ['Furnished room', 'Fiber internet', 'Shared kitchen',
             'Washing machine', 'Balcony'],
}

# (slug, titre, type, chambres, ville, quartier, prix, surface, meuble, metro,
#  calme, owner, statut, photos, description, amenities, dispo, reference, note, avis, vues)
LISTINGS = [
    ('sunlit-ariana', 'Sunlit S+1 near Ariana Centre', 'appartement', 1, 'Ariana',
     'Ariana Centre', 680, 62, True, True, True, 'youssef', 'actif',
     ['living-2.jpg', 'living-5.jpg', 'room-2.jpg'],
     "A calm, light-filled apartment a short walk from Ariana’s main avenue. The living room opens onto a small balcony with room for a coffee table, and the bedroom stays quiet through the afternoon. Parquet floors, fitted storage and a fully equipped kitchen make it easy to settle in from the first week.\n\nThe building is quiet and well maintained, with a caretaker during the week. Bills are separate and typically come to around 90 DT per month depending on the season. The owner asks for one month’s rent as a deposit and a simple 12-month lease.",
     'base', '2026-12-01', 'ARI-01', 4.8, 24, 1248),
    ('quiet-menzah', 'Quiet S+2 in Menzah 6', 'appartement', 2, 'Ariana', 'Menzah 6',
     850, 88, False, False, True, 'youssef', 'actif',
     ['living-1.jpg', 'kitchen-1.jpg', 'room-1.jpg'],
     "Two bright bedrooms, a wide living room and a separate kitchen in a well-kept building in Menzah 6. The flat faces a residential street, so mornings are quiet and the balcony gets sun until late afternoon.\n\nUnfurnished, with fitted wardrobes and a storage room. Ideal for a couple or two friends sharing. Parking is available in the building and the airport is fifteen minutes away by car.",
     'base', '2026-11-20', 'MEN-06', 4.6, 18, 862),
    ('classic-tunis', 'Classic apartment in Tunis Centre', 'appartement', 1, 'Tunis',
     'Bab Bhar', 640, 70, False, True, False, 'ines', 'actif',
     ['living-3.jpg', 'room-3.jpg', 'kitchen-2.jpg'],
     "A classic Tunis Centre flat with high ceilings, long windows and the metro two streets away. The building dates from the 1950s and has been gradually renovated: new wiring, a modern bathroom and a repainted kitchen.\n\nIt is a lively neighbourhood, with the market, cafés and the medina within walking distance. Best suited to someone who wants to live in the middle of the city rather than a quiet suburb.",
     'base', '2026-12-15', 'TUN-04', 4.5, 11, 640),
    ('bardo-room', 'Furnished room in a shared flat, Bardo', 'chambre', 1, 'Tunis',
     'Bardo', 380, 24, True, True, True, 'hatem', 'actif',
     ['room-4.jpg', 'living-4.jpg'],
     "A furnished room in a three-person shared flat, five minutes from Bardo metro. The room has a double bed, a desk and a wardrobe; the shared kitchen and living room are fully equipped.\n\nUtilities and internet are included in the rent. The two current flatmates are a nurse and a PhD student, both quiet and away most of the day.",
     'room', '2026-11-10', 'BAR-08', 4.4, 9, 512),
    ('draft-marsa', 'Sunny room in La Marsa', 'chambre', 1, 'La Marsa', 'Marsa Plage',
     480, 20, True, True, True, 'youssef', 'brouillon', ['room-4.jpg'],
     'A sunny furnished room in a shared flat near Marsa Plage. Utilities included.',
     'room', '2026-12-01', 'MAR-18', 0, 0, 3),
    ('modern-benarous', 'Modern S+1 in Ben Arous', 'appartement', 1, 'Ben Arous',
     'Nouvelle Médina', 590, 58, True, True, True, 'youssef', 'en_attente',
     ['kitchen-1.jpg', 'living-6.jpg'],
     "Newly finished one-bedroom flat in a modern building in Nouvelle Médina. Bright living room, fitted kitchen, elevator and a small balcony. Close to the train station and the main road into Tunis.",
     'base', '2026-12-01', 'BEN-11', 4.3, 4, 96),
    ('studio-manouba', 'Furnished studio near Manouba station', 'studio', 1, 'Manouba',
     'Denden', 420, 30, True, True, False, 'salma', 'refuse', ['room-3.jpg'],
     "Fully furnished studio, five minutes from the station. Water and electricity included. Ideal for one person.",
     ['Furnished', 'Water included', 'Electricity included'], '2026-11-15', 'MAN-02', 3.8, 2, 45),
    ('villa-marsa', 'Family villa with garden in La Marsa', 'maison', 3, 'La Marsa',
     'La Marsa Plage', 1450, 180, False, True, True, 'ines', 'actif',
     ['house-2.jpg', 'house-3.jpg', 'living-7.jpg', 'kitchen-2.jpg'],
     "A family villa two streets from the beach, with a mature garden, a shaded terrace and three bedrooms upstairs. The living room opens fully onto the garden, which is quiet all day.\n\nLong lease preferred, one month deposit. Garden maintenance is included; water and electricity are separate.",
     'house', '2027-01-05', 'MAR-12', 4.9, 16, 921),
    ('menzah9-flat', 'Two-bedroom flat, Menzah 9', 'appartement', 2, 'Tunis', 'Menzah 9',
     920, 92, False, False, True, 'salma', 'en_attente', ['living-5.jpg', 'room-2.jpg'],
     "Two-bedroom flat with a large living room in Menzah 9. The title says S+1 but the flat actually has two bedrooms, one of which can be used as an office. Close to shops and schools.",
     ['Parking', 'Balcony', 'Fiber internet'], '2026-12-10', 'MEN-09', 4.2, 5, 74),
    ('lac-room', 'Room in a bright shared flat, Lac 2', 'chambre', 1, 'Tunis',
     'Les Berges du Lac 2', 450, 22, True, False, True, 'hatem', 'actif',
     ['room-1.jpg', 'living-6.jpg'],
     "A furnished room in a modern shared flat in Lac 2, with a large shared living room and a balcony. Utilities included. The current flatmate works in tech and is out during the day.",
     'room', '2026-12-01', 'LAC-03', 4.6, 7, 388),
    ('sidibou-studio', 'Cosy studio in Sidi Bou Said', 'studio', 1, 'Sidi Bou Said',
     'Village', 520, 34, True, True, True, 'ines', 'actif', ['living-4.jpg'],
     "A small studio in the village, with white walls, a comfortable bed and a terrace corner. Best for one person who wants to live near the sea and the TGM.",
     ['Furnished', 'Terrace', 'Fiber internet', 'Air conditioning'], '2026-11-25',
     'SBS-05', 4.7, 6, 447),
    ('ennasr-flat', 'Spacious S+3 in Ennasr', 'appartement', 3, 'Ariana', 'Ennasr 2',
     1100, 120, False, False, False, 'youssef', 'actif',
     ['living-7.jpg', 'kitchen-1.jpg'],
     "A large family flat in Ennasr 2, with three bedrooms, two bathrooms and a wide balcony. Shops, schools and the bus are right outside; the centre of Tunis is fifteen minutes away.",
     'base', '2026-12-20', 'ENN-07', 4.4, 8, 733),
    ('gammarth-house', 'Contemporary house with pool, Gammarth', 'maison', 4, 'Gammarth',
     'Gammarth Supérieur', 2200, 240, True, False, True, 'karim', 'actif',
     ['house-1.jpg', 'house-4.jpg', 'living-2.jpg'],
     "A contemporary house with a pool, a large garden and four bedrooms, five minutes from the beach. Fully furnished and available for a long lease.",
     'house', '2026-12-01', 'GAM-01', 4.9, 21, 1104),
    ('menzah6-room', 'Room in a shared flat, Menzah 6', 'chambre', 1, 'Ariana',
     'Menzah 6', 430, 18, True, True, True, 'youssef', 'actif', ['room-2.jpg', 'living-1.jpg'],
     "A furnished room in a two-bedroom shared flat in Menzah 6. Shared kitchen and living room, quiet building, metro eight minutes away. Bills included.",
     'room', '2026-12-05', 'MEN-14', 4.5, 5, 210),
]

ROOMMATES = {
    'amira': dict(age=24, profession='Data science student', budget=700, layout=1,
                  lifestyle=['Early bird', 'Tidy', 'Quiet evenings'], smoking=False,
                  pets=False, clean=4, noise=2, hours='soir', visitors='occasionnel',
                  habits='calme, études, cuisine'),
    'sarah': dict(age=28, profession='Primary school teacher', budget=750, layout=2,
                  lifestyle=['Early bird', 'Tidy', 'Social'], smoking=False,
                  pets=False, clean=4, noise=3, hours='matin', visitors='occasionnel',
                  habits='cuisine, sport, lecture'),
    'rania': dict(age=26, profession='Junior accountant', budget=620, layout=1,
                  lifestyle=['Early bird', 'Tidy', 'Quiet evenings'], smoking=False,
                  pets=False, clean=5, noise=2, hours='matin', visitors='rare',
                  habits='calme, cuisine, sport'),
    'yosra': dict(age=22, profession='Pharmacy student', budget=500, layout=1,
                  lifestyle=['Night owl', 'Relaxed', 'Cat owner'], smoking=False,
                  pets=True, clean=3, noise=2, hours='nuit', visitors='rare',
                  habits='études, musique'),
    'amine': dict(age=27, profession='Software engineer', budget=900, layout=2,
                  lifestyle=['Early bird', 'Work from home', 'Tidy'], smoking=False,
                  pets=False, clean=4, noise=2, hours='soir', visitors='rare',
                  habits='cuisine, sport, télétravail'),
    'nour': dict(age=25, profession='Graphic designer', budget=850, layout=1,
                  lifestyle=['Homebody', 'Relaxed', 'Plants'], smoking=False,
                  pets=False, clean=3, noise=2, hours='soir', visitors='occasionnel',
                  habits='plantes, cuisine, calme'),
}


class Command(BaseCommand):
    help = 'Crée les données réelles de la démonstration Homey (comptes, annonces, messages…).'

    def handle(self, *args, **options):
        emails = [u[3] for u in USERS]
        Conversation.objects.filter(participants__email__in=emails).distinct().delete()
        CustomUser.objects.filter(email__in=emails).delete()

        equipements = {}
        for name in sorted({n for spec in LISTINGS for n in self._amenities(spec[15])}):
            equipements[name] = Equipement.objects.get_or_create(nom=name)[0]

        users = self._users()
        self._profiles(users)
        listings = self._listings(users, equipements)
        self._favorites(users, listings)
        self._conversations(users, listings)
        self._requests(users, listings)
        self._notifications(users, listings)
        self._alerts(listings)
        PropositionMatching.objects.filter(expediteur__email__in=emails).delete()

        for listing in listings:
            _lancer_analyse(listing)

        self.stdout.write(self.style.SUCCESS(
            f'Démo prête : {len(users)} comptes, {len(listings)} annonces, '
            f'{DemandeVisite.objects.count()} demandes, '
            f'{Conversation.objects.count()} conversations.'
        ))

    def _amenities(self, key):
        if isinstance(key, list):
            return list(key)
        return list(AMENITIES[key])

    def _users(self):
        users = {}
        for key, first, last, email, role, city, bio, avatar, verified in USERS:
            user = CustomUser.objects.create(
                username=key, email=email, first_name=first, last_name=last,
                role=role, ville=city, bio=bio, avatar=f'/photos/{avatar}',
                is_staff=role == 'admin',
            )
            user.set_password(PASSWORD)
            user.save()
            if role == 'proprietaire':
                ProfilProprietaire.objects.create(user=user, verifie=verified)
            users[key] = user
        return users

    def _profiles(self, users):
        for key, data in ROOMMATES.items():
            user = users[key]
            ProfilLocataire.objects.create(
                user=user,
                budget_min=max(0, data['budget'] - 150),
                budget_max=data['budget'],
                ville=user.ville,
                chambres_souhaitees=data['layout'],
                meuble=True,
                pres_metro=True,
                calme=data['noise'] <= 2,
                mode_recherche='coloc',
                veut_colocation=True,
                fumeur=data['smoking'],
                animaux=data['pets'],
                niveau_proprete=data['clean'],
                niveau_bruit=data['noise'],
                horaires=data['hours'],
                visiteurs=data['visitors'],
                habitudes=data['habits'],
                age=data['age'],
                profession=data['profession'],
                bio=user.bio,
                lifestyle=data['lifestyle'],
            )

    def _listings(self, users, equipements):
        MEDIA_SEED.mkdir(parents=True, exist_ok=True)
        listings = []
        for (slug, titre, type_, chambres, ville, quartier, prix, surface, meuble,
             metro, calme, owner, statut, photos, description, amenities,
             dispo, reference, note, avis, vues) in LISTINGS:
            logement = Logement.objects.create(
                proprietaire=users[owner], type=type_, titre=titre,
                description=description, ville=ville, quartier=quartier,
                surface=surface, chambres=chambres, sdb=max(1, chambres // 2),
                prix=prix, meuble=meuble, near_metro=metro, quiet=calme,
                deposit=prix, reference=reference, note=note, nb_avis=avis, vues=vues,
                disponible_de=date.fromisoformat(dispo),
                statut=statut,
            )
            logement.equipements.set([equipements[n] for n in self._amenities(amenities)])
            for order, filename in enumerate(photos):
                src = PHOTO_SRC / filename
                if not src.exists():
                    continue
                dest_name = f'{slug}-{order}{src.suffix}'
                shutil.copyfile(src, MEDIA_SEED / dest_name)
                Photo.objects.create(
                    logement=logement,
                    image=f'logements/seed/{dest_name}',
                    ordre=order,
                )
            listings.append(logement)
        return listings

    def _favorites(self, users, listings):
        by_ref = {item.reference: item for item in listings}
        for ref in ('MEN-06', 'MAR-12'):
            Favori.objects.get_or_create(user=users['amira'], logement=by_ref[ref])

    def _conversations(self, users, listings):
        by_ref = {item.reference: item for item in listings}
        now = timezone.now()

        def make(a, b, ref, lines):
            conv = Conversation.objects.create(
                type=Conversation.Type.DIRECT, logement=by_ref[ref],
            )
            conv.participants.set([users[a], users[b]])
            for offset, sender, text in lines:
                message = Message.objects.create(
                    conversation=conv, expediteur=users[sender], contenu=text,
                )
                message.created_at = now - timedelta(minutes=offset)
                message.save(update_fields=['created_at'])
            conv.save()
            return conv

        make('amira', 'youssef', 'ARI-01', [
            (48, 'amira', 'Hello, I would like to visit the apartment this Friday if possible.'),
            (44, 'youssef', 'Of course. I have a slot at 16:00, does that suit you?'),
            (40, 'amira', '16:00 is perfect, thank you.'),
        ])
        make('amira', 'sarah', 'MEN-06', [
            (300, 'sarah', 'Would you be open to a call this week to talk about the flat?'),
            (280, 'amira', 'Yes, Thursday after 18:00 works for me.'),
            (120, 'sarah', 'Perfect, I will call you Thursday at 18:30.'),
        ])
        make('amira', 'hatem', 'BAR-08', [
            (1500, 'hatem', 'Yes, one private space in the basement is included in the rent.'),
        ])
        make('amira', 'ines', 'MAR-12', [
            (2200, 'ines', 'I can arrange a visit on Saturday morning, would that work?'),
        ])
        make('amira', 'karim', 'MEN-06', [
            (3000, 'amira', 'Is the rent inclusive of building fees?'),
            (2980, 'karim', 'Yes, building fees are included. Water and electricity are separate.'),
        ])
        make('youssef', 'rania', 'MEN-06', [
            (60, 'rania', 'Could you tell me whether the second bathroom has a shower? I’d like to visit this week.'),
        ])
        make('youssef', 'nour', 'MEN-06', [
            (2400, 'nour', 'I’m interested in sharing the flat with one other person. Would that be acceptable?'),
            (2380, 'youssef', 'Yes, that is fine as long as the lease lists both names.'),
        ])

    def _requests(self, users, listings):
        by_ref = {item.reference: item for item in listings}
        rows = [
            ('nour', 'MEN-06', 'I’m interested in sharing the flat with one other person. Would that be acceptable?', '2026-12-15', 'acceptee', 4),
            ('yosra', 'ARI-01', 'Hello, is the rent inclusive of building fees? My budget is 650 DT maximum.', '2026-11-20', 'refusee', 2),
            ('rania', 'MEN-06', 'Could you tell me whether the second bathroom has a shower? I’d like to visit this week.', '2027-01-01', 'en_attente', 3),
            ('amira', 'ARI-01', 'Hello, I’m a master’s student and I’d like to visit this Friday. I can provide a guarantor and a 12-month lease.', '2026-12-01', 'en_attente', 5),
        ]
        now = timezone.now()
        for tenant, ref, message, move_in, statut, days in rows:
            listing = by_ref[ref]
            demande = DemandeVisite.objects.create(
                logement=listing, locataire=users[tenant],
                proprietaire=listing.proprietaire, message=message,
                date_souhaitee=date.fromisoformat(move_in), statut=statut,
            )
            DemandeVisite.objects.filter(pk=demande.pk).update(
                created_at=now - timedelta(days=days)
            )

    def _notifications(self, users, listings):
        rows = [
            ('youssef', 'annonce', 'Nouvelle demande de visite — Quiet S+2 in Menzah 6',
             'Rania Mejri souhaite visiter l’appartement cette semaine.', '/owner/requests', False),
            ('youssef', 'annonce', 'Annonce en attente de validation',
             'Modern S+1 in Ben Arous est en cours de vérification.', '/owner/listings', False),
            ('youssef', 'message', 'Nouveau message de Rania Mejri',
             'Could you tell me whether the second bathroom has a shower?', '/owner/messages', False),
            ('amira', 'annonce', 'Votre demande de visite a été reçue',
             'Youssef Ben Ali répond généralement en moins d’une heure.', '/messages', False),
            ('amira', 'message', 'Nouveau message de Sarah Ben Romdhane',
             'Perfect, I will call you Thursday at 18:30.', '/messages', True),
        ]
        for key, type_, titre, corps, lien, lue in rows:
            Notification.objects.create(
                user=users[key], type=type_, titre=titre, corps=corps,
                lien=lien, lue=lue,
            )

    def _alerts(self, listings):
        by_ref = {item.reference: item for item in listings}
        AnomalyFlag.objects.get_or_create(
            logement=by_ref['MAN-02'], statut=AnomalyFlag.Statut.A_VERIFIER,
            defaults={'prix_predit': 540, 'ecart_pct': -22.2,
                      'message': 'Prix potentiellement inhabituel — vérification recommandée.'},
        )
        AnomalyFlag.objects.get_or_create(
            logement=by_ref['MAR-12'], statut=AnomalyFlag.Statut.A_VERIFIER,
            defaults={'prix_predit': 1300, 'ecart_pct': 11.5,
                      'message': 'Prix légèrement au-dessus des logements comparables.'},
        )
