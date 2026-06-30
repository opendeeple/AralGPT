from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    ollama_native_url: str = "http://localhost:11434"
    main_model: str = "qwen3.5:4b"
    lex_model: str = "qwen3.5:9b"

    class Config:
        env_file = str(Path(__file__).parent / ".env")
        extra = "ignore"


settings = Settings()
