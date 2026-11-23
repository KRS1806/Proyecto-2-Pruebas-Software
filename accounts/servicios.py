from django.db.models import ProtectedError

from auditoria.models import RegistroAuditoria
from auditoria.servicio import registrar
from config.errores import ReglaDeNegocioError


def guardar_usuario(formulario, request):
    usuario = formulario.save()
    rol_anterior = formulario.rol_anterior
    if rol_anterior is not None and usuario.rol != rol_anterior:
        registrar(
            RegistroAuditoria.CAMBIO_ROL, request=request,
            detalle=f"Usuario '{usuario.nombre_usuario}': rol {rol_anterior.nombre} -> {usuario.rol.nombre}",
        )
    return usuario


def eliminar_usuario(usuario, solicitante):
    if usuario.pk == solicitante.pk:
        raise ReglaDeNegocioError('No puede eliminar su propio usuario.')
    usuario.delete()


def guardar_rol(formulario, request):
    creado = not formulario.instance.pk
    rol = formulario.save()
    permisos = rol.codigos_permisos()
    if creado:
        detalle = f"Rol '{rol.nombre}' creado con permisos {permisos}"
    elif permisos != formulario.permisos_anteriores or rol.nombre != formulario.nombre_anterior:
        detalle = (
            f"Rol '{formulario.nombre_anterior}' -> '{rol.nombre}': "
            f'permisos {formulario.permisos_anteriores} -> {permisos}'
        )
    else:
        return rol
    registrar(RegistroAuditoria.CAMBIO_ROL, request=request, detalle=detalle)
    return rol


def eliminar_rol(rol, request):
    if rol.es_base:
        raise ReglaDeNegocioError('Los roles base no se pueden eliminar.')
    nombre = rol.nombre
    try:
        rol.delete()
    except ProtectedError:
        raise ReglaDeNegocioError('No se puede eliminar un rol que tiene usuarios asignados.') from None
    registrar(RegistroAuditoria.CAMBIO_ROL, request=request, detalle=f"Rol '{nombre}' eliminado")
