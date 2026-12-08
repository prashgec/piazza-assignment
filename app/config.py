from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    jwt_secret: str
    database_url: str = "sqlite:///./data/piazza.db"
    access_token_minutes: int = 30
    version: str = "1.0.0"

    def __post_init__(self):
        if len(self.jwt_secret) < 32:
            raise ValueError("JWT_SECRET must contain at least 32 characters")
        if self.access_token_minutes <= 0:
            raise ValueError("ACCESS_TOKEN_MINUTES must be positive")
        if not self.database_url.startswith("sqlite:"):
            raise ValueError("DATABASE_URL must select SQLite")

    @classmethod
    def from_env(cls):
        return cls(
            jwt_secret=os.environ["JWT_SECRET"],
            database_url=os.getenv("DATABASE_URL", "sqlite:///./data/piazza.db"),
            access_token_minutes=int(os.getenv("ACCESS_TOKEN_MINUTES", "30")),
            version=os.getenv("APP_VERSION", "1.0.0"),
        )
