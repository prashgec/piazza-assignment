from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy import func, select

from app.application import create_app
from app.models import Comment, Post, Reaction, User

pytestmark = pytest.mark.api


def test_tc01_tc20_required_piazza_scenario(client, users, make_post, clock):
    # TC01-02: fixture registered/logged in all four users, with distinct IDs.
    assert len({u["id"] for u in users.values()}) == 4
    assert all(u["headers"]["Authorization"].startswith("Bearer ") for u in users.values())
    # TC03
    assert client.get("/posts").status_code == 401
    # TC04-06
    olga = make_post("olga")
    nick = make_post("nick")
    mary = make_post("mary")
    auth = users["olga"]["headers"]
    # TC07
    initial = client.get("/posts?topic=Tech", headers=auth).json()
    assert {p["id"] for p in initial} == {olga["id"], nick["id"], mary["id"]}
    assert all((p["likes"], p["dislikes"], p["comments"]) == (0, 0, []) for p in initial)
    # TC08-09
    for who, target, value in [("nick", mary, "like"), ("olga", mary, "like"),
                               ("nestor", nick, "like"), ("nestor", mary, "dislike")]:
        response = client.put(f"/posts/{target['id']}/reaction", json={"value": value}, headers=users[who]["headers"])
        assert response.status_code == 200
    # TC10-11
    detail = client.get(f"/posts/{mary['id']}", headers=auth).json()
    assert (detail["likes"], detail["dislikes"]) == (2, 1)
    assert client.get(f"/posts/{nick['id']}", headers=auth).json()["likes"] == 1
    assert client.put(f"/posts/{mary['id']}/reaction", json={"value": "like"}, headers=users["mary"]["headers"]).status_code == 403
    # TC12-13
    for who in ("nick", "olga"):
        for n in range(2):
            result = client.post(f"/posts/{mary['id']}/comments", json={"body": f"{who} comment {n}"}, headers=users[who]["headers"])
            assert result.status_code == 201
            assert result.json()["author"]["id"] == users[who]["id"]
    browsed = client.get("/posts?topic=Tech", headers=auth).json()
    mary_view = next(p for p in browsed if p["id"] == mary["id"])
    assert (mary_view["likes"], mary_view["dislikes"]) == (2, 1)
    assert len(mary_view["comments"]) == 4
    assert {c["body"] for c in mary_view["comments"]} == {f"{who} comment {n}" for who in ("nick", "olga") for n in range(2)}
    # TC14-16
    health = make_post("nestor", topics=["Health"], expires_at=(clock() + timedelta(seconds=10)).isoformat())
    assert [p["id"] for p in client.get("/posts?topic=Health", headers=auth).json()] == [health["id"]]
    response = client.post(f"/posts/{health['id']}/comments", json={"body": "Health comment"}, headers=users["mary"]["headers"])
    assert response.status_code == 201
    assert response.json()["author"]["id"] == users["mary"]["id"]
    # TC17-18: exact expiry; Tech posts and login tokens remain live.
    clock.advance(seconds=10)
    assert client.put(f"/posts/{health['id']}/reaction", json={"value": "like"}, headers=users["mary"]["headers"]).status_code == 409
    history = client.get(f"/posts/{health['id']}", headers=auth)
    assert history.status_code == 200
    assert history.json()["status"] == "Expired"
    assert [c["body"] for c in history.json()["comments"]] == ["Health comment"]
    # TC19-20
    assert client.get("/posts?topic=Sport&status=Expired", headers=auth).json() == []
    ranked = client.get("/topics/Tech/most-active", headers=auth)
    assert ranked.status_code == 200
    assert [p["id"] for p in ranked.json()] == [mary["id"]]


def test_registration_hashes_password_and_never_exposes_credentials(client, app):
    payload = {"email": "Olga@email.com", "password": "secret"}
    registered = client.post("/auth/register", json=payload)
    assert registered.status_code == 201
    assert registered.json() == {"id": 1, "email": "olga@email.com"}
    with app.state.sessions() as db:
        user = db.get(User, 1)
        assert user.password_hash.startswith("$argon2id$")
        assert user.password_hash != payload["password"]
    assert client.post("/auth/register", json={**payload, "email": "olga@email.com"}).status_code == 409
    assert client.post("/auth/login", json=payload).status_code == 200


