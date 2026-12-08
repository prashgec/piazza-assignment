# API contract

These examples describe the interface, not deployment evidence. Generated
OpenAPI at `/openapi.json` is the machine-readable contract; `/docs` exposes
interactive request/response schemas. JSON input rejects unknown fields.

| Method | Path | Input | Success response |
| --- | --- | --- | --- |
| POST | `/auth/register` | email, password | 201 public user |
| POST | `/auth/login` | email, password | 200 token |
| POST | `/posts` | title, body, topics, expires_at | 201 post |
| GET | `/posts` | optional topic and status query filters | 200 list of posts |
| GET | `/posts/{post_id}` | integer ID | 200 post |
| PUT | `/posts/{post_id}/reaction` | value: like or dislike | 200 likes/dislikes |
| POST | `/posts/{post_id}/comments` | body | 201 comment |
| GET | `/topics/{topic}/most-active` | one valid topic | 200 list of zero or one post |
| GET | `/health` | none | 200 status/version |

## Fields

- Credentials: `email` is a validated address, normalised to lowercase;
  `password` is a nonempty string, stored only as an Argon2id hash.
- Public user: server-generated integer `id`, `email`. No password/hash.
- Token: `access_token` (signed JWT string), `token_type` (`bearer`). The
  token's `sub` is the server's user ID; `exp` is a UTC NumericDate.
- New post: non-whitespace `title` and `body`; `topics` is a nonempty list
  drawn from Politics, Health, Sport, Tech; `expires_at` is an ISO timestamp
  with an explicit timezone, strictly later than server creation time.
  Duplicate topics are collapsed. Numerical/naive expiry timestamps are rejected.
- Post response: integer `id`, `author` (public user), `title`, `body`,
  `topics`, `created_at`, `expires_at`, `status` (Live/Expired), integer
  `likes`, integer `dislikes`, `comments` (list of comment responses).
- Reaction: request `value` is exactly `like` or `dislike`; response
  `likes` and `dislikes` are integer counts. Repeated requests keep one row;
  switching replaces the old value. Authors cannot react to their own live posts.
- Comment: request `body` must contain non-whitespace text; response has
  integer `id`, public `author`, `body`, and UTC `created_at`. Authors can
  comment on their own live posts, including multiple comments.
- Health: `status` is `ok`, `version` is the configured application version.

All author IDs and creation timestamps come from the server. Stored/returned
dates use UTC (`Z`). Expiry is evaluated at request time, including equality.
No status filter returns live and expired posts; no matches returns `[]`.
Ranking counts likes plus dislikes, excludes comments and expired posts,
then prefers newest creation and lowest integer ID. Zero reactions can win.

## Request examples

```json
{"email":"olga@example.com","password":"example-test-password"}
```

Use that JSON for registration and login. Use the token from login in the
Authorize dialog or an `Authorization: Bearer <access_token>` header.

```json
{
  "title":"Cloud computing discussion",
  "body":"What are the advantages of containers?",
  "topics":["Tech","Health"],
  "expires_at":"2027-06-01T12:00:00Z"
}
```

Select an expiry later than the actual request time. For reactions use
`{"value":"like"}` or `{"value":"dislike"}`. For comments use
`{"body":"A comment"}`. Browse with `/posts?topic=Tech&status=Live`.

## Illustrative response examples

Public user: `{"id":1,"email":"olga@example.com"}`.
Login: `{"access_token":"<JWT>","token_type":"bearer"}`.
Counts: `{"likes":2,"dislikes":1}`.
Health: `{"status":"ok","version":"1.0.0"}`.

```json
{
  "id":1,
  "author":{"id":1,"email":"olga@example.com"},
  "title":"Cloud computing discussion",
  "body":"What are the advantages of containers?",
  "topics":["Health","Tech"],
  "created_at":"2027-01-01T12:00:00Z",
  "expires_at":"2027-06-01T12:00:00Z",
  "status":"Live",
  "likes":0,
  "dislikes":0,
  "comments":[]
}
```

Comment: `{"id":1,"author":{"id":2,"email":"nick@example.com"},"body":"A comment","created_at":"2027-01-01T12:01:00Z"}`.

## Errors

| Code | Meaning |
| --- | --- |
| 401 | Missing/invalid/expired credentials or incorrect login |
| 403 | Author reacting to their own live post |
| 404 | Post does not exist |
| 409 | Duplicate registration or interaction on expired post |
| 422 | Invalid fields, topic, status, value or expiry |

Errors use FastAPI's `detail` field. For example, an expired interaction
returns `{"detail":"Post has expired"}`. Validation errors use FastAPI's
structured detail list. For authenticated valid interaction inputs, existence
is checked before expiry, which is checked before self-reaction.
