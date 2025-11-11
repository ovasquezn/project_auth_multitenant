# Sistema de Autenticación Multitenant

Sistema de autenticación y gestión de usuarios diseñado para soportar múltiples organizaciones (tenants) de forma independiente y segura. Implementado con Django, PostgreSQL y JWT para proporcionar una base sólida para aplicaciones SaaS.

## Descripción

Este proyecto implementa un sistema completo de autenticación que permite a múltiples organizaciones operar de manera aislada dentro de la misma aplicación. Cada organización tiene su propio conjunto de usuarios, roles y configuraciones, mientras que el sistema mantiene la separación de datos mediante middleware y filtros de base de datos.

## Características Implementadas

### Autenticación y Seguridad
- Autenticación basada en JWT con tokens de acceso y renovación
- Verificación de email para activación de cuentas
- Recuperación de contraseña mediante tokens temporales
- Validación de contraseñas siguiendo buenas prácticas de seguridad
- Protección contra ataques de fuerza bruta mediante rate limiting

### Sistema Multitenant
- Creación automática de tenant al registrarse (si no se especifica uno)
- Unión a tenants existentes mediante slug o código de invitación
- Roles jerárquicos: propietario, administrador, gerente y usuario
- Invitaciones por email con expiración configurable
- Límites de usuarios según plan de suscripción

### Gestión de Usuarios
- Perfiles de usuario extendidos con información adicional
- Dashboard personalizado con información del tenant
- Gestión de perfil y cambio de contraseña
- Historial de accesos y última IP registrada

### API REST
- Endpoints completos para todas las operaciones
- Documentación automática con Swagger/Redoc
- Serializers con validaciones exhaustivas
- Paginación y filtrado de resultados

## Requisitos Previos

- Docker y Docker Compose instalados
- Git para clonar el repositorio
- Al menos 2GB de RAM disponible para los contenedores

## Instalación y Configuración

### 1. Clonar el repositorio

```bash
git clone <url-del-repositorio>
cd project_auth_multitenant
```

### 2. Configurar variables de entorno

Crea un archivo `.env` en la raíz del proyecto con las siguientes variables:

```bash
# Base de datos PostgreSQL
POSTGRES_DB=authx_db
POSTGRES_USER=authx_user
POSTGRES_PASSWORD=tu_contraseña_segura_aqui
POSTGRES_HOST=db
POSTGRES_PORT=5432

# Configuración de Django
SECRET_KEY=genera_una_clave_secreta_aleatoria_aqui
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

# URL del frontend (para enlaces en emails)
FRONTEND_URL=http://localhost:8000

# Configuración de email (para desarrollo con Mailpit)
EMAIL_HOST=mailpit
EMAIL_PORT=1025
EMAIL_USE_TLS=False
DEFAULT_FROM_EMAIL=noreply@authx.local
```

### 3. Iniciar los servicios

```bash
docker-compose up -d
```

Este comando iniciará los siguientes servicios:
- **web**: Aplicación Django con Gunicorn
- **db**: Base de datos PostgreSQL
- **redis**: Cache y broker para Celery
- **mailpit**: Servidor de email para desarrollo
- **celery**: Worker para tareas asíncronas

### 4. Aplicar migraciones

```bash
docker-compose exec web python manage.py migrate
```

### 5. Crear un superusuario (opcional)

```bash
docker-compose exec web python manage.py createsuperuser
```

El superusuario tiene acceso completo al sistema y puede crear nuevos tenants.

## Uso del Sistema

### Acceso a la Aplicación

Una vez iniciados los servicios, puedes acceder a:

- **Interfaz web**: http://localhost:8000
- **Documentación de API**: http://localhost:8000/api/docs/
- **Panel de administración Django**: http://localhost:8000/admin/
- **Interfaz de Mailpit (emails)**: http://localhost:8025

### Flujo de Registro

1. **Registro sin tenant**: Al registrarse sin especificar un tenant, el sistema crea automáticamente uno nuevo basado en el email del usuario. El usuario se convierte en propietario de ese tenant.

2. **Registro con tenant existente**: Si se proporciona el slug de un tenant existente, el usuario se une a ese tenant con rol de propietario.

3. **Registro con invitación**: Si se proporciona un código de invitación, el usuario se une al tenant con el rol especificado en la invitación.

### Flujo de Autenticación

1. El usuario inicia sesión con email y contraseña
2. El sistema genera tokens JWT (access y refresh)
3. El access token se incluye en las peticiones a la API
4. Cuando el access token expira, se usa el refresh token para obtener uno nuevo

### Gestión de Tenants

Los superusuarios pueden:
- Crear nuevos tenants manualmente
- Ver todos los tenants del sistema
- Gestionar usuarios dentro de cada tenant

Los usuarios regulares pueden:
- Ver los tenants a los que pertenecen
- Ver su rol en cada tenant

