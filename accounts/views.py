from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST

from accounts import servicios
from accounts.forms import InicioSesionForm, RolForm, UsuarioForm
from accounts.models import Rol, Usuario
from config.decoradores import solo_superadmin
from config.errores import ReglaDeNegocioError


@method_decorator(login_not_required, name='dispatch')
class InicioSesionView(LoginView):
    template_name = 'accounts/login.html'
    authentication_form = InicioSesionForm
    redirect_authenticated_user = True


class CierreSesionView(LogoutView):
    http_method_names = ['post', 'options']


def usuarios(request):
    lista = Usuario.objects.prefetch_related('rol__permisos')
    busqueda = request.GET.get('q', '').strip()
    if busqueda:
        lista = lista.filter(
            Q(nombre_usuario__icontains=busqueda)
            | Q(nombre_completo__icontains=busqueda)
            | Q(identificacion__icontains=busqueda)
        )
    return render(request, 'accounts/usuarios.html', {'usuarios': lista, 'busqueda': busqueda})


@solo_superadmin
def usuario_crear(request):
    formulario = UsuarioForm(request.POST or None, solicitante=request.user)
    if request.method == 'POST' and formulario.is_valid():
        usuario = servicios.guardar_usuario(formulario, request)
        messages.success(request, f'Usuario {usuario.nombre_usuario} creado.')
        return redirect('accounts:usuarios')
    return render(request, 'accounts/usuario_form.html', {'formulario': formulario, 'titulo': 'Nuevo usuario'})


@solo_superadmin
def usuario_editar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    formulario = UsuarioForm(request.POST or None, instance=usuario, solicitante=request.user)
    if request.method == 'POST' and formulario.is_valid():
        usuario = servicios.guardar_usuario(formulario, request)
        messages.success(request, f'Usuario {usuario.nombre_usuario} actualizado.')
        return redirect('accounts:usuarios')
    return render(request, 'accounts/usuario_form.html', {
        'formulario': formulario, 'titulo': f'Editar usuario {usuario.nombre_usuario}',
    })


@solo_superadmin
@require_POST
def usuario_borrar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    try:
        servicios.eliminar_usuario(usuario, request.user)
    except ReglaDeNegocioError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f'Usuario {usuario.nombre_usuario} eliminado.')
    return redirect('accounts:usuarios')


@solo_superadmin
def roles(request):
    lista = Rol.objects.prefetch_related('permisos').all()
    return render(request, 'accounts/roles.html', {'roles': lista})


@solo_superadmin
def rol_crear(request):
    formulario = RolForm(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        rol = servicios.guardar_rol(formulario, request)
        messages.success(request, f'Rol {rol.nombre} creado.')
        return redirect('accounts:roles')
    return render(request, 'accounts/rol_form.html', {'formulario': formulario, 'titulo': 'Nuevo rol'})


@solo_superadmin
def rol_editar(request, pk):
    rol = get_object_or_404(Rol, pk=pk)
    formulario = RolForm(request.POST or None, instance=rol)
    if request.method == 'POST' and formulario.is_valid():
        rol = servicios.guardar_rol(formulario, request)
        messages.success(request, f'Rol {rol.nombre} actualizado.')
        return redirect('accounts:roles')
    return render(request, 'accounts/rol_form.html', {'formulario': formulario, 'titulo': f'Editar rol {rol.nombre}'})


@solo_superadmin
@require_POST
def rol_borrar(request, pk):
    rol = get_object_or_404(Rol, pk=pk)
    nombre = rol.nombre
    try:
        servicios.eliminar_rol(rol, request)
    except ReglaDeNegocioError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f'Rol {nombre} eliminado.')
    return redirect('accounts:roles')
