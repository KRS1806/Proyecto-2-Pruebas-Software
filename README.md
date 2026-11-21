# Sistema Web Seguro de Pedidos de Restaurante (ISW-622, Proyecto 2)

Dominio 10: pedidos de restaurante. Entidad principal: Platillo. Rol operativo: Mesero.

Stack: Python 3.14, Django 6.0, PostgreSQL 16 (Docker), hash de contraseñas con Argon2id.

## Requisitos

- Python 3.12 o superior (desarrollado en 3.14)
- Docker Desktop en ejecución

## Instalación

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Si PowerShell bloquea la activación, ejecutar una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. También se puede usar el Python del entorno sin activarlo: `.\.venv\Scripts\python`.

Copiar `env.example.txt` como `.env` en la raíz del proyecto y completar los valores. El archivo explica cada variable. El `.env` nunca se sube al repositorio.

Variables:

| Variable | Descripción |
|---|---|
| `DJANGO_SECRET_KEY` | Llave secreta de Django (obligatoria) |
| `DJANGO_DEBUG` | `true` en desarrollo, `false` en cualquier otro caso |
| `DJANGO_ALLOWED_HOSTS` | Hosts permitidos, separados por coma |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Orígenes confiables separados por coma (producción) |
| `POSTGRES_DB` | Nombre de la base de datos |
| `POSTGRES_USER` | Usuario de la base de datos |
| `POSTGRES_PASSWORD` | Contraseña de la base de datos (obligatoria) |
| `POSTGRES_HOST` | Por defecto `localhost` |
| `POSTGRES_PORT` | Por defecto `5437` (puerto publicado por Docker) |

### Cómo obtener `DJANGO_SECRET_KEY`

Se genera, no se inventa. Con el entorno virtual activo (o usando `.\.venv\Scripts\python` en lugar de `python`):

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

Pegar el resultado completo en el `.env`. Cada ambiente (local, producción) debe tener su propia llave y nunca se comparte ni se sube al repositorio, porque permitiría falsificar sesiones.

### Cómo definir `DJANGO_CSRF_TRUSTED_ORIGINS`

No se genera. Es la lista de URLs completas, con esquema, desde las que Django acepta formularios `POST`.

- **Local:** dejarla vacía.
- **Producción:** la URL pública exacta, separada por comas si son varias. Ejemplo:

```
DJANGO_CSRF_TRUSTED_ORIGINS=localhost
```

Si falta en producción, los formularios fallan con error 403 de CSRF.

### Docker y el `.env`

`docker-compose.yml` toma las variables `POSTGRES_*` del `.env` de la raíz, por lo que no hace falta configurar nada más.

## Ejecución

```bash
docker compose up -d
python manage.py migrate
python manage.py runserver
```

## Estructura del proyecto

- `config/` configuración y URLs del proyecto
- `accounts/` usuarios, roles, permisos y autenticación
- `restaurante/` dominio: platillos, mesas y pedidos
- `auditoria/` registro de auditoría
