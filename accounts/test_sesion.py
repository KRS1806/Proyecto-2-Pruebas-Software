from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.fabricas import crear_usuario


class InicioYCierreDeSesionTests(TestCase):
    def setUp(self):
        self.usuario = crear_usuario('ana', 'Mesero')

    def iniciar_sesion(self, clave='Clave-segura-123'):
        return self.client.post(reverse('accounts:login'), {'username': 'ana', 'password': clave})

    def test_login_correcto_redirige_al_inicio(self):
        self.assertRedirects(self.iniciar_sesion(), reverse('inicio'))

    def test_login_con_clave_incorrecta_no_crea_sesion(self):
        respuesta = self.iniciar_sesion(clave='incorrecta')
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_guarda_el_ultimo_inicio_de_sesion(self):
        self.assertIsNone(self.usuario.last_login)
        self.iniciar_sesion()
        self.usuario.refresh_from_db()
        self.assertIsNotNone(self.usuario.last_login)

    def test_usuario_inactivo_no_puede_entrar(self):
        self.usuario.activo = False
        self.usuario.save()
        self.iniciar_sesion()
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_cierra_la_sesion(self):
        self.iniciar_sesion()
        self.client.post(reverse('accounts:logout'))
        self.assertEqual(self.client.get(reverse('inicio')).status_code, 302)

    def test_cada_peticion_renueva_el_plazo_de_la_sesion(self):
        self.iniciar_sesion()
        Session.objects.update(expire_date=timezone.now() + timedelta(seconds=5))
        self.client.get(reverse('inicio'))
        restante = Session.objects.get().expire_date - timezone.now()
        self.assertGreater(restante, timedelta(seconds=50))


class FormularioDeLoginTests(TestCase):
    def test_el_formulario_incluye_token_csrf(self):
        self.assertContains(self.client.get(reverse('accounts:login')), 'csrfmiddlewaretoken')


class HstsTests(TestCase):
    def test_hsts_solo_cuando_se_usa_https(self):
        respuesta = self.client.get(reverse('accounts:login'))
        if settings.USA_HTTPS:
            self.assertIn('Strict-Transport-Security', respuesta)
        else:
            self.assertNotIn('Strict-Transport-Security', respuesta)


class PaginasDeErrorTests(TestCase):
    def test_pagina_404_no_expone_trazas(self):
        crear_usuario('ana', 'Mesero')
        self.client.post(reverse('accounts:login'), {'username': 'ana', 'password': 'Clave-segura-123'})
        respuesta = self.client.get('/ruta-que-no-existe/')
        self.assertEqual(respuesta.status_code, 404)
        self.assertNotContains(respuesta, 'Traceback', status_code=404)
        self.assertNotContains(respuesta, 'urlpatterns', status_code=404)
