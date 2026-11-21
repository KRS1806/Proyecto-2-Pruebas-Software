def permisos_usuario(request):
    usuario = getattr(request, 'user', None)
    if usuario is not None and usuario.is_authenticated:
        return {'permisos_usuario': usuario.codigos_permisos()}
    return {'permisos_usuario': set()}
