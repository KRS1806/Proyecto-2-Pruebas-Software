from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.tests import crear_usuario
from restaurante import servicios
from restaurante.models import Mesa, Pedido, Platillo
from restaurante.tests import crear_platillo


def datos_platillo(**cambios):
    datos = {
        'codigo': 'N001', 'nombre': 'Gallo pinto', 'descripcion': 'Con huevo',
        'categoria': Platillo.PLATOS_FUERTES, 'precio': '1500.00', 'disponible': 'on',
    }
    datos.update(cambios)
    return datos


class PlatillosTests(TestCase):
    def setUp(self):
        self.mesero = crear_usuario('ana', 'Mesero')
        self.auditor = crear_usuario('luis', 'Auditor')

    def test_todos_los_roles_leen_el_menu_por_categorias(self):
        crear_platillo(categoria=Platillo.POSTRES, nombre='Tres leches')
        for usuario in (self.mesero, self.auditor, crear_usuario('root', 'SuperAdmin')):
            cliente = self.client_class()
            cliente.force_login(usuario)
            respuesta = cliente.get(reverse('restaurante:platillos'))
            self.assertContains(respuesta, 'Postres')
            self.assertContains(respuesta, 'Tres leches')

    def test_el_auditor_no_ve_acciones_de_escritura(self):
        self.client.force_login(self.auditor)
        self.assertNotContains(self.client.get(reverse('restaurante:platillos')), 'Nuevo platillo')

    def test_mesero_crea_un_platillo_y_se_sanea_la_entrada(self):
        self.client.force_login(self.mesero)
        respuesta = self.client.post(
            reverse('restaurante:platillo_crear'), datos_platillo(nombre='  Gallo pinto  ', codigo=' N001 '),
        )
        self.assertRedirects(respuesta, reverse('restaurante:platillos'))
        platillo = Platillo.objects.get(codigo='N001')
        self.assertEqual(platillo.nombre, 'Gallo pinto')
        self.assertEqual(platillo.precio, Decimal('1500.00'))

    def test_rechaza_entradas_invalidas(self):
        self.client.force_login(self.mesero)
        for cambio in ({'codigo': 'N-001'}, {'precio': '0'}, {'precio': '-5'}, {'precio': 'abc'}, {'categoria': 'otra'}, {'nombre': ''}):
            respuesta = self.client.post(reverse('restaurante:platillo_crear'), datos_platillo(**cambio))
            self.assertEqual(respuesta.status_code, 200, cambio)
        self.assertEqual(Platillo.objects.count(), 0)

    def test_marcar_la_disponibilidad(self):
        platillo = crear_platillo()
        self.client.force_login(self.mesero)
        datos = datos_platillo(codigo=platillo.codigo)
        datos.pop('disponible')
        self.client.post(reverse('restaurante:platillo_editar', args=[platillo.pk]), datos)
        platillo.refresh_from_db()
        self.assertFalse(platillo.disponible)

    def test_mesero_borra_un_platillo(self):
        platillo = crear_platillo()
        self.client.force_login(self.mesero)
        self.client.post(reverse('restaurante:platillo_borrar', args=[platillo.pk]))
        self.assertFalse(Platillo.objects.filter(pk=platillo.pk).exists())

    def test_no_se_borra_un_platillo_usado_en_pedidos(self):
        platillo = crear_platillo()
        pedido = servicios.abrir_pedido(Mesa.objects.get(numero=1), self.mesero)
        servicios.agregar_platillo(pedido, platillo, 1)
        self.client.force_login(self.mesero)
        self.client.post(reverse('restaurante:platillo_borrar', args=[platillo.pk]))
        self.assertTrue(Platillo.objects.filter(pk=platillo.pk).exists())


