from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.utils import timezone

from restaurante.models import CENTIMO, DetallePedido, Pedido, Platillo, calcular_impuesto


class ReglaDeNegocioError(Exception):
    pass


def _bloquear(pedido):
    Pedido.objects.select_for_update().get(pk=pedido.pk)
    pedido.refresh_from_db()


def _exigir_modificable(pedido):
    if pedido.esta_pagado:
        raise ReglaDeNegocioError('Un pedido pagado no se puede modificar.')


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
            pedido.metodo_pago = metodo_pago
            pedido.referencia_pago = referencia_pago[:20]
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
    pedidos = Pedido.objects.filter(estado=Pedido.PAGADO, fecha_pago__date=fecha).prefetch_related('detalles')
    importe = ExpressionWrapper(
        F('cantidad') * F('precio_unitario'), output_field=DecimalField(max_digits=14, decimal_places=2),
    )
    filas = (
        DetallePedido.objects.filter(pedido__in=pedidos)
        .values('platillo__categoria')
        .annotate(cantidad_total=Sum('cantidad'), subtotal_total=Sum(importe))
    )
    nombres = dict(Platillo.CATEGORIAS)
    categorias = []
    for fila in filas:
        subtotal = fila['subtotal_total'] or Decimal('0.00')
        impuesto = calcular_impuesto(subtotal)
        categorias.append({
            'categoria': fila['platillo__categoria'],
            'nombre': nombres.get(fila['platillo__categoria'], fila['platillo__categoria']),
            'cantidad': fila['cantidad_total'],
            'subtotal': subtotal,
            'impuesto': impuesto,
            'total': subtotal + impuesto,
        })
    categorias.sort(key=lambda fila: fila['nombre'])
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
