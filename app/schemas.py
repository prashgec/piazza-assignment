from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator


class Topic(StrEnum):
    Politics = "Politics"
    Health = "Health"
    Sport = "Sport"
    Tech = "Tech"


class Status(StrEnum):
    Live = "Live"
    Expired = "Expired"


NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
ReactionValue = Literal["like", "dislike"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1)]

    @field_validator("email")
    @classmethod
    def normalise_email(cls, value):
        return value.lower()

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"email": "email@example.com", "password": "password"}]})


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class PostCreate(Input):
    title: NonBlank
    body: NonBlank
    topics: list[Topic] = Field(min_length=1)
    expires_at: AwareDatetime

    @field_validator("expires_at", mode="before")
    @classmethod
    def require_datetime_input(cls, value):
        if not isinstance(value, (str, datetime)):
            raise ValueError("expires_at must be an ISO timestamp with an explicit timezone")
        return value

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{
        "title": "Cloud computing discussion", "body": "What are the advantages of containers?",
        "topics": ["Tech"], "expires_at": "2027-06-01T12:00:00Z",
    }]})


class ReactionSet(Input):
    value: ReactionValue


class CommentCreate(Input):
    body: NonBlank


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    author: UserOut
    body: str
    created_at: datetime


class CountsOut(BaseModel):
    likes: int
    dislikes: int


class PostOut(CountsOut):
    id: int
    author: UserOut
    title: str
    body: str
    topics: list[Topic]
    created_at: datetime
    expires_at: datetime
    status: Status
    comments: list[CommentOut]


class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str
