"""
Tenant models for multitenant system.
"""

from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import RegexValidator
from django.utils import timezone
import uuid

User = get_user_model()


class Tenant(models.Model):
    """
    Model representing a tenant (company/organization) in the multitenant system.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, verbose_name="Nombre de la Empresa")
    slug = models.SlugField(
        max_length=50,
        unique=True,
        validators=[
            RegexValidator(
                regex=r'^[a-z0-9-]+$',
                message='El slug solo puede contener letras minúsculas, números y guiones.'
            )
        ],
        verbose_name="Slug"
    )
    domain = models.CharField(
        max_length=100,
        unique=True,
        validators=[
            RegexValidator(
                regex=r'^[a-z0-9.-]+\.[a-z]{2,}$',
                message='Formato de dominio inválido.'
            )
        ],
        verbose_name="Dominio"
    )
    admin_email = models.EmailField(verbose_name="Email del Administrador")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Fecha de Actualización")
    subscription_plan = models.CharField(
        max_length=20,
        choices=[
            ('free', 'Gratuito'),
            ('basic', 'Básico'),
            ('premium', 'Premium'),
            ('enterprise', 'Empresarial'),
        ],
        default='free',
        verbose_name="Plan de Suscripción"
    )
    max_users = models.PositiveIntegerField(default=5, verbose_name="Máximo de Usuarios")
    settings = models.JSONField(default=dict, blank=True, verbose_name="Configuraciones")

    class Meta:
        verbose_name = "Tenant"
        verbose_name_plural = "Tenants"
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} ({self.slug})"

    @property
    def current_user_count(self):
        """Return the current number of users in this tenant."""
        return self.users.count()

    @property
    def can_add_users(self):
        """Check if the tenant can add more users."""
        return self.current_user_count < self.max_users

    def get_domain_url(self):
        """Get the full domain URL for this tenant."""
        protocol = 'https' if not self.domain.startswith('localhost') else 'http'
        return f"{protocol}://{self.domain}"


class TenantUser(models.Model):
    """
    Model representing the relationship between users and tenants.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='tenant_user',
        verbose_name="Usuario"
    )
    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.CASCADE,
        related_name='users',
        verbose_name="Tenant"
    )
    role = models.CharField(
        max_length=20,
        choices=[
            ('owner', 'Propietario'),
            ('admin', 'Administrador'),
            ('manager', 'Gerente'),
            ('user', 'Usuario'),
        ],
        default='user',
        verbose_name="Rol"
    )
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    joined_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Ingreso")
    last_login = models.DateTimeField(null=True, blank=True, verbose_name="Último Acceso")

    class Meta:
        verbose_name = "Usuario del Tenant"
        verbose_name_plural = "Usuarios del Tenant"
        unique_together = ['user', 'tenant']
        ordering = ['-joined_at']

    def __str__(self):
        return f"{self.user.email} en {self.tenant.name}"

    def update_last_login(self):
        """Update the last login timestamp."""
        self.last_login = timezone.now()
        self.save(update_fields=['last_login'])


class TenantInvitation(models.Model):
    """
    Model for managing tenant invitations.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tenant = models.ForeignKey(
        Tenant,
        on_delete=models.CASCADE,
        related_name='invitations',
        verbose_name="Tenant"
    )
    email = models.EmailField(verbose_name="Email Invitado")
    role = models.CharField(
        max_length=20,
        choices=[
            ('admin', 'Administrador'),
            ('manager', 'Gerente'),
            ('user', 'Usuario'),
        ],
        default='user',
        verbose_name="Rol"
    )
    invited_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='sent_invitations',
        verbose_name="Invitado por"
    )
    token = models.CharField(max_length=100, unique=True, verbose_name="Token")
    is_accepted = models.BooleanField(default=False, verbose_name="Aceptada")
    expires_at = models.DateTimeField(verbose_name="Expira en")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Fecha de Creación")

    class Meta:
        verbose_name = "Invitación del Tenant"
        verbose_name_plural = "Invitaciones del Tenant"
        ordering = ['-created_at']

    def __str__(self):
        return f"Invitación para {self.email} en {self.tenant.name}"

    @property
    def is_expired(self):
        """Check if the invitation has expired."""
        return timezone.now() > self.expires_at

    @property
    def is_valid(self):
        """Check if the invitation is valid (not expired and not accepted)."""
        return not self.is_expired and not self.is_accepted