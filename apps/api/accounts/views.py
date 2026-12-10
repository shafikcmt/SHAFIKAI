from django.contrib.auth import authenticate, login, logout, password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from audit.services import record
from workspaces.models import Membership
from workspaces.serializers import WorkspaceSerializer
from workspaces.services import workspaces_for

from . import serializers as s
from .authentication import CsrfForAnonymous
from .models import User
from .services import create_user, send_password_reset, user_from_reset
from .throttles import LoginThrottle, PasswordResetThrottle, SignupThrottle


def _me_payload(user: User) -> dict:
    roles = dict(Membership.objects.filter(user=user).values_list("workspace_id", "role"))
    return {
        "user": s.MeSerializer(user).data,
        "workspaces": WorkspaceSerializer(
            workspaces_for(user), many=True, context={"roles": roles}
        ).data,
    }


# Unauthenticated POSTs are not CSRF-checked by DRF's SessionAuthentication, so the
# login/signup/reset views use CsrfForAnonymous to stop login CSRF.


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def csrf(request: Request) -> Response:
    return Response({"detail": "ok"})


@api_view(["POST"])
@authentication_classes([CsrfForAnonymous])
@permission_classes([AllowAny])
@throttle_classes([SignupThrottle])
def signup(request: Request) -> Response:
    data = s.SignupSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    user = create_user(**data.validated_data)
    login(request._request, user, backend="django.contrib.auth.backends.ModelBackend")
    record("auth.signup", request=request, actor=user)
    return Response(_me_payload(user), status=status.HTTP_201_CREATED)


@api_view(["POST"])
@authentication_classes([CsrfForAnonymous])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def login_view(request: Request) -> Response:
    data = s.LoginSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    email = data.validated_data["email"].strip().lower()
    user = authenticate(request._request, username=email, password=data.validated_data["password"])
    if user is None:
        record("auth.login_failed", request=request, email=email)
        return Response(
            {"detail": "Email or password is incorrect."}, status=status.HTTP_400_BAD_REQUEST
        )
    login(request._request, user)
    record("auth.login", request=request, actor=user)
    return Response(_me_payload(user))


@api_view(["POST"])
def logout_view(request: Request) -> Response:
    record("auth.logout", request=request)
    logout(request._request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET", "PATCH"])
def me(request: Request) -> Response:
    if request.method == "PATCH":
        data = s.MeSerializer(request.user, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        data.save()
    return Response(_me_payload(request.user))


@api_view(["POST"])
@authentication_classes([CsrfForAnonymous])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetThrottle])
def password_reset(request: Request) -> Response:
    data = s.PasswordResetRequestSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    email = data.validated_data["email"].strip().lower()
    user = User.objects.filter(email__iexact=email, is_active=True).first()
    if user is not None:
        send_password_reset(user)
        record("auth.password_reset_requested", request=request, actor=user)
    # Same answer either way, so the endpoint does not reveal which emails have accounts.
    return Response({"detail": "If that email has an account, a reset link is on its way."})


@api_view(["POST"])
@authentication_classes([CsrfForAnonymous])
@permission_classes([AllowAny])
@throttle_classes([PasswordResetThrottle])
def password_reset_confirm(request: Request) -> Response:
    data = s.PasswordResetConfirmSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    user = user_from_reset(data.validated_data["uid"], data.validated_data["token"])
    if user is None:
        return Response(
            {"detail": "This reset link is invalid or has expired."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        password_validation.validate_password(data.validated_data["new_password"], user=user)
    except DjangoValidationError as exc:
        return Response({"new_password": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
    user.set_password(data.validated_data["new_password"])
    user.save(update_fields=["password"])
    record("auth.password_reset_completed", request=request, actor=user)
    return Response({"detail": "Password updated. You can log in now."})
