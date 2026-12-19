import numpy as np
import pytest

from soundify.ingest import synth


@pytest.mark.parametrize("spec", synth.SPECS, ids=lambda s: s.key)
def test_every_generator_renders_a_valid_short_sound(spec):
    x = synth.render(spec, 0)
    assert np.isfinite(x).all()
    assert 0.05 < x.size / synth.SR <= 30
    assert np.sqrt(np.mean(x ** 2)) > 0.01


def test_rendering_is_deterministic():
    spec = synth.SPECS[0]
    assert np.array_equal(synth.render(spec, 1), synth.render(spec, 1))


def test_no_brand_words_in_tags():
    for spec in synth.SPECS:
        assert not any("vine" in t or "windows" in t or "netflix" in t for t in spec.tags), spec.key
