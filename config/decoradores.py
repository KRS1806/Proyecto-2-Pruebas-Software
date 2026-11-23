from functools import wraps

from django.core.exceptions import PermissionDenied


def permiso_requerido(codigo):
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated or not request.user.tiene_permiso(codigo):
                raise PermissionDenied
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador


def solo_superadmin(vista):
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.es_superadmin:
            raise PermissionDenied
        return vista(request, *args, **kwargs)
    return envoltura