@pytest.mark.parametrize("credentials", [
    {"email": "olga@email.com", "password": "wrong"},
    {"email": "nobody@email.com", "password": "anything"},
])
def test_incorrect_login(client, users, credentials):
    result = client.post("/auth/login", json=credentials)
    assert result.status_code == 401
    assert result.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("method,path,body", [
    ("get", "/posts", None), ("post", "/posts", {"title": "T", "body": "B", "topics": ["Tech"], "expires_at": "2028-01-01T00:00:00Z"}),
    ("get", "/posts/1", None), ("put", "/posts/1/reaction", {"value": "like"}),
    ("post", "/posts/1/comments", {"body": "Comment"}),
    ("get", "/topics/Tech/most-active", None),
])
@pytest.mark.parametrize("authorization", [None, "Bearer invalid", "Basic invalid"])
def test_all_business_endpoints_require_valid_bearer(client, method, path, body, authorization):
    headers = {"Authorization": authorization} if authorization else {}
    result = client.request(method, path, json=body, headers=headers)
    assert result.status_code == 401


@pytest.mark.parametrize("kind", ["expired", "bad-signature", "missing-exp", "unknown-user", "wrong-algorithm", "bad-subject", "bad-expiry", "future-nbf"])
def test_invalid_and_expired_tokens(client, users, settings, clock, kind):
    claims = {"sub": str(users["olga"]["id"]), "exp": clock().timestamp() + 60}
    key, algorithm = settings.jwt_secret, "HS256"
    if kind == "expired": claims["exp"] = clock().timestamp()
    elif kind == "bad-signature": key = "a-different-signing-secret-0123456789"
    elif kind == "missing-exp": del claims["exp"]
    elif kind == "unknown-user": claims["sub"] = "99999"
    elif kind == "wrong-algorithm": algorithm = "HS384"
    elif kind == "bad-subject": claims["sub"] = "abc"
    elif kind == "bad-expiry": claims["exp"] = "tomorrow"
    elif kind == "future-nbf": claims["nbf"] = clock().timestamp() + 30
    token = jwt.encode(claims, key, algorithm=algorithm)
    assert client.get("/posts", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_login_tokens_expire_at_configured_boundary(client, users, clock, settings):
    auth = users["olga"]["headers"]
    clock.advance(minutes=settings.access_token_minutes, microseconds=-1)
    assert client.get("/posts", headers=auth).status_code == 200
    clock.advance(microseconds=1)
    assert client.get("/posts", headers=auth).status_code == 401


@pytest.mark.parametrize("change", [
    {"title": ""}, {"title": " \n\t"}, {"body": ""}, {"body": " \n\t"},
    {"topics": []}, {"topics": ["tech"]}, {"topics": ["Science"]}, {"topics": ["Tech", "Invalid"]},
    {"expires_at": "2027-01-01T12:00:00Z"}, {"expires_at": "2026-01-01T12:00:00Z"},
    {"expires_at": "2028-01-01T00:00:00"}, {"expires_at": "not-a-date"},
    {"expires_at": 2000000000}, {"author_id": 4}, {"id": 50}, {"created_at": "2026-01-01T00:00:00Z"},
])
def test_invalid_post_inputs_are_422_and_leave_database_unchanged(client, users, app, change):
    payload = {"title": "Title", "body": "Body", "topics": ["Tech"], "expires_at": "2028-01-01T00:00:00Z", **change}
    result = client.post("/posts", json=payload, headers=users["olga"]["headers"])
    assert result.status_code == 422, result.text
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Post)) == 0


@pytest.mark.parametrize("path", ["/posts?topic=tech", "/posts?topic=Science", "/posts?status=live", "/posts?status=Invalid", "/topics/tech/most-active"])
def test_invalid_filters_and_topics(client, users, path):
    assert client.get(path, headers=users["olga"]["headers"]).status_code == 422


@pytest.mark.parametrize("path", ["/auth/register", "/auth/login"])
@pytest.mark.parametrize("payload", [{"email": "bad", "password": "secret"}, {"email": "a@email.com", "password": ""}, {"email": "a@email.com"}])
def test_invalid_credentials_are_422(client, path, payload):
    assert client.post(path, json=payload).status_code == 422


