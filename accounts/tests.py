from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.test import RequestFactory, TestCase

from accounts.decoradores import permiso_requerido, solo_superadmin
from accounts.models import Permiso, Rol
from accounts.permisos import BORRAR, CREAR, EDITAR, VER_REPORTES

Usuario = get_user_model()


def crear_usuario(nombre_usuario, rol, clave='Clave-segura-123'):
    return Usuario.objects.create_user(
        nombre_usuario=nombre_usuario,
        correo=f'{nombre_usuario}@ejemplo.com',
        nombre_completo=f'Usuario {nombre_usuario}',
        identificacion=f'ID-{nombre_usuario}',
        rol=Rol.objects.get(nombre=rol),
        password=clave,
    )


class ContrasenaTests(TestCase):
    def test_la_contrasena_verifica(self):
        usuario = crear_usuario('ana', 'Mesero')
        self.assertTrue(usuario.check_password('Clave-segura-123'))
        self.assertFalse(usuario.check_password('otra'))


class RolesBaseTests(TestCase):
    def test_existen_los_cuatro_permisos_independientes(self):
        self.assertEqual(
            set(Permiso.objects.values_list('codigo', flat=True)),
            {CREAR, EDITAR, BORRAR, VER_REPORTES},
        )

    def test_cada_rol_base_tiene_los_permisos_esperados(self):
        esperados = {
            'SuperAdmin': {CREAR, EDITAR, BORRAR, VER_REPORTES},
            'Auditor': set(),
            'Mesero': {CREAR, EDITAR, BORRAR, VER_REPORTES},
        }
        self.assertEqual(set(Rol.objects.values_list('nombre', flat=True)), set(esperados))
        for nombre, codigos in esperados.items():
            with self.subTest(rol=nombre):
                rol = Rol.objects.get(nombre=nombre)
                self.assertEqual(set(rol.permisos.values_list('codigo', flat=True)), codigos)

    def test_los_permisos_se_asignan_a_roles_no_a_usuarios(self):
        campos = {campo.name for campo in Usuario._meta.get_fields()}
        self.assertNotIn('permisos', campos)
        self.assertIn('rol', campos)


class PermisosDelUsuarioTests(TestCase):
    def test_tiene_permiso_segun_su_rol(self):
        mesero = crear_usuario('ana', 'Mesero')
        auditor = crear_usuario('luis', 'Auditor')
        self.assertTrue(mesero.tiene_permiso(CREAR))
        self.assertFalse(auditor.tiene_permiso(CREAR))

    def test_es_superadmin(self):
        self.assertTrue(crear_usuario('root', 'SuperAdmin').es_superadmin)
        self.assertFalse(crear_usuario('ana', 'Mesero').es_superadmin)

    def test_usuario_inactivo_no_esta_activo(self):
        usuario = crear_usuario('ana', 'Mesero')
        usuario.activo = False
        self.assertFalse(usuario.is_active)


class DecoradoresTests(TestCase):
    def setUp(self):
        self.fabrica = RequestFactory()

    def vista(self, request):
        return HttpResponse('ok')

    def peticion(self, usuario):
        request = self.fabrica.get('/')
        request.user = usuario
        return request

    def test_permiso_requerido_permite_con_permiso(self):
        usuario = crear_usuario('ana', 'Mesero')
        respuesta = permiso_requerido(CREAR)(self.vista)(self.peticion(usuario))
        self.assertEqual(respuesta.status_code, 200)

    def test_permiso_requerido_lanza_403_sin_permiso(self):
        usuario = crear_usuario('luis', 'Auditor')
        with self.assertRaises(PermissionDenied):
            permiso_requerido(CREAR)(self.vista)(self.peticion(usuario))

    def test_solo_superadmin_rechaza_a_los_demas_roles(self):
        with self.assertRaises(PermissionDenied):
            solo_superadmin(self.vista)(self.peticion(crear_usuario('ana', 'Mesero')))
        respuesta = solo_superadmin(self.vista)(self.peticion(crear_usuario('root', 'SuperAdmin')))
        self.assertEqual(respuesta.status_code, 200)
