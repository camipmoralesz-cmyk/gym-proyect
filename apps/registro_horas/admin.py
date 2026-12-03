from django.contrib import admin
from .models import Horario, Reserva


@admin.register(Horario)
class HorarioAdmin(admin.ModelAdmin):
    list_display = ('idHorario', 'diaSemana', 'fecha', 'horaInicio', 'horaFin', 'capacidadMaxima', 'cuposOcupados')
    list_filter = ('diaSemana', 'fecha')
    search_fields = ('diaSemana',)


@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = ('id', 'usuario', 'bloque_horario', 'fecha_reserva')
    list_filter = ('fecha_reserva',)
    search_fields = ('usuario__username', 'usuario__email', 'bloque_horario')