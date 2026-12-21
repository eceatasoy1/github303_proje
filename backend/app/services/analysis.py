"""Image quality analysis.

Pure: takes a file path, returns a dict. No database, FastAPI or WebSocket imports.
Deterministic for the same input file.
"""
import threading

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.config import settings

_tls = threading.local()  # CascadeClassifier is not safe to share across threads


def _face_detector() -> cv2.CascadeClassifier:
    det = getattr(_tls, "faces", None)
    if det is None:
        det = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        if det.empty():
            raise RuntimeError("OpenCV face cascade could not be loaded")
        _tls.faces = det
    return det


def classify(score: float) -> str:
    """Class for a 0-100 score, using the thresholds in config.py."""
    if score >= settings.good_threshold:
        return "good"
    if score >= settings.medium_threshold:
        return "medium"
    return "bad"


def _clamp01(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def sharpness_of(gray: np.ndarray) -> float:
    """Variance of the Laplacian, mapped linearly to 0-1 between config bounds."""
    if gray.size == 0:
        return 0.0
    var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    lo, hi = settings.sharpness_min, settings.sharpness_max
    return _clamp01((var - lo) / (hi - lo))


def brightness_of(gray: np.ndarray) -> float:
    return _clamp01(float(gray.mean()) / 255.0)


def exposure_of(gray: np.ndarray, brightness: float) -> float:
    """1.0 for a well-exposed image; lower when too dark/bright or heavily clipped."""
    # Plateau between 0.3 and 0.7 mean brightness, falling to 0 at 0.05 / 0.95.
    if brightness < 0.3:
        level = (brightness - 0.05) / 0.25
    elif brightness > 0.7:
        level = (0.95 - brightness) / 0.25
    else:
        level = 1.0
    clipped = float(np.mean((gray <= settings.dark_level) | (gray >= settings.bright_level)))
    clip_penalty = _clamp01(clipped / settings.clip_share_max)
    return _clamp01(level) * (1.0 - clip_penalty)


def detect_faces(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
    min_side = max(24, min(gray.shape) // 20)
    boxes = _face_detector().detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(min_side, min_side)
    )
    return [tuple(int(v) for v in b) for b in boxes]


_clip_lock = threading.Lock()
_clip_cache: dict = {}


def _load_clip():
    """Load the CLIP model once per process (lazy, thread-safe)."""
    with _clip_lock:
        if "model" not in _clip_cache:
            try:
                import open_clip
                import torch
            except ImportError as exc:
                raise RuntimeError(
                    "CLIP-IQA needs torch and open_clip_torch; install them or set QEVER_USE_CLIP=false"
                ) from exc
            try:
                model, _, preprocess = open_clip.create_model_and_transforms(
                    settings.clip_model, pretrained=settings.clip_pretrained, device="cpu"
                )
                tokenizer = open_clip.get_tokenizer(settings.clip_model)
            except Exception as exc:
                raise RuntimeError(f"CLIP model {settings.clip_model!r} could not be loaded: {exc}") from exc
            model.eval()
            prompts = [p for pair in settings.clip_prompts for p in pair]
            with torch.no_grad():
                text = model.encode_text(tokenizer(prompts)).float()
                text = text / text.norm(dim=-1, keepdim=True)
            _clip_cache.update(
                torch=torch, model=model, preprocess=preprocess, text=text,
                scale=model.logit_scale.exp().item(),
            )
        return _clip_cache


def clip_iqa_score(image: Image.Image) -> float:
    """0-1 CLIP-IQA quality: P("good") over each (good, bad) prompt pair, averaged."""
    c = _load_clip()
    torch = c["torch"]
    with torch.no_grad():
        img = c["model"].encode_image(c["preprocess"](image).unsqueeze(0)).float()
        img = img / img.norm(dim=-1, keepdim=True)
        logits = (c["scale"] * img @ c["text"].T).view(-1, 2)  # one row per prompt pair
        p_good = logits.softmax(dim=-1)[:, 0].mean()
    return _clamp01(float(p_good))


def _load_gray(path: str) -> tuple[Image.Image, np.ndarray, int, int]:
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        width, height = im.size
        rgb = im.convert("RGB")
    # Downscale for speed and so the sharpness scale does not depend on resolution.
    work = rgb.copy()
    work.thumbnail((settings.analysis_max_side, settings.analysis_max_side), Image.Resampling.LANCZOS)
    gray = cv2.cvtColor(np.asarray(work), cv2.COLOR_RGB2GRAY)
    return rgb, gray, width, height


def analyze_image(path: str) -> dict:
    rgb, gray, width, height = _load_gray(path)

    sharp = sharpness_of(gray)
    bright = brightness_of(gray)
    exposure = exposure_of(gray, bright)

    faces = detect_faces(gray)
    if faces:
        face_sharp = min(sharpness_of(gray[y : y + h, x : x + w]) for x, y, w, h in faces)
    else:
        face_sharp = sharp

    parts = [
        (settings.w_sharpness, sharp),
        (settings.w_face_sharpness, face_sharp),
        (settings.w_exposure, exposure),
    ]
    if settings.use_clip:
        parts.append((settings.w_clip, clip_iqa_score(rgb)))

    total_w = sum(w for w, _ in parts)
    score = 100.0 * sum(w * v for w, v in parts) / total_w
    score = round(min(100.0, max(0.0, score)), 1)

    return {
        "quality_score": score,
        "quality_class": classify(score),
        "sharpness": round(sharp, 3),
        "brightness": round(bright, 3),
        "faces": len(faces),
        "width": width,
        "height": height,
    }
