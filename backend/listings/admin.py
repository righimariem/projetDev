from django.contrib import admin

from .models import Boost, Equipement, Logement, Photo


class PhotoInline(admin.TabularInline):
    model = Photo
    extra = 1


@admin.register(Logement)
class LogementAdmin(admin.ModelAdmin):
    list_display = ('titre', 'ville', 'prix', 'surface', 'chambres', 'statut', 'proprietaire')
    list_filter = ('statut', 'ville', 'type', 'meuble')
    search_fields = ('titre', 'ville', 'quartier')
    inlines = [PhotoInline]


@admin.register(Boost)
class BoostAdmin(admin.ModelAdmin):
    list_display = ('logement', 'proprietaire', 'montant', 'duree_jours', 'methode',
                    'statut', 'expire_le')
    list_filter = ('statut', 'methode')
    search_fields = ('logement__titre', 'reference_paiement')


admin.site.register(Equipement)
admin.site.register(Photo)
