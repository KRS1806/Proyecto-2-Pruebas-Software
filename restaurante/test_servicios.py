from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from accounts.fabricas import crear_usuario
from restaurante import servicios
from restaurante.fabricas import crear_platillo
from restaurante.models import DetallePedido, Mesa, Pedido, Platillo
from restaurante.servicios import ReglaDeNegocioError


class PlatilloTests(TestCase):
    def test_el_codigo_debe_ser_alfanumerico(self):
        platillo = Platillo(codigo='AB-1', nombre='X', categoria=Platillo.BEBIDAS, precio=Decimal('500'))
        with self.assertRaises(ValidationError) as error:
            platillo.full_clean()
        self.assertIn('codigo', error.exception.message_dict)

    def test_el_precio_debe_ser_mayor_que_cero(self):
        platillo = Platillo(codigo='AB1', nombre='X', categoria=Platillo.BEBIDAS, precio=Decimal('0'))
        with self.assertRaises(ValidationError) as error:
            platillo.full_clean()
        self.assertIn('precio', error.exception.message_dict)

    def test_el_codigo_es_unico(self):
        crear_platillo()
        with self.assertRaises(IntegrityError), transaction.atomic():
            crear_platillo(nombre='Otro')


class AbrirPedidoTests(TestCase):
    def setUp(self):
        self.mesero = crear_usuario('ana', 'Mesero')
        self.mesa = Mesa.objects.get(numero=1)

    def test_abrir_pedido_queda_en_estado_tomado(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        self.assertEqual(pedido.estado, Pedido.TOMADO)
        self.assertEqual(pedido.mesero, self.mesero)

    def test_una_mesa_solo_puede_tener_un_pedido_abierto(self):
        servicios.abrir_pedido(self.mesa, self.mesero)
        with self.assertRaises(ReglaDeNegocioError):
            servicios.abrir_pedido(self.mesa, self.mesero)
        self.assertEqual(Pedido.objects.filter(mesa=self.mesa).count(), 1)

    def test_la_base_de_datos_tambien_impide_dos_pedidos_abiertos(self):
        Pedido.objects.create(mesa=self.mesa, mesero=self.mesero)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Pedido.objects.create(mesa=self.mesa, mesero=self.mesero)

    def test_una_mesa_con_pedido_pagado_se_puede_volver_a_usar(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        servicios.agregar_platillo(pedido, crear_platillo(), 1)
        for _ in range(2):
            servicios.avanzar_estado(pedido)
        servicios.avanzar_estado(pedido, metodo_pago=Pedido.EFECTIVO)
        nuevo = servicios.abrir_pedido(self.mesa, self.mesero)
        self.assertEqual(nuevo.estado, Pedido.TOMADO)

    def test_otras_mesas_no_se_ven_afectadas(self):
        servicios.abrir_pedido(self.mesa, self.mesero)
        otro = servicios.abrir_pedido(Mesa.objects.get(numero=2), self.mesero)
        self.assertEqual(otro.estado, Pedido.TOMADO)


class AgregarPlatillosTests(TestCase):
    def setUp(self):
        self.mesero = crear_usuario('ana', 'Mesero')
        self.pedido = servicios.abrir_pedido(Mesa.objects.get(numero=1), self.mesero)

    def test_no_se_agrega_un_platillo_no_disponible(self):
        agotado = crear_platillo(codigo='P002', disponible=False)
        with self.assertRaises(ReglaDeNegocioError):
            servicios.agregar_platillo(self.pedido, agotado, 1)
        self.assertEqual(self.pedido.detalles.count(), 0)

    def test_la_cantidad_debe_ser_positiva(self):
        platillo = crear_platillo()
        for cantidad in (0, -1):
            with self.assertRaises(ReglaDeNegocioError):
                servicios.agregar_platillo(self.pedido, platillo, cantidad)

    def test_guarda_el_precio_vigente_al_momento_de_agregar(self):
        platillo = crear_platillo(precio='1000.00')
        servicios.agregar_platillo(self.pedido, platillo, 1)
        platillo.precio = Decimal('2000.00')
        platillo.save()
        self.assertEqual(self.pedido.detalles.get().precio_unitario, Decimal('1000.00'))

    def test_agregar_el_mismo_platillo_suma_la_cantidad(self):
        platillo = crear_platillo()
        servicios.agregar_platillo(self.pedido, platillo, 1)
        servicios.agregar_platillo(self.pedido, platillo, 2)
        self.assertEqual(self.pedido.detalles.get().cantidad, 3)

    def test_subtotal_impuesto_y_total(self):
        servicios.agregar_platillo(self.pedido, crear_platillo(precio='1000.00'), 2)
        servicios.agregar_platillo(self.pedido, crear_platillo(codigo='P002', nombre='Fresco', precio='500.00'), 1)
        self.assertEqual(self.pedido.subtotal, Decimal('2500.00'))
        self.assertEqual(self.pedido.impuesto, Decimal('325.00'))
        self.assertEqual(self.pedido.total, Decimal('2825.00'))

    def test_el_impuesto_se_redondea_a_dos_decimales(self):
        servicios.agregar_platillo(self.pedido, crear_platillo(precio='1.15'), 1)
        self.assertEqual(self.pedido.impuesto, Decimal('0.15'))

    def test_quitar_un_detalle(self):
        servicios.agregar_platillo(self.pedido, crear_platillo(), 1)
        servicios.quitar_detalle(self.pedido.detalles.get())
        self.assertEqual(self.pedido.detalles.count(), 0)


class EstadosTests(TestCase):
    def setUp(self):
        self.mesero = crear_usuario('ana', 'Mesero')
        self.pedido = servicios.abrir_pedido(Mesa.objects.get(numero=1), self.mesero)
        servicios.agregar_platillo(self.pedido, crear_platillo(), 1)

    def test_el_pedido_avanza_en_orden(self):
        esperados = [Pedido.EN_COCINA, Pedido.SERVIDO]
        for esperado in esperados:
            servicios.avanzar_estado(self.pedido)
            self.assertEqual(self.pedido.estado, esperado)
        servicios.avanzar_estado(self.pedido, metodo_pago=Pedido.TARJETA, referencia_pago='1234')
        self.assertEqual(self.pedido.estado, Pedido.PAGADO)
        self.assertIsNotNone(self.pedido.fecha_pago)
        self.assertEqual(self.pedido.metodo_pago, Pedido.TARJETA)

    def test_no_avanza_un_pedido_sin_platillos(self):
        vacio = servicios.abrir_pedido(Mesa.objects.get(numero=2), self.mesero)
        with self.assertRaises(ReglaDeNegocioError):
            servicios.avanzar_estado(vacio)

    def test_pagar_exige_un_metodo_de_pago_valido(self):
        servicios.avanzar_estado(self.pedido)
        servicios.avanzar_estado(self.pedido)
        for metodo in ('', 'cheque'):
            with self.assertRaises(ReglaDeNegocioError):
                servicios.avanzar_estado(self.pedido, metodo_pago=metodo)
        self.assertEqual(self.pedido.estado, Pedido.SERVIDO)

    def pagar(self):
        servicios.avanzar_estado(self.pedido)
        servicios.avanzar_estado(self.pedido)
        servicios.avanzar_estado(self.pedido, metodo_pago=Pedido.EFECTIVO)

    def test_un_pedido_pagado_no_se_modifica(self):
        self.pagar()
        with self.assertRaises(ReglaDeNegocioError):
            servicios.agregar_platillo(self.pedido, crear_platillo(codigo='P002', nombre='Otro'), 1)
        with self.assertRaises(ReglaDeNegocioError):
            servicios.quitar_detalle(self.pedido.detalles.get())
        with self.assertRaises(ReglaDeNegocioError):
            servicios.avanzar_estado(self.pedido, metodo_pago=Pedido.EFECTIVO)
        with self.assertRaises(ReglaDeNegocioError):
            servicios.eliminar_pedido(self.pedido)
        self.assertEqual(self.pedido.detalles.count(), 1)

    def test_eliminar_un_pedido_abierto(self):
        servicios.eliminar_pedido(self.pedido)
        self.assertFalse(Pedido.objects.filter(pk=self.pedido.pk).exists())
        self.assertEqual(DetallePedido.objects.count(), 0)


class CierreDelDiaTests(TestCase):
    def setUp(self):
        self.mesero = crear_usuario('ana', 'Mesero')

    def vender(self, numero_mesa, lineas):
        pedido = servicios.abrir_pedido(Mesa.objects.get(numero=numero_mesa), self.mesero)
        for platillo, cantidad in lineas:
            servicios.agregar_platillo(pedido, platillo, cantidad)
        servicios.avanzar_estado(pedido)
        servicios.avanzar_estado(pedido)
        servicios.avanzar_estado(pedido, metodo_pago=Pedido.EFECTIVO)
        return pedido

    def test_ventas_del_dia_por_categoria(self):
        plato = crear_platillo(precio='1000.00')
        bebida = crear_platillo(codigo='B1', nombre='Fresco', categoria=Platillo.BEBIDAS, precio='500.00')
        pedido = self.vender(1, [(plato, 2), (bebida, 1)])
        self.vender(2, [(plato, 1)])
        reporte = servicios.ventas_del_dia(timezone.localtime(pedido.fecha_pago).date())
        por_categoria = {fila['categoria']: fila for fila in reporte['categorias']}
        self.assertEqual(por_categoria[Platillo.PLATOS_FUERTES]['subtotal'], Decimal('3000.00'))
        self.assertEqual(por_categoria[Platillo.PLATOS_FUERTES]['cantidad'], 3)
        self.assertEqual(por_categoria[Platillo.BEBIDAS]['subtotal'], Decimal('500.00'))
        self.assertEqual(reporte['subtotal'], Decimal('3500.00'))
        self.assertEqual(reporte['impuesto'], Decimal('455.00'))
        self.assertEqual(reporte['total'], Decimal('3955.00'))
        self.assertEqual(reporte['pedidos'], 2)

    def test_no_cuenta_pedidos_sin_pagar_ni_de_otros_dias(self):
        plato = crear_platillo()
        pedido = self.vender(1, [(plato, 1)])
        abierto = servicios.abrir_pedido(Mesa.objects.get(numero=2), self.mesero)
        servicios.agregar_platillo(abierto, plato, 5)
        hoy = timezone.localtime(pedido.fecha_pago).date()
        self.assertEqual(servicios.ventas_del_dia(hoy.replace(year=2000))['pedidos'], 0)
        self.assertEqual(servicios.ventas_del_dia(hoy)['pedidos'], 1)

    def test_el_impuesto_del_cierre_se_suma_pedido_por_pedido(self):
        # Cada pedido de 0.05 paga 0.01 de impuesto (0.0065 redondeado); el cierre debe sumar 0.02, no 0.01.
        barato = crear_platillo(codigo='C1', nombre='Caramelo', precio='0.05')
        pedido = self.vender(1, [(barato, 1)])
        self.vender(2, [(barato, 1)])
        reporte = servicios.ventas_del_dia(timezone.localtime(pedido.fecha_pago).date())
        self.assertEqual(reporte['subtotal'], Decimal('0.10'))
        self.assertEqual(reporte['impuesto'], Decimal('0.02'))
        self.assertEqual(reporte['total'], Decimal('0.12'))
        self.assertNotIn('impuesto', reporte['categorias'][0])


class ReferenciaDePagoTests(TestCase):
    def setUp(self):
        self.mesero = crear_usuario('ana', 'Mesero')
        self.pedido = servicios.abrir_pedido(Mesa.objects.get(numero=1), self.mesero)
        servicios.agregar_platillo(self.pedido, crear_platillo(), 1)
        for _ in range(2):
            servicios.avanzar_estado(self.pedido)

    def pagar(self, referencia):
        return servicios.avanzar_estado(self.pedido, metodo_pago=Pedido.TARJETA, referencia_pago=referencia)

    def test_acepta_un_codigo_corto_o_los_ultimos_digitos(self):
        for referencia in ('', '4321', 'AUT-9981'):
            self.pedido.refresh_from_db()
            Pedido.objects.filter(pk=self.pedido.pk).update(estado=Pedido.SERVIDO)
            self.assertEqual(self.pagar(referencia).referencia_pago, referencia)

    def test_rechaza_un_numero_de_tarjeta_completo(self):
        for referencia in ('4111111111111111', '4111-1111-1111-11'):
            with self.assertRaises(ReglaDeNegocioError):
                self.pagar(referencia)
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.estado, Pedido.SERVIDO)
        self.assertEqual(self.pedido.referencia_pago, '')

    def test_rechaza_caracteres_no_permitidos(self):
        for referencia in ('<script>', 'ref 123', "1'; --"):
            with self.assertRaises(ReglaDeNegocioError):
                self.pagar(referencia)


class CantidadMaximaTests(TestCase):
    def setUp(self):
        self.pedido = servicios.abrir_pedido(Mesa.objects.get(numero=1), crear_usuario('ana', 'Mesero'))
        self.platillo = crear_platillo()

    def test_una_sola_linea_no_supera_el_maximo(self):
        with self.assertRaises(ReglaDeNegocioError):
            servicios.agregar_platillo(self.pedido, self.platillo, 101)

    def test_las_sumas_repetidas_tampoco_superan_el_maximo(self):
        servicios.agregar_platillo(self.pedido, self.platillo, 60)
        with self.assertRaises(ReglaDeNegocioError):
            servicios.agregar_platillo(self.pedido, self.platillo, 41)
        self.assertEqual(self.pedido.detalles.get().cantidad, 60)
        servicios.agregar_platillo(self.pedido, self.platillo, 40)
        self.assertEqual(self.pedido.detalles.get().cantidad, 100)
