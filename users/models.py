"""
Custom User model for the multitenant authentication system.
"""

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils import timezone
from django.core.validators import RegexValidator
import uuid


class UserManager(BaseUserManager):
    """
    Custom user manager for the User model.
    """
    
    def create_user(self, email, password=None, **extra_fields):
        """Create and return a regular user with an email and password."""
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, email, password=None, **extra_fields):
        """Create and return a superuser with an email and password."""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_verified', True)
        
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')
        
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """
    Custom User model extending Django's AbstractUser.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, verbose_name="Email")
    first_name = models.CharField(max_length=30, verbose_name="Nombre")
    last_name = models.CharField(max_length=30, verbose_name="Apellido")
    phone = models.CharField(
        max_length=15,
        blank=True,
        null=True,
        validators=[
            RegexValidator(
                regex=r'^\+?1?\d{9,15}$',
                message='Formato de teléfono inválido.'
            )
        ],
        verbose_name="Teléfono"
    )
    avatar = models.ImageField(
        upload_to='avatars/',
        blank=True,
        null=True,
        verbose_name="Avatar"
    )
    is_verified = models.BooleanField(default=False, verbose_name="Verificado")
    is_tenant_admin = models.BooleanField(default=False, verbose_name="Admin de Tenant")
    last_login_ip = models.GenericIPAddressField(blank=True, null=True, verbose_name="Última IP")
    timezone = models.CharField(
        max_length=50,
        default='America/Mexico_City',
        verbose_name="Zona Horaria"
    )
    language = models.CharField(
        max_length=10,
        choices=[
            ('es', 'Español'),
            ('en', 'English'),
        ],
        default='es',
        verbose_name="Idioma"
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Fecha de Actualización")

    # Remove username field since we're using email
    username = None

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']
    
    objects = UserManager()

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.email} ({self.get_full_name()})"

    def get_full_name(self):
        """Return the first_name plus the last_name, with a space in between."""
        full_name = f"{self.first_name} {self.last_name}"
        return full_name.strip()

    def get_short_name(self):
        """Return the short name for the user."""
        return self.first_name

    @property
    def current_tenant(self):
        """Get the current tenant for this user."""
        from tenants.models import TenantUser
        tenant_user = self.tenant_users.filter(is_active=True).first()
        return tenant_user.tenant if tenant_user else None

    @property
    def current_tenant_role(self):
        """Get the current tenant role for this user."""
        from tenants.models import TenantUser
        tenant_user = self.tenant_users.filter(is_active=True).first()
        return tenant_user.role if tenant_user else None

    def can_access_tenant(self, tenant):
        """Check if user can access a specific tenant."""
        from tenants.models import TenantUser
        return self.tenant_users.filter(tenant=tenant, is_active=True).exists()

    def get_tenant_role(self, tenant):
        """Get user's role in a specific tenant."""
        from tenants.models import TenantUser
        tenant_user = self.tenant_users.filter(tenant=tenant).first()
        return tenant_user.role if tenant_user else None


class UserProfile(models.Model):
    """
    Extended profile information for users.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='profile',
        verbose_name="Usuario"
    )
    bio = models.TextField(blank=True, verbose_name="Biografía")
    website = models.URLField(blank=True, verbose_name="Sitio Web")
    location = models.CharField(max_length=100, blank=True, verbose_name="Ubicación")
    birth_date = models.DateField(blank=True, null=True, verbose_name="Fecha de Nacimiento")
    notifications_enabled = models.BooleanField(default=True, verbose_name="Notificaciones Habilitadas")
    email_notifications = models.BooleanField(default=True, verbose_name="Notificaciones por Email")
    two_factor_enabled = models.BooleanField(default=False, verbose_name="Autenticación de Dos Factores")
    security_questions = models.JSONField(default=dict, blank=True, verbose_name="Preguntas de Seguridad")
    preferences = models.JSONField(default=dict, blank=True, verbose_name="Preferencias")

    class Meta:
        verbose_name = "Perfil de Usuario"
        verbose_name_plural = "Perfiles de Usuario"

    def __str__(self):
        return f"Perfil de {self.user.email}"


class UserSession(models.Model):
    """
    Model to track user sessions for security purposes.
    """
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='sessions',
        verbose_name="Usuario"
    )
    session_key = models.CharField(max_length=40, unique=True, verbose_name="Clave de Sesión")
    ip_address = models.GenericIPAddressField(verbose_name="Dirección IP")
    user_agent = models.TextField(verbose_name="User Agent")
    is_active = models.BooleanField(default=True, verbose_name="Activa")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    last_activity = models.DateTimeField(auto_now=True, verbose_name="Última Actividad")

    class Meta:
        verbose_name = "Sesión de Usuario"
        verbose_name_plural = "Sesiones de Usuario"
        ordering = ['-last_activity']

    def __str__(self):
        return f"Sesión de {self.user.email} - {self.ip_address}"

    @property
    def is_expired(self):
        """Check if session is expired (24 hours)."""
        return timezone.now() > self.last_activity + timezone.timedelta(hours=24)


class PasswordResetToken(models.Model):
    """
    Model for password reset tokens.
    """
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='password_reset_tokens',
        verbose_name="Usuario"
    )
    token = models.CharField(max_length=100, unique=True, verbose_name="Token")
    is_used = models.BooleanField(default=False, verbose_name="Usado")
    expires_at = models.DateTimeField(verbose_name="Expira en")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    ip_address = models.GenericIPAddressField(blank=True, null=True, verbose_name="Dirección IP")

    class Meta:
        verbose_name = "Token de Recuperación"
        verbose_name_plural = "Tokens de Recuperación"
        ordering = ['-created_at']

    def __str__(self):
        return f"Token de recuperación para {self.user.email}"

    @property
    def is_expired(self):
        """Check if the token has expired."""
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        """Check if the token is valid (not expired and not used)."""
        return not self.is_expired and not self.is_used


class EmailVerificationToken(models.Model):
    """
    Model for email verification tokens.
    """
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='email_verification_tokens',
        verbose_name="Usuario"
    )
    token = models.CharField(max_length=100, unique=True, verbose_name="Token")
    is_used = models.BooleanField(default=False, verbose_name="Usado")
    expires_at = models.DateTimeField(verbose_name="Expira en")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    ip_address = models.GenericIPAddressField(blank=True, null=True, verbose_name="Dirección IP")

    class Meta:
        verbose_name = "Token de Verificación"
        verbose_name_plural = "Tokens de Verificación"
        ordering = ['-created_at']

    def __str__(self):
        return f"Token de verificación para {self.user.email}"

    @property
    def is_expired(self):
        """Check if the token has expired."""
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        """Check if the token is valid (not expired and not used)."""
        return not self.is_expired and not self.is_used