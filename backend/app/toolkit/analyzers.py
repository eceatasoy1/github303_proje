"""Analysis plugins registered automatically by a metaclass.

To add a new measurement, write a class:

    class NoiseAnalyzer(Analyzer):
        name = "noise"
        def analyze(self, image): ...

Nothing else is needed: AnalyzerMeta sees the new class when Python creates
it and puts it in the registry, so run_plugins() starts using it at once.

The plugins reuse the measuring functions of app/services/analysis.py (they
are imported, not changed) and add two new ones: colorfulness and dhash.
They do not use CLIP, so they are light enough for threads and processes
(see concurrency.py and parallel.py).
"""
from abc import ABCMeta, abstractmethod
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.config import settings
from app.services.analysis import brightness_of, detect_faces, exposure_of, sharpness_of
from app.toolkit.algorithms import dhash
from app.toolkit.decorators import timed


class AnalyzerMeta(ABCMeta):
    """Metaclass that registers every concrete Analyzer subclass by its `name`.

    It also checks the class while it is being created:
    - a concrete analyzer must have a non-empty string `name`
    - two analyzers cannot use the same name
    Classes with `abstract = True` in their body are not registered.
    """

    registry: dict[str, type] = {}

    def __new__(mcls, cls_name, bases, namespace, **kwargs):
        cls = super().__new__(mcls, cls_name, bases, namespace, **kwargs)
        if namespace.get("abstract", False):
            return cls
        name = namespace.get("name")
        if not isinstance(name, str) or not name:
            raise TypeError(f"{cls_name} must define a non-empty string 'name'")
        if name in mcls.registry:
            raise TypeError(f"Analyzer name {name!r} is already used by {mcls.registry[name].__name__}")
        mcls.registry[name] = cls
        return cls


@dataclass
class PhotoImage:
    """A photo loaded once and shared by all analyzers."""

    path: str
    rgb: np.ndarray  # H x W x 3, uint8, downscaled
    gray: np.ndarray  # H x W, uint8, downscaled
    width: int  # original size
    height: int

    @classmethod
    def load(cls, path: str | Path) -> "PhotoImage":
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im)
            width, height = im.size
            rgb = im.convert("RGB")
        rgb.thumbnail((settings.analysis_max_side, settings.analysis_max_side), Image.Resampling.LANCZOS)
        arr = np.asarray(rgb)
        return cls(str(path), arr, cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY), width, height)


class Analyzer(metaclass=AnalyzerMeta):
    """Base class. Subclasses set `name` and implement analyze()."""

    abstract = True
    name: str = ""

    @abstractmethod
    def analyze(self, image: PhotoImage) -> float | int:
        """Return one measurement for the image."""

    def __repr__(self) -> str:
        return f"<{type(self).__name__} name={self.name!r}>"


class SharpnessAnalyzer(Analyzer):
    name = "sharpness"

    def analyze(self, image: PhotoImage) -> float:
        return round(sharpness_of(image.gray), 3)


class BrightnessAnalyzer(Analyzer):
    name = "brightness"

    def analyze(self, image: PhotoImage) -> float:
        return round(brightness_of(image.gray), 3)


class ExposureAnalyzer(Analyzer):
    name = "exposure"

    def analyze(self, image: PhotoImage) -> float:
        return round(exposure_of(image.gray, brightness_of(image.gray)), 3)


class FaceCountAnalyzer(Analyzer):
    name = "faces"

    def analyze(self, image: PhotoImage) -> int:
        return len(detect_faces(image.gray))


class ColorfulnessAnalyzer(Analyzer):
    """Hasler & Suesstrunk (2003) colorfulness, scaled to 0-1 (100 or more = 1)."""

    name = "colorfulness"

    def analyze(self, image: PhotoImage) -> float:
        r, g, b = (image.rgb[..., i].astype(np.float32) for i in range(3))
        rg = r - g
        yb = 0.5 * (r + g) - b
        value = np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2)
        return round(float(min(1.0, value / 100.0)), 3)


class HashAnalyzer(Analyzer):
    """64-bit perceptual hash, used to find near-duplicate photos."""

    name = "dhash"

    def analyze(self, image: PhotoImage) -> int:
        return dhash(image.gray)


def available() -> list[str]:
    """Names of all registered analyzers, sorted."""
    return sorted(AnalyzerMeta.registry)


def create(name: str) -> Analyzer:
    """Factory: make an analyzer from its registered name."""
    try:
        return AnalyzerMeta.registry[name]()
    except KeyError:
        raise ValueError(f"Unknown analyzer {name!r}. Available: {', '.join(available())}") from None


@timed("plugins.run")
def run_plugins(path: str | Path, names: list[str] | None = None) -> dict:
    """Load the image once and run the chosen (default: all) analyzers on it."""
    image = PhotoImage.load(path)
    result: dict = {"path": str(path), "width": image.width, "height": image.height}
    for name in names or available():
        result[name] = create(name).analyze(image)
    return result
