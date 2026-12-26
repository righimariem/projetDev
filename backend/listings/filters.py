import django_filters
from django.db.models import F, Value
from django.db.models.functions import Coalesce

from .models import Logement


def caution_demandee(data) -> bool:
    """Vrai si le paramètre `inclure_caution` demande de compter la caution."""
    return str(data.get('inclure_caution', '')).lower() in ('1', 'true', 'oui', 'yes')


class LogementFilter(django_filters.FilterSet):
    """Critères de recherche F1 (US3.3)."""

    ville = django_filters.CharFilter(field_name='ville', lookup_expr='iexact')
    quartier = django_filters.CharFilter(field_name='quartier', lookup_expr='icontains')
    type = django_filters.CharFilter(field_name='type')
    prix_min = django_filters.NumberFilter(method='filter_prix_min')
    prix_max = django_filters.NumberFilter(method='filter_prix_max')
    chambres_min = django_filters.NumberFilter(field_name='chambres', lookup_expr='gte')
    surface_min = django_filters.NumberFilter(field_name='surface', lookup_expr='gte')
    surface_max = django_filters.NumberFilter(field_name='surface', lookup_expr='lte')
    meuble = django_filters.BooleanFilter(field_name='meuble')
    near_metro = django_filters.BooleanFilter(field_name='near_metro')
    quiet = django_filters.BooleanFilter(field_name='quiet')
    etat = django_filters.CharFilter(field_name='etat')
    equipements = django_filters.CharFilter(method='filter_equipements')
    disponible_a = django_filters.DateFilter(field_name='disponible_de', lookup_expr='lte')

    class Meta:
        model = Logement
        fields = ['ville', 'type', 'meuble', 'etat']

    def filter_prix_min(self, queryset, name, value):
        """Le minimum porte toujours sur le loyer seul."""
        return queryset.filter(prix__gte=value)

    def filter_prix_max(self, queryset, name, value):
        """Plafond du budget.

        Sans `inclure_caution` : le loyer doit tenir dans le budget.
        Avec `inclure_caution=1` : loyer + caution (mois de caution × loyer)
        doit tenir dans le budget. Le dépôt est recalculé depuis
        `deposit_mois` pour rester juste même si le montant stocké est ancien.
        """
        if caution_demandee(self.data):
            return queryset.annotate(
                cout_initial=F('prix') + F('prix') * Coalesce('deposit_mois', Value(1))
            ).filter(cout_initial__lte=value)
        return queryset.filter(prix__lte=value)

    def filter_equipements(self, queryset, name, value):
        """equipements=clim,wifi → logements ayant TOUS ces équipements."""
        noms = [n.strip() for n in value.split(',') if n.strip()]
        for nom in noms:
            queryset = queryset.filter(equipements__nom__iexact=nom)
        return queryset
