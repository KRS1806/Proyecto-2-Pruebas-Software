from django.urls import include, path

from config import vistas

urlpatterns = [
    path('', vistas.inicio, name='inicio'),
    path('cuentas/', include('accounts.urls')),
    path('auditoria/', include('auditoria.urls')),
    path('', include('restaurante.urls')),
]

handler403 = 'auditoria.views.acceso_denegado'
