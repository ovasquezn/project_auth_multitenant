"""
Frontend views for the authentication system.
"""

from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.views.generic import TemplateView
from django.conf import settings
import requests
import json


class LoginView(TemplateView):
    """
    Login page view.
    """
    template_name = 'frontend/login.html'

    def get(self, request, *args, **kwargs):
        """Display login form."""
        if request.user.is_authenticated:
            return redirect('frontend:dashboard')
        return super().get(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        """Handle login form submission."""
        from authentication.serializers import UserLoginSerializer
        from rest_framework_simplejwt.tokens import RefreshToken
        from django.utils import timezone
        import logging
        
        logger = logging.getLogger(__name__)
        
        email = request.POST.get('email')
        password = request.POST.get('password')
        
        if not email or not password:
            messages.error(request, 'Email y contraseña son requeridos.')
            return render(request, self.template_name)
        
        # Use serializer directly instead of HTTP request
        try:
            serializer = UserLoginSerializer(data={
                'email': email,
                'password': password
            })
            
            if serializer.is_valid():
                user = serializer.validated_data['user']
                
                # Authenticate user in Django session (required for login_required decorator)
                login(request, user)
                
                # Update last login
                user.last_login = timezone.now()
                user.save(update_fields=['last_login'])
                
                # Generate tokens
                refresh = RefreshToken.for_user(user)
                access_token = refresh.access_token
                
                # Store tokens in session
                request.session['access_token'] = str(access_token)
                request.session['refresh_token'] = str(refresh)
                request.session['user_data'] = {
                    'id': str(user.id),
                    'email': user.email,
                    'first_name': user.first_name,
                    'last_name': user.last_name,
                    'is_verified': user.is_verified,
                }
                
                messages.success(request, 'Inicio de sesión exitoso.')
                return redirect('frontend:dashboard')
            else:
                # Handle validation errors
                errors = serializer.errors
                if 'non_field_errors' in errors:
                    for error in errors['non_field_errors']:
                        messages.error(request, error)
                else:
                    for field, field_errors in errors.items():
                        if isinstance(field_errors, list):
                            for error in field_errors:
                                messages.error(request, f"{field}: {error}")
                        else:
                            messages.error(request, f"{field}: {field_errors}")
        except Exception as e:
            logger.error(f"Error in login: {str(e)}", exc_info=True)
            messages.error(request, 'Error al iniciar sesión. Por favor, intenta nuevamente.')
        
        return render(request, self.template_name)