from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Callable

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import select, text
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database import Base, make_engine
from app.models import Comment, Post, PostTopic, Reaction, User
from app.rules import most_active, post_status, reaction_counts, utc_now
from app.schemas import (
    CommentCreate, CommentOut, CountsOut, Credentials, HealthOut, PostCreate,
    PostOut, ReactionSet, Status, TokenOut, Topic, UserOut,
)
from app.security import create_token, password_hasher, token_user_id


def create_app(settings: Settings, clock: Callable[[], datetime] = utc_now) -> FastAPI:
    engine = make_engine(settings.database_url)
    sessions = sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app):
        Base.metadata.create_all(engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Piazza API", version=settings.version, lifespan=lifespan,
                  description="Authenticated discussion posts, topic browsing, reactions and comments. All dates use UTC.")
    app.state.engine = engine
    app.state.sessions = sessions
    app.state.settings = settings
    app.state.clock = clock
    bearer = HTTPBearer(auto_error=False)

    def get_db():
        with sessions() as session:
            yield session

    def now():
        return app.state.clock().astimezone(timezone.utc)

    def unauthorized():
        return HTTPException(401, "Missing, invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"})

    def current_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
        db: Session = Depends(get_db),
        current: datetime = Depends(now),
    ):
        if credentials is None:
            raise unauthorized()
        try:
            user_id = token_user_id(credentials.credentials, settings, current)
        except InvalidTokenError:
            raise unauthorized()
        user = db.get(User, user_id)
        if user is None:
            raise unauthorized()
        return user

    def find_post(db, post_id):
        post = db.get(Post, post_id)
        if post is None:
            raise HTTPException(404, "Post not found")
        return post

    def live_post(db, post_id, current):
        post = find_post(db, post_id)
        if post_status(post.expires_at, current) == Status.Expired:
            raise HTTPException(409, "Post has expired")
        return post

    def post_out(post, current):
        return PostOut(
            id=post.id, author=post.author, title=post.title, body=post.body,
            topics=[t.topic for t in post.topics], created_at=post.created_at,
            expires_at=post.expires_at, status=post_status(post.expires_at, current),
            comments=post.comments, **reaction_counts(r.value for r in post.reactions),
        )

    @app.post("/auth/register", response_model=UserOut, status_code=201, tags=["Authentication"])
    def register(data: Credentials, db: Session = Depends(get_db)):
        user = User(email=str(data.email), password_hash=password_hasher.hash(data.password))
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Email already registered")
        return user

    @app.post("/auth/login", response_model=TokenOut, tags=["Authentication"])
    def login(data: Credentials, db: Session = Depends(get_db), current: datetime = Depends(now)):
        user = db.scalar(select(User).where(User.email == str(data.email)))
        if user is None or not password_hasher.verify(data.password, user.password_hash):
            raise unauthorized()
        return TokenOut(access_token=create_token(user.id, settings, current))

    @app.post("/posts", response_model=PostOut, status_code=201, tags=["Posts"])
    def create_post(data: PostCreate, user: User = Depends(current_user),
                    db: Session = Depends(get_db), current: datetime = Depends(now)):
        expires = data.expires_at.astimezone(timezone.utc)
        if expires <= current:
            raise HTTPException(422, "expires_at must be later than creation time")
        post = Post(author_id=user.id, title=data.title, body=data.body,
                    created_at=current, expires_at=expires,
                    topics=[PostTopic(topic=t.value) for t in sorted(set(data.topics))])
        db.add(post)
        db.commit()
        return post_out(post, current)

    @app.get("/posts", response_model=list[PostOut], tags=["Posts"])
    def browse(topic: Topic | None = None, status: Status | None = None,
               user: User = Depends(current_user), db: Session = Depends(get_db),
               current: datetime = Depends(now)):
        query = select(Post).order_by(Post.id)
        if topic is not None:
            query = query.where(Post.topics.any(PostTopic.topic == topic.value))
        if status == Status.Live:
            query = query.where(Post.expires_at > current)
        elif status == Status.Expired:
            query = query.where(Post.expires_at <= current)
        return [post_out(p, current) for p in db.scalars(query)]

    @app.get("/posts/{post_id}", response_model=PostOut, tags=["Posts"])
    def retrieve(post_id: int, user: User = Depends(current_user),
                 db: Session = Depends(get_db), current: datetime = Depends(now)):
        return post_out(find_post(db, post_id), current)

    @app.put("/posts/{post_id}/reaction", response_model=CountsOut, tags=["Interactions"])
    def react(post_id: int, data: ReactionSet, user: User = Depends(current_user),
              db: Session = Depends(get_db), current: datetime = Depends(now)):
        post = live_post(db, post_id, current)
        if post.author_id == user.id:
            raise HTTPException(403, "Authors cannot react to their own posts")
        # The unique key plus SQLite UPSERT gives one row even for retries.
        statement = insert(Reaction).values(post_id=post.id, author_id=user.id, value=data.value)
        db.execute(statement.on_conflict_do_update(
            index_elements=["post_id", "author_id"], set_={"value": data.value},
        ))
        db.commit()
        db.expire(post, ["reactions"])
        return reaction_counts(r.value for r in post.reactions)

    @app.post("/posts/{post_id}/comments", response_model=CommentOut, status_code=201, tags=["Interactions"])
    def comment(post_id: int, data: CommentCreate, user: User = Depends(current_user),
                db: Session = Depends(get_db), current: datetime = Depends(now)):
        post = live_post(db, post_id, current)
        item = Comment(post_id=post.id, author_id=user.id, body=data.body, created_at=current)
        db.add(item)
        db.commit()
        return item

    @app.get("/topics/{topic}/most-active", response_model=list[PostOut], tags=["Topics"])
    def rank(topic: Topic, user: User = Depends(current_user),
             db: Session = Depends(get_db), current: datetime = Depends(now)):
        posts = db.scalars(select(Post).where(Post.topics.any(PostTopic.topic == topic.value)))
        return [post_out(p, current) for p in most_active(posts, current)]

    @app.get("/health", response_model=HealthOut, tags=["Health"])
    def health(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        return {"status": "ok", "version": settings.version}

    return app
