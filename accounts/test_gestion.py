from django.test import TestCase
from django.urls import reverse

from accounts.fabricas import crear_usuario
from accounts.models import Permiso, Rol, Usuario
from accounts.permisos import CREAR, VER_REPORTES
from auditoria.models import RegistroAuditoria

CLAVE_NUEVA = 'Otra-clave-segura-456'


def datos_usuario(**cambios):
    datos = {
        'nombre_usuario': 'nuevo',
        'correo': 'nuevo@ejemplo.com',
        'nombre_completo': 'Usuario Nuevo',
        'identificacion': '1-1111-1111',
        'rol': Rol.objects.get(nombre='Mesero').pk,
        'activo': 'on',
        'password1': CLAVE_NUEVA,
        'password2': CLAVE_NUEVA,
    }
    datos.update(cambios)
    return datos


class ListaDeUsuariosTests(TestCase):
    def test_todos_los_roles_leen_la_lista_con_sus_columnas(self):
        crear_usuario('ana', 'Mesero')
        for rol in ('SuperAdmin', 'Auditor', 'Mesero'):
            cliente = self.client_class()
            cliente.force_login(crear_usuario(f'u_{rol.lower()}', rol))
            respuesta = cliente.get(reverse('accounts:usuarios'))
            self.assertEqual(respuesta.status_code, 200)
            for columna in ('Nombre', 'Identificación', 'Rol', 'Permisos', 'Último inicio de sesión'):
                self.assertContains(respuesta, columna)
            self.assertContains(respuesta, 'Usuario ana')

    def test_solo_el_superadmin_ve_las_acciones_de_escritura(self):
        crear_usuario('ana', 'Mesero')
        self.client.force_login(crear_usuario('luis', 'Auditor'))
        self.assertNotContains(self.client.get(reverse('accounts:usuarios')), 'Nuevo usuario')
        self.client.force_login(crear_usuario('root', 'SuperAdmin'))
        self.assertContains(self.client.get(reverse('accounts:usuarios')), 'Nuevo usuario')

    def test_la_busqueda_encuentra_por_nombre(self):
        crear_usuario('ana', 'Mesero')
        crear_usuario('luis', 'Auditor')
        self.client.force_login(crear_usuario('root', 'SuperAdmin'))
        respuesta = self.client.get(reverse('accounts:usuarios'), {'q': 'ana'})
        self.assertContains(respuesta, 'Usuario ana')
        self.assertNotContains(respuesta, 'Usuario luis')


