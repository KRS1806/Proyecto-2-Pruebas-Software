from django import forms
from django.contrib.auth.password_validation import validate_password

from accounts.models import Permiso, Rol, Usuario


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

    def clean(self):
        datos = super().clean()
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
