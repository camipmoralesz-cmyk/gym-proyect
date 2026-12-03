from rest_framework import serializers
from .models import Horario, Reserva


class HorarioSerializer(serializers.ModelSerializer):
    """
    Serializador base para el modelo Horario.
    Incluye cupos_disponibles como campo calculado de solo lectura.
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
    Permite consultar y registrar reservas vinculadas a un usuario y bloque horario.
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