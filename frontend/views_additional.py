"""
Additional frontend views for the authentication system.
"""

from django.shortcuts import render, redirect
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.views.generic import TemplateView
from authentication.serializers import UserRegistrationSerializer
import logging

logger = logging.getLogger(__name__)


class RegisterView(TemplateView):
    """
    Registration page view.
    """
    template_name = 'frontend/register.html'

    def get(self, request, *args, **kwargs):
        """Display registration form."""
        if request.user.is_authenticated:
            return redirect('frontend:dashboard')
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        """Handle registration form submission."""
        # Prepare data for serializer
        # Only include optional fields if they have a value (not empty)
        data = {
            'email': request.POST.get('email'),
            'first_name': request.POST.get('first_name'),
            'last_name': request.POST.get('last_name'),
            'phone': request.POST.get('phone', '') or None,
            'password': request.POST.get('password'),
            'password_confirm': request.POST.get('password_confirm'),
        }
        
        # Add optional fields only if they have values
        tenant_slug = request.POST.get('tenant_slug', '').strip()
        if tenant_slug:
            data['tenant_slug'] = tenant_slug
        
        invitation_token = request.POST.get('invitation_token', '').strip()
        if invitation_token:
            data['invitation_token'] = invitation_token
        
        # Use the serializer directly instead of HTTP request
        try:
            serializer = UserRegistrationSerializer(data=data)
            if serializer.is_valid():
                user = serializer.save()
                
                # Send verification email
                from authentication.tasks import send_verification_email
                try:
                    send_verification_email.delay(user.id)
                except Exception as e:
                    logger.warning(f"Celery not available, sending email synchronously: {str(e)}")
                    try:
                        send_verification_email(user.id)
                    except Exception as email_error:
                        logger.error(f"Error sending verification email: {str(email_error)}")
                
                messages.success(request, 'Registro exitoso. Revisa tu email para verificar tu cuenta.')
                return redirect('frontend:login')
            else:
                # Handle validation errors
                for field, errors in serializer.errors.items():
                    if isinstance(errors, list):
                        for error in errors:
                            messages.error(request, f"{field}: {error}")
                    else:
                        messages.error(request, f"{field}: {errors}")
        except Exception as e:
            logger.error(f"Error in registration: {str(e)}", exc_info=True)
            messages.error(request, f'Error al registrar: {str(e)}')
        
        return render(request, self.template_name)


class DashboardView(TemplateView):
    """
    Dashboard view.
    """
    template_name = 'frontend/dashboard.html'

    @method_decorator(login_required)
    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Get dashboard context data."""
        context = super().get_context_data(**kwargs)
        
        # Get user data from session or from authenticated user
        # Use 'user_data' instead of 'user' to avoid overriding the User object
        user_data = self.request.session.get('user_data', {})
        if not user_data and self.request.user.is_authenticated:
            user_data = {
                'id': str(self.request.user.id),
                'email': self.request.user.email,
                'first_name': self.request.user.first_name,
                'last_name': self.request.user.last_name,
                'is_verified': self.request.user.is_verified,
            }
        context['user_data'] = user_data
        
        # Get tenant data if available
        if hasattr(self.request, 'tenant') and self.request.tenant:
            context['tenant'] = {
                'name': self.request.tenant.name,
                'slug': self.request.tenant.slug,
                'domain': self.request.tenant.domain,
            }
        else:
            # If no tenant, try to get user's tenant from database
            if self.request.user.is_authenticated:
                from tenants.models import TenantUser
                tenant_user = TenantUser.objects.filter(user=self.request.user, is_active=True).first()
                if tenant_user:
                    context['tenant'] = {
                        'name': tenant_user.tenant.name,
                        'slug': tenant_user.tenant.slug,
                        'domain': tenant_user.tenant.domain,
                    }
        
        return context


def logout_view(request):
    """
    Logout view.
    """
    # Get refresh token from session
    refresh_token = request.session.get('refresh_token')
    if refresh_token:
        # Make API call to logout
        api_url = f"{request.build_absolute_uri('/')}api/auth/logout/"
        data = {'refresh': refresh_token}
        
        try:
            requests.post(api_url, json=data)
        except:
            pass
    
    # Clear session
    request.session.flush()
    logout(request)
    
    messages.success(request, 'Sesión cerrada exitosamente.')
    return redirect('frontend:login')


@csrf_exempt
def verify_email(request):
    """
    Email verification view.
    """
    from authentication.serializers import EmailVerificationSerializer
    import logging
    
    logger = logging.getLogger(__name__)
    
    token = request.GET.get('token')
    if not token:
        messages.error(request, 'Token de verificación no proporcionado.')
        return redirect('frontend:login')
    
    # Use serializer directly instead of HTTP request
    try:
        serializer = EmailVerificationSerializer(data={'token': token})
        if serializer.is_valid():
            user = serializer.save()
            messages.success(request, f'¡Email verificado exitosamente! Ya puedes iniciar sesión con {user.email}.')
        else:
            # Handle validation errors
            errors = serializer.errors
            if 'token' in errors:
                for error in errors['token']:
                    messages.error(request, error)
            else:
                messages.error(request, 'Error al verificar el email. El token puede ser inválido o haber expirado.')
    except Exception as e:
        logger.error(f"Error in email verification: {str(e)}", exc_info=True)
        messages.error(request, 'Error al verificar el email. Por favor, intenta nuevamente o solicita un nuevo enlace de verificación.')
    
    return redirect('frontend:login')


class ProfileView(TemplateView):
    """
    User profile view.
    """
    template_name = 'frontend/profile.html'

    @method_decorator(login_required)
    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Get profile context data."""
        context = super().get_context_data(**kwargs)
        context['user'] = self.request.user
        if hasattr(self.request.user, 'profile'):
            context['profile'] = self.request.user.profile
        return context


