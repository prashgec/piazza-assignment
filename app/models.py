from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, UTCDateTime


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="valid_expiry"),
        CheckConstraint("length(trim(title)) > 0", name="nonempty_title"),
        CheckConstraint("length(trim(body)) > 0", name="nonempty_body"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)

    author: Mapped[User] = relationship(lazy="selectin")
    topics: Mapped[list["PostTopic"]] = relationship(lazy="selectin", cascade="all, delete-orphan", order_by="PostTopic.topic")
    reactions: Mapped[list["Reaction"]] = relationship(lazy="selectin", cascade="all, delete-orphan")
    comments: Mapped[list["Comment"]] = relationship(lazy="selectin", cascade="all, delete-orphan", order_by="Comment.id")


class PostTopic(Base):
    __tablename__ = "post_topics"
    __table_args__ = (CheckConstraint("topic IN ('Politics','Health','Sport','Tech')", name="valid_topic"),)

    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), primary_key=True)
    topic: Mapped[str] = mapped_column(String(16), primary_key=True, index=True)


class Reaction(Base):
    __tablename__ = "reactions"
    __table_args__ = (
        UniqueConstraint("post_id", "author_id", name="one_reaction_per_user_post"),
        CheckConstraint("value IN ('like','dislike')", name="valid_reaction"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    value: Mapped[str] = mapped_column(String(7))


class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = (CheckConstraint("length(trim(body)) > 0", name="nonempty_comment"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    author: Mapped[User] = relationship(lazy="selectin")
