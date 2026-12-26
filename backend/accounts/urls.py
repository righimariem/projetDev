from django.urls import path

from .views import (
    AbonnementProView,
    AdminAbonnementProDecisionView,
    AdminAbonnementsProView,
    MeView,
    OwnerStatsView,
    PreferencesView,
)

urlpatterns = [
    path('me/', MeView.as_view(), name='me'),
    path('me/preferences/', PreferencesView.as_view(), name='preferences'),
    # Abonnement Pro propriétaire (49 DT / mois)
    path('me/abonnement-pro/', AbonnementProView.as_view(), name='abonnement-pro'),
    path('me/statistiques/', OwnerStatsView.as_view(), name='owner-statistiques'),
    path('admin/abonnements-pro/', AdminAbonnementsProView.as_view(),
         name='admin-abonnements-pro'),
    path('admin/abonnements-pro/<int:abonnement_id>/decision/',
         AdminAbonnementProDecisionView.as_view(), name='admin-abonnement-pro-decision'),
]
