import pytest

from app.toolkit import analyzers
from app.toolkit.analyzers import Analyzer, AnalyzerMeta, PhotoImage, available, create, run_plugins
from tests.conftest import FIXTURES

BUILT_IN = {"brightness", "colorfulness", "dhash", "exposure", "faces", "sharpness"}


@pytest.fixture
def clean_registry():
    """Plugins defined inside a test are removed afterwards."""
    saved = dict(AnalyzerMeta.registry)
    yield
    AnalyzerMeta.registry.clear()
    AnalyzerMeta.registry.update(saved)


def test_built_in_plugins_are_registered():
    assert BUILT_IN <= set(available())
    assert isinstance(create("sharpness"), analyzers.SharpnessAnalyzer)


def test_new_subclass_is_registered_automatically(clean_registry):
    class WidthAnalyzer(Analyzer):
        name = "width_px"

        def analyze(self, image):
            return image.width

    assert "width_px" in available()
    assert run_plugins(FIXTURES / "sharp.jpg", ["width_px"])["width_px"] == 800


def test_metaclass_rejects_missing_or_duplicate_names(clean_registry):
    with pytest.raises(TypeError, match="non-empty string 'name'"):
        class NoName(Analyzer):
            def analyze(self, image):
                return 0

    with pytest.raises(TypeError, match="already used"):
        class Copy(Analyzer):
            name = "sharpness"

            def analyze(self, image):
                return 0


def test_abstract_classes_are_not_registered_or_created(clean_registry):
    class Base(Analyzer):
        abstract = True

    assert "Base" not in available() and "" not in available()
    with pytest.raises(TypeError):
        Analyzer()


def test_unknown_plugin():
    with pytest.raises(ValueError, match="Unknown analyzer"):
        create("nope")


def test_plugin_results_on_fixtures():
    sharp = run_plugins(FIXTURES / "sharp.jpg")
    blurred = run_plugins(FIXTURES / "blurred.jpg")
    dark = run_plugins(FIXTURES / "dark.jpg")
    assert set(sharp) == BUILT_IN | {"path", "width", "height"}
    assert sharp["sharpness"] > blurred["sharpness"]
    assert dark["brightness"] < sharp["brightness"]
    assert dark["exposure"] < sharp["exposure"]
    for r in (sharp, blurred, dark):
        for key in ("sharpness", "brightness", "exposure", "colorfulness"):
            assert 0 <= r[key] <= 1
    assert run_plugins(FIXTURES / "sharp.jpg") == sharp  # deterministic


def test_photo_image_load():
    img = PhotoImage.load(FIXTURES / "sharp.jpg")
    assert (img.width, img.height) == (800, 600)
    assert img.gray.ndim == 2 and img.rgb.shape[2] == 3
