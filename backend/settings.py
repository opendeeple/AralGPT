from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    ollama_native_url: str = "http://localhost:11434"
    main_model: str = "qwen3.5:4b"
    lex_model: str = "qwen3.5:9b"
    whisper_model: str = "small"
    vision_model: str = "qwen3.5:9b"
    emergency_model: str = "qwen3.5:9b"

    embed_model: str = "bge-m3"
    chroma_dir: str = str(Path(__file__).parent / "chroma_db")
    chroma_collection: str = "lex_articles"
    lex_top_k: int = 8
    # Tuned on bge-m3 cosine scores: relevant hits run 0.59-0.74 (0.49+ for terse
    # queries like "QQS stavkasi"), off-domain queries peak around 0.44.
    lex_score_threshold: float = 0.48

    class Config:
        env_file = str(Path(__file__).parent / ".env")
        extra = "ignore"


settings = Settings()
