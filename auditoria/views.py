from django.core.paginator import Paginator
from django.shortcuts import render

from config.decoradores import solo_superadmin
from auditoria.models import RegistroAuditoria
from auditoria.servicio import registrar


def acceso_denegado(request, exception=None):
    registrar(RegistroAuditoria.ACCESO_DENEGADO, request=request)
    return render(request, '403.html', status=403)


def fallo_csrf(request, reason=''):
    registrar(RegistroAuditoria.ACCESO_DENEGADO, request=request, detalle='Token CSRF ausente o inválido')
    return render(request, '403.html', status=403)


@solo_superadmin
def lista(request):
    registros = RegistroAuditoria.objects.select_related('usuario')
    tipo = request.GET.get('tipo', '')
    if tipo in dict(RegistroAuditoria.TIPOS):
        registros = registros.filter(tipo=tipo)
    else:
        tipo = ''
    pagina = Paginator(registros, 25).get_page(request.GET.get('pagina'))
    return render(request, 'auditoria/lista.html', {
        'pagina': pagina, 'tipos': RegistroAuditoria.TIPOS, 'tipo': tipo,
    })
