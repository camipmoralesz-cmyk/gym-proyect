from rest_framework import serializers
from .models import Horario, Reserva


class HorarioSerializer(serializers.ModelSerializer):
    """
    Serializador base para el modelo Horario.
    Expone los campos del bloque horario y el cálculo de cupos disponibles.
    """
    cupos_disponibles = serializers.IntegerField(read_only=True)

    class Meta:
        model = Horario
        fields = [
            'idHorario',
            'diaSemana',
            'fecha',
            'horaInicio',
            'horaFin',
            'capacidadMaxima',
            'cuposOcupados',
            'cupos_disponibles',
        ]
        read_only_fields = ['idHorario', 'cupos_disponibles']


class ReservaSerializer(serializers.ModelSerializer):
    """
    Serializador base para el modelo Reserva.
    Permite serializar reservas asociadas a un usuario y bloque horario.
    """

    class Meta:
        model = Reserva
        fields = [
            'id',
            'usuario',
            'bloque_horario',
            'fecha_reserva',
        ]
        read_only_fields = ['id', 'fecha_reserva']