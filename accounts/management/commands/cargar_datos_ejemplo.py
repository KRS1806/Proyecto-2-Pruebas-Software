from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Rol, Usuario
from accounts.permisos import ROL_AUDITOR, ROL_MESERO, ROL_SUPERADMIN
from restaurante.models import Platillo

USUARIOS_EJEMPLO = [
    ('admin', 'admin@restaurante.test', 'Administrador General', '1-0001-0001', ROL_SUPERADMIN, 'Admin#Prueba-2026'),
    ('auditor', 'auditor@restaurante.test', 'Laura Auditora', '1-0002-0002', ROL_AUDITOR, 'Auditor#Prueba-2026'),
    ('mesero', 'mesero@restaurante.test', 'Marco Mesero', '1-0003-0003', ROL_MESERO, 'Mesero#Prueba-2026'),
]

PLATILLOS_EJEMPLO = [
    ('E001', 'Ceviche de pescado', 'Pescado fresco con limón y culantro', 'entradas', '3500.00', True),
    ('E002', 'Empanadas de queso', 'Tres unidades', 'entradas', '2200.00', True),
    ('P001', 'Casado con pollo', 'Arroz, frijoles, ensalada y plátano', 'platos_fuertes', '4500.00', True),
    ('P002', 'Arroz con camarones', 'Camarones salteados', 'platos_fuertes', '6800.00', True),
    ('P003', 'Gallo pinto', 'Con huevo y natilla', 'platos_fuertes', '2800.00', False),
    ('D001', 'Tres leches', 'Porción individual', 'postres', '2500.00', True),
    ('B001', 'Fresco natural', 'Mora, naranja o piña', 'bebidas', '1200.00', True),
    ('B002', 'Café chorreado', 'Taza de 8 oz', 'bebidas', '1000.00', True),
]


class Command(BaseCommand):
    help = 'Carga usuarios y platillos de ejemplo (datos ficticios). Es seguro ejecutarlo varias veces.'

    @transaction.atomic
    def handle(self, *args, **opciones):
        for nombre_usuario, correo, nombre, identificacion, rol, clave in USUARIOS_EJEMPLO:
            if Usuario.objects.filter(nombre_usuario=nombre_usuario).exists():
                continue
            Usuario.objects.create_user(
                nombre_usuario=nombre_usuario, correo=correo, nombre_completo=nombre,
                identificacion=identificacion, rol=Rol.objects.get(nombre=rol), password=clave,
            )
            self.stdout.write(f'Usuario creado: {nombre_usuario} ({rol})')
        for codigo, nombre, descripcion, categoria, precio, disponible in PLATILLOS_EJEMPLO:
            _, creado = Platillo.objects.get_or_create(codigo=codigo, defaults={
                'nombre': nombre, 'descripcion': descripcion, 'categoria': categoria,
                'precio': Decimal(precio), 'disponible': disponible,
            })
            if creado:
                self.stdout.write(f'Platillo creado: {codigo} {nombre}')
        self.stdout.write(self.style.SUCCESS('Datos de ejemplo cargados.'))