class PasswordChangeView(TemplateView):
    """
    Password change view.
    """
    template_name = 'frontend/password_change.html'

    @method_decorator(login_required)
    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        """Handle password change form submission."""
        from authentication.serializers import PasswordChangeSerializer
        import logging
        
        logger = logging.getLogger(__name__)
        
        data = {
            'old_password': request.POST.get('old_password'),
            'new_password': request.POST.get('new_password'),
            'new_password_confirm': request.POST.get('new_password_confirm'),
        }
        
        try:
            serializer = PasswordChangeSerializer(data=data, context={'request': request})
            if serializer.is_valid():
                user = request.user
                user.set_password(serializer.validated_data['new_password'])
                user.save()
                
                messages.success(request, 'Contraseña cambiada exitosamente. Por favor, inicia sesión nuevamente.')
                return redirect('frontend:login')
            else:
                # Handle validation errors
                errors = serializer.errors
                for field, field_errors in errors.items():
                    if isinstance(field_errors, list):
                        for error in field_errors:
                            messages.error(request, f"{field}: {error}")
                    else:
                        messages.error(request, f"{field}: {field_errors}")
        except Exception as e:
            logger.error(f"Error in password change: {str(e)}", exc_info=True)
            messages.error(request, 'Error al cambiar la contraseña. Por favor, intenta nuevamente.')
        
        return render(request, self.template_name)