class PedidosTests(TestCase):
    def setUp(self):
        self.mesero = crear_usuario('ana', 'Mesero')
        self.auditor = crear_usuario('luis', 'Auditor')
        self.mesa = Mesa.objects.get(numero=1)
        self.platillo = crear_platillo()

    def test_el_mesero_abre_un_pedido(self):
        self.client.force_login(self.mesero)
        respuesta = self.client.post(reverse('restaurante:pedido_abrir'), {'mesa': self.mesa.pk})
        pedido = Pedido.objects.get()
        self.assertRedirects(respuesta, reverse('restaurante:pedido_detalle', args=[pedido.pk]))
        self.assertEqual(pedido.mesero, self.mesero)

    def test_una_regla_de_negocio_se_muestra_como_mensaje_y_no_como_error(self):
        servicios.abrir_pedido(self.mesa, self.mesero)
        self.client.force_login(self.mesero)
        respuesta = self.client.post(reverse('restaurante:pedido_abrir'), {'mesa': self.mesa.pk}, follow=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'ya tiene un pedido abierto')

    def test_mesero_elimina_un_pedido_abierto(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        self.client.force_login(self.mesero)
        respuesta = self.client.post(reverse('restaurante:pedido_borrar', args=[pedido.pk]))
        self.assertRedirects(respuesta, reverse('restaurante:pedidos'))
        self.assertFalse(Pedido.objects.filter(pk=pedido.pk).exists())

    def test_un_pedido_pagado_no_se_puede_eliminar_desde_la_interfaz(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        servicios.agregar_platillo(pedido, self.platillo, 1)
        for _ in range(2):
            servicios.avanzar_estado(pedido)
        servicios.avanzar_estado(pedido, metodo_pago=Pedido.EFECTIVO)
        self.client.force_login(self.mesero)
        self.client.post(reverse('restaurante:pedido_borrar', args=[pedido.pk]))
        self.assertTrue(Pedido.objects.filter(pk=pedido.pk).exists())

    def test_agregar_platillos_y_ver_totales(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        self.client.force_login(self.mesero)
        self.client.post(
            reverse('restaurante:pedido_agregar', args=[pedido.pk]), {'platillo': self.platillo.pk, 'cantidad': 2},
        )
        respuesta = self.client.get(reverse('restaurante:pedido_detalle', args=[pedido.pk]))
        self.assertContains(respuesta, 'Casado')
        self.assertContains(respuesta, '2000')
        self.assertContains(respuesta, '260')
        self.assertContains(respuesta, '2260')

    def test_no_se_agrega_un_platillo_no_disponible(self):
        agotado = crear_platillo(codigo='P9', nombre='Agotado', disponible=False)
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        self.client.force_login(self.mesero)
        self.client.post(reverse('restaurante:pedido_agregar', args=[pedido.pk]), {'platillo': agotado.pk, 'cantidad': 1})
        self.assertEqual(pedido.detalles.count(), 0)

    def test_cantidad_invalida_se_rechaza(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        self.client.force_login(self.mesero)
        for cantidad in ('0', '-1', 'abc', ''):
            self.client.post(
                reverse('restaurante:pedido_agregar', args=[pedido.pk]), {'platillo': self.platillo.pk, 'cantidad': cantidad},
            )
        self.assertEqual(pedido.detalles.count(), 0)

    def test_el_pedido_avanza_hasta_pagado(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        servicios.agregar_platillo(pedido, self.platillo, 1)
        self.client.force_login(self.mesero)
        url = reverse('restaurante:pedido_avanzar', args=[pedido.pk])
        self.client.post(url)
        self.client.post(url)
        self.client.post(url, {'metodo_pago': Pedido.TARJETA, 'referencia_pago': '4321'})
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, Pedido.PAGADO)

    def test_el_auditor_puede_leer_pedidos(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(reverse('restaurante:pedidos')).status_code, 200)
        self.assertEqual(self.client.get(reverse('restaurante:pedido_detalle', args=[pedido.pk])).status_code, 200)

    def test_los_datos_de_pago_solo_los_ven_quienes_pueden_ver_reportes(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        servicios.agregar_platillo(pedido, self.platillo, 1)
        for _ in range(2):
            servicios.avanzar_estado(pedido)
        servicios.avanzar_estado(pedido, metodo_pago=Pedido.TARJETA, referencia_pago='REF-4321')
        self.client.force_login(self.auditor)
        self.assertNotContains(self.client.get(reverse('restaurante:pedido_detalle', args=[pedido.pk])), 'REF-4321')
        self.client.force_login(self.mesero)
        self.assertContains(self.client.get(reverse('restaurante:pedido_detalle', args=[pedido.pk])), 'REF-4321')

    def test_quitar_un_platillo_del_pedido(self):
        pedido = servicios.abrir_pedido(self.mesa, self.mesero)
        detalle = servicios.agregar_platillo(pedido, self.platillo, 1)
        self.client.force_login(self.mesero)
        self.client.post(reverse('restaurante:pedido_quitar', args=[pedido.pk, detalle.pk]))
        self.assertEqual(pedido.detalles.count(), 0)


class ReporteTests(TestCase):
    def setUp(self):
        self.mesero = crear_usuario('ana', 'Mesero')
        pedido = servicios.abrir_pedido(Mesa.objects.get(numero=1), self.mesero)
        servicios.agregar_platillo(pedido, crear_platillo(precio='1000.00'), 2)
        for _ in range(2):
            servicios.avanzar_estado(pedido)
        servicios.avanzar_estado(pedido, metodo_pago=Pedido.EFECTIVO)
        self.hoy = timezone.localdate()

    def test_auditor_no_ve_el_reporte(self):
        self.client.force_login(crear_usuario('luis', 'Auditor'))
        self.assertEqual(self.client.get(reverse('restaurante:cierre_del_dia')).status_code, 403)

    def test_mesero_y_superadmin_ven_el_cierre_del_dia(self):
        for usuario in (self.mesero, crear_usuario('root', 'SuperAdmin')):
            cliente = self.client_class()
            cliente.force_login(usuario)
            respuesta = cliente.get(reverse('restaurante:cierre_del_dia'))
            self.assertContains(respuesta, 'Platos fuertes')
            self.assertContains(respuesta, '2000')
            self.assertContains(respuesta, '2260')

    def test_filtra_por_fecha(self):
        self.client.force_login(self.mesero)
        respuesta = self.client.get(reverse('restaurante:cierre_del_dia'), {'fecha': '2000-01-01'})
        self.assertNotContains(respuesta, 'Platos fuertes')

    def test_una_fecha_invalida_muestra_el_dia_de_hoy(self):
        self.client.force_login(self.mesero)
        respuesta = self.client.get(reverse('restaurante:cierre_del_dia'), {'fecha': 'no-es-fecha'})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Platos fuertes')
