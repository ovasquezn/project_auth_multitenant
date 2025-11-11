"""
Views for tenant management.
"""

from rest_framework import generics, status, permissions
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.shortcuts import get_object_or_404
from django.db.models import Q
from .models import Tenant, TenantUser, TenantInvitation
from .serializers import (
    TenantSerializer, TenantUserSerializer, TenantInvitationSerializer,
    TenantCreateSerializer, TenantUserCreateSerializer
)
from users.models import User
from authentication.tasks import send_tenant_invitation_email, send_welcome_email
import logging

logger = logging.getLogger(__name__)


class TenantListView(generics.ListAPIView):
    """
    List all tenants for the current user.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TenantSerializer

    def get_queryset(self):
        """Get tenants where user is a member."""
        return Tenant.objects.filter(
            users__user=self.request.user,
            users__is_active=True
        ).distinct()


class TenantDetailView(generics.RetrieveUpdateAPIView):
    """
    Retrieve or update tenant details.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TenantSerializer

    def get_queryset(self):
        """Get tenant if user is a member."""
        return Tenant.objects.filter(
            users__user=self.request.user,
            users__is_active=True
        ).distinct()

    def get_object(self):
        """Get tenant by slug or ID."""
        tenant_slug = self.kwargs.get('slug')
        if tenant_slug:
            return get_object_or_404(
                self.get_queryset(),
                slug=tenant_slug
            )
        return super().get_object()


class TenantCreateView(generics.CreateAPIView):
    """
    Create a new tenant.
    Only superusers can create tenants.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TenantCreateSerializer

    def check_permissions(self, request):
        """Check if user is superuser."""
        if not request.user.is_superuser:
            self.permission_denied(
                request, 
                message="Solo los administradores del sistema pueden crear tenants."
            )
        return super().check_permissions(request)

    def perform_create(self, serializer):
        """Create tenant and assign user as owner."""
        tenant = serializer.save()
        
        # Create tenant user relationship
        TenantUser.objects.create(
            user=self.request.user,
            tenant=tenant,
            role='owner'
        )
        
        # Send welcome email
        send_welcome_email.delay(self.request.user.id, tenant.id)


class TenantUserListView(generics.ListCreateAPIView):
    """
    List and create tenant users.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TenantUserSerializer

    def get_queryset(self):
        """Get users for the current tenant."""
        tenant_slug = self.kwargs.get('tenant_slug')
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=self.request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        return TenantUser.objects.filter(tenant=tenant)

    def get_serializer_class(self):
        """Return appropriate serializer based on request method."""
        if self.request.method == 'POST':
            return TenantUserCreateSerializer
        return TenantUserSerializer

    def perform_create(self, serializer):
        """Create tenant user."""
        tenant_slug = self.kwargs.get('tenant_slug')
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=self.request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        
        # Check if tenant can add more users
        if not tenant.can_add_users:
            raise serializers.ValidationError("El tenant ha alcanzado el límite de usuarios.")
        
        serializer.save(tenant=tenant)


class TenantUserDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    Retrieve, update or delete tenant user.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TenantUserSerializer

    def get_queryset(self):
        """Get tenant users for the current tenant."""
        tenant_slug = self.kwargs.get('tenant_slug')
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=self.request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        return TenantUser.objects.filter(tenant=tenant)


class TenantInvitationListView(generics.ListCreateAPIView):
    """
    List and create tenant invitations.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TenantInvitationSerializer

    def get_queryset(self):
        """Get invitations for the current tenant."""
        tenant_slug = self.kwargs.get('tenant_slug')
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=self.request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        return TenantInvitation.objects.filter(tenant=tenant)

    def perform_create(self, serializer):
        """Create tenant invitation."""
        tenant_slug = self.kwargs.get('tenant_slug')
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=self.request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        
        invitation = serializer.save(
            tenant=tenant,
            invited_by=self.request.user
        )
        
        # Send invitation email
        send_tenant_invitation_email.delay(invitation.id)


class TenantInvitationDetailView(generics.RetrieveDestroyAPIView):
    """
    Retrieve or delete tenant invitation.
    """
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = TenantInvitationSerializer

    def get_queryset(self):
        """Get invitations for the current tenant."""
        tenant_slug = self.kwargs.get('tenant_slug')
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=self.request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        return TenantInvitation.objects.filter(tenant=tenant)


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def resend_invitation(request, tenant_slug, invitation_id):
    """
    Resend tenant invitation.
    """
    try:
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        
        invitation = get_object_or_404(
            TenantInvitation.objects.filter(tenant=tenant),
            id=invitation_id
        )
        
        if invitation.is_accepted:
            return Response(
                {'error': 'La invitación ya fue aceptada.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if invitation.is_expired:
            return Response(
                {'error': 'La invitación ha expirado.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Send invitation email
        send_tenant_invitation_email.delay(invitation.id)
        
        return Response({'message': 'Invitación reenviada exitosamente.'})
        
    except Exception as e:
        logger.error(f"Error resending invitation: {str(e)}")
        return Response(
            {'error': 'Error al reenviar la invitación.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def tenant_stats(request, tenant_slug):
    """
    Get tenant statistics.
    """
    try:
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        
        stats = {
            'total_users': tenant.current_user_count,
            'max_users': tenant.max_users,
            'active_users': tenant.users.filter(is_active=True).count(),
            'pending_invitations': tenant.invitations.filter(is_accepted=False).count(),
            'subscription_plan': tenant.subscription_plan,
            'created_at': tenant.created_at,
        }
        
        return Response(stats)
        
    except Exception as e:
        logger.error(f"Error getting tenant stats: {str(e)}")
        return Response(
            {'error': 'Error al obtener estadísticas del tenant.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
@permission_classes([permissions.IsAuthenticated])
def switch_tenant(request, tenant_slug):
    """
    Switch to a different tenant.
    """
    try:
        tenant = get_object_or_404(
            Tenant.objects.filter(
                users__user=request.user,
                users__is_active=True
            ),
            slug=tenant_slug
        )
        
        # Update user's current tenant (this would be stored in session or user model)
        # For now, we'll just return success
        return Response({
            'message': f'Cambiado a tenant {tenant.name}',
            'tenant': TenantSerializer(tenant).data
        })
        
    except Exception as e:
        logger.error(f"Error switching tenant: {str(e)}")
        return Response(
            {'error': 'Error al cambiar de tenant.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )