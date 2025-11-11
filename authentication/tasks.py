"""
Celery tasks for authentication system.
"""

from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone
from users.models import User, PasswordResetToken, EmailVerificationToken
from tenants.models import TenantInvitation
import secrets
import string
from datetime import timedelta
import logging

logger = logging.getLogger(__name__)


@shared_task
def send_verification_email(user_id):
    """
    Send email verification email to user.
    """
    try:
        user = User.objects.get(id=user_id)
        
        # Invalidate existing unused tokens
        EmailVerificationToken.objects.filter(user=user, is_used=False).update(is_used=True)
        
        # Generate secure verification token
        token = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))
        expires_at = timezone.now() + timedelta(days=7)  # Token expires in 7 days
        
        # Create verification token
        verification_token = EmailVerificationToken.objects.create(
            user=user,
            token=token,
            expires_at=expires_at
        )
        
        # Build verification URL
        verification_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
        
        # Contenido del email de verificación
        subject = 'Verifica tu cuenta de email'
        user_name = user.get_full_name() or user.email.split('@')[0]
        message = f"""
Hola {user_name},

Gracias por registrarte en nuestro sistema. Para completar tu registro y 
activar tu cuenta, necesitamos verificar que esta dirección de email te pertenece.

Haz clic en el siguiente enlace para verificar tu cuenta:

{verification_url}

Este enlace será válido durante los próximos 7 días. Después de ese tiempo, 
deberás solicitar un nuevo enlace de verificación.

Si no creaste una cuenta con nosotros, puedes ignorar este mensaje de forma segura.

Si tienes alguna pregunta o necesitas ayuda, no dudes en contactarnos.

Saludos cordiales,
Equipo de Soporte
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
        
        # Contenido del email de recuperación de contraseña
        subject = 'Solicitud de restablecimiento de contraseña'
        user_name = user.get_full_name() or user.email.split('@')[0]
        message = f"""
Hola {user_name},

Recibimos una solicitud para restablecer la contraseña de tu cuenta. 
Si fuiste tú quien hizo esta solicitud, haz clic en el siguiente enlace 
para crear una nueva contraseña:

{settings.FRONTEND_URL}/reset-password?token={token}

Este enlace será válido durante las próximas 24 horas. Después de ese tiempo, 
deberás solicitar un nuevo enlace si aún necesitas cambiar tu contraseña.

IMPORTANTE: Si no solicitaste este cambio de contraseña, ignora este mensaje. 
Tu cuenta permanecerá segura y no se realizará ningún cambio.

Si continúas teniendo problemas para acceder a tu cuenta, contacta a nuestro 
equipo de soporte.

Saludos cordiales,
Equipo de Soporte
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
        
        # Contenido del email de invitación
        inviter_name = invitation.invited_by.get_full_name() or invitation.invited_by.email
        role_display = invitation.get_role_display().lower()
        subject = f'Invitación para unirte a {invitation.tenant.name}'
        message = f"""
Hola,

{inviter_name} te ha invitado a formar parte de {invitation.tenant.name} 
en nuestro sistema. Te han asignado el rol de {role_display}, lo que te permitirá 
acceder a las funcionalidades correspondientes a este nivel de acceso.

Para aceptar esta invitación y crear tu cuenta, haz clic en el siguiente enlace:

{settings.FRONTEND_URL}/accept-invitation?token={invitation.token}

Esta invitación será válida durante los próximos 7 días. Después de ese tiempo, 
deberás solicitar una nueva invitación si aún deseas unirte.

Si no conoces a {inviter_name} o no esperabas esta invitación, puedes ignorar 
este mensaje de forma segura.

Si tienes alguna pregunta sobre esta invitación, puedes contactar directamente 
a {inviter_name} o a nuestro equipo de soporte.

Saludos cordiales,
Equipo de {invitation.tenant.name}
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
        
        # Contenido del email de bienvenida
        user_name = user.get_full_name() or user.email.split('@')[0]
        subject = f'¡Bienvenido a {tenant.name}!'
        message = f"""
Hola {user_name},

¡Nos complace darte la bienvenida a {tenant.name}!

Tu cuenta ha sido creada exitosamente y ya tienes acceso completo a la plataforma. 
Puedes comenzar a utilizar todas las funcionalidades disponibles para tu perfil.

Para acceder a tu cuenta, visita:

{tenant.get_domain_url()}

Inicia sesión con tu email ({user.email}) y la contraseña que configuraste.

Si tienes alguna pregunta, necesitas ayuda con alguna funcionalidad o encuentras 
algún problema, no dudes en contactarnos. Estamos aquí para ayudarte.

Esperamos que disfrutes usando nuestra plataforma.

Saludos cordiales,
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


