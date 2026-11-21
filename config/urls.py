from django.urls import include, path

from accounts import views as vistas_cuentas

urlpatterns = [
    path('', vistas_cuentas.inicio, name='inicio'),
    path('cuentas/', include('accounts.urls')),
    path('auditoria/', include('auditoria.urls')),
    path('', include('restaurante.urls')),
]

handler403 = 'auditoria.views.acceso_denegado'
