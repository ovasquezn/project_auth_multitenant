"""
Serializers for authentication API.
"""

from rest_framework import serializers
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from users.models import User, UserProfile, PasswordResetToken
from tenants.models import Tenant, TenantUser, TenantInvitation
import secrets
import string
from datetime import timedelta
from django.utils import timezone


class UserRegistrationSerializer(serializers.ModelSerializer):
    """
    Serializer for user registration.
    """
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)
    tenant_slug = serializers.CharField(write_only=True, required=False)
    invitation_token = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = [
            'email', 'first_name', 'last_name', 'phone',
            'password', 'password_confirm', 'tenant_slug', 'invitation_token'
        ]

    def validate(self, attrs):
        """Validate the registration data."""
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError("Las contraseñas no coinciden.")
        
        # Check if user is registering with invitation
        if attrs.get('invitation_token'):
            try:
                invitation = TenantInvitation.objects.get(
                    token=attrs['invitation_token'],
                    is_accepted=False
                )
                if invitation.is_expired:
                    raise serializers.ValidationError("La invitación ha expirado.")
            except TenantInvitation.DoesNotExist:
                raise serializers.ValidationError("Token de invitación inválido.")
        
        # Check if user is registering for a new tenant
        elif attrs.get('tenant_slug'):
            try:
                tenant = Tenant.objects.get(slug=attrs['tenant_slug'], is_active=True)
                if not tenant.can_add_users:
                    raise serializers.ValidationError("El tenant ha alcanzado el límite de usuarios.")
            except Tenant.DoesNotExist:
                raise serializers.ValidationError("Tenant no encontrado.")
        
        return attrs

    def create(self, validated_data):
        """Create a new user."""
        validated_data.pop('password_confirm')
        tenant_slug = validated_data.pop('tenant_slug', None)
        invitation_token = validated_data.pop('invitation_token', None)
        
        # Create user
        user = User.objects.create_user(**validated_data)
        
        # Create user profile
        UserProfile.objects.create(user=user)
        
        # Handle tenant assignment
        if invitation_token:
            invitation = TenantInvitation.objects.get(token=invitation_token)
            TenantUser.objects.create(
                user=user,
                tenant=invitation.tenant,
                role=invitation.role
            )
            invitation.is_accepted = True
            invitation.save()
        elif tenant_slug:
            tenant = Tenant.objects.get(slug=tenant_slug)
            TenantUser.objects.create(
                user=user,
                tenant=tenant,
                role='owner'  # First user becomes owner
            )
        
        return user


class UserLoginSerializer(serializers.Serializer):
    """
    Serializer for user login.
    """
    email = serializers.EmailField()
    password = serializers.CharField()

    def validate(self, attrs):
        """Validate login credentials."""
        email = attrs.get('email')
        password = attrs.get('password')
        
        if email and password:
            user = authenticate(email=email, password=password)
            if not user:
                raise serializers.ValidationError("Credenciales inválidas.")
            if not user.is_active:
                raise serializers.ValidationError("La cuenta está desactivada.")
            if not user.is_verified:
                raise serializers.ValidationError("La cuenta no está verificada.")
            
            attrs['user'] = user
        else:
            raise serializers.ValidationError("Email y contraseña son requeridos.")
        
        return attrs


class PasswordChangeSerializer(serializers.Serializer):
    """
    Serializer for password change.
    """
    old_password = serializers.CharField()
    new_password = serializers.CharField(validators=[validate_password])
    new_password_confirm = serializers.CharField()

    def validate(self, attrs):
        """Validate password change data."""
        if attrs['new_password'] != attrs['new_password_confirm']:
            raise serializers.ValidationError("Las nuevas contraseñas no coinciden.")
        return attrs

    def validate_old_password(self, value):
        """Validate old password."""
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError("La contraseña actual es incorrecta.")
        return value


