# Piazza Assignment

Assignment backend using Python 3.12, FastAPI, Pydantic, SQLAlchemy/SQLite,
JWT bearer authentication, pytest, Docker and GKE. No frontend or CI/CD.

## Local setup

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p data
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export DATABASE_URL=sqlite:///./data/piazza.db
python -m uvicorn app.main:app --reload
```

## To run test cases

```sh
python -m pytest
```

## To Generate test evidence
```sh
set -o pipefail
python -m pytest -v --junitxml=evidence/pytest.xml 2>&1 | tee evidence/pytest.txt
```

## Delivery status

On 14 December 2026, the Docker image `piazza:1.0.0` was deployed to `piazza-vm` in project
`cc-assignment-517313`, zone `europe-west2-a`.

- [Live API documentation](http://34.147.183.71:8000/docs)
- [Health endpoint](http://34.147.183.71:8000/health)

## Assignment brief

[warestack/cc - Advanced Cloud Computing assignment](https://github.com/warestack/cc/tree/main/assignment)
