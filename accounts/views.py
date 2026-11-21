from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST

from accounts.decoradores import solo_superadmin
from accounts.forms import RolForm, UsuarioForm
from accounts.models import Rol, Usuario
from auditoria.models import RegistroAuditoria
from auditoria.servicio import registrar


@method_decorator(login_not_required, name='dispatch')
class InicioSesionView(LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True


class CierreSesionView(LogoutView):
    http_method_names = ['post', 'options']


def inicio(request):
    return render(request, 'inicio.html')


def usuarios(request):
    lista = Usuario.objects.select_related('rol').prefetch_related('rol__permisos')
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
    formulario = UsuarioForm(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        usuario = formulario.save()
        messages.success(request, f'Usuario {usuario.nombre_usuario} creado.')
        return redirect('accounts:usuarios')
    return render(request, 'accounts/usuario_form.html', {'formulario': formulario, 'titulo': 'Nuevo usuario'})


@solo_superadmin
def usuario_editar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    rol_anterior = usuario.rol.nombre
    formulario = UsuarioForm(request.POST or None, instance=usuario)
    if request.method == 'POST' and formulario.is_valid():
        usuario = formulario.save()
        if usuario.rol.nombre != rol_anterior:
            registrar(
                RegistroAuditoria.CAMBIO_ROL, request=request,
                detalle=f"Usuario '{usuario.nombre_usuario}': rol {rol_anterior} -> {usuario.rol.nombre}",
            )
        messages.success(request, f'Usuario {usuario.nombre_usuario} actualizado.')
        return redirect('accounts:usuarios')
    return render(request, 'accounts/usuario_form.html', {
        'formulario': formulario, 'titulo': f'Editar usuario {usuario.nombre_usuario}',
    })


@solo_superadmin
@require_POST
def usuario_borrar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    if usuario.pk == request.user.pk:
        messages.error(request, 'No puede eliminar su propio usuario.')
    else:
        usuario.delete()
        messages.success(request, f'Usuario {usuario.nombre_usuario} eliminado.')
    return redirect('accounts:usuarios')


@solo_superadmin
def roles(request):
    lista = Rol.objects.prefetch_related('permisos').all()
    return render(request, 'accounts/roles.html', {'roles': lista})


def codigos_de_permisos(rol):
    return sorted(rol.permisos.values_list('codigo', flat=True))


@solo_superadmin
def rol_crear(request):
    formulario = RolForm(request.POST or None)
    if request.method == 'POST' and formulario.is_valid():
        rol = formulario.save()
        registrar(
            RegistroAuditoria.CAMBIO_ROL, request=request,
            detalle=f"Rol '{rol.nombre}' creado con permisos {codigos_de_permisos(rol)}",
        )
        messages.success(request, f'Rol {rol.nombre} creado.')
        return redirect('accounts:roles')
    return render(request, 'accounts/rol_form.html', {'formulario': formulario, 'titulo': 'Nuevo rol'})


@solo_superadmin
def rol_editar(request, pk):
    rol = get_object_or_404(Rol, pk=pk)
    nombre_anterior = rol.nombre
    permisos_anteriores = codigos_de_permisos(rol)
    formulario = RolForm(request.POST or None, instance=rol)
    if request.method == 'POST' and formulario.is_valid():
        rol = formulario.save()
        permisos_nuevos = codigos_de_permisos(rol)
        if permisos_nuevos != permisos_anteriores or rol.nombre != nombre_anterior:
            registrar(
                RegistroAuditoria.CAMBIO_ROL, request=request,
                detalle=(
                    f"Rol '{nombre_anterior}' -> '{rol.nombre}': "
                    f'permisos {permisos_anteriores} -> {permisos_nuevos}'
                ),
            )
        messages.success(request, f'Rol {rol.nombre} actualizado.')
        return redirect('accounts:roles')
    return render(request, 'accounts/rol_form.html', {'formulario': formulario, 'titulo': f'Editar rol {rol.nombre}'})


@solo_superadmin
@require_POST
def rol_borrar(request, pk):
    rol = get_object_or_404(Rol, pk=pk)
    if rol.es_base:
        messages.error(request, 'Los roles base no se pueden eliminar.')
        return redirect('accounts:roles')
    nombre = rol.nombre
    try:
        rol.delete()
    except ProtectedError:
        messages.error(request, 'No se puede eliminar un rol que tiene usuarios asignados.')
        return redirect('accounts:roles')
    registrar(RegistroAuditoria.CAMBIO_ROL, request=request, detalle=f"Rol '{nombre}' eliminado")
    messages.success(request, f'Rol {nombre} eliminado.')
    return redirect('accounts:roles')
