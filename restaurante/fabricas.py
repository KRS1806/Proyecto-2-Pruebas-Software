from decimal import Decimal

from restaurante.models import Platillo


def crear_platillo(codigo='P001', nombre='Casado', precio='1000.00', categoria=Platillo.PLATOS_FUERTES, disponible=True):
    return Platillo.objects.create(
        codigo=codigo, nombre=nombre, descripcion='Plato del día', categoria=categoria,
        precio=Decimal(precio), disponible=disponible,
    )
