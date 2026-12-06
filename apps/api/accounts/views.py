from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from audit.services import record
from channels.tasks import send_welcome_email
from workspaces.models import Workspace
from workspaces.services import create_personal_workspace

from .models import User
from .serializers import (
    LoginSerializer,
    ResetConfirmSerializer,
    ResetRequestSerializer,
    SignupSerializer,
    UserSerializer,
)


class CsrfSession(SessionAuthentication):
    """Session auth that enforces CSRF even for anonymous POSTs (login CSRF protection)."""

    def authenticate(self, request):
        user = super().authenticate(request)
        if user is None:
            self.enforce_csrf(request)
        return user


class PublicView(APIView):
    authentication_classes = [CsrfSession]
    permission_classes = [AllowAny]


class CsrfView(PublicView):
    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class SignupView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"

    def post(self, request):
        s = SignupSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        user = User.objects.create_user(
            username=d["email"],
            email=d["email"],
            password=d["password"],
            first_name=d.get("first_name", ""),
        )
        ws = create_personal_workspace(user)
        login(request, user)
        record("auth.signup", request=request, actor=user, workspace=ws)
        transaction.on_commit(lambda: send_welcome_email.delay(str(user.pk)))
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        email = s.validated_data["email"].lower()
        user = authenticate(request, username=email, password=s.validated_data["password"])
        if user is None:
            record("auth.login_failed", request=request, email=email)
            return Response({"detail": "Invalid email or password."}, status=400)
        login(request, user)
        record("auth.login", request=request, actor=user)
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request):
        record("auth.logout", request=request, actor=request.user)
        logout(request)
        return Response(status=204)


class MeView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        data = UserSerializer(request.user).data
        data["workspaces"] = [
            {"id": str(w.id), "name": w.name} for w in Workspace.objects.for_user(request.user)
        ]
        return Response(data)


class PasswordResetRequestView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        s = ResetRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        email = s.validated_data["email"].lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.WEB_ORIGIN}/reset-password?uid={uid}&token={token}"
            send_mail(
                f"Reset your {settings.APP_BRAND_NAME} password",
                f"Use this link to reset your password:\n{link}\n",
                None,
                [user.email],
            )
            record("auth.password_reset_requested", request=request, actor=user)
        # Same response whether or not the account exists (no enumeration).
        return Response({"detail": "If the account exists, an email was sent."})


class PasswordResetConfirmView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        s = ResetConfirmSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            user = User.objects.get(pk=urlsafe_base64_decode(d["uid"]).decode())
        except (User.DoesNotExist, ValueError, TypeError, OverflowError):
            user = None
        if user is None or not default_token_generator.check_token(user, d["token"]):
            return Response({"detail": "Invalid or expired reset link."}, status=400)
        user.set_password(d["password"])
        user.save(update_fields=["password", "updated_at"])
        record("auth.password_reset_completed", request=request, actor=user)
        return Response({"detail": "Password updated."})
