"""
Pytest configuration and fixtures.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    """Create a test client for the FastAPI app."""
    return TestClient(app)


@pytest.fixture
def auth_headers() -> dict:
    """
    Create mock authentication headers.

    TODO: Replace with actual JWT token generation for integration tests.
    """
    return {"Authorization": "Bearer mock-token"}
