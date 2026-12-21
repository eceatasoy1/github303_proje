import pytest

from app.config import settings
from app.services.analysis import analyze_image, classify
from tests.conftest import FIXTURES


def run(name):
    return analyze_image(str(FIXTURES / name))


def test_sharp_beats_blurred():
    sharp, blurred = run("sharp.jpg"), run("blurred.jpg")
    assert sharp["sharpness"] > blurred["sharpness"]
    assert sharp["quality_score"] > blurred["quality_score"]


def test_dark_has_lower_brightness():
    assert run("dark.jpg")["brightness"] < run("sharp.jpg")["brightness"]


def test_result_shape_and_ranges():
    r = run("sharp.jpg")
    assert set(r) == {"quality_score", "quality_class", "sharpness", "brightness", "faces", "width", "height"}
    assert 0 <= r["quality_score"] <= 100
    assert 0 <= r["sharpness"] <= 1 and 0 <= r["brightness"] <= 1
    assert r["quality_class"] == classify(r["quality_score"])


def test_deterministic():
    assert run("blurred.jpg") == run("blurred.jpg")


@pytest.mark.parametrize(
    "score, expected",
    [(39.9, "bad"), (40, "medium"), (69.9, "medium"), (70, "good"), (0, "bad"), (100, "good")],
)
def test_class_thresholds(score, expected):
    assert classify(score) == expected


def test_clip_prefers_sharp_over_blurred():
    from PIL import Image

    from app.services.analysis import clip_iqa_score

    def clip(name):
        with Image.open(FIXTURES / name) as im:
            return clip_iqa_score(im.convert("RGB"))

    sharp, blurred = clip("sharp.jpg"), clip("blurred.jpg")
    assert 0 <= blurred < sharp <= 1


def test_clip_load_failure_raises(monkeypatch):
    from app.services import analysis

    monkeypatch.setattr(settings, "use_clip", True)  # also when QEVER_USE_CLIP=false
    monkeypatch.setattr(analysis, "_clip_cache", {})
    monkeypatch.setattr(settings, "clip_model", "no-such-model")
    with pytest.raises(RuntimeError, match="could not be loaded"):
        run("sharp.jpg")


def test_without_clip_weights_renormalise(monkeypatch):
    monkeypatch.setattr(settings, "use_clip", False)
    assert run("sharp.jpg")["quality_score"] == 100.0
