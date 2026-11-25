"""Suite de pruebas automatizadas de seguridad (UTN-10).

Cada caso indica su identificador (TC-xx), la categoría OWASP y el resultado esperado.
Ejecución: pytest pruebas_seguridad
"""
import os
import pathlib
import re
import subprocess
import sys
from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.models import Session
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Permiso, Rol, Usuario
from accounts.fabricas import crear_usuario
from auditoria.models import RegistroAuditoria
from auditoria.servicio import MAXIMO_INTENTOS_FALLIDOS, registrar
from restaurante import servicios
from restaurante.models import Mesa, Platillo
from restaurante.fabricas import crear_platillo

CLAVE = 'Clave-segura-123'
RUTAS_PROTEGIDAS = [
    '/',
    '/cuentas/usuarios/',
    '/cuentas/usuarios/nuevo/',
    '/cuentas/roles/',
    '/auditoria/',
    '/platillos/',
    '/pedidos/',
    '/reportes/cierre-del-dia/',
]


class InyeccionSqlTests(TestCase):
    def test_tc01_sql_injection_en_el_inicio_de_sesion(self):
        """TC-01 | A03:2021 Injection | ' OR '1'='1 en el usuario | Acceso denegado o error controlado."""
        crear_usuario('ana', 'Mesero')
        for carga in ("' OR '1'='1", "ana' --", "' OR 1=1 --", "admin'/*"):
            cliente = Client()
            respuesta = cliente.post(reverse('accounts:login'), {'username': carga, 'password': "' OR '1'='1"})
            self.assertEqual(respuesta.status_code, 200)
            self.assertNotIn('_auth_user_id', cliente.session)

    def test_tc02_sql_injection_union_en_la_busqueda(self):
        """TC-02 | A03:2021 Injection | ' UNION SELECT ... -- en la búsqueda | Sin datos expuestos."""
        crear_usuario('ana', 'Mesero')
        crear_platillo()
        self.client.force_login(crear_usuario('luis', 'Auditor'))
        cargas = [
            "' UNION SELECT contrasena_hash,2,3,4,5,6 FROM usuarios --",
            "x' UNION SELECT NULL,NULL,NULL --",
            "'; DROP TABLE platillos; --",
        ]
        for url in (reverse('restaurante:platillos'), reverse('accounts:usuarios')):
            for carga in cargas:
                respuesta = self.client.get(url, {'q': carga})
                self.assertEqual(respuesta.status_code, 200)
                self.assertNotContains(respuesta, 'argon2')
        self.assertEqual(Platillo.objects.count(), 1)

    def test_tc15_sql_injection_en_parametros_de_reportes_y_filtros(self):
        """TC-15 | A03:2021 Injection | Carga SQL en fecha y estado | Sin error 500 ni alteración de datos."""
        self.client.force_login(crear_usuario('ana', 'Mesero'))
        respuesta = self.client.get(reverse('restaurante:cierre_del_dia'), {'fecha': "2026-01-01' OR '1'='1"})
        self.assertEqual(respuesta.status_code, 200)
        respuesta = self.client.get(reverse('restaurante:pedidos'), {'estado': "tomado' OR '1'='1"})
        self.assertEqual(respuesta.status_code, 200)


