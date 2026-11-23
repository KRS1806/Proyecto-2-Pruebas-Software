from django.test import TestCase
from django.urls import reverse

from accounts.fabricas import crear_usuario
from accounts.forms import UsuarioForm
from accounts.models import Permiso, Rol, Usuario
from accounts.permisos import CREAR, ROL_SUPERADMIN
from auditoria.models import RegistroAuditoria


def datos_edicion(usuario, **cambios):
    datos = {
        'nombre_usuario': usuario.nombre_usuario,
        'correo': usuario.correo,
        'nombre_completo': usuario.nombre_completo,
        'identificacion': usuario.identificacion,
        'rol': usuario.rol_id,
        'activo': 'on',
    }
    datos.update(cambios)
    return {campo: valor for campo, valor in datos.items() if valor is not None}


class RolesBaseProtegidosTests(TestCase):
    def setUp(self):
        self.client.force_login(crear_usuario('root', 'SuperAdmin'))

    def test_el_nombre_de_un_rol_base_no_se_puede_cambiar(self):
        rol = Rol.objects.get(nombre=ROL_SUPERADMIN)
        permisos = list(rol.permisos.values_list('pk', flat=True))
        self.client.post(reverse('accounts:rol_editar', args=[rol.pk]), {'nombre': 'Otro', 'permisos': permisos})
        rol.refresh_from_db()
        self.assertEqual(rol.nombre, ROL_SUPERADMIN)

    def test_los_permisos_de_un_rol_base_si_se_pueden_editar(self):
        rol = Rol.objects.get(nombre='Auditor')
        permiso = Permiso.objects.get(codigo=CREAR)
        self.client.post(reverse('accounts:rol_editar', args=[rol.pk]), {'nombre': 'Auditor', 'permisos': [permiso.pk]})
        self.assertEqual(rol.codigos_permisos(), [CREAR])

    def test_el_nombre_de_un_rol_propio_si_se_puede_cambiar_y_queda_auditado(self):
        rol = Rol.objects.create(nombre='Cajero')
        self.client.post(reverse('accounts:rol_editar', args=[rol.pk]), {'nombre': 'Cajero 2', 'permisos': []})
        rol.refresh_from_db()
        self.assertEqual(rol.nombre, 'Cajero 2')
        self.assertTrue(
            RegistroAuditoria.objects.filter(tipo=RegistroAuditoria.CAMBIO_ROL, detalle__contains='Cajero 2').exists()
        )


class CuentaPropiaTests(TestCase):
    def setUp(self):
        self.admin = crear_usuario('root', 'SuperAdmin')
        self.client.force_login(self.admin)

    def editar(self, usuario, **cambios):
        return self.client.post(reverse('accounts:usuario_editar', args=[usuario.pk]), datos_edicion(usuario, **cambios))

    def test_no_puede_cambiarse_su_propio_rol(self):
        respuesta = self.editar(self.admin, rol=Rol.objects.get(nombre='Auditor').pk)
        self.assertContains(respuesta, 'No puede cambiar su propio rol.')
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol.nombre, ROL_SUPERADMIN)

    def test_no_puede_desactivarse_a_si_mismo(self):
        respuesta = self.editar(self.admin, activo=None)
        self.assertContains(respuesta, 'No puede desactivar su propio usuario.')
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.activo)

    def test_si_puede_editar_sus_datos_sin_tocar_rol_ni_estado(self):
        self.editar(self.admin, nombre_completo='Nuevo Nombre')
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.nombre_completo, 'Nuevo Nombre')

    def test_puede_bajar_a_otro_superadmin_porque_queda_uno_activo(self):
        otro = crear_usuario('segundo', 'SuperAdmin')
        mesero = Rol.objects.get(nombre='Mesero')
        self.editar(otro, rol=mesero.pk)
        otro.refresh_from_db()
        self.assertEqual(otro.rol, mesero)

    def test_no_puede_eliminarse_a_si_mismo(self):
        self.client.post(reverse('accounts:usuario_borrar', args=[self.admin.pk]))
        self.assertTrue(Usuario.objects.filter(pk=self.admin.pk).exists())


class UltimoSuperadminTests(TestCase):
    def test_no_se_puede_quitar_el_rol_ni_desactivar_al_unico_superadmin(self):
        crear_usuario('root', 'SuperAdmin')
        mesero = Rol.objects.get(nombre='Mesero')
        for cambio in ({'rol': mesero.pk}, {'activo': None}):
            unico = Usuario.objects.get(nombre_usuario='root')
            formulario = UsuarioForm(datos_edicion(unico, **cambio), instance=unico)
            self.assertFalse(formulario.is_valid(), cambio)
            self.assertIn('Debe existir al menos un SuperAdmin activo.', formulario.non_field_errors())

    def test_un_superadmin_inactivo_no_cuenta_como_respaldo(self):
        unico = crear_usuario('root', 'SuperAdmin')
        respaldo = crear_usuario('respaldo', 'SuperAdmin')
        respaldo.activo = False
        respaldo.save()
        formulario = UsuarioForm(
            datos_edicion(unico, rol=Rol.objects.get(nombre='Mesero').pk), instance=unico,
        )
        self.assertFalse(formulario.is_valid())

    def test_con_otro_superadmin_activo_si_se_permite(self):
        unico = crear_usuario('root', 'SuperAdmin')
        crear_usuario('respaldo', 'SuperAdmin')
        formulario = UsuarioForm(datos_edicion(unico, activo=None), instance=unico)
        self.assertTrue(formulario.is_valid(), formulario.errors)


class ConsultasDePermisosTests(TestCase):
    def test_los_permisos_se_consultan_una_sola_vez_por_usuario(self):
        crear_usuario('ana', 'Mesero')
        mesero = Usuario.objects.get(nombre_usuario='ana')
        with self.assertNumQueries(1):
            mesero.tiene_permiso(CREAR)
            mesero.tiene_permiso('editar')
            mesero.codigos_permisos()

    def test_el_rol_se_carga_junto_con_el_usuario(self):
        crear_usuario('ana', 'Mesero')
        with self.assertNumQueries(1):
            self.assertEqual(Usuario.objects.get(nombre_usuario='ana').rol.nombre, 'Mesero')
