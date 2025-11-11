"""
Context processors for frontend app.
"""

from tenants.models import TenantUser


def tenant_context(request):
    """
    Add tenant information to template context.
    """
    context = {}
    
    if request.user.is_authenticated:
        # Get tenant from request if available (set by middleware)
        if hasattr(request, 'tenant') and request.tenant:
            context['tenant'] = {
                'id': str(request.tenant.id),
                'name': request.tenant.name,
                'slug': request.tenant.slug,
                'domain': request.tenant.domain,
            }
        else:
            # Try to get tenant from database
            tenant_user = TenantUser.objects.filter(user=request.user, is_active=True).first()
            if tenant_user:
                context['tenant'] = {
                    'id': str(tenant_user.tenant.id),
                    'name': tenant_user.tenant.name,
                    'slug': tenant_user.tenant.slug,
                    'domain': tenant_user.tenant.domain,
                }
    
    return context

