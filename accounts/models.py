from functools import cached_property

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from accounts.permisos import ROL_SUPERADMIN


class Permiso(models.Model):
    codigo = models.CharField('código', max_length=30, unique=True)
    nombre = models.CharField(max_length=60)

    class Meta:
        db_table = 'permisos'
        ordering = ['id']

    def __str__(self):
        return self.nombre


class Rol(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    descripcion = models.CharField('descripción', max_length=200, blank=True)
    es_base = models.BooleanField('rol base', default=False)
    permisos = models.ManyToManyField(
        Permiso, db_table='roles_permisos', related_name='roles', blank=True,
    )

    class Meta:
        db_table = 'roles'
        ordering = ['id']
        verbose_name_plural = 'roles'

    def __str__(self):
        return self.nombre

    def codigos_permisos(self):
        return sorted(self.permisos.values_list('codigo', flat=True))


class UsuarioManager(BaseUserManager):
    def get_queryset(self):
        return super().get_queryset().select_related('rol')

    def create_user(self, nombre_usuario, correo, nombre_completo, identificacion, rol, password=None):
        if not nombre_usuario or not correo:
            raise ValueError('El nombre de usuario y el correo son obligatorios.')
        usuario = self.model(
            nombre_usuario=nombre_usuario,
            correo=self.normalize_email(correo),
            nombre_completo=nombre_completo,
            identificacion=identificacion,
            rol=rol,
        )
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, nombre_usuario, correo, nombre_completo, identificacion, password=None):
        rol = Rol.objects.get(nombre=ROL_SUPERADMIN)
        return self.create_user(nombre_usuario, correo, nombre_completo, identificacion, rol, password)


class Usuario(AbstractBaseUser):
    nombre_usuario = models.CharField('nombre de usuario', max_length=50, unique=True)
    password = models.CharField('contraseña', max_length=128, db_column='contrasena_hash')
    correo = models.EmailField('correo electrónico', unique=True)
    nombre_completo = models.CharField('nombre completo', max_length=120)
    identificacion = models.CharField('identificación', max_length=30, unique=True)
    rol = models.ForeignKey(Rol, on_delete=models.PROTECT, related_name='usuarios')
    activo = models.BooleanField(default=True)
    last_login = models.DateTimeField(
        'último inicio de sesión', db_column='ultimo_inicio_sesion', blank=True, null=True,
    )
    fecha_creacion = models.DateTimeField('fecha de creación', auto_now_add=True)

    objects = UsuarioManager()

    USERNAME_FIELD = 'nombre_usuario'
    EMAIL_FIELD = 'correo'
    REQUIRED_FIELDS = ['correo', 'nombre_completo', 'identificacion']

    class Meta:
        db_table = 'usuarios'
        ordering = ['nombre_usuario']

    def __str__(self):
        return self.nombre_usuario

    @property
    def is_active(self):
        return self.activo

    @property
    def es_superadmin(self):
        return self.rol.nombre == ROL_SUPERADMIN

    @cached_property
    def _permisos(self):
        return frozenset(self.rol.codigos_permisos())

    def codigos_permisos(self):
        return set(self._permisos)

    def tiene_permiso(self, codigo):
        return codigo in self._permisos
