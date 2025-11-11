"""
Authentication views for the API.
"""

from rest_framework import status, generics, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from django.contrib.auth import login, logout
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone
from django.template.loader import render_to_string
from django.shortcuts import get_object_or_404
from .serializers import (
    UserRegistrationSerializer, UserLoginSerializer, PasswordChangeSerializer,
    PasswordResetRequestSerializer, PasswordResetConfirmSerializer,
    EmailVerificationSerializer, UserSerializer, UserProfileSerializer
)
from users.models import User, PasswordResetToken
from tenants.models import Tenant, TenantInvitation
from .tasks import send_verification_email, send_password_reset_email
import logging

logger = logging.getLogger(__name__)


class UserRegistrationView(APIView):
    """
    User registration endpoint.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        """Register a new user."""
        try:
            serializer = UserRegistrationSerializer(data=request.data)
            if serializer.is_valid():
                user = serializer.save()
                
                # Send verification email (async if Celery is available, sync otherwise)
                try:
                    send_verification_email.delay(user.id)
                except Exception as e:
                    # If Celery is not available, send email synchronously
                    logger.warning(f"Celery not available, sending email synchronously: {str(e)}")
                    try:
                        send_verification_email(user.id)
                    except Exception as email_error:
                        logger.error(f"Error sending verification email: {str(email_error)}")
                
                return Response({
                    'message': 'Usuario registrado exitosamente. Revisa tu email para verificar tu cuenta.',
                    'user_id': str(user.id)
                }, status=status.HTTP_201_CREATED)
            
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error in user registration: {str(e)}", exc_info=True)
            return Response({
                'error': 'Error interno del servidor. Por favor, intenta nuevamente.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class UserLoginView(TokenObtainPairView):
    """
    User login endpoint with JWT tokens.
    """
    serializer_class = UserLoginSerializer

    def post(self, request, *args, **kwargs):
        """Login user and return JWT tokens."""
        serializer = self.get_serializer(data=request.data)
        if serializer.is_valid():
            user = serializer.validated_data['user']
            
            # Update last login
            user.last_login = timezone.now()
            user.save(update_fields=['last_login'])
            
            # Update tenant user last login
            if hasattr(request, 'tenant') and request.tenant:
                try:
                    tenant_user = user.tenant_users.filter(tenant=request.tenant).first()
                    if tenant_user:
                        tenant_user.update_last_login()
                except:
                    pass
            
            # Generate tokens
            refresh = RefreshToken.for_user(user)
            access_token = refresh.access_token
            
            # Add custom claims
            access_token['tenant_id'] = str(request.tenant.id) if hasattr(request, 'tenant') and request.tenant else None
            access_token['tenant_role'] = user.current_tenant_role if hasattr(request, 'tenant') and request.tenant else None
            
            return Response({
                'access': str(access_token),
                'refresh': str(refresh),
                'user': UserSerializer(user).data
            }, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class TokenRefreshView(TokenRefreshView):
    """
    Token refresh endpoint.
    """
    pass


class UserLogoutView(APIView):
    """
    User logout endpoint.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        """Logout user and blacklist refresh token."""
        try:
            refresh_token = request.data["refresh"]
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response({'message': 'Sesión cerrada exitosamente.'}, status=status.HTTP_200_OK)
        except Exception as e:
            return Response({'error': 'Token inválido.'}, status=status.HTTP_400_BAD_REQUEST)


class PasswordChangeView(APIView):
    """
    Password change endpoint.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        """Change user password."""
        serializer = PasswordChangeSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            user = request.user
            user.set_password(serializer.validated_data['new_password'])
            user.save()
            
            # Logout from all devices
            user.auth_token_set.all().delete()
            
            return Response({'message': 'Contraseña cambiada exitosamente.'}, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetRequestView(APIView):
    """
    Password reset request endpoint.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        """Request password reset."""
        serializer = PasswordResetRequestSerializer(data=request.data, context={'request': request})
        if serializer.is_valid():
            token = serializer.save()
            
            # Send password reset email
            user = User.objects.get(email=serializer.validated_data['email'])
            send_password_reset_email.delay(user.id, token)
            
            return Response({
                'message': 'Se ha enviado un email con las instrucciones para restablecer tu contraseña.'
            }, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetConfirmView(APIView):
    """
    Password reset confirmation endpoint.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        """Confirm password reset."""
        serializer = PasswordResetConfirmSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            
            # Logout from all devices
            user.auth_token_set.all().delete()
            
            return Response({'message': 'Contraseña restablecida exitosamente.'}, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class EmailVerificationView(APIView):
    """
    Email verification endpoint.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        """Verify user email."""
        try:
            serializer = EmailVerificationSerializer(data=request.data)
            if serializer.is_valid():
                user = serializer.save()
                return Response({
                    'message': 'Email verificado exitosamente. Ya puedes iniciar sesión.',
                    'user_id': str(user.id)
                }, status=status.HTTP_200_OK)
            
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            logger.error(f"Error in email verification: {str(e)}", exc_info=True)
            return Response({
                'error': 'Error al verificar el email. Por favor, intenta nuevamente.'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ResendVerificationEmailView(APIView):
    """
    Resend verification email endpoint.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        """Resend verification email."""
        user = request.user
        if user.is_verified:
            return Response({'error': 'El usuario ya está verificado.'}, status=status.HTTP_400_BAD_REQUEST)
        
        send_verification_email.delay(user.id)
        return Response({'message': 'Email de verificación enviado.'}, status=status.HTTP_200_OK)


class UserProfileView(generics.RetrieveUpdateAPIView):
    """
    User profile endpoint.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class UserProfileUpdateView(generics.UpdateAPIView):
    """
    User profile update endpoint.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = UserProfileSerializer

    def get_object(self):
        return self.request.user.profile


@api_view(['POST'])
@permission_classes([permissions.AllowAny])
def accept_invitation(request):
    """
    Accept tenant invitation.
    """
    invitation_token = request.data.get('token')
    if not invitation_token:
        return Response({'error': 'Token de invitación requerido.'}, status=status.HTTP_400_BAD_REQUEST)
    
    try:
        invitation = TenantInvitation.objects.get(token=invitation_token)
        if not invitation.is_valid:
            return Response({'error': 'Invitación inválida o expirada.'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Check if user already exists
        try:
            user = User.objects.get(email=invitation.email)
            if user.tenant_users.filter(tenant=invitation.tenant).exists():
                return Response({'error': 'El usuario ya pertenece a este tenant.'}, status=status.HTTP_400_BAD_REQUEST)
        except User.DoesNotExist:
            return Response({'error': 'Usuario no encontrado. Regístrate primero.'}, status=status.HTTP_400_BAD_REQUEST)
        
        # Create tenant user relationship
        TenantUser.objects.create(
            user=user,
            tenant=invitation.tenant,
            role=invitation.role
        )
        
        # Mark invitation as accepted
        invitation.is_accepted = True
        invitation.save()
        
        return Response({'message': 'Invitación aceptada exitosamente.'}, status=status.HTTP_200_OK)
    
    except TenantInvitation.DoesNotExist:
        return Response({'error': 'Invitación no encontrada.'}, status=status.HTTP_404_NOT_FOUND)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def user_info(request):
    """
    Get current user information.
    """
    serializer = UserSerializer(request.user)
    return Response(serializer.data)