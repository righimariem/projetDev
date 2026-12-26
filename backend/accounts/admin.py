from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import AbonnementPro, CustomUser, ProfilLocataire, ProfilProprietaire


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    list_display = ('username', 'email', 'role', 'is_suspended', 'is_staff')
    list_filter = ('role', 'is_suspended')
    fieldsets = UserAdmin.fieldsets + (
        ('HOMEY', {'fields': ('role', 'telephone', 'is_suspended')}),
    )


admin.site.register(ProfilLocataire)


@admin.register(ProfilProprietaire)
class ProfilProprietaireAdmin(admin.ModelAdmin):
    list_display = ('user', 'agence', 'plan', 'pro_jusqu_a', 'verifie')
    list_filter = ('plan', 'verifie')
    search_fields = ('user__username', 'user__email', 'agence')


@admin.register(AbonnementPro)
class AbonnementProAdmin(admin.ModelAdmin):
    list_display = ('proprietaire', 'montant', 'duree_jours', 'methode', 'statut',
                    'expire_le')
    list_filter = ('statut', 'methode')
    search_fields = ('proprietaire__username', 'proprietaire__email', 'reference_paiement')
