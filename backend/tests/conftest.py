from types import SimpleNamespace
import pytest
from app.db.models import User
from app.main import app
from app.workflow.auth import current_user, current_organisation

@pytest.fixture(autouse=True)
def default_reviewer():
    """Earlier-phase tests act as a reviewer."""
    added = current_user not in app.dependency_overrides
    membership_added = current_organisation not in app.dependency_overrides

    if added:
        app.dependency_overrides[current_user] = lambda: User(
            id=1, username="test", role="reviewer"
        )

    if membership_added:
        app.dependency_overrides[current_organisation] = lambda: SimpleNamespace(
            id=1,
            user_id=1,
            organisation_id=1,
            role="reviewer",
            status="active",
        )

    yield

    if added:
        app.dependency_overrides.pop(current_user, None)

    if membership_added:
        app.dependency_overrides.pop(current_organisation, None)
