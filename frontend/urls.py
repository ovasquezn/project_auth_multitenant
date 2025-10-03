"""
URLs for frontend app.
"""

from django.urls import path
from . import views
from .views_additional import (
    RegisterView, DashboardView, logout_view,
    verify_email, password_reset, password_reset_confirm
)

app_name = 'frontend'

urlpatterns = [
    # Authentication pages
    path('login/', views.LoginView.as_view(), name='login'),
    path('register/', RegisterView.as_view(), name='register'),
    path('logout/', logout_view, name='logout'),
    
    # Dashboard
    path('dashboard/', DashboardView.as_view(), name='dashboard'),
    path('', DashboardView.as_view(), name='home'),
    
    # Email verification and password reset
    path('verify-email/', verify_email, name='verify_email'),
    path('password-reset/', password_reset, name='password_reset'),
    path('password-reset/confirm/', password_reset_confirm, name='password_reset_confirm'),
]
