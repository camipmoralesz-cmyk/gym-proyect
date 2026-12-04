from django.contrib import admin
from .models import Maquina


@admin.register(Maquina)
class MaquinaAdmin(admin.ModelAdmin):
    list_display = ('idMaquina', 'nombre', 'estadoDisponible', 'idAdministrador')
    list_filter = ('estadoDisponible',)
    search_fields = ('nombre', 'descripcion')
    list_editable = ('estadoDisponible',)