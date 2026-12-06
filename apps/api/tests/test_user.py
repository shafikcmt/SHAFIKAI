import uuid

import pytest
from django.contrib.auth import get_user_model


@pytest.mark.django_db
def test_user_has_uuid_pk_and_aware_timestamps():
    user = get_user_model().objects.create_user("a", "a@example.com", "pw-12345-xyz")
    assert isinstance(user.id, uuid.UUID)
    assert user.created_at.tzinfo is not None
    assert user.updated_at.tzinfo is not None
