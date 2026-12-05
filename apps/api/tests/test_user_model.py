import uuid

import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_user_has_uuid_pk_and_timestamps():
    User = get_user_model()
    user = User.objects.create_user(username="a", email="a@example.com", password="x-Test-pass-1")
    assert isinstance(user.pk, uuid.UUID)
    assert user.created_at is not None and user.created_at.tzinfo is not None
    assert user.check_password("x-Test-pass-1")


@pytest.mark.django_db
def test_email_unique():
    from django.db import IntegrityError

    User = get_user_model()
    User.objects.create_user(username="a", email="a@example.com", password="p")
    with pytest.raises(IntegrityError):
        User.objects.create_user(username="b", email="a@example.com", password="p")


def test_auth_user_model_setting(settings):
    assert settings.AUTH_USER_MODEL == "accounts.User"
