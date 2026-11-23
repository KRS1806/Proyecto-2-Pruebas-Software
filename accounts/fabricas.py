from accounts.models import Rol, Usuario


def crear_usuario(nombre_usuario, rol, clave='Clave-segura-123'):
    return Usuario.objects.create_user(
        nombre_usuario=nombre_usuario,
        correo=f'{nombre_usuario}@ejemplo.com',
        nombre_completo=f'Usuario {nombre_usuario}',
        identificacion=f'ID-{nombre_usuario}',
        rol=Rol.objects.get(nombre=rol),
        password=clave,
    )