## Estructura del Proyecto

```
project_auth_multitenant/
├── core/                    # Configuración principal
│   ├── settings.py         # Configuraciones de Django
│   ├── urls.py             # URLs principales
│   └── wsgi.py             # Configuración WSGI
│
├── users/                   # Modelo de usuario personalizado
│   ├── models.py           # User y UserProfile
│   └── admin.py            # Configuración del admin
│
├── tenants/                 # Sistema multitenant
│   ├── models.py           # Tenant, TenantUser, TenantInvitation
│   ├── views.py            # Vistas de API para tenants
│   ├── serializers.py      # Serializers de DRF
│   └── middleware.py       # Middleware para separación de datos
│
├── authentication/          # Sistema de autenticación
│   ├── views.py            # Endpoints de autenticación
│   ├── serializers.py      # Serializers de registro/login
│   └── tasks.py            # Tareas de Celery (emails)
│
├── frontend/                # Interfaz web
│   ├── views.py            # Vistas de login/registro
│   ├── views_additional.py # Vistas adicionales (dashboard, perfil)
│   ├── urls.py             # URLs del frontend
│   └── context_processors.py # Context processors
│
├── templates/               # Templates HTML
│   ├── base.html           # Template base
│   └── frontend/           # Templates específicos
│
├── static/                  # Archivos estáticos
│   ├── css/                # Estilos CSS
│   └── js/                 # JavaScript
│
├── docker-compose.yml       # Configuración de Docker Compose
├── Dockerfile              # Imagen de Docker
└── requirements.txt        # Dependencias de Python
```

## Modelos Principales

### User
Modelo de usuario personalizado que extiende `AbstractUser` de Django. Utiliza email como identificador único en lugar de username.

**Campos principales:**
- `email`: Email único del usuario
- `first_name`, `last_name`: Nombre completo
- `is_verified`: Estado de verificación de email
- `timezone`, `language`: Preferencias del usuario

### Tenant
Representa una organización o empresa en el sistema.

**Campos principales:**
- `name`: Nombre de la organización
- `slug`: Identificador único en URL
- `domain`: Dominio asociado al tenant
- `subscription_plan`: Plan de suscripción (free, basic, premium, enterprise)
- `max_users`: Límite de usuarios según el plan

### TenantUser
Relación entre usuarios y tenants, incluyendo el rol del usuario en ese tenant.

**Campos principales:**
- `user`: Usuario relacionado
- `tenant`: Tenant relacionado
- `role`: Rol del usuario (owner, admin, manager, user)
- `is_active`: Estado activo/inactivo en el tenant

### TenantInvitation
Invitaciones para unirse a un tenant.

**Campos principales:**
- `tenant`: Tenant al que se invita
- `email`: Email del invitado
- `role`: Rol que tendrá el invitado
- `token`: Token único para la invitación
- `expires_at`: Fecha de expiración

## API Endpoints Principales

### Autenticación

- `POST /api/auth/register/` - Registro de nuevo usuario
- `POST /api/auth/login/` - Inicio de sesión
- `POST /api/auth/token/refresh/` - Renovar access token
- `POST /api/auth/password-reset/` - Solicitar recuperación de contraseña
- `POST /api/auth/password-reset/confirm/` - Confirmar nueva contraseña
- `POST /api/auth/verify-email/` - Verificar email con token

### Tenants

- `GET /api/tenants/` - Listar tenants (según permisos)
- `POST /api/tenants/` - Crear tenant (solo superusuarios)
- `GET /api/tenants/{id}/` - Detalles de un tenant
- `PUT /api/tenants/{id}/` - Actualizar tenant

### Usuarios

- `GET /api/users/me/` - Información del usuario actual
- `PUT /api/users/me/` - Actualizar perfil

## Desarrollo

### Ejecutar tests

```bash
docker-compose exec web python manage.py test
```

### Acceder al shell de Django

```bash
docker-compose exec web python manage.py shell
```

### Ver logs

```bash
docker-compose logs -f web
```

### Reiniciar servicios

```bash
docker-compose restart web
```

## Producción

Para desplegar en producción, considera:

1. **Seguridad**:
   - Cambiar `DEBUG=False`
   - Configurar `SECRET_KEY` seguro
   - Configurar `ALLOWED_HOSTS` correctamente
   - Usar HTTPS

2. **Base de datos**:
   - Usar una base de datos PostgreSQL externa y confiable
   - Configurar backups automáticos
   - Usar conexiones SSL

3. **Email**:
   - Configurar un servidor SMTP real (Gmail, SendGrid, etc.)
   - Verificar dominio para evitar spam

4. **Performance**:
   - Configurar cache (Redis)
   - Usar CDN para archivos estáticos
   - Optimizar queries de base de datos

## Licencia

Este proyecto está bajo la Licencia MIT. Ver el archivo [LICENSE](LICENSE) para más detalles.
