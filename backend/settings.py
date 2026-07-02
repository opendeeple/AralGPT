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
    lex_top_k: int = 12
    # Tuned on bge-m3 cosine scores AFTER section-hierarchy headers were added
    # (longer headers shifted the distribution down): topical queries run
    # 0.46-0.73, off-domain peaks at ~0.44.
    lex_score_threshold: float = 0.45

    class Config:
        env_file = str(Path(__file__).parent / ".env")
        extra = "ignore"


settings = Settings()
