from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import BoostView, LogementViewSet, PhotoViewSet, SearchNaturalView
from .views_admin import AdminBoostDecisionView, AdminBoostsView

router = DefaultRouter()
router.register('logements', LogementViewSet, basename='logement')
router.register('photos', PhotoViewSet, basename='photo')

urlpatterns = [
    # US6.1 — recherche en langage naturel
    path('search-natural/', SearchNaturalView.as_view(), name='search-natural'),
    # Monétisation — boost payant d'une annonce
    path('logements/<int:logement_id>/boost/', BoostView.as_view(), name='logement-boost'),
    path('admin/boosts/', AdminBoostsView.as_view(), name='admin-boosts'),
    path('admin/boosts/<int:boost_id>/decision/', AdminBoostDecisionView.as_view(),
         name='admin-boost-decision'),
] + router.urls
