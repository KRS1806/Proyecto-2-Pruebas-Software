from django.conf import settings
from django.db import models


class RegistroAuditoria(models.Model):
    INICIO_SESION_EXITOSO = 'inicio_sesion_exitoso'
    INICIO_SESION_FALLIDO = 'inicio_sesion_fallido'
    CAMBIO_ROL = 'cambio_rol'
    ACCESO_DENEGADO = 'acceso_denegado'
    TIPOS = [
        (INICIO_SESION_EXITOSO, 'Inicio de sesión exitoso'),
        (INICIO_SESION_FALLIDO, 'Inicio de sesión fallido'),
        (CAMBIO_ROL, 'Cambio de rol o permisos'),
        (ACCESO_DENEGADO, 'Acceso denegado (403)'),
    ]

    fecha_hora = models.DateTimeField('fecha y hora', auto_now_add=True, db_index=True)
    tipo = models.CharField(max_length=30, choices=TIPOS, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name='registros_auditoria',
    )
    nombre_usuario = models.CharField('nombre de usuario', max_length=150, blank=True)
    ip = models.GenericIPAddressField('dirección IP', null=True, blank=True)
    ruta = models.CharField(max_length=300, blank=True)
    detalle = models.CharField(max_length=500, blank=True)

    class Meta:
        db_table = 'registros_auditoria'
        ordering = ['-fecha_hora', '-id']
        verbose_name_plural = 'registros de auditoría'

    def __str__(self):
        return f'{self.fecha_hora:%Y-%m-%d %H:%M:%S} {self.tipo}'
