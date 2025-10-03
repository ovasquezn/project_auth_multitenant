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
        email = request.POST.get('email')
        password = request.POST.get('password')
        
        if not email or not password:
            messages.error(request, 'Email y contraseña son requeridos.')
            return render(request, self.template_name)
        
        # Make API call to login
        api_url = f"{request.build_absolute_uri('/')}api/auth/login/"
        data = {
            'email': email,
            'password': password
        }
        
        try:
            response = requests.post(api_url, json=data)
            if response.status_code == 200:
                response_data = response.json()
                # Store tokens in session
                request.session['access_token'] = response_data['access']
                request.session['refresh_token'] = response_data['refresh']
                request.session['user_data'] = response_data['user']
                
                messages.success(request, 'Inicio de sesión exitoso.')
                return redirect('frontend:dashboard')
            else:
                error_data = response.json()
                messages.error(request, error_data.get('detail', 'Error en el inicio de sesión.'))
        except Exception as e:
            messages.error(request, 'Error de conexión. Intenta nuevamente.')
        
        return render(request, self.template_name)