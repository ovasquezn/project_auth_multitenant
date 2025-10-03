"""
Middleware for multitenant system.
"""

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.deprecation import MiddlewareMixin
from .models import Tenant


class TenantMiddleware(MiddlewareMixin):
    """
    Middleware to identify and set the current tenant based on the request.
    """
    
    def process_request(self, request):
        """
        Process the request to identify the tenant.
        """
        # Skip tenant resolution for certain paths
        skip_paths = [
            '/admin/',
            '/api/auth/',
            '/static/',
            '/media/',
            '/favicon.ico',
        ]
        
        if any(request.path.startswith(path) for path in skip_paths):
            return None
        
        # Get tenant from subdomain or domain
        host = request.get_host().split(':')[0]  # Remove port if present
        
        # For development, use localhost subdomains
        if 'localhost' in host or '127.0.0.1' in host:
            if '.' in host:
                subdomain = host.split('.')[0]
                if subdomain != 'www':
                    try:
                        tenant = Tenant.objects.get(slug=subdomain, is_active=True)
                        request.tenant = tenant
                        return None
                    except Tenant.DoesNotExist:
                        pass
        
        # For production, use full domain
        try:
            tenant = Tenant.objects.get(domain=host, is_active=True)
            request.tenant = tenant
        except Tenant.DoesNotExist:
            # If no tenant found, set to None
            request.tenant = None
        
        return None

    def process_view(self, request, view_func, view_args, view_kwargs):
        """
        Process the view to ensure tenant access.
        """
        # Skip tenant checks for certain views
        if hasattr(view_func, 'skip_tenant_check'):
            return None
        
        # If no tenant is set and we're not in admin or auth views
        if not hasattr(request, 'tenant') or request.tenant is None:
            if not any(request.path.startswith(path) for path in ['/admin/', '/api/auth/']):
                raise Http404("Tenant not found")
        
        return None
