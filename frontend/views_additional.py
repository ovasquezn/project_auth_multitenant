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
import requests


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
        data = {
            'email': request.POST.get('email'),
            'first_name': request.POST.get('first_name'),
            'last_name': request.POST.get('last_name'),
            'phone': request.POST.get('phone', ''),
            'password': request.POST.get('password'),
            'password_confirm': request.POST.get('password_confirm'),
            'tenant_slug': request.POST.get('tenant_slug', ''),
            'invitation_token': request.POST.get('invitation_token', ''),
        }
        
        # Make API call to register
        api_url = f"{request.build_absolute_uri('/')}api/auth/register/"
        
        try:
            response = requests.post(api_url, json=data)
            if response.status_code == 201:
                messages.success(request, 'Registro exitoso. Revisa tu email para verificar tu cuenta.')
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
        
        # Get user data from session
        user_data = self.request.session.get('user_data', {})
        context['user'] = user_data
        
        # Get tenant data if available
        if hasattr(self.request, 'tenant') and self.request.tenant:
            context['tenant'] = {
                'name': self.request.tenant.name,
                'slug': self.request.tenant.slug,
                'domain': self.request.tenant.domain,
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
    token = request.GET.get('token')
    if not token:
        messages.error(request, 'Token de verificación no proporcionado.')
        return redirect('frontend:login')
    
    # Make API call to verify email
    api_url = f"{request.build_absolute_uri('/')}api/auth/verify-email/"
    data = {'token': token}
    
    try:
        response = requests.post(api_url, json=data)
        if response.status_code == 200:
            messages.success(request, 'Email verificado exitosamente.')
        else:
            error_data = response.json()
            messages.error(request, error_data.get('error', 'Error al verificar el email.'))
    except Exception as e:
        messages.error(request, 'Error de conexión. Intenta nuevamente.')
    
    return redirect('frontend:login')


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