class XssTests(TestCase):
    def test_tc03_xss_reflejado_en_un_parametro_de_la_url(self):
        """TC-03 | A03:2021 Injection (XSS) | <script>alert(1)</script> en la URL | El script no se ejecuta."""
        self.client.force_login(crear_usuario('luis', 'Auditor'))
        carga = '<script>alert(1)</script>'
        for url in (reverse('restaurante:platillos'), reverse('accounts:usuarios')):
            respuesta = self.client.get(url, {'q': carga})
            self.assertNotContains(respuesta, carga)
            self.assertContains(respuesta, '&lt;script&gt;alert(1)&lt;/script&gt;')

    def test_tc04_xss_almacenado_en_un_campo_de_texto(self):
        """TC-04 | A03:2021 Injection (XSS) | <img src=x onerror=alert(1)> guardado | Sin ejecución al mostrarlo."""
        carga = '<img src=x onerror=alert(1)>'
        admin = crear_usuario('root', 'SuperAdmin')
        self.client.force_login(admin)
        self.client.post(reverse('restaurante:platillo_crear'), {
            'codigo': 'XSS1', 'nombre': carga, 'descripcion': carga,
            'categoria': Platillo.BEBIDAS, 'precio': '500', 'disponible': 'on',
        })
        malicioso = crear_usuario('xss', 'Auditor')
        malicioso.nombre_completo = carga
        malicioso.save()
        registrar(RegistroAuditoria.INICIO_SESION_FALLIDO, nombre_usuario=carga, detalle=carga)
        for url in (reverse('restaurante:platillos'), reverse('accounts:usuarios'), reverse('auditoria:lista')):
            respuesta = self.client.get(url)
            self.assertNotContains(respuesta, carga, msg_prefix=url)
            self.assertContains(respuesta, '&lt;img src=x onerror=alert(1)&gt;', msg_prefix=url)

    def test_tc16_las_plantillas_no_usan_html_sin_escapar(self):
        """TC-16 | A03:2021 Injection (XSS DOM) | Búsqueda en plantillas | Sin |safe, autoescape off ni innerHTML."""
        raiz = pathlib.Path(settings.BASE_DIR)
        for plantilla in list((raiz / 'templates').rglob('*.html')):
            texto = plantilla.read_text(encoding='utf-8')
            for patron in ('|safe', 'autoescape off', 'mark_safe', 'innerHTML', '<script'):
                self.assertNotIn(patron, texto, f'{plantilla.name} contiene {patron}')
        self.assertFalse(list((raiz / 'static').rglob('*.js')))


class SesionTests(TestCase):
    def test_tc05_sesion_cerrada_tras_mas_de_60_segundos_de_inactividad(self):
        """TC-05 | A07:2021 Identification and Authentication Failures | Inactividad > 60 s | Sesión cerrada."""
        crear_usuario('ana', 'Mesero')
        self.client.post(reverse('accounts:login'), {'username': 'ana', 'password': CLAVE})
        self.assertEqual(self.client.get(reverse('inicio')).status_code, 200)
        Session.objects.update(expire_date=timezone.now() - timedelta(seconds=1))
        respuesta = self.client.get(reverse('inicio'))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse('accounts:login'), respuesta['Location'])
        self.assertEqual(settings.SESSION_COOKIE_AGE, 60)

    def test_tc09_cookie_de_sesion_httponly_y_sin_datos_sensibles(self):
        """TC-09 | A02:2021 Cryptographic Failures | Inspeccionar la cookie | Sin datos sensibles; HttpOnly."""
        crear_usuario('ana', 'Mesero')
        respuesta = self.client.post(reverse('accounts:login'), {'username': 'ana', 'password': CLAVE})
        cookie = respuesta.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['samesite'], 'Lax')
        for dato in ('ana', 'ana@ejemplo.com', 'Mesero', CLAVE):
            self.assertNotIn(dato, cookie.value)
        self.assertEqual(settings.SESSION_COOKIE_SECURE, settings.USA_HTTPS)

    def test_tc12_ninguna_ruta_es_accesible_sin_sesion(self):
        """TC-12 | A01:2021 Broken Access Control | Acceso anónimo a cada ruta | Redirige al inicio de sesión."""
        for ruta in RUTAS_PROTEGIDAS:
            respuesta = self.client.get(ruta)
            self.assertEqual(respuesta.status_code, 302, ruta)
            self.assertTrue(respuesta['Location'].startswith(reverse('accounts:login')), ruta)


