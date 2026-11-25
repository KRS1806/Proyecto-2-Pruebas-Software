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
pip install -r requirements-dev.txt
```

`requirements.txt` trae solo lo necesario para ejecutar el sistema (es lo que instala Render). `requirements-dev.txt` agrega pytest y coverage para las pruebas.

Si PowerShell bloquea la activación, ejecutar una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. También se puede usar el Python del entorno sin activarlo: `.\.venv\Scripts\python`.

Copiar `.env.example` como `.env` en la raíz del proyecto y completar los valores. El archivo explica cada variable. El `.env` nunca se sube al repositorio.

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
| `POSTGRES_HOST` | Por defecto `127.0.0.1` (evitar `localhost`: en Windows la conexión tarda 10 s por IPv6) |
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
DJANGO_CSRF_TRUSTED_ORIGINS=https://mi-app.onrender.com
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

## Datos de ejemplo y credenciales de prueba

Los roles base (SuperAdmin, Auditor, Mesero), los 4 permisos y las 10 mesas se crean con las migraciones. Para cargar usuarios y platillos de ejemplo (datos ficticios, se puede ejecutar varias veces):

```bash
python manage.py cargar_datos_ejemplo
```

| Usuario | Contraseña | Rol |
|---|---|---|
| `admin` | `Admin#Prueba-2026` | SuperAdmin |
| `auditor` | `Auditor#Prueba-2026` | Auditor |
| `mesero` | `Mesero#Prueba-2026` | Mesero |

## Roles y permisos

Los permisos son independientes (Crear, Editar, Borrar, Ver reportes) y se asignan a roles, nunca a usuarios.

| Rol | Permisos | Alcance |
|---|---|---|
| SuperAdmin | Crear, Editar, Borrar, Ver reportes | CRUD de usuarios y roles, registro de auditoría, todo el dominio |
| Auditor | Ninguno (solo lectura) | Lee usuarios, menú y pedidos. No ve datos de pago |
| Mesero | Crear, Editar, Borrar, Ver reportes | CRUD de platillos y pedidos, cierre del día. Solo lectura de usuarios |

Cualquier acción sin permiso responde HTTP 403 con una página genérica y queda en el registro de auditoría.

## Pruebas

Un solo comando ejecuta toda la suite y genera el reporte HTML en `reportes/reporte_pruebas.html`:

```bash
pytest
```

Solo las pruebas de seguridad (casos TC-01 a TC-24: SQL Injection, XSS, CSRF, control de acceso 403, sesión, cookies y encabezados HTTP):

```bash
pytest pruebas_seguridad
```

Requiere Docker en ejecución (usa una base de datos temporal `test_*` en el mismo Postgres).

## Seguridad implementada

- Contraseñas con Argon2id (único hasher permitido).
- Consultas solo con ORM de Django (sin SQL concatenado).
- Plantillas con escape automático, sin `|safe` ni JavaScript propio.
- Sesión de 60 s de inactividad, cookies `HttpOnly` y `SameSite=Lax` (`Secure` y HSTS con `DJANGO_HTTPS=true`).
- Protección CSRF en todos los formularios y acciones de escritura solo por `POST`.
- Encabezados: `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`.
- Ninguna ruta es accesible sin sesión (`LoginRequiredMiddleware`).
- Los roles base no se pueden renombrar ni eliminar. Un usuario no puede cambiarse el rol, desactivarse ni eliminarse a sí mismo, y siempre debe quedar al menos un SuperAdmin activo.
- La referencia de pago solo admite un código corto (letras, números y guion) y rechaza cualquier número con 13 o más dígitos, para no almacenar una tarjeta completa.
- Bloqueo temporal de 15 minutos tras 5 intentos fallidos de inicio de sesión de una misma cuenta (los intentos bloqueados no extienden el bloqueo).
- Registro de auditoría: inicios de sesión exitosos y fallidos con IP, cambios de rol o permisos y accesos 403 (incluye rechazos por CSRF). Solo lo ve el SuperAdmin.

## Despliegue en Render

El archivo `render.yaml` (Blueprint) define el servicio web y la base PostgreSQL, y `build.sh` instala dependencias, recolecta estáticos, aplica migraciones y carga los datos de ejemplo.

1. Subir el repositorio a GitHub.
2. En Render: **New > Blueprint**, elegir el repositorio y aplicar. Render crea la base `restaurante-db` y el servicio `restaurante-seguro`.
3. Esperar el primer despliegue. La URL pública es `https://<nombre-del-servicio>.onrender.com`.
4. Ingresar con las credenciales de prueba de este README.

Variables que el Blueprint configura solo: `DJANGO_SECRET_KEY` (generada), `DJANGO_DEBUG=false`, `DJANGO_HTTPS=true` (activa cookies `Secure`, HSTS y redirección a HTTPS) y las `POSTGRES_*` tomadas de la base. El host público se agrega solo a `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` con `RENDER_EXTERNAL_HOSTNAME`.

Notas del plan gratuito: el servicio se duerme tras unos minutos sin tráfico y el primer acceso tarda cerca de un minuto en responder. Conviene abrirlo antes de una demostración o del pentest. Revisar en Render la vigencia de la base gratuita.

## Estructura del proyecto

Cada app tiene la misma forma: `models.py` (datos y reglas de integridad), `forms.py` (validación de entrada), `servicios.py` (reglas de negocio y auditoría) y `views.py` (solo traducen HTTP).

- `config/` configuración, URLs, página de inicio, `decoradores.py` (control de acceso) y `errores.py` (`ReglaDeNegocioError`), compartidos por todas las apps
- `accounts/` usuarios, roles, permisos y autenticación
- `restaurante/` dominio: platillos, mesas y pedidos
- `auditoria/` registro de auditoría (no depende de las otras apps)
- `pruebas_seguridad/` suite de seguridad TC-01 a TC-24

Las pruebas se llaman `test_*.py` y los datos de prueba reutilizables están en `fabricas.py` de cada app.