def test_server_author_timestamps_and_timezone_normalisation(client, users, make_post, clock):
    result = make_post(topics=["Tech", "Tech", "Health"], expires_at="2027-01-01T14:00:00+01:00")
    assert result["author"] == {"id": users["olga"]["id"], "email": "olga@email.com"}
    assert isinstance(result["id"], int)
    assert datetime.fromisoformat(result["created_at"]) == clock()
    assert datetime.fromisoformat(result["expires_at"]) == clock() + timedelta(hours=1)
    assert result["expires_at"].endswith("Z")
    assert set(result["topics"]) == {"Tech", "Health"}
    for topic in ("Tech", "Health"):
        assert [p["id"] for p in client.get(f"/posts?topic={topic}", headers=users["nick"]["headers"]).json()] == [result["id"]]


def test_repeated_and_switched_reactions_keep_one_row(client, users, make_post, app):
    item = make_post()
    path = f"/posts/{item['id']}/reaction"
    for value, expected in [("like", (1, 0)), ("like", (1, 0)), ("dislike", (0, 1)), ("dislike", (0, 1)), ("like", (1, 0))]:
        result = client.put(path, json={"value": value}, headers=users["nick"]["headers"])
        assert result.status_code == 200
        assert result.json() == dict(zip(("likes", "dislikes"), expected))
        with app.state.sessions() as db:
            rows = db.scalars(select(Reaction)).all()
            assert len(rows) == 1
            assert rows[0].author_id == users["nick"]["id"]
            assert rows[0].value == value


@pytest.mark.parametrize("payload", [{"value": "love"}, {"value": "Like"}, {"value": ""}, {}, {"value": "like", "author_id": 3}])
def test_invalid_reaction(client, users, make_post, payload):
    item = make_post()
    assert client.put(f"/posts/{item['id']}/reaction", json=payload, headers=users["nick"]["headers"]).status_code == 422


@pytest.mark.parametrize("payload", [{"body": ""}, {"body": " \n\t"}, {}, {"body": "comment", "author_id": 3}])
def test_invalid_comment(client, users, make_post, app, payload):
    item = make_post()
    assert client.post(f"/posts/{item['id']}/comments", json=payload, headers=users["nick"]["headers"]).status_code == 422
    with app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(Comment)) == 0


def test_author_can_comment_multiple_times_on_own_live_post(client, users, make_post, clock):
    item = make_post()
    auth = users["olga"]["headers"]
    for body in ("First", "Second"):
        result = client.post(f"/posts/{item['id']}/comments", json={"body": body}, headers=auth)
        assert result.status_code == 201
        assert result.json()["author"]["id"] == users["olga"]["id"]
        assert datetime.fromisoformat(result.json()["created_at"]) == clock()
    assert [c["body"] for c in client.get(f"/posts/{item['id']}", headers=auth).json()["comments"]] == ["First", "Second"]


@pytest.mark.parametrize("method,path,payload", [("get", "/posts/999", None), ("put", "/posts/999/reaction", {"value": "like"}), ("post", "/posts/999/comments", {"body": "Hello"})])
def test_missing_post_is_404(client, users, method, path, payload):
    assert client.request(method, path, json=payload, headers=users["olga"]["headers"]).status_code == 404


@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_expiry_boundary_blocks_both_interactions_and_keeps_history(client, users, make_post, clock, offset):
    expiry = clock() + timedelta(seconds=5)
    item = make_post(expires_at=expiry.isoformat())
    path = f"/posts/{item['id']}"
    auth = users["nick"]["headers"]
    assert client.put(path + "/reaction", json={"value": "like"}, headers=auth).status_code == 200
    assert client.post(path + "/comments", json={"body": "Before expiry"}, headers=auth).status_code == 201
    clock.value = expiry + timedelta(microseconds=offset)
    expected = 200 if offset < 0 else 409
    assert client.put(path + "/reaction", json={"value": "like"}, headers=auth).status_code == expected
    assert client.put(path + "/reaction", json={"value": "dislike"}, headers=auth).status_code == expected
    assert client.post(path + "/comments", json={"body": "At boundary"}, headers=auth).status_code == (201 if offset < 0 else 409)
    detail = client.get(path, headers=auth)
    assert detail.status_code == 200
    data = detail.json()
    assert data["status"] == ("Live" if offset < 0 else "Expired")
    assert data["comments"][0]["body"] == "Before expiry"
    assert len(data["comments"]) == (2 if offset < 0 else 1)
    assert (data["likes"], data["dislikes"]) == ((0, 1) if offset < 0 else (1, 0))
    if offset >= 0:
        # Expiry takes precedence over the self-reaction rule (409, not 403).
        assert client.put(path + "/reaction", json={"value": "like"}, headers=users["olga"]["headers"]).status_code == 409
        assert client.post(path + "/comments", json={"body": "Author comment"}, headers=users["olga"]["headers"]).status_code == 409


