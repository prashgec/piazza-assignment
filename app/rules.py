from datetime import datetime, timezone
from typing import Iterable

from app.models import Post
from app.schemas import Status


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def post_status(expires_at: datetime, now: datetime) -> Status:
    return Status.Expired if now >= expires_at else Status.Live


def reaction_counts(values: Iterable[str]) -> dict[str, int]:
    values = list(values)
    return {"likes": values.count("like"), "dislikes": values.count("dislike")}


def most_active(posts: Iterable[Post], now: datetime) -> list[Post]:
    live = [p for p in posts if post_status(p.expires_at, now) == Status.Live]
    if not live:
        return []
    winner = min(live, key=lambda p: (
        -len(p.reactions), -p.created_at.timestamp(), p.id,
    ))
    return [winner]
