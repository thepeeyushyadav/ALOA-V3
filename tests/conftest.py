"""
Pytest configuration ensuring existing offline feature suites run against a
deterministic authenticated test user while `test_supabase_auth.py` clears
overrides to exercise strict Bearer enforcement and cross-user isolation.
"""

import pytest
from backend.auth import AuthenticatedUser, get_current_user
from backend.server import app
from backend.supabase_db import set_supabase_db
from tests.in_memory_supabase import InMemorySupabaseDB


@pytest.fixture(autouse=True)
def _isolated_in_memory_db(request):
    if request.module.__name__.endswith("test_live_supabase_integration"):
        set_supabase_db(None)
        yield
        set_supabase_db(None)
        return

    store = InMemorySupabaseDB()
    set_supabase_db(store)
    try:
        yield store
    finally:
        set_supabase_db(None)


@pytest.fixture(autouse=True)
def _default_test_auth_override(request):
    if request.module.__name__.endswith(("test_supabase_auth", "test_live_supabase_integration")):
        app.dependency_overrides.clear()
        yield
        app.dependency_overrides.clear()
        return

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        user_id="00000000-0000-0000-0000-000000000001",
        email="pytest@aloav3.local",
        role="authenticated",
    )
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_current_user, None)
