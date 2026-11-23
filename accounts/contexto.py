from accounts.permisos import BORRAR, CREAR, EDITAR, VER_REPORTES


def permisos_usuario(request):
    usuario = getattr(request, 'user', None)
    concedidos = usuario.codigos_permisos() if usuario is not None and usuario.is_authenticated else set()
    return {'puede': {codigo: codigo in concedidos for codigo in (CREAR, EDITAR, BORRAR, VER_REPORTES)}}