class PasswordResetRequestSerializer(serializers.Serializer):
    """
    Serializer for password reset request.
    """
    email = serializers.EmailField()

    def validate_email(self, value):
        """Validate email exists."""
        try:
            User.objects.get(email=value, is_active=True)
        except User.DoesNotExist:
            raise serializers.ValidationError("No existe una cuenta con este email.")
        return value

    def save(self):
        """Create password reset token."""
        email = self.validated_data['email']
        user = User.objects.get(email=email)
        
        # Invalidate existing tokens
        PasswordResetToken.objects.filter(user=user, is_used=False).update(is_used=True)
        
        # Create new token
        token = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
        expires_at = timezone.now() + timedelta(hours=24)
        
        PasswordResetToken.objects.create(
            user=user,
            token=token,
            expires_at=expires_at,
            ip_address=self.context['request'].META.get('REMOTE_ADDR')
        )
        
        return token


class PasswordResetConfirmSerializer(serializers.Serializer):
    """
    Serializer for password reset confirmation.
    """
    token = serializers.CharField()
    new_password = serializers.CharField(validators=[validate_password])
    new_password_confirm = serializers.CharField()

    def validate(self, attrs):
        """Validate password reset data."""
        if attrs['new_password'] != attrs['new_password_confirm']:
            raise serializers.ValidationError("Las contraseñas no coinciden.")
        return attrs

    def validate_token(self, value):
        """Validate reset token."""
        try:
            reset_token = PasswordResetToken.objects.get(token=value, is_used=False)
            if reset_token.is_expired:
                raise serializers.ValidationError("El token ha expirado.")
            self.reset_token = reset_token
        except PasswordResetToken.DoesNotExist:
            raise serializers.ValidationError("Token inválido.")
        return value

    def save(self):
        """Reset user password."""
        user = self.reset_token.user
        user.set_password(self.validated_data['new_password'])
        user.save()
        
        # Mark token as used
        self.reset_token.is_used = True
        self.reset_token.save()
        
        return user


class EmailVerificationSerializer(serializers.Serializer):
    """
    Serializer for email verification.
    """
    token = serializers.CharField()

    def validate_token(self, value):
        """Validate verification token."""
        # This would be implemented based on your email verification system
        # For now, we'll just validate the format
        if len(value) != 32:
            raise serializers.ValidationError("Token inválido.")
        return value


class TenantInvitationSerializer(serializers.ModelSerializer):
    """
    Serializer for tenant invitations.
    """
    class Meta:
        model = TenantInvitation
        fields = ['email', 'role']
        read_only_fields = ['id', 'token', 'invited_by', 'created_at', 'expires_at']

    def create(self, validated_data):
        """Create tenant invitation."""
        tenant = self.context['tenant']
        invited_by = self.context['request'].user
        
        # Generate token
        token = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
        expires_at = timezone.now() + timedelta(days=7)
        
        invitation = TenantInvitation.objects.create(
            tenant=tenant,
            invited_by=invited_by,
            token=token,
            expires_at=expires_at,
            **validated_data
        )
        
        return invitation


class UserProfileSerializer(serializers.ModelSerializer):
    """
    Serializer for user profile.
    """
    class Meta:
        model = UserProfile
        fields = [
            'bio', 'website', 'location', 'birth_date',
            'notifications_enabled', 'email_notifications',
            'two_factor_enabled', 'preferences'
        ]


class UserSerializer(serializers.ModelSerializer):
    """
    Serializer for user data.
    """
    profile = UserProfileSerializer(read_only=True)
    current_tenant = serializers.SerializerMethodField()
    current_tenant_role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'id', 'email', 'first_name', 'last_name', 'phone',
            'avatar', 'is_verified', 'is_tenant_admin',
            'timezone', 'language', 'created_at', 'updated_at',
            'profile', 'current_tenant', 'current_tenant_role'
        ]
        read_only_fields = ['id', 'is_verified', 'is_tenant_admin', 'created_at', 'updated_at']

    def get_current_tenant(self, obj):
        """Get current tenant information."""
        try:
            tenant = obj.current_tenant
            if tenant:
                return {
                    'id': str(tenant.id),
                    'name': tenant.name,
                    'slug': tenant.slug,
                    'domain': tenant.domain
                }
        except:
            pass
        return None

    def get_current_tenant_role(self, obj):
        """Get current tenant role."""
        try:
            return obj.current_tenant_role
        except:
            return None
