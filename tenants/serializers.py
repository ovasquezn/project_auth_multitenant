"""
Serializers for tenant management.
"""

from rest_framework import serializers
from .models import Tenant, TenantUser, TenantInvitation
from users.models import User
from authentication.serializers import UserSerializer


class TenantSerializer(serializers.ModelSerializer):
    """
    Serializer for Tenant model.
    """
    current_user_count = serializers.ReadOnlyField()
    can_add_users = serializers.ReadOnlyField()
    domain_url = serializers.ReadOnlyField(source='get_domain_url')

    class Meta:
        model = Tenant
        fields = [
            'id', 'name', 'slug', 'domain', 'admin_email', 'is_active',
            'subscription_plan', 'max_users', 'current_user_count',
            'can_add_users', 'domain_url', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class TenantCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating a new tenant.
    """
    class Meta:
        model = Tenant
        fields = [
            'name', 'slug', 'domain', 'admin_email', 'subscription_plan',
            'max_users', 'settings'
        ]

    def validate_slug(self, value):
        """Validate tenant slug."""
        if Tenant.objects.filter(slug=value).exists():
            raise serializers.ValidationError("Ya existe un tenant con este slug.")
        return value

    def validate_domain(self, value):
        """Validate tenant domain."""
        if Tenant.objects.filter(domain=value).exists():
            raise serializers.ValidationError("Ya existe un tenant con este dominio.")
        return value


class TenantUserSerializer(serializers.ModelSerializer):
    """
    Serializer for TenantUser model.
    """
    user = UserSerializer(read_only=True)
    user_email = serializers.EmailField(write_only=True, required=False)
    user_first_name = serializers.CharField(write_only=True, required=False)
    user_last_name = serializers.CharField(write_only=True, required=False)
    user_phone = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = TenantUser
        fields = [
            'id', 'user', 'role', 'is_active', 'joined_at', 'last_login',
            'user_email', 'user_first_name', 'user_last_name', 'user_phone'
        ]
        read_only_fields = ['id', 'joined_at', 'last_login']

    def validate_role(self, value):
        """Validate user role."""
        valid_roles = ['owner', 'admin', 'manager', 'user']
        if value not in valid_roles:
            raise serializers.ValidationError(f"Rol inválido. Debe ser uno de: {', '.join(valid_roles)}")
        return value


class TenantUserCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating a new tenant user.
    """
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    phone = serializers.CharField(required=False, allow_blank=True)
    password = serializers.CharField(write_only=True)

    class Meta:
        model = TenantUser
        fields = [
            'email', 'first_name', 'last_name', 'phone', 'password',
            'role', 'is_active'
        ]

    def validate_email(self, value):
        """Validate email."""
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Ya existe un usuario con este email.")
        return value

    def validate_role(self, value):
        """Validate user role."""
        valid_roles = ['admin', 'manager', 'user']  # Owner can't be assigned
        if value not in valid_roles:
            raise serializers.ValidationError(f"Rol inválido. Debe ser uno de: {', '.join(valid_roles)}")
        return value

    def create(self, validated_data):
        """Create user and tenant user relationship."""
        # Extract user data
        user_data = {
            'email': validated_data['email'],
            'first_name': validated_data['first_name'],
            'last_name': validated_data['last_name'],
            'phone': validated_data.get('phone', ''),
            'password': validated_data['password'],
        }
        
        # Create user
        user = User.objects.create_user(**user_data)
        
        # Create tenant user relationship
        tenant_user = TenantUser.objects.create(
            user=user,
            tenant=self.context['tenant'],
            role=validated_data['role'],
            is_active=validated_data.get('is_active', True)
        )
        
        return tenant_user


class TenantInvitationSerializer(serializers.ModelSerializer):
    """
    Serializer for TenantInvitation model.
    """
    invited_by = UserSerializer(read_only=True)
    is_expired = serializers.ReadOnlyField()
    is_valid = serializers.ReadOnlyField()

    class Meta:
        model = TenantInvitation
        fields = [
            'id', 'email', 'role', 'invited_by', 'is_accepted',
            'is_expired', 'is_valid', 'expires_at', 'created_at'
        ]
        read_only_fields = [
            'id', 'invited_by', 'is_accepted', 'is_expired',
            'is_valid', 'expires_at', 'created_at'
        ]

    def validate_role(self, value):
        """Validate invitation role."""
        valid_roles = ['admin', 'manager', 'user']  # Owner can't be invited
        if value not in valid_roles:
            raise serializers.ValidationError(f"Rol inválido. Debe ser uno de: {', '.join(valid_roles)}")
        return value

    def validate_email(self, value):
        """Validate email."""
        # Check if user already exists in this tenant
        if hasattr(self, 'context') and 'tenant' in self.context:
            tenant = self.context['tenant']
            if TenantUser.objects.filter(
                tenant=tenant,
                user__email=value,
                is_active=True
            ).exists():
                raise serializers.ValidationError("El usuario ya pertenece a este tenant.")
        
        return value


class TenantStatsSerializer(serializers.Serializer):
    """
    Serializer for tenant statistics.
    """
    total_users = serializers.IntegerField()
    max_users = serializers.IntegerField()
    active_users = serializers.IntegerField()
    pending_invitations = serializers.IntegerField()
    subscription_plan = serializers.CharField()
    created_at = serializers.DateTimeField()


class TenantSwitchSerializer(serializers.Serializer):
    """
    Serializer for tenant switching.
    """
    tenant_slug = serializers.SlugField()

    def validate_tenant_slug(self, value):
        """Validate tenant slug exists and user has access."""
        try:
            tenant = Tenant.objects.get(slug=value, is_active=True)
            # Check if user has access to this tenant
            if not TenantUser.objects.filter(
                tenant=tenant,
                user=self.context['request'].user,
                is_active=True
            ).exists():
                raise serializers.ValidationError("No tienes acceso a este tenant.")
            return value
        except Tenant.DoesNotExist:
            raise serializers.ValidationError("Tenant no encontrado.")


