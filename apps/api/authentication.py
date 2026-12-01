from drf_spectacular.authentication import SessionScheme
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied

from apps.api.errors import CSRF_MESSAGE


class ProjectSessionAuthentication(SessionAuthentication):
    def authenticate_header(self, request):
        return "Session"

    def enforce_csrf(self, request):
        try:
            super().enforce_csrf(request)
        except PermissionDenied:
            raise PermissionDenied(CSRF_MESSAGE, code="csrf_failed") from None


class ProjectSessionScheme(SessionScheme):
    target_class = ProjectSessionAuthentication
