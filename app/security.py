from datetime import datetime, timedelta
import math

import jwt
from pwdlib import PasswordHash

from app.config import Settings

password_hasher = PasswordHash.recommended()


def create_token(user_id: int, settings: Settings, now: datetime) -> str:
    return jwt.encode({
        "sub": str(user_id),
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }, settings.jwt_secret, algorithm="HS256")


def token_user_id(token: str, settings: Settings, now: datetime) -> int:
    # PyJWT verifies signature/algorithm; expiry uses the same injectable clock
    # as the application rules so boundary checks need no wall-clock sleeps.
    claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], options={
        "require": ["sub", "exp"], "verify_exp": False,
        "verify_iat": False, "verify_nbf": False,
    })
    for name in ("exp", "iat", "nbf"):
        if name not in claims:
            continue
        value = claims[name]
        if type(value) not in (int, float) or (isinstance(value, float) and not math.isfinite(value)):
            raise jwt.InvalidTokenError("Invalid token timestamp")
        if name == "exp" and value <= now.timestamp():
            raise jwt.ExpiredSignatureError("Token expired")
        if name != "exp" and value > now.timestamp():
            raise jwt.ImmatureSignatureError("Token not yet valid")
    subject = claims["sub"]
    if not isinstance(subject, str) or not subject.isascii() or not subject.isdigit() or len(subject) > 18 or int(subject) <= 0:
        raise jwt.InvalidTokenError("Invalid subject")
    return int(subject)
