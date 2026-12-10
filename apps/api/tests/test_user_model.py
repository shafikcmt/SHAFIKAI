import uuid

import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_user_has_uuid_pk_and_unique_email() -> None:
    User = get_user_model()
    user = User.objects.create_user(
        username="a@example.com", email="a@example.com", password="x-Pass-123"
    )
    assert isinstance(user.pk, uuid.UUID)
    assert user.created_at is not None and user.created_at.tzinfo is not None
    with pytest.raises(Exception):  # noqa: B017 - IntegrityError wrapped by Django
        User.objects.create_user(
            username="b@example.com", email="a@example.com", password="x-Pass-123"
        )