class CrudDeUsuariosTests(TestCase):
    def setUp(self):
        self.admin = crear_usuario('root', 'SuperAdmin')
        self.client.force_login(self.admin)

    def test_superadmin_crea_un_usuario_con_su_rol(self):
        respuesta = self.client.post(reverse('accounts:usuario_crear'), datos_usuario())
        self.assertRedirects(respuesta, reverse('accounts:usuarios'))
        usuario = Usuario.objects.get(nombre_usuario='nuevo')
        self.assertEqual(usuario.rol.nombre, 'Mesero')
        self.assertTrue(usuario.check_password(CLAVE_NUEVA))

    def test_rechaza_clave_debil_y_claves_distintas(self):
        respuesta = self.client.post(reverse('accounts:usuario_crear'), datos_usuario(password1='123', password2='123'))
        self.assertEqual(respuesta.status_code, 200)
        respuesta = self.client.post(reverse('accounts:usuario_crear'), datos_usuario(password2='distinta'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Usuario.objects.filter(nombre_usuario='nuevo').exists())

    def test_rechaza_nombre_de_usuario_repetido(self):
        crear_usuario('nuevo', 'Mesero')
        datos = datos_usuario(correo='otro@ejemplo.com', identificacion='9-9999-9999')
        respuesta = self.client.post(reverse('accounts:usuario_crear'), datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(Usuario.objects.filter(nombre_usuario='nuevo').count(), 1)

    def test_editar_sin_clave_conserva_la_clave_actual(self):
        usuario = crear_usuario('ana', 'Mesero')
        datos = datos_usuario(
            nombre_usuario='ana', correo='ana@ejemplo.com', identificacion='ID-ana',
            nombre_completo='Ana Editada', password1='', password2='',
        )
        self.client.post(reverse('accounts:usuario_editar', args=[usuario.pk]), datos)
        usuario.refresh_from_db()
        self.assertEqual(usuario.nombre_completo, 'Ana Editada')
        self.assertTrue(usuario.check_password('Clave-segura-123'))

    def test_cambiar_el_rol_de_un_usuario_queda_en_auditoria(self):
        usuario = crear_usuario('ana', 'Mesero')
        datos = datos_usuario(
            nombre_usuario='ana', correo='ana@ejemplo.com', identificacion='ID-ana',
            rol=Rol.objects.get(nombre='Auditor').pk, password1='', password2='',
        )
        self.client.post(reverse('accounts:usuario_editar', args=[usuario.pk]), datos)
        registro = RegistroAuditoria.objects.get(tipo=RegistroAuditoria.CAMBIO_ROL)
        self.assertEqual(registro.usuario, self.admin)
        self.assertIn('ana', registro.detalle)
        self.assertIn('Auditor', registro.detalle)

    def test_superadmin_borra_un_usuario(self):
        usuario = crear_usuario('ana', 'Mesero')
        self.client.post(reverse('accounts:usuario_borrar', args=[usuario.pk]))
        self.assertFalse(Usuario.objects.filter(pk=usuario.pk).exists())

    def test_no_se_puede_borrar_a_si_mismo(self):
        self.client.post(reverse('accounts:usuario_borrar', args=[self.admin.pk]))
        self.assertTrue(Usuario.objects.filter(pk=self.admin.pk).exists())


class ControlDeAccesoUsuariosTests(TestCase):
    def test_roles_sin_permiso_no_pueden_crear_ni_editar_usuarios(self):
        objetivo = crear_usuario('objetivo', 'Mesero')
        for rol in ('Auditor', 'Mesero'):
            cliente = self.client_class()
            cliente.force_login(crear_usuario(f'u_{rol.lower()}', rol))
            self.assertEqual(cliente.get(reverse('accounts:usuario_crear')).status_code, 403)
            self.assertEqual(cliente.post(reverse('accounts:usuario_crear'), datos_usuario()).status_code, 403)
            self.assertEqual(cliente.get(reverse('accounts:usuario_editar', args=[objetivo.pk])).status_code, 403)
        self.assertFalse(Usuario.objects.filter(nombre_usuario='nuevo').exists())


class CrudDeRolesTests(TestCase):
    def setUp(self):
        self.admin = crear_usuario('root', 'SuperAdmin')
        self.client.force_login(self.admin)

    def test_superadmin_crea_un_rol_con_permisos(self):
        permisos = Permiso.objects.filter(codigo__in=[CREAR, VER_REPORTES]).values_list('pk', flat=True)
        respuesta = self.client.post(reverse('accounts:rol_crear'), {
            'nombre': 'Cajero', 'descripcion': 'Cobra pedidos', 'permisos': list(permisos),
        })
        self.assertRedirects(respuesta, reverse('accounts:roles'))
        rol = Rol.objects.get(nombre='Cajero')
        self.assertEqual(set(rol.permisos.values_list('codigo', flat=True)), {CREAR, VER_REPORTES})
        self.assertFalse(rol.es_base)

    def test_editar_permisos_de_un_rol_queda_en_auditoria(self):
        rol = Rol.objects.create(nombre='Cajero')
        permiso = Permiso.objects.get(codigo=CREAR)
        self.client.post(reverse('accounts:rol_editar', args=[rol.pk]), {
            'nombre': 'Cajero', 'descripcion': '', 'permisos': [permiso.pk],
        })
        registro = RegistroAuditoria.objects.get(tipo=RegistroAuditoria.CAMBIO_ROL)
        self.assertEqual(registro.usuario, self.admin)
        self.assertIn('Cajero', registro.detalle)
        self.assertIn(CREAR, registro.detalle)

    def test_editar_sin_cambios_no_genera_registro(self):
        rol = Rol.objects.create(nombre='Cajero')
        self.client.post(reverse('accounts:rol_editar', args=[rol.pk]), {'nombre': 'Cajero', 'descripcion': ''})
        self.assertFalse(RegistroAuditoria.objects.filter(tipo=RegistroAuditoria.CAMBIO_ROL).exists())

    def test_borrar_un_rol_personalizado(self):
        rol = Rol.objects.create(nombre='Cajero')
        self.client.post(reverse('accounts:rol_borrar', args=[rol.pk]))
        self.assertFalse(Rol.objects.filter(pk=rol.pk).exists())
        self.assertTrue(RegistroAuditoria.objects.filter(tipo=RegistroAuditoria.CAMBIO_ROL).exists())

    def test_los_roles_base_no_se_pueden_borrar(self):
        rol = Rol.objects.get(nombre='Auditor')
        self.client.post(reverse('accounts:rol_borrar', args=[rol.pk]))
        self.assertTrue(Rol.objects.filter(pk=rol.pk).exists())

    def test_un_rol_con_usuarios_no_se_puede_borrar(self):
        rol = Rol.objects.create(nombre='Cajero')
        Usuario.objects.create_user('caja', 'caja@ejemplo.com', 'Caja', 'ID-caja', rol, 'Clave-segura-123')
        self.client.post(reverse('accounts:rol_borrar', args=[rol.pk]))
        self.assertTrue(Rol.objects.filter(pk=rol.pk).exists())
