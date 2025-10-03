"""
Celery tasks for authentication system.
"""

from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
from users.models import User, PasswordResetToken
from tenants.models import TenantInvitation
import logging

logger = logging.getLogger(__name__)


@shared_task
def send_verification_email(user_id):
    """
    Send email verification email to user.
    """
    try:
        user = User.objects.get(id=user_id)
        
        # Generate verification token (simplified for demo)
        verification_token = f"verify_{user.id}_{timezone.now().timestamp()}"
        
        # Email content
        subject = 'Verifica tu cuenta - AuthX'
        message = f"""
        Hola {user.get_full_name()},
        
        Gracias por registrarte en AuthX. Para completar tu registro, 
        por favor verifica tu dirección de email haciendo clic en el siguiente enlace:
        
        {settings.FRONTEND_URL}/verify-email?token={verification_token}
        
        Si no creaste esta cuenta, puedes ignorar este email.
        
        Saludos,
        El equipo de AuthX
        """
        
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
        
        logger.info(f"Verification email sent to {user.email}")
        
    except User.DoesNotExist:
        logger.error(f"User with id {user_id} not found")
    except Exception as e:
        logger.error(f"Error sending verification email: {str(e)}")


@shared_task
def send_password_reset_email(user_id, token):
    """
    Send password reset email to user.
    """
    try:
        user = User.objects.get(id=user_id)
        
        # Email content
        subject = 'Restablece tu contraseña - AuthX'
        message = f"""
        Hola {user.get_full_name()},
        
        Recibimos una solicitud para restablecer la contraseña de tu cuenta.
        Si solicitaste este cambio, haz clic en el siguiente enlace:
        
        {settings.FRONTEND_URL}/reset-password?token={token}
        
        Este enlace expirará en 24 horas.
        
        Si no solicitaste este cambio, puedes ignorar este email.
        
        Saludos,
        El equipo de AuthX
        """
        
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
        
        logger.info(f"Password reset email sent to {user.email}")
        
    except User.DoesNotExist:
        logger.error(f"User with id {user_id} not found")
    except Exception as e:
        logger.error(f"Error sending password reset email: {str(e)}")


@shared_task
def send_tenant_invitation_email(invitation_id):
    """
    Send tenant invitation email.
    """
    try:
        invitation = TenantInvitation.objects.get(id=invitation_id)
        
        # Email content
        subject = f'Invitación para unirte a {invitation.tenant.name} - AuthX'
        message = f"""
        Hola,
        
        {invitation.invited_by.get_full_name()} te ha invitado a unirte a {invitation.tenant.name} 
        en AuthX con el rol de {invitation.get_role_display()}.
        
        Para aceptar la invitación, haz clic en el siguiente enlace:
        
        {settings.FRONTEND_URL}/accept-invitation?token={invitation.token}
        
        Esta invitación expirará en 7 días.
        
        Si no deseas unirte, puedes ignorar este email.
        
        Saludos,
        El equipo de AuthX
        """
        
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [invitation.email],
            fail_silently=False,
        )
        
        logger.info(f"Tenant invitation email sent to {invitation.email}")
        
    except TenantInvitation.DoesNotExist:
        logger.error(f"TenantInvitation with id {invitation_id} not found")
    except Exception as e:
        logger.error(f"Error sending tenant invitation email: {str(e)}")


@shared_task
def send_welcome_email(user_id, tenant_id):
    """
    Send welcome email to new tenant user.
    """
    try:
        user = User.objects.get(id=user_id)
        tenant = Tenant.objects.get(id=tenant_id)
        
        # Email content
        subject = f'Bienvenido a {tenant.name} - AuthX'
        message = f"""
        Hola {user.get_full_name()},
        
        ¡Bienvenido a {tenant.name}!
        
        Tu cuenta ha sido creada exitosamente y ya puedes acceder a la plataforma.
        
        Puedes iniciar sesión en: {tenant.get_domain_url()}
        
        Si tienes alguna pregunta, no dudes en contactarnos.
        
        Saludos,
        El equipo de {tenant.name}
        """
        
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
        
        logger.info(f"Welcome email sent to {user.email}")
        
    except (User.DoesNotExist, Tenant.DoesNotExist):
        logger.error(f"User {user_id} or Tenant {tenant_id} not found")
    except Exception as e:
        logger.error(f"Error sending welcome email: {str(e)}")


@shared_task
def cleanup_expired_tokens():
    """
    Clean up expired password reset tokens and invitations.
    """
    try:
        # Clean up expired password reset tokens
        expired_tokens = PasswordResetToken.objects.filter(
            expires_at__lt=timezone.now()
        )
        count_tokens = expired_tokens.count()
        expired_tokens.delete()
        
        # Clean up expired invitations
        expired_invitations = TenantInvitation.objects.filter(
            expires_at__lt=timezone.now(),
            is_accepted=False
        )
        count_invitations = expired_invitations.count()
        expired_invitations.delete()
        
        logger.info(f"Cleaned up {count_tokens} expired tokens and {count_invitations} expired invitations")
        
    except Exception as e:
        logger.error(f"Error cleaning up expired tokens: {str(e)}")
