from rest_framework import serializers
from .models import Maquina


class MaquinaSerializer(serializers.ModelSerializer):
    """
    Serializador base para el modelo Maquina.
    Convierte instancias de Maquina a JSON y valida datos en POST/PUT/PATCH.
    """

    class Meta:
        model = Maquina
        fields = [
            'idMaquina',
            'nombre',
            'descripcion',
            'instruccionesUso',
            'estadoDisponible',
            'imagen',
            'idAdministrador',
        ]
        # idMaquina es autoincremental; tus compañeras pueden ajustar read_only_fields si lo necesitan
        read_only_fields = ['idMaquina']