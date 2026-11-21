from django.db import migrations

CANTIDAD_DE_MESAS = 10


def crear_mesas(apps, schema_editor):
    Mesa = apps.get_model('restaurante', 'Mesa')
    for numero in range(1, CANTIDAD_DE_MESAS + 1):
        Mesa.objects.get_or_create(numero=numero, defaults={'capacidad': 4})


def eliminar_mesas(apps, schema_editor):
    apps.get_model('restaurante', 'Mesa').objects.filter(numero__lte=CANTIDAD_DE_MESAS).delete()


class Migration(migrations.Migration):
    dependencies = [('restaurante', '0001_initial')]
    operations = [migrations.RunPython(crear_mesas, eliminar_mesas)]