def test_filters_return_live_expired_or_both(client, users, make_post, clock):
    old = make_post(expires_at=(clock() + timedelta(seconds=1)).isoformat())
    live = make_post()
    clock.advance(seconds=1)
    auth = users["olga"]["headers"]
    for query, expected in [("", [old["id"], live["id"]]), ("?topic=Tech&status=Live", [live["id"]]), ("?topic=Tech&status=Expired", [old["id"]]), ("?topic=Politics", [])]:
        result = client.get("/posts" + query, headers=auth)
        assert result.status_code == 200
        assert [p["id"] for p in result.json()] == expected


def test_ranking_zero_reactions_ties_and_expired_high_score(client, users, make_post, clock):
    first = make_post()
    second = make_post()
    auth = users["nick"]["headers"]
    rank = lambda: client.get("/topics/Tech/most-active", headers=auth).json()
    assert [p["id"] for p in rank()] == [first["id"]]  # same timestamp, lower ID
    clock.advance(seconds=1)
    newest = make_post(expires_at=(clock() + timedelta(seconds=1)).isoformat())
    assert [p["id"] for p in rank()] == [newest["id"]]
    assert client.put(f"/posts/{newest['id']}/reaction", json={"value": "dislike"}, headers=auth).status_code == 200
    clock.advance(seconds=1)
    assert [p["id"] for p in rank()] == [first["id"]]
    for _ in range(3):
        assert client.post(f"/posts/{second['id']}/comments", json={"body": "Comment activity excluded"}, headers=auth).status_code == 201
    assert [p["id"] for p in rank()] == [first["id"]]


def test_empty_ranking_and_browsing(client, users, make_post, clock):
    auth = users["olga"]["headers"]
    assert client.get("/posts", headers=auth).json() == []
    assert client.get("/topics/Tech/most-active", headers=auth).json() == []
    make_post(expires_at=(clock() + timedelta(seconds=1)).isoformat())
    clock.advance(seconds=1)
    assert client.get("/topics/Tech/most-active", headers=auth).json() == []
    assert client.get("/topics/Health/most-active", headers=auth).json() == []


def test_data_survives_closing_and_reopening_application(settings, clock):
    first = create_app(settings, clock)
    credentials = {"email": "persistent@email.com", "password": "password"}
    second_credentials = {"email": "reactor@email.com", "password": "password"}
    with TestClient(first) as client:
        for data in (credentials, second_credentials):
            assert client.post("/auth/register", json=data).status_code == 201
        token = client.post("/auth/login", json=credentials).json()["access_token"]
        auth = {"Authorization": f"Bearer {token}"}
        other = {"Authorization": "Bearer " + client.post("/auth/login", json=second_credentials).json()["access_token"]}
        created = client.post("/posts", json={"title": "Persistent", "body": "Stored", "topics": ["Tech", "Health"], "expires_at": (clock() + timedelta(hours=1)).isoformat()}, headers=auth)
        assert created.status_code == 201
        path = f"/posts/{created.json()['id']}"
        assert client.put(path + "/reaction", json={"value": "dislike"}, headers=other).status_code == 200
        assert client.post(path + "/comments", json={"body": "Also stored"}, headers=auth).status_code == 201
    # The old TestClient lifespan disposed its engine. Open a new engine/app.
    with TestClient(create_app(settings, clock)) as client:
        assert client.post("/auth/login", json=credentials).status_code == 200
        result = client.get(path, headers=auth)
        assert result.status_code == 200
        data = result.json()
        assert (data["title"], data["body"], data["likes"], data["dislikes"]) == ("Persistent", "Stored", 0, 1)
        assert set(data["topics"]) == {"Tech", "Health"}
        assert [c["body"] for c in data["comments"]] == ["Also stored"]
        assert data["comments"][0]["author"]["email"] == credentials["email"]


def test_public_health_and_generated_api_documentation(client):
    assert client.get("/health").json() == {"status": "ok", "version": "1.0.0"}
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert set(schema.json()["paths"]) == {"/auth/register", "/auth/login", "/posts", "/posts/{post_id}", "/posts/{post_id}/reaction", "/posts/{post_id}/comments", "/topics/{topic}/most-active", "/health"}
    assert schema.json()["paths"]["/posts"]["get"]["security"] == [{"HTTPBearer": []}]
