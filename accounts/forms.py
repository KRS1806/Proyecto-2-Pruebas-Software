from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.password_validation import validate_password

from accounts.models import Permiso, Rol, Usuario
from accounts.permisos import ROL_SUPERADMIN
from auditoria.models import RegistroAuditoria
from auditoria.servicio import DETALLE_CUENTA_BLOQUEADA, cuenta_bloqueada, registrar


class InicioSesionForm(AuthenticationForm):
    def clean(self):
        nombre = self.cleaned_data.get('username')
        if nombre and cuenta_bloqueada(nombre):
            registrar(
                RegistroAuditoria.INICIO_SESION_FALLIDO, request=self.request,
                nombre_usuario=nombre, detalle=DETALLE_CUENTA_BLOQUEADA,
            )
            raise forms.ValidationError(
                'Demasiados intentos fallidos. Intente de nuevo en unos minutos.', code='bloqueada',
            )
        return super().clean()


class UsuarioForm(forms.ModelForm):
    password1 = forms.CharField(
        label='Contraseña', required=False, strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )
    password2 = forms.CharField(
        label='Confirmar contraseña', required=False, strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )

    class Meta:
        model = Usuario
        fields = ['nombre_usuario', 'correo', 'nombre_completo', 'identificacion', 'rol', 'activo']

    def __init__(self, *args, solicitante=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.solicitante = solicitante
        self.rol_anterior = self.instance.rol if self.instance.pk else None

    def clean(self):
        datos = super().clean()
        self._validar_cuenta_propia_y_ultimo_superadmin(datos)
        clave = datos.get('password1')
        confirmacion = datos.get('password2')
        if not self.instance.pk and not clave:
            self.add_error('password1', 'La contraseña es obligatoria.')
        if clave or confirmacion:
            if clave != confirmacion:
                self.add_error('password2', 'Las contraseñas no coinciden.')
            else:
                try:
                    validate_password(clave, user=self.instance)
                except forms.ValidationError as error:
                    self.add_error('password1', error)
        return datos

    def _validar_cuenta_propia_y_ultimo_superadmin(self, datos):
        if not self.instance.pk:
            return
        rol = datos.get('rol')
        activo = datos.get('activo')
        if self.solicitante is not None and self.solicitante.pk == self.instance.pk:
            if rol is not None and rol != self.rol_anterior:
                self.add_error('rol', 'No puede cambiar su propio rol.')
            if activo is False:
                self.add_error('activo', 'No puede desactivar su propio usuario.')
        era_superadmin = self.rol_anterior.nombre == ROL_SUPERADMIN
        dejara_de_serlo = (rol is not None and rol.nombre != ROL_SUPERADMIN) or activo is False
        if era_superadmin and dejara_de_serlo and not self._hay_otro_superadmin_activo():
            self.add_error(None, 'Debe existir al menos un SuperAdmin activo.')

    def _hay_otro_superadmin_activo(self):
        return Usuario.objects.filter(rol__nombre=ROL_SUPERADMIN, activo=True).exclude(pk=self.instance.pk).exists()

    def save(self, commit=True):
        usuario = super().save(commit=False)
        clave = self.cleaned_data.get('password1')
        if clave:
            usuario.set_password(clave)
        if commit:
            usuario.save()
        return usuario


class RolForm(forms.ModelForm):
    permisos = forms.ModelMultipleChoiceField(
        queryset=Permiso.objects.all(), required=False, widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Rol
        fields = ['nombre', 'descripcion', 'permisos']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.instance.es_base:
            self.fields['nombre'].disabled = True
            self.fields['nombre'].help_text = 'El nombre de un rol base no se puede cambiar.'
        self.nombre_anterior = self.instance.nombre
        self.permisos_anteriores = self.instance.codigos_permisos() if self.instance.pk else []
