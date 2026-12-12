from django.conf import settings
from rest_framework import permissions


class IsDeveloperOrReadOnly(permissions.BasePermission):
    """
    Allows read-only access to Developer, Manager, and Viewer roles.
    Write operations (POST, PUT, PATCH, DELETE) require Developer role.
    """

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True

        user = getattr(request, 'user', None)
        if user and user.is_authenticated:
            if user.is_superuser or user.groups.filter(name='Developer').exists():
                return True
            return False

        # In local DEBUG mode before Honey One / session auth is wired,
        # respect explicit X-User-Role header (defaulting to Developer only in DEBUG).
        if settings.DEBUG:
            role = request.headers.get('X-User-Role', 'Developer')
            return role == 'Developer'

        return False