class ControlDeAccesoTests(TestCase):
    def test_tc06_roles_sin_permiso_entran_directo_a_las_urls_de_administracion(self):
        """TC-06 | A01:2021 Broken Access Control | Auditor y Mesero abren /cuentas/roles/ | HTTP 403."""
        rutas = ('/cuentas/roles/', '/cuentas/roles/nuevo/', '/auditoria/')
        for rol in ('Auditor', 'Mesero'):
            cliente = self.client_class()
            cliente.force_login(crear_usuario(f'u_{rol.lower()}', rol))
            for ruta in rutas:
                self.assertEqual(cliente.get(ruta).status_code, 403, f'{rol} {ruta}')

    def test_tc07_rol_sin_permiso_intenta_borrar_un_usuario(self):
        """TC-07 | A01:2021 Broken Access Control | Mesero y Auditor borran un usuario por POST | HTTP 403."""
        objetivo = crear_usuario('objetivo', 'Auditor')
        for rol in ('Mesero', 'Auditor'):
            cliente = self.client_class()
            cliente.force_login(crear_usuario(f'u_{rol.lower()}', rol))
            respuesta = cliente.post(reverse('accounts:usuario_borrar', args=[objetivo.pk]))
            self.assertEqual(respuesta.status_code, 403, rol)
        self.assertTrue(Usuario.objects.filter(pk=objetivo.pk).exists())

    def test_tc13_el_auditor_no_puede_escribir_en_el_dominio(self):
        """TC-13 | A01:2021 Broken Access Control | Auditor escribe en platillos y pedidos | HTTP 403."""
        platillo = crear_platillo()
        mesa = Mesa.objects.get(numero=1)
        pedido = servicios.abrir_pedido(Mesa.objects.get(numero=2), crear_usuario('ana', 'Mesero'))
        self.client.force_login(crear_usuario('luis', 'Auditor'))
        acciones = [
            self.client.post(reverse('restaurante:platillo_crear'), {'codigo': 'Z1'}),
            self.client.post(reverse('restaurante:platillo_editar', args=[platillo.pk]), {'codigo': 'Z1'}),
            self.client.post(reverse('restaurante:platillo_borrar', args=[platillo.pk])),
            self.client.post(reverse('restaurante:pedido_abrir'), {'mesa': mesa.pk}),
            self.client.post(reverse('restaurante:pedido_agregar', args=[pedido.pk]), {'platillo': platillo.pk, 'cantidad': 1}),
            self.client.post(reverse('restaurante:pedido_avanzar', args=[pedido.pk])),
            self.client.post(reverse('restaurante:pedido_borrar', args=[pedido.pk])),
        ]
        for respuesta in acciones:
            self.assertEqual(respuesta.status_code, 403)
        self.assertTrue(Platillo.objects.filter(pk=platillo.pk).exists())
        self.assertEqual(pedido.detalles.count(), 0)

    def test_tc14_el_rol_no_puede_escalar_sus_propios_permisos(self):
        """TC-14 | A01:2021 Broken Access Control | Mesero edita su rol | HTTP 403 y rol sin cambios."""
        mesero = crear_usuario('ana', 'Mesero')
        self.client.force_login(mesero)
        rol = Rol.objects.get(nombre='Auditor')
        respuesta = self.client.post(reverse('accounts:rol_editar', args=[rol.pk]), {'nombre': 'Auditor', 'permisos': list(Permiso.objects.values_list('pk', flat=True))})
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(rol.permisos.count(), 0)

    def test_tc17_la_pagina_403_no_expone_datos_ni_trazas(self):
        """TC-17 | A05:2021 Security Misconfiguration | Página de error 403 | Sin trazas ni rutas internas."""
        self.client.force_login(crear_usuario('luis', 'Auditor'))
        respuesta = self.client.get('/cuentas/roles/')
        self.assertContains(respuesta, 'Acceso denegado', status_code=403)
        for fuga in ('Traceback', 'PermissionDenied', 'accounts/views.py', 'settings.py'):
            self.assertNotContains(respuesta, fuga, status_code=403)


class CsrfTests(TestCase):
    def test_tc08_formulario_modificador_sin_token(self):
        """TC-08 | A01:2021 Broken Access Control (CSRF) | POST sin token | Solicitud rechazada."""
        mesero = crear_usuario('ana', 'Mesero')
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(mesero)
        respuesta = cliente.post(reverse('restaurante:platillo_crear'), {
            'codigo': 'CSRF1', 'nombre': 'Intruso', 'categoria': Platillo.BEBIDAS, 'precio': '10', 'disponible': 'on',
        })
        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(Platillo.objects.filter(codigo='CSRF1').exists())

    def test_tc18_las_acciones_destructivas_rechazan_get(self):
        """TC-18 | A01:2021 Broken Access Control (CSRF) | GET a rutas de borrado | HTTP 405."""
        platillo = crear_platillo()
        objetivo = crear_usuario('objetivo', 'Mesero')
        rol = Rol.objects.create(nombre='Cajero')
        self.client.force_login(crear_usuario('root', 'SuperAdmin'))
        for ruta in (
            reverse('restaurante:platillo_borrar', args=[platillo.pk]),
            reverse('accounts:usuario_borrar', args=[objetivo.pk]),
            reverse('accounts:rol_borrar', args=[rol.pk]),
            reverse('accounts:logout'),
        ):
            self.assertEqual(self.client.get(ruta).status_code, 405, ruta)


class EncabezadosYClavesTests(TestCase):
    def test_tc10_encabezados_de_seguridad(self):
        """TC-10 | A05:2021 Security Misconfiguration | curl -I a la URL | CSP, X-Frame-Options y nosniff."""
        for ruta in (reverse('accounts:login'), '/ruta-inexistente/'):
            respuesta = self.client.get(ruta)
            self.assertIn("default-src 'self'", respuesta['Content-Security-Policy'])
            self.assertIn("frame-ancestors 'none'", respuesta['Content-Security-Policy'])
            self.assertEqual(respuesta['X-Frame-Options'], 'DENY')
            self.assertEqual(respuesta['X-Content-Type-Options'], 'nosniff')

    def test_tc11_las_contrasenas_usan_argon2id(self):
        """TC-11 | A02:2021 Cryptographic Failures | Hash guardado en la BD | Argon2id, nunca MD5/SHA-1/SHA-256."""
        usuario = crear_usuario('ana', 'Mesero')
        usuario.refresh_from_db()
        self.assertTrue(usuario.password.startswith('argon2$argon2id$'))
        self.assertNotIn(CLAVE, usuario.password)
        self.assertEqual(settings.PASSWORD_HASHERS, ['django.contrib.auth.hashers.Argon2PasswordHasher'])


class BloqueoDeCuentaTests(TestCase):
    def _fallar(self, cliente, nombre, veces):
        for _ in range(veces):
            cliente.post(reverse('accounts:login'), {'username': nombre, 'password': 'incorrecta'})

    def test_tc19_la_cuenta_se_bloquea_tras_intentos_fallidos_consecutivos(self):
        """TC-19 | A07:2021 Identification and Authentication Failures | Fuerza bruta de contraseña | Cuenta bloqueada."""
        crear_usuario('ana', 'Mesero')
        cliente = Client()
        self._fallar(cliente, 'ana', MAXIMO_INTENTOS_FALLIDOS)
        respuesta = cliente.post(reverse('accounts:login'), {'username': 'ana', 'password': CLAVE})
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('_auth_user_id', cliente.session)
        self.assertContains(respuesta, 'Demasiados intentos fallidos')

    def test_tc20_el_bloqueo_es_por_cuenta_y_los_intentos_bloqueados_no_lo_extienden(self):
        """TC-20 | A07:2021 | Bloqueo de una cuenta | Otras cuentas siguen entrando; el bloqueo expira."""
        crear_usuario('ana', 'Mesero')
        crear_usuario('luis', 'Auditor')
        cliente = Client()
        self._fallar(cliente, 'ana', MAXIMO_INTENTOS_FALLIDOS + 3)
        otro = Client()
        otro.post(reverse('accounts:login'), {'username': 'luis', 'password': CLAVE})
        self.assertIn('_auth_user_id', otro.session)
        credenciales = RegistroAuditoria.objects.filter(
            tipo=RegistroAuditoria.INICIO_SESION_FALLIDO, nombre_usuario='ana', detalle='Credenciales inválidas',
        )
        self.assertEqual(credenciales.count(), MAXIMO_INTENTOS_FALLIDOS)
        RegistroAuditoria.objects.filter(nombre_usuario='ana').update(fecha_hora=timezone.now() - timedelta(hours=1))
        cliente.post(reverse('accounts:login'), {'username': 'ana', 'password': CLAVE})
        self.assertIn('_auth_user_id', cliente.session)


