from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest

from app.application import create_app
from app.config import Settings


@dataclass
class Clock:
    value: datetime = datetime(2027, 1, 1, 12, tzinfo=timezone.utc)

    def __call__(self):
        return self.value

    def advance(self, **delta):
        self.value += timedelta(**delta)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def settings(tmp_path):
    return Settings(jwt_secret="test-secret-for-tests-1234567890-abcdefghijklmnopqrstuvwxyz",
                    database_url=f"sqlite:///{tmp_path / 'piazza.db'}",
                    access_token_minutes=180)


@pytest.fixture
def app(settings, clock):
    return create_app(settings, clock)


@pytest.fixture
def client(app):
    with TestClient(app) as client:
        yield client


@pytest.fixture
def users(client):
    result = {}
    for name in ("olga", "nick", "mary", "nestor"):
        credentials = {"email": f"{name}@email.com", "password": "test-password"}
        registration = client.post("/auth/register", json=credentials)
        assert registration.status_code == 201, registration.text
        login = client.post("/auth/login", json=credentials)
        assert login.status_code == 200, login.text
        result[name] = {
            "id": registration.json()["id"],
            "headers": {"Authorization": f"Bearer {login.json()['access_token']}"},
            "credentials": credentials,
        }
    return result


@pytest.fixture
def make_post(client, users, clock):
    def create(author="olga", **overrides):
        body = {"title": "A discussion", "body": "A message", "topics": ["Tech"],
                "expires_at": (clock() + timedelta(hours=1)).isoformat()}
        body.update(overrides)
        response = client.post("/posts", json=body, headers=users[author]["headers"])
        assert response.status_code == 201, response.text
        return response.json()
    return create
