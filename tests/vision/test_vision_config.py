import json

import pytest

from vision.config import DEFAULT_RANGES, VisionConfig


def test_defaults_match_the_documented_screening_bounds():
    c = VisionConfig()
    assert c.rng("fat_pct") == (2.0, 10.0) and c.rng("snf_pct") == (7.0, 10.5) and c.rng("clr") == (20.0, 35.0)
    assert c.date_order == "dmy" and 0 < c.min_confidence <= 1


def test_overrides_merge_and_do_not_mutate_defaults(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"ranges": {"fat_pct": [1.5, 11]}, "min_confidence": 0.9, "sample_id_pattern": "^X-\\d+$"}))
    c = VisionConfig.from_json(p)
    assert c.rng("fat_pct") == (1.5, 11.0) and c.rng("snf_pct") == (7.0, 10.5) and c.min_confidence == 0.9
    assert DEFAULT_RANGES["fat_pct"] == (2.0, 10.0) and VisionConfig().rng("fat_pct") == (2.0, 10.0)


@pytest.mark.parametrize("bad", [{"nope": 1}, {"ranges": {"fat_pct": [5, 2]}}, {"date_order": "ydm"}, {"min_confidence": 0}])
def test_invalid_config_is_rejected(bad):
    with pytest.raises(ValueError):
        VisionConfig.from_dict(bad)
