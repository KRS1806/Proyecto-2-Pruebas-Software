import re
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone

from config.errores import ReglaDeNegocioError
from restaurante.models import (
    CANTIDAD_MAXIMA_POR_PLATILLO, CENTIMO, DetallePedido, Pedido, Platillo,
)

REFERENCIA_PERMITIDA = re.compile(r'^[A-Za-z0-9-]*$')
DIGITOS_DE_UNA_TARJETA = 13


def _bloquear(pedido):
    Pedido.objects.select_for_update().get(pk=pedido.pk)
    pedido.refresh_from_db()


def _exigir_modificable(pedido):
    if pedido.esta_pagado:
        raise ReglaDeNegocioError('Un pedido pagado no se puede modificar.')


def _validar_referencia_pago(referencia):
    if not REFERENCIA_PERMITIDA.match(referencia):
        raise ReglaDeNegocioError('La referencia solo admite letras, números y guion.')
    if sum(caracter.isdigit() for caracter in referencia) >= DIGITOS_DE_UNA_TARJETA:
        raise ReglaDeNegocioError('La referencia no puede ser un número de tarjeta; use un código o los últimos 4 dígitos.')


def abrir_pedido(mesa, mesero):
    try:
        with transaction.atomic():
            if Pedido.objects.filter(mesa=mesa).exclude(estado=Pedido.PAGADO).exists():
                raise ReglaDeNegocioError(f'La {mesa} ya tiene un pedido abierto.')
            return Pedido.objects.create(mesa=mesa, mesero=mesero)
    except IntegrityError:
        raise ReglaDeNegocioError(f'La {mesa} ya tiene un pedido abierto.')


def agregar_platillo(pedido, platillo, cantidad):
    if cantidad is None or cantidad < 1:
        raise ReglaDeNegocioError('La cantidad debe ser al menos 1.')
    if cantidad > CANTIDAD_MAXIMA_POR_PLATILLO:
        raise ReglaDeNegocioError(f'No puede superar {CANTIDAD_MAXIMA_POR_PLATILLO} unidades por platillo.')
    with transaction.atomic():
        _bloquear(pedido)
        _exigir_modificable(pedido)
        platillo = Platillo.objects.get(pk=platillo.pk)
        if not platillo.disponible:
            raise ReglaDeNegocioError(f'El platillo {platillo.nombre} no está disponible.')
        detalle, creado = DetallePedido.objects.get_or_create(
            pedido=pedido, platillo=platillo,
            defaults={'cantidad': cantidad, 'precio_unitario': platillo.precio},
        )
        if not creado:
            if detalle.cantidad + cantidad > CANTIDAD_MAXIMA_POR_PLATILLO:
                raise ReglaDeNegocioError(
                    f'No puede superar {CANTIDAD_MAXIMA_POR_PLATILLO} unidades de {platillo.nombre} en un pedido.'
                )
            detalle.cantidad += cantidad
            detalle.save(update_fields=['cantidad'])
        return detalle


def quitar_detalle(detalle):
    with transaction.atomic():
        pedido = detalle.pedido
        _bloquear(pedido)
        _exigir_modificable(pedido)
        detalle.delete()


def avanzar_estado(pedido, metodo_pago='', referencia_pago=''):
    with transaction.atomic():
        _bloquear(pedido)
        _exigir_modificable(pedido)
        siguiente = pedido.siguiente_estado
        if not pedido.detalles.exists():
            raise ReglaDeNegocioError('El pedido no tiene platillos.')
        if siguiente == Pedido.PAGADO:
            if metodo_pago not in dict(Pedido.METODOS_PAGO):
                raise ReglaDeNegocioError('Debe indicar un método de pago válido.')
            _validar_referencia_pago(referencia_pago)
            pedido.metodo_pago = metodo_pago
            pedido.referencia_pago = referencia_pago
            pedido.fecha_pago = timezone.now()
        pedido.estado = siguiente
        pedido.save()
        return pedido


def eliminar_pedido(pedido):
    with transaction.atomic():
        _bloquear(pedido)
        _exigir_modificable(pedido)
        pedido.delete()


def ventas_del_dia(fecha):
    pedidos = list(
        Pedido.objects.filter(estado=Pedido.PAGADO, fecha_pago__date=fecha).prefetch_related('detalles')
    )
    importe = ExpressionWrapper(
        F('cantidad') * F('precio_unitario'), output_field=DecimalField(max_digits=14, decimal_places=2),
    )
    filas = (
        DetallePedido.objects.filter(pedido__in=[p.pk for p in pedidos])
        .values('platillo__categoria')
        .annotate(cantidad_total=Sum('cantidad'), subtotal_total=Sum(importe))
    )
    nombres = dict(Platillo.CATEGORIAS)
    categorias = sorted(
        (
            {
                'categoria': fila['platillo__categoria'],
                'nombre': nombres.get(fila['platillo__categoria'], fila['platillo__categoria']),
                'cantidad': fila['cantidad_total'],
                'subtotal': fila['subtotal_total'] or Decimal('0.00'),
            }
            for fila in filas
        ),
        key=lambda fila: fila['nombre'],
    )
    subtotal = sum((p.subtotal for p in pedidos), Decimal('0.00'))
    impuesto = sum((p.impuesto for p in pedidos), Decimal('0.00'))
    return {
        'fecha': fecha,
        'categorias': categorias,
        'pedidos': len(pedidos),
        'subtotal': subtotal.quantize(CENTIMO),
        'impuesto': impuesto.quantize(CENTIMO),
        'total': (subtotal + impuesto).quantize(CENTIMO),
    }
