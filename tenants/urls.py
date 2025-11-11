"""
URLs for tenants app.
"""

from django.urls import path
from . import views

app_name = 'tenants'

urlpatterns = [
    # Tenant management
    path('', views.TenantListView.as_view(), name='tenant-list'),
    path('create/', views.TenantCreateView.as_view(), name='tenant-create'),
    path('<slug:slug>/', views.TenantDetailView.as_view(), name='tenant-detail'),
    path('<slug:tenant_slug>/stats/', views.tenant_stats, name='tenant-stats'),
    path('<slug:tenant_slug>/switch/', views.switch_tenant, name='tenant-switch'),
    
    # Tenant users
    path('<slug:tenant_slug>/users/', views.TenantUserListView.as_view(), name='tenant-user-list'),
    path('<slug:tenant_slug>/users/<int:pk>/', views.TenantUserDetailView.as_view(), name='tenant-user-detail'),
    
    # Tenant invitations
    path('<slug:tenant_slug>/invitations/', views.TenantInvitationListView.as_view(), name='tenant-invitation-list'),
    path('<slug:tenant_slug>/invitations/<int:pk>/', views.TenantInvitationDetailView.as_view(), name='tenant-invitation-detail'),
    path('<slug:tenant_slug>/invitations/<int:invitation_id>/resend/', views.resend_invitation, name='tenant-invitation-resend'),
]


