"""Application settings. The only place for paths, thresholds, weights and model names."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/ folder: default paths are anchored here, whatever the working directory.
BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_prefix="QEVER_", extra="ignore")

    db_url: str = f"sqlite:///{BASE_DIR / 'qever.db'}"
    media_dir: Path = BASE_DIR / "media"
    # Static frontend served at "/". Only this folder is exposed, never backend/.
    frontend_dir: Path = BASE_DIR.parent / "frontend"
    max_upload_mb: int = 25
    # Largest accepted image, in pixels (guards against decompression bombs). 100 MP.
    max_image_pixels: int = 100_000_000

    # Must match classify() in app.js (70 / 40). Change both together.
    good_threshold: float = 70
    medium_threshold: float = 40

    thumb_size: tuple[int, int] = (400, 400)

    # CORS: the frontend is a static file (file://, origin "null") or a local dev server.
    cors_origins: list[str] = ["*"]

    # --- Analysis ---------------------------------------------------------
    # Variance of the Laplacian mapped linearly to 0-1 between these bounds.
    sharpness_min: float = 10.0
    sharpness_max: float = 500.0
    # Pixels below/above these gray levels count as crushed shadows/blown highlights.
    dark_level: int = 16
    bright_level: int = 240
    # Share of clipped pixels at which the exposure penalty is maximal.
    clip_share_max: float = 0.5
    # How many analyses may run at the same time (CLIP is CPU- and memory-heavy).
    analysis_workers: int = 2
    # Images are downscaled to this longest side before measuring (speed + scale invariance).
    analysis_max_side: int = 1024

    # Weights for the 0-100 score.
    w_sharpness: float = 0.40
    w_face_sharpness: float = 0.20
    w_exposure: float = 0.20
    w_clip: float = 0.20

    # CLIP-IQA. When False the CLIP weight is left out and the other weights
    # are renormalised. This is a deliberate setting, not a fallback: keep it
    # fixed for an event so scores stay comparable.
    use_clip: bool = True
    clip_model: str = "ViT-B-32-quickgelu"  # OpenAI weights need QuickGELU
    clip_pretrained: str = "openai"
    # (good, bad) prompt pairs; the score is the mean softmax probability of "good".
    clip_prompts: list[tuple[str, str]] = [
        ("Good photo.", "Bad photo."),
        ("A high quality photo.", "A low quality photo."),
    ]


settings = Settings()