class AuditoriaDeCsrfTests(TestCase):
    def test_tc21_un_rechazo_por_csrf_queda_en_la_auditoria(self):
        """TC-21 | A09:2021 Security Logging and Monitoring Failures | POST sin token | 403 registrado."""
        mesero = crear_usuario('ana', 'Mesero')
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(mesero)
        respuesta = cliente.post(reverse('restaurante:platillo_crear'), {})
        self.assertContains(respuesta, 'Acceso denegado', status_code=403)
        for fuga in ('Traceback', 'CSRF verification failed', 'settings.py'):
            self.assertNotContains(respuesta, fuga, status_code=403)
        registro = RegistroAuditoria.objects.get(tipo=RegistroAuditoria.ACCESO_DENEGADO)
        self.assertEqual(registro.nombre_usuario, 'ana')
        self.assertEqual(registro.ruta, reverse('restaurante:platillo_crear'))


class ConfiguracionYPlantillasTests(TestCase):
    def test_tc22_con_https_las_cookies_son_secure_y_hay_hsts(self):
        """TC-22 | A02:2021 Cryptographic Failures | DJANGO_HTTPS=true | Cookies Secure, HSTS y redirección."""
        codigo = (
            'from config import settings as s; '
            'print(s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE, s.SECURE_SSL_REDIRECT, s.SECURE_HSTS_SECONDS > 0)'
        )
        salida = subprocess.run(
            [sys.executable, '-c', codigo], env={**os.environ, 'DJANGO_HTTPS': 'true'},
            cwd=settings.BASE_DIR, capture_output=True, text=True, check=True,
        ).stdout.strip()
        self.assertEqual(salida, 'True True True True')

    def test_tc23_las_plantillas_no_usan_estilos_ni_eventos_en_linea(self):
        """TC-23 | A05:2021 Security Misconfiguration | style=, <style> y on*= en plantillas | Ninguno (CSP)."""
        patron = re.compile(r'<style|\sstyle\s*=|\son[a-z]+\s*=', re.IGNORECASE)
        for plantilla in (pathlib.Path(settings.BASE_DIR) / 'templates').rglob('*.html'):
            self.assertIsNone(patron.search(plantilla.read_text(encoding='utf-8')), plantilla.name)

    def test_tc24_xss_almacenado_en_roles(self):
        """TC-24 | A03:2021 Injection (XSS) | Carga en nombre y descripción de un rol | Escapada al mostrarse."""
        carga = '<img src=x onerror=alert(1)>'
        self.client.force_login(crear_usuario('root', 'SuperAdmin'))
        Rol.objects.create(nombre=carga, descripcion=carga)
        respuesta = self.client.get(reverse('accounts:roles'))
        self.assertNotContains(respuesta, carga)
        self.assertContains(respuesta, '&lt;img src=x onerror=alert(1)&gt;')
