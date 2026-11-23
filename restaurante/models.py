from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q

CENTIMO = Decimal('0.01')
CANTIDAD_MAXIMA_POR_PLATILLO = 100
LARGO_REFERENCIA_PAGO = 20


def calcular_impuesto(subtotal):
    return (subtotal * settings.IMPUESTO_VENTAS).quantize(CENTIMO, rounding=ROUND_HALF_UP)


class Platillo(models.Model):
    ENTRADAS = 'entradas'
    PLATOS_FUERTES = 'platos_fuertes'
    POSTRES = 'postres'
    BEBIDAS = 'bebidas'
    CATEGORIAS = [
        (ENTRADAS, 'Entradas'),
        (PLATOS_FUERTES, 'Platos fuertes'),
        (POSTRES, 'Postres'),
        (BEBIDAS, 'Bebidas'),
    ]

    codigo = models.CharField(
        'código', max_length=20, unique=True,
        validators=[RegexValidator(r'^[A-Za-z0-9]+$', 'El código solo admite letras y números.')],
    )
    nombre = models.CharField(max_length=100)
    descripcion = models.CharField('descripción', max_length=300, blank=True)
    categoria = models.CharField('categoría', max_length=20, choices=CATEGORIAS)
    precio = models.DecimalField(
        max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))],
    )
    disponible = models.BooleanField(default=True)

    class Meta:
        db_table = 'platillos'
        ordering = ['categoria', 'nombre']

    def __str__(self):
        return f'{self.codigo} - {self.nombre}'


class Mesa(models.Model):
    numero = models.PositiveSmallIntegerField('número', unique=True)
    capacidad = models.PositiveSmallIntegerField(default=4)

    class Meta:
        db_table = 'mesas'
        ordering = ['numero']

    def __str__(self):
        return f'Mesa {self.numero}'


class Pedido(models.Model):
    TOMADO = 'tomado'
    EN_COCINA = 'en_cocina'
    SERVIDO = 'servido'
    PAGADO = 'pagado'
    ESTADOS = [
        (TOMADO, 'Tomado'),
        (EN_COCINA, 'En cocina'),
        (SERVIDO, 'Servido'),
        (PAGADO, 'Pagado'),
    ]
    ORDEN_ESTADOS = [TOMADO, EN_COCINA, SERVIDO, PAGADO]

    EFECTIVO = 'efectivo'
    TARJETA = 'tarjeta'
    SINPE = 'sinpe'
    METODOS_PAGO = [
        (EFECTIVO, 'Efectivo'),
        (TARJETA, 'Tarjeta'),
        (SINPE, 'SINPE Móvil'),
    ]

    mesa = models.ForeignKey(Mesa, on_delete=models.PROTECT, related_name='pedidos')
    mesero = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name='pedidos',
    )
    estado = models.CharField(max_length=20, choices=ESTADOS, default=TOMADO)
    fecha_creacion = models.DateTimeField('fecha de creación', auto_now_add=True)
    fecha_pago = models.DateTimeField('fecha de pago', null=True, blank=True, db_index=True)
    metodo_pago = models.CharField('método de pago', max_length=20, choices=METODOS_PAGO, blank=True)
    referencia_pago = models.CharField('referencia de pago', max_length=LARGO_REFERENCIA_PAGO, blank=True)

    class Meta:
        db_table = 'pedidos'
        ordering = ['-fecha_creacion']
        constraints = [
            models.UniqueConstraint(
                fields=['mesa'], condition=~Q(estado='pagado'), name='un_pedido_abierto_por_mesa',
            ),
        ]

    def __str__(self):
        return f'Pedido {self.pk} - {self.mesa}'

    @property
    def esta_pagado(self):
        return self.estado == self.PAGADO

    @property
    def subtotal(self):
        return sum((d.subtotal for d in self.detalles.all()), Decimal('0.00'))

    @property
    def impuesto(self):
        return calcular_impuesto(self.subtotal)

    @property
    def total(self):
        return self.subtotal + self.impuesto

    @property
    def siguiente_estado(self):
        posicion = self.ORDEN_ESTADOS.index(self.estado)
        if posicion + 1 < len(self.ORDEN_ESTADOS):
            return self.ORDEN_ESTADOS[posicion + 1]
        return None


class DetallePedido(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name='detalles')
    platillo = models.ForeignKey(Platillo, on_delete=models.PROTECT, related_name='detalles')
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    precio_unitario = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        db_table = 'detalles_pedido'
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(fields=['pedido', 'platillo'], name='un_platillo_por_pedido'),
        ]

    @property
    def subtotal(self):
        return self.cantidad * self.precio_unitario
