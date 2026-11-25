from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.dispatch import receiver

from auditoria.models import RegistroAuditoria
from auditoria.servicio import DETALLE_CREDENCIALES_INVALIDAS, registrar


@receiver(user_logged_in)
def registrar_inicio_exitoso(sender, request, user, **kwargs):
    registrar(RegistroAuditoria.INICIO_SESION_EXITOSO, request=request, usuario=user)


@receiver(user_login_failed)
def registrar_inicio_fallido(sender, credentials, request=None, **kwargs):
    nombre = str(credentials.get('username') or credentials.get('nombre_usuario') or '')
    registrar(
        RegistroAuditoria.INICIO_SESION_FALLIDO,
        request=request,
        nombre_usuario=nombre,
        detalle=DETALLE_CREDENCIALES_INVALIDAS,
    )
