import hashlib

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.db import transaction
from django.middleware.csrf import get_token
from django.utils.http import urlsafe_base64_decode
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from audit.services import record
from channels.tasks import send_password_reset_email, send_welcome_email
from workspaces.models import Workspace
from workspaces.services import create_personal_workspace

from . import invites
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


class RegistrationView(PublicView):
    """Lets the sign-up page know whether an invite code is needed."""

    def get(self, request):
        return Response({"mode": settings.REGISTRATION_MODE})


class SignupView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"

    def post(self, request):
        invite_only = settings.REGISTRATION_MODE != "open"
        raw = request.data if hasattr(request.data, "get") else {}
        if invite_only:
            # Checked BEFORE validation so uninvited callers learn nothing (not even whether an
            # account exists) and weak-password/duplicate errors can't be used as an oracle.
            try:
                invites.check(str(raw.get("invite_code", "")), str(raw.get("email", "")))
            except invites.InviteError as exc:
                record("auth.signup_rejected", request=request, reason="invite")
                return Response({"detail": exc.message, "code": "invite_required"}, status=403)
        s = SignupSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=d["email"],
                    email=d["email"],
                    password=d["password"],
                    first_name=d.get("first_name", ""),
                )
                if invite_only:
                    invites.consume(d.get("invite_code", ""), d["email"], user)
                ws = create_personal_workspace(user)
        except invites.InviteError as exc:  # raced: the invite was used by a parallel request
            record("auth.signup_rejected", request=request, reason="invite_raced")
            return Response({"detail": exc.message, "code": "invite_required"}, status=403)
        login(request, user)
        record("auth.signup", request=request, actor=user, workspace=ws, invited=invite_only)
        transaction.on_commit(lambda: send_welcome_email.delay(str(user.pk)))
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(PublicView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        email = s.validated_data["email"].lower()
        # Per-ACCOUNT lockout window on top of the per-IP throttle: a botnet spreading guesses
        # across many IPs still cannot brute-force one account.
        key = "login-fail:" + hashlib.sha256(email.encode()).hexdigest()
        if cache.get(key, 0) >= settings.LOGIN_MAX_FAILURES:
            record("auth.login_locked", request=request, email=email)
            return Response(
                {"detail": "Too many failed attempts. Try again in a few minutes."}, status=429
            )
        user = authenticate(request, username=email, password=s.validated_data["password"])
        if user is None:
            cache.add(key, 0, settings.LOGIN_FAILURE_WINDOW_SECONDS)
            try:
                cache.incr(key)
            except ValueError:
                cache.set(key, 1, settings.LOGIN_FAILURE_WINDOW_SECONDS)
            record("auth.login_failed", request=request, email=email)
            return Response({"detail": "Invalid email or password."}, status=400)
        cache.delete(key)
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
            record("auth.password_reset_requested", request=request, actor=user)
            transaction.on_commit(lambda: send_password_reset_email.delay(str(user.pk)))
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
