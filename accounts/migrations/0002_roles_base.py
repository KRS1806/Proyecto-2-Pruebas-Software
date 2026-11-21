from django.db import migrations

from accounts.permisos import NOMBRES_PERMISOS, PERMISOS_POR_ROL_BASE


def crear_roles_base(apps, schema_editor):
    Permiso = apps.get_model('accounts', 'Permiso')
    Rol = apps.get_model('accounts', 'Rol')
    permisos = {
        codigo: Permiso.objects.create(codigo=codigo, nombre=nombre)
        for codigo, nombre in NOMBRES_PERMISOS.items()
    }
    for nombre_rol, codigos in PERMISOS_POR_ROL_BASE.items():
        rol = Rol.objects.create(nombre=nombre_rol, es_base=True)
        rol.permisos.set([permisos[codigo] for codigo in codigos])


def eliminar_roles_base(apps, schema_editor):
    apps.get_model('accounts', 'Rol').objects.filter(es_base=True).delete()
    apps.get_model('accounts', 'Permiso').objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [('accounts', '0001_initial')]
    operations = [migrations.RunPython(crear_roles_base, eliminar_roles_base)]
