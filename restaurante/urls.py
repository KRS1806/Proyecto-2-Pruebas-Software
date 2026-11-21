from django.urls import path

from restaurante import views

app_name = 'restaurante'

urlpatterns = [
    path('platillos/', views.platillos, name='platillos'),
    path('platillos/nuevo/', views.platillo_crear, name='platillo_crear'),
    path('platillos/<int:pk>/editar/', views.platillo_editar, name='platillo_editar'),
    path('platillos/<int:pk>/borrar/', views.platillo_borrar, name='platillo_borrar'),
    path('pedidos/', views.pedidos, name='pedidos'),
    path('pedidos/abrir/', views.pedido_abrir, name='pedido_abrir'),
    path('pedidos/<int:pk>/', views.pedido_detalle, name='pedido_detalle'),
    path('pedidos/<int:pk>/agregar/', views.pedido_agregar, name='pedido_agregar'),
    path('pedidos/<int:pk>/detalle/<int:detalle_pk>/quitar/', views.pedido_quitar, name='pedido_quitar'),
    path('pedidos/<int:pk>/avanzar/', views.pedido_avanzar, name='pedido_avanzar'),
    path('pedidos/<int:pk>/borrar/', views.pedido_borrar, name='pedido_borrar'),
    path('reportes/cierre-del-dia/', views.cierre_del_dia, name='cierre_del_dia'),
]