class TenantListView(TemplateView):
    """
    List tenants view.
    - Regular users see only their tenants
    - Superusers see all tenants in the system
    """
    template_name = 'frontend/tenants.html'

    @method_decorator(login_required)
    def dispatch(self, request, *args, **kwargs):
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Get tenants context data."""
        context = super().get_context_data(**kwargs)
        from tenants.models import TenantUser, Tenant
        
        if self.request.user.is_superuser:
            # Superusers see all tenants
            all_tenants = Tenant.objects.all().order_by('-created_at')
            context['tenants'] = all_tenants
            # Get tenant_users for display (to show admin's role in each tenant)
            tenant_users = TenantUser.objects.filter(
                user=self.request.user, 
                is_active=True
            ).select_related('tenant')
            # Create a list of tenant_users for template iteration
            context['tenant_users'] = list(tenant_users)
            context['is_admin_view'] = True
        else:
            # Regular users see only their tenants
            tenant_users = TenantUser.objects.filter(
                user=self.request.user, 
                is_active=True
            ).select_related('tenant')
            context['tenant_users'] = tenant_users
            context['tenants'] = [tu.tenant for tu in tenant_users]
            context['is_admin_view'] = False
        
        return context


class TenantCreateView(TemplateView):
    """
    Create tenant view.
    Only superusers can access this view.
    """
    template_name = 'frontend/tenant_create.html'

    @method_decorator(login_required)
    def dispatch(self, request, *args, **kwargs):
        # Only superusers can create tenants
        if not request.user.is_superuser:
            messages.error(request, 'Solo los administradores del sistema pueden crear tenants.')
            return redirect('frontend:dashboard')
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        """Handle tenant creation form submission."""
        from tenants.serializers import TenantCreateSerializer
        from tenants.models import TenantUser
        from authentication.tasks import send_welcome_email
        import logging
        
        logger = logging.getLogger(__name__)
        
        # Double check permission
        if not request.user.is_superuser:
            messages.error(request, 'Solo los administradores del sistema pueden crear tenants.')
            return redirect('frontend:dashboard')
        
        data = {
            'name': request.POST.get('name'),
            'slug': request.POST.get('slug'),
            'domain': request.POST.get('domain'),
            'admin_email': request.POST.get('admin_email', request.user.email),
            'subscription_plan': request.POST.get('subscription_plan', 'free'),
            'max_users': request.POST.get('max_users', 5),
        }
        
        try:
            serializer = TenantCreateSerializer(data=data)
            if serializer.is_valid():
                tenant = serializer.save()
                
                # Create tenant user relationship
                TenantUser.objects.create(
                    user=request.user,
                    tenant=tenant,
                    role='owner'
                )
                
                # Send welcome email
                try:
                    send_welcome_email.delay(request.user.id, tenant.id)
                except Exception as e:
                    logger.warning(f"Celery not available, sending email synchronously: {str(e)}")
                    try:
                        send_welcome_email(request.user.id, tenant.id)
                    except Exception as email_error:
                        logger.error(f"Error sending welcome email: {str(email_error)}")
                
                messages.success(request, f'Tenant "{tenant.name}" creado exitosamente. Eres el propietario.')
                return redirect('frontend:tenants')
            else:
                # Handle validation errors
                errors = serializer.errors
                for field, field_errors in errors.items():
                    if isinstance(field_errors, list):
                        for error in field_errors:
                            messages.error(request, f"{field}: {error}")
                    else:
                        messages.error(request, f"{field}: {field_errors}")
        except Exception as e:
            logger.error(f"Error creating tenant: {str(e)}", exc_info=True)
            messages.error(request, f'Error al crear el tenant: {str(e)}')
        
        return render(request, self.template_name)


@csrf_exempt
def password_reset(request):
    """
    Password reset view.
    """
    if request.method == 'POST':
        email = request.POST.get('email')
        if not email:
            messages.error(request, 'Email es requerido.')
            return render(request, 'frontend/password_reset.html')
        
        # Make API call to request password reset
        api_url = f"{request.build_absolute_uri('/')}api/auth/password/reset/"
        data = {'email': email}
        
        try:
            response = requests.post(api_url, json=data)
            if response.status_code == 200:
                messages.success(request, 'Se ha enviado un email con las instrucciones para restablecer tu contraseña.')
            else:
                error_data = response.json()
                messages.error(request, error_data.get('error', 'Error al solicitar el restablecimiento de contraseña.'))
        except Exception as e:
            messages.error(request, 'Error de conexión. Intenta nuevamente.')
    
    return render(request, 'frontend/password_reset.html')


@csrf_exempt
def password_reset_confirm(request):
    """
    Password reset confirmation view.
    """
    token = request.GET.get('token')
    if not token:
        messages.error(request, 'Token de restablecimiento no proporcionado.')
        return redirect('frontend:password_reset')
    
    if request.method == 'POST':
        data = {
            'token': token,
            'new_password': request.POST.get('new_password'),
            'new_password_confirm': request.POST.get('new_password_confirm'),
        }
        
        # Make API call to confirm password reset
        api_url = f"{request.build_absolute_uri('/')}api/auth/password/reset/confirm/"
        
        try:
            response = requests.post(api_url, json=data)
            if response.status_code == 200:
                messages.success(request, 'Contraseña restablecida exitosamente.')
                return redirect('frontend:login')
            else:
                error_data = response.json()
                for field, errors in error_data.items():
                    if isinstance(errors, list):
                        for error in errors:
                            messages.error(request, f"{field}: {error}")
                    else:
                        messages.error(request, f"{field}: {errors}")
        except Exception as e:
            messages.error(request, 'Error de conexión. Intenta nuevamente.')
    
    return render(request, 'frontend/password_reset_confirm.html', {'token': token})


