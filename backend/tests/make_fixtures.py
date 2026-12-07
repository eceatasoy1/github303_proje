"""Regenerate the sample images in tests/fixtures (deterministic)."""
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).parent / "fixtures"


def scene(h: int = 600, w: int = 800) -> np.ndarray:
    rng = np.random.default_rng(42)
    img = np.full((h, w, 3), 128, np.uint8)
    for _ in range(60):
        x1, y1 = int(rng.integers(0, w)), int(rng.integers(0, h))
        x2, y2 = int(rng.integers(0, w)), int(rng.integers(0, h))
        color = tuple(int(c) for c in rng.integers(40, 220, 3))
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        cv2.putText(img, "Qever", (x1, y1), cv2.FONT_HERSHEY_SIMPLEX, 1.2, color, 2)
    return img


def main() -> None:
    OUT.mkdir(exist_ok=True)
    sharp = scene()
    cv2.imwrite(str(OUT / "sharp.jpg"), sharp, [cv2.IMWRITE_JPEG_QUALITY, 95])
    cv2.imwrite(str(OUT / "blurred.jpg"), cv2.GaussianBlur(sharp, (0, 0), 6))
    cv2.imwrite(str(OUT / "dark.jpg"), (sharp.astype(np.float32) * 0.12).astype(np.uint8))


if __name__ == "__main__":
    main()
