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
        """
        Valida los datos de registro.
        Verifica que las contraseñas coincidan y valida la existencia
        de invitaciones o tenants si se proporcionan.
        """
        if attrs['password'] != attrs['password_confirm']:
            raise serializers.ValidationError(
                "Las contraseñas ingresadas no coinciden. Por favor, verifica que ambas sean idénticas."
            )
        
        # Normalizar valores opcionales: convertir strings vacíos a None
        invitation_token = attrs.get('invitation_token')
        tenant_slug = attrs.get('tenant_slug')
        
        if invitation_token:
            invitation_token = invitation_token.strip() or None
        else:
            invitation_token = None
            
        if tenant_slug:
            tenant_slug = tenant_slug.strip() or None
        else:
            tenant_slug = None
        
        # Validar invitación si se proporciona
        if invitation_token:
            try:
                invitation = TenantInvitation.objects.get(
                    token=invitation_token,
                    is_accepted=False
                )
                if invitation.is_expired:
                    raise serializers.ValidationError(
                        "Esta invitación ya ha expirado. Por favor, solicita una nueva invitación."
                    )
            except TenantInvitation.DoesNotExist:
                raise serializers.ValidationError(
                    "El código de invitación proporcionado no es válido. Verifica que lo hayas copiado correctamente."
                )
        
        # Validar tenant existente si se proporciona slug
        elif tenant_slug:
            try:
                tenant = Tenant.objects.get(slug=tenant_slug, is_active=True)
                if not tenant.can_add_users:
                    raise serializers.ValidationError(
                        f"La organización '{tenant.name}' ha alcanzado el límite máximo de usuarios "
                        f"permitidos en su plan actual. Contacta al administrador para más información."
                    )
            except Tenant.DoesNotExist:
                raise serializers.ValidationError(
                    f"No se encontró ninguna organización con el identificador '{tenant_slug}'. "
                    f"Verifica que el identificador sea correcto o deja este campo vacío para crear una nueva organización."
                )
        
        # Si no se proporciona ni invitación ni slug, se creará un tenant automáticamente
        # Esto se maneja en el método create()
        
        # Actualizar attrs con valores normalizados
        attrs['invitation_token'] = invitation_token
        attrs['tenant_slug'] = tenant_slug
        
        return attrs

    def create(self, validated_data):
        """
        Crea un nuevo usuario y lo asocia a un tenant.
        
        El proceso puede seguir tres caminos:
        1. Si hay código de invitación: une al usuario al tenant de la invitación
        2. Si hay slug de tenant: une al usuario al tenant existente como propietario
        3. Si no hay ninguno: crea automáticamente un nuevo tenant para el usuario
        """
        validated_data.pop('password_confirm')
        tenant_slug = validated_data.pop('tenant_slug', None)
        invitation_token = validated_data.pop('invitation_token', None)
        
        # Normalizar strings vacíos a None
        if tenant_slug:
            tenant_slug = tenant_slug.strip() or None
        if invitation_token:
            invitation_token = invitation_token.strip() or None
        
        # Crear el usuario
        user = User.objects.create_user(**validated_data)
        
        # Crear el perfil del usuario
        UserProfile.objects.create(user=user)
        
        # Asignar tenant según el caso
        if invitation_token:
            # El usuario se une mediante invitación
            invitation = TenantInvitation.objects.get(token=invitation_token)
            TenantUser.objects.create(
                user=user,
                tenant=invitation.tenant,
                role=invitation.role
            )
            invitation.is_accepted = True
            invitation.save()
        elif tenant_slug:
            # El usuario se une a un tenant existente
            tenant = Tenant.objects.get(slug=tenant_slug)
            TenantUser.objects.create(
                user=user,
                tenant=tenant,
                role='owner'  # El primer usuario se convierte en propietario
            )
        else:
            # Crear un nuevo tenant automáticamente para el usuario
            from django.utils.text import slugify
            import re
            
            # Generar nombre del tenant a partir del nombre del usuario o su email
            tenant_name = f"{validated_data.get('first_name', '')} {validated_data.get('last_name', '')}".strip()
            if not tenant_name:
                tenant_name = validated_data.get('email', 'Usuario').split('@')[0]
            
            # Generar slug a partir del email (parte antes del @)
            base_slug = validated_data.get('email', '').split('@')[0]
            base_slug = slugify(base_slug)
            # Asegurar que el slug solo contenga letras minúsculas, números y guiones
            base_slug = re.sub(r'[^a-z0-9-]', '', base_slug.lower())
            base_slug = base_slug[:50]  # Limitar a 50 caracteres
            
            # Asegurar que el slug sea único
            slug = base_slug
            counter = 1
            while Tenant.objects.filter(slug=slug).exists():
                slug = f"{base_slug}-{counter}"[:50]
                counter += 1
            
            # Generar dominio a partir del slug
            base_domain = f"{slug}.localhost"
            domain = base_domain
            counter = 1
            while Tenant.objects.filter(domain=domain).exists():
                domain = f"{slug}-{counter}.localhost"
                counter += 1
            
            # Crear el tenant
            tenant = Tenant.objects.create(
                name=tenant_name[:100],  # Limitar a 100 caracteres
                slug=slug,
                domain=domain,
                admin_email=validated_data.get('email'),
                subscription_plan='free',
                max_users=5,
            )
            
            # Asignar al usuario como propietario del nuevo tenant
            TenantUser.objects.create(
                user=user,
                tenant=tenant,
                role='owner'
            )
        
        return user


class UserLoginSerializer(serializers.Serializer):
    """
    Serializer for user login.
    """
    email = serializers.EmailField()
    password = serializers.CharField()

    def validate(self, attrs):
        """
        Valida las credenciales de inicio de sesión.
        Verifica que el usuario exista, esté activo y verificado.
        """
        email = attrs.get('email')
        password = attrs.get('password')
        
        if email and password:
            user = authenticate(email=email, password=password)
            if not user:
                raise serializers.ValidationError({
                    'non_field_errors': [
                        'El email o la contraseña son incorrectos. '
                        'Verifica que hayas ingresado los datos correctamente.'
                    ]
                })
            if not user.is_active:
                raise serializers.ValidationError({
                    'non_field_errors': [
                        'Tu cuenta ha sido desactivada. '
                        'Si crees que esto es un error, contacta al administrador del sistema.'
                    ]
                })
            if not user.is_verified:
                raise serializers.ValidationError({
                    'non_field_errors': [
                        'Tu cuenta aún no ha sido verificada. '
                        'Por favor, revisa tu bandeja de entrada y haz clic en el enlace de verificación '
                        'que enviamos a tu email. Si no recibiste el email, puedes solicitar uno nuevo.'
                    ]
                })
            
            attrs['user'] = user
        else:
            raise serializers.ValidationError({
                'non_field_errors': [
                    'Debes proporcionar tanto el email como la contraseña para iniciar sesión.'
                ]
            })
        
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
        from users.models import EmailVerificationToken
        
        try:
            verification_token = EmailVerificationToken.objects.get(token=value, is_used=False)
            if verification_token.is_expired:
                raise serializers.ValidationError("El token de verificación ha expirado.")
            self.verification_token = verification_token
        except EmailVerificationToken.DoesNotExist:
            raise serializers.ValidationError("Token de verificación inválido.")
        return value
    
    def save(self):
        """Mark user as verified."""
        verification_token = self.verification_token
        user = verification_token.user
        user.is_verified = True
        user.save()
        
        # Mark token as used
        verification_token.is_used = True
        verification_token.save()
        
        return user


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
