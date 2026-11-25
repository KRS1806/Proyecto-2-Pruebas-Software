from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from auditoria.models import RegistroAuditoria

DETALLE_CREDENCIALES_INVALIDAS = 'Credenciales inválidas'
DETALLE_CUENTA_BLOQUEADA = 'Cuenta bloqueada temporalmente por intentos fallidos'
MAXIMO_INTENTOS_FALLIDOS = 5
VENTANA_BLOQUEO = timedelta(minutes=5)


def obtener_ip(request):
    if request is None:
        return None
    if settings.USA_HTTPS:
        reenviada = request.META.get('HTTP_X_FORWARDED_FOR', '')
        if reenviada:
            return reenviada.split(',')[0].strip() or None
    return request.META.get('REMOTE_ADDR') or None


def registrar(tipo, request=None, usuario=None, nombre_usuario='', detalle='', ruta=''):
    if usuario is None and request is not None and getattr(request, 'user', None) is not None:
        if request.user.is_authenticated:
            usuario = request.user
    if usuario is not None and not nombre_usuario:
        nombre_usuario = usuario.nombre_usuario
    if request is not None and not ruta:
        ruta = request.path
    return RegistroAuditoria.objects.create(
        tipo=tipo,
        usuario=usuario,
        nombre_usuario=nombre_usuario[:150],
        ip=obtener_ip(request),
        ruta=ruta[:300],
        detalle=detalle[:500],
    )


def cuenta_bloqueada(nombre_usuario):
    desde = timezone.now() - VENTANA_BLOQUEO
    fallidos = RegistroAuditoria.objects.filter(
        tipo=RegistroAuditoria.INICIO_SESION_FALLIDO, nombre_usuario=nombre_usuario[:150],
        detalle=DETALLE_CREDENCIALES_INVALIDAS, fecha_hora__gte=desde,
    ).count()
    return fallidos >= MAXIMO_INTENTOS_FALLIDOS
