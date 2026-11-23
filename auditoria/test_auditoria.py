from django.test import TestCase
from django.urls import reverse

from accounts.fabricas import crear_usuario
from auditoria.models import RegistroAuditoria
from auditoria.servicio import registrar

CLAVE = 'Clave-segura-123'


class RegistroDeSesionesTests(TestCase):
    def test_inicio_de_sesion_exitoso_se_registra_con_fecha_e_ip(self):
        usuario = crear_usuario('ana', 'Mesero')
        self.client.post(
            reverse('accounts:login'), {'username': 'ana', 'password': CLAVE}, REMOTE_ADDR='10.0.0.7',
        )
        registro = RegistroAuditoria.objects.get(tipo=RegistroAuditoria.INICIO_SESION_EXITOSO)
        self.assertEqual(registro.usuario, usuario)
        self.assertEqual(registro.nombre_usuario, 'ana')
        self.assertEqual(registro.ip, '10.0.0.7')
        self.assertIsNotNone(registro.fecha_hora)

    def test_inicio_de_sesion_fallido_se_registra_sin_guardar_la_clave(self):
        crear_usuario('ana', 'Mesero')
        self.client.post(
            reverse('accounts:login'), {'username': 'ana', 'password': 'intento-erroneo'}, REMOTE_ADDR='10.0.0.8',
        )
        registro = RegistroAuditoria.objects.get(tipo=RegistroAuditoria.INICIO_SESION_FALLIDO)
        self.assertEqual(registro.nombre_usuario, 'ana')
        self.assertEqual(registro.ip, '10.0.0.8')
        self.assertNotIn('intento-erroneo', registro.detalle)

    def test_fallo_con_usuario_inexistente_tambien_se_registra(self):
        self.client.post(reverse('accounts:login'), {'username': 'nadie', 'password': 'x'})
        registro = RegistroAuditoria.objects.get(tipo=RegistroAuditoria.INICIO_SESION_FALLIDO)
        self.assertEqual(registro.nombre_usuario, 'nadie')
        self.assertIsNone(registro.usuario)


class AccesoDenegadoTests(TestCase):
    def test_un_403_registra_ruta_usuario_y_hora(self):
        mesero = crear_usuario('ana', 'Mesero')
        self.client.force_login(mesero)
        respuesta = self.client.get(reverse('auditoria:lista'))
        self.assertEqual(respuesta.status_code, 403)
        registro = RegistroAuditoria.objects.get(tipo=RegistroAuditoria.ACCESO_DENEGADO)
        self.assertEqual(registro.usuario, mesero)
        self.assertEqual(registro.ruta, reverse('auditoria:lista'))
        self.assertIsNotNone(registro.fecha_hora)


class ConsultaDeRegistrosTests(TestCase):
    def test_solo_el_superadmin_accede_a_los_registros(self):
        for rol in ('Mesero', 'Auditor'):
            cliente = self.client_class()
            cliente.force_login(crear_usuario(f'u_{rol.lower()}', rol))
            self.assertEqual(cliente.get(reverse('auditoria:lista')).status_code, 403)
        self.client.force_login(crear_usuario('root', 'SuperAdmin'))
        self.assertEqual(self.client.get(reverse('auditoria:lista')).status_code, 200)

    def test_filtra_por_tipo(self):
        admin = crear_usuario('root', 'SuperAdmin')
        registrar(RegistroAuditoria.CAMBIO_ROL, detalle='cambio-visible')
        registrar(RegistroAuditoria.INICIO_SESION_FALLIDO, detalle='fallo-oculto', nombre_usuario='x')
        self.client.force_login(admin)
        respuesta = self.client.get(reverse('auditoria:lista'), {'tipo': RegistroAuditoria.CAMBIO_ROL})
        self.assertContains(respuesta, 'cambio-visible')
        self.assertNotContains(respuesta, 'fallo-oculto')
