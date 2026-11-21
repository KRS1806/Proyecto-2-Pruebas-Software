from django.urls import path

from accounts import views

app_name = 'accounts'

urlpatterns = [
    path('ingresar/', views.InicioSesionView.as_view(), name='login'),
    path('salir/', views.CierreSesionView.as_view(), name='logout'),
    path('usuarios/', views.usuarios, name='usuarios'),
    path('usuarios/nuevo/', views.usuario_crear, name='usuario_crear'),
    path('usuarios/<int:pk>/editar/', views.usuario_editar, name='usuario_editar'),
    path('usuarios/<int:pk>/borrar/', views.usuario_borrar, name='usuario_borrar'),
    path('roles/', views.roles, name='roles'),
    path('roles/nuevo/', views.rol_crear, name='rol_crear'),
    path('roles/<int:pk>/editar/', views.rol_editar, name='rol_editar'),
    path('roles/<int:pk>/borrar/', views.rol_borrar, name='rol_borrar'),
]
