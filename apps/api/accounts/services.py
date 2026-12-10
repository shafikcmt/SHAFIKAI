from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import transaction
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from workspaces.services import create_personal_workspace

from .models import User


@transaction.atomic
def create_user(*, name: str, email: str, password: str) -> User:
    email = email.strip().lower()
    user = User.objects.create_user(
        username=email, email=email, password=password, first_name=name.strip()
    )
    create_personal_workspace(user)
    return user


def send_password_reset(user: User) -> None:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = f"{settings.WEB_ORIGIN}/reset-password?uid={uid}&token={token}"
    brand = settings.APP_BRAND_NAME
    send_mail(
        subject=f"Reset your {brand} password",
        message=(
            f"Hi {user.first_name or ''},\n\n"
            f"Use this link to set a new password. It expires in one hour.\n{link}\n\n"
            "If you did not ask for this, you can ignore this email."
        ),
        from_email=None,
        recipient_list=[user.email],
    )


def user_from_reset(uid: str, token: str) -> User | None:
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)))
    except (User.DoesNotExist, ValueError, TypeError, OverflowError):
        return None
    if not default_token_generator.check_token(user, token):
        return None
    return user
