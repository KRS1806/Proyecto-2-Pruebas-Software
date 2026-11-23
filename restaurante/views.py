from datetime import date

from django.contrib import messages
from django.db.models import Prefetch, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permisos import BORRAR, CREAR, EDITAR, VER_REPORTES
from config.decoradores import permiso_requerido
from config.errores import ReglaDeNegocioError
from restaurante import servicios
from restaurante.forms import AbrirPedidoForm, AgregarPlatilloForm, PagoForm, PlatilloForm
from restaurante.models import DetallePedido, Mesa, Pedido, Platillo


def platillos(request):
    lista = Platillo.objects.all()
    busqueda = request.GET.get('q', '').strip()
    if busqueda:
        lista = lista.filter(
            Q(nombre__icontains=busqueda) | Q(codigo__icontains=busqueda) | Q(descripcion__icontains=busqueda)
        )
    grupos = []
    for codigo, nombre in Platillo.CATEGORIAS:
        del_grupo = [p for p in lista if p.categoria == codigo]
        if del_grupo:
            grupos.append((nombre, del_grupo))
    return render(request, 'restaurante/platillos.html', {'grupos': grupos, 'busqueda': busqueda})


@permiso_requerido(CREAR)
def platillo_crear(request):
    formulario = PlatilloForm(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        platillo = formulario.save()
        messages.success(request, f'Platillo {platillo.nombre} creado.')
        return redirect('restaurante:platillos')
    return render(request, 'restaurante/platillo_form.html', {'formulario': formulario, 'titulo': 'Nuevo platillo'})


@permiso_requerido(EDITAR)
def platillo_editar(request, pk):
    platillo = get_object_or_404(Platillo, pk=pk)
    formulario = PlatilloForm(request.POST or None, instance=platillo)
    if request.method == 'POST' and formulario.is_valid():
        formulario.save()
        messages.success(request, f'Platillo {platillo.nombre} actualizado.')
        return redirect('restaurante:platillos')
    return render(request, 'restaurante/platillo_form.html', {
        'formulario': formulario, 'titulo': f'Editar platillo {platillo.nombre}',
    })


@permiso_requerido(BORRAR)
@require_POST
def platillo_borrar(request, pk):
    platillo = get_object_or_404(Platillo, pk=pk)
    try:
        platillo.delete()
    except ProtectedError:
        messages.error(request, 'No se puede eliminar un platillo que ya se usó en pedidos. Márquelo como no disponible.')
    else:
        messages.success(request, f'Platillo {platillo.nombre} eliminado.')
    return redirect('restaurante:platillos')


def pedidos(request):
    lista = Pedido.objects.select_related('mesa', 'mesero')
    estado = request.GET.get('estado', '')
    if estado in dict(Pedido.ESTADOS):
        lista = lista.filter(estado=estado)
    else:
        estado = ''
    return render(request, 'restaurante/pedidos.html', {
        'pedidos': lista[:100], 'estados': Pedido.ESTADOS, 'estado': estado, 'mesas': Mesa.objects.all(),
    })


@permiso_requerido(CREAR)
@require_POST
def pedido_abrir(request):
    formulario = AbrirPedidoForm(request.POST)
    if not formulario.is_valid():
        messages.error(request, 'Seleccione una mesa válida.')
        return redirect('restaurante:pedidos')
    try:
        pedido = servicios.abrir_pedido(formulario.cleaned_data['mesa'], request.user)
    except ReglaDeNegocioError as error:
        messages.error(request, str(error))
        return redirect('restaurante:pedidos')
    return redirect('restaurante:pedido_detalle', pk=pedido.pk)


def pedido_detalle(request, pk):
    pedido = get_object_or_404(
        Pedido.objects.select_related('mesa', 'mesero').prefetch_related(
            Prefetch('detalles', queryset=DetallePedido.objects.select_related('platillo')),
        ),
        pk=pk,
    )
    return render(request, 'restaurante/pedido_detalle.html', {
        'pedido': pedido,
        'detalles': pedido.detalles.all(),
        'disponibles': Platillo.objects.filter(disponible=True),
        'metodos_pago': Pedido.METODOS_PAGO,
        've_pagos': request.user.tiene_permiso(VER_REPORTES),
    })


@permiso_requerido(CREAR)
@require_POST
def pedido_agregar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    formulario = AgregarPlatilloForm(request.POST)
    if not formulario.is_valid():
        messages.error(request, 'Seleccione un platillo y una cantidad válida (1 a 100).')
    else:
        try:
            servicios.agregar_platillo(pedido, formulario.cleaned_data['platillo'], formulario.cleaned_data['cantidad'])
        except ReglaDeNegocioError as error:
            messages.error(request, str(error))
    return redirect('restaurante:pedido_detalle', pk=pedido.pk)


@permiso_requerido(EDITAR)
@require_POST
def pedido_quitar(request, pk, detalle_pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    detalle = get_object_or_404(DetallePedido, pk=detalle_pk, pedido=pedido)
    try:
        servicios.quitar_detalle(detalle)
    except ReglaDeNegocioError as error:
        messages.error(request, str(error))
    return redirect('restaurante:pedido_detalle', pk=pedido.pk)


@permiso_requerido(EDITAR)
@require_POST
def pedido_avanzar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    formulario = PagoForm(request.POST)
    if not formulario.is_valid():
        messages.error(request, 'Revise el método y la referencia de pago.')
        return redirect('restaurante:pedido_detalle', pk=pedido.pk)
    try:
        servicios.avanzar_estado(pedido, **formulario.cleaned_data)
    except ReglaDeNegocioError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f'El pedido pasó a estado {pedido.get_estado_display()}.')
    return redirect('restaurante:pedido_detalle', pk=pedido.pk)


@permiso_requerido(BORRAR)
@require_POST
def pedido_borrar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    try:
        servicios.eliminar_pedido(pedido)
    except ReglaDeNegocioError as error:
        messages.error(request, str(error))
        return redirect('restaurante:pedido_detalle', pk=pedido.pk)
    messages.success(request, 'Pedido eliminado.')
    return redirect('restaurante:pedidos')


@permiso_requerido(VER_REPORTES)
def cierre_del_dia(request):
    try:
        fecha = date.fromisoformat(request.GET.get('fecha', ''))
    except ValueError:
        fecha = timezone.localdate()
    return render(request, 'restaurante/cierre_del_dia.html', {
        'reporte': servicios.ventas_del_dia(fecha), 'fecha': fecha,
    })
