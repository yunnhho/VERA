import json

import pytest

from pilot.analysis.generator import dataset_hash
from pilot.analysis.simdata import GenConfig, generate


def cfg(kind="B", seed=7, ds="T-det"):
    return GenConfig(kind, seed, ds, 2, 50, {})


def test_same_seed_same_hash():
    assert dataset_hash(generate(cfg())) == dataset_hash(generate(cfg()))


def test_different_seed_or_shuffle_changes_hash():
    base = dataset_hash(generate(cfg()))[0]
    assert dataset_hash(generate(cfg(seed=8)))[0] != base
    assert dataset_hash(generate(cfg("B_SHUFFLE", ds="T-det")))[0] != base


def test_payload_is_canonical_json_and_hash_matches():
    import hashlib
    g = generate(cfg())
    for p, h in g.tables["mqtt_message"][["payload", "payload_hash"]].sample(200, random_state=1).itertuples(index=False):
        obj = json.loads(p)
        assert p == json.dumps(obj, sort_keys=True, separators=(",", ":"))
        assert h == hashlib.sha256(p.encode()).hexdigest()


def test_dataset_a_has_no_injection_and_b_has():
    a, b = generate(cfg("A")), generate(cfg("B"))
    assert a.dataset_params["injected"] == [] and len(b.dataset_params["injected"]) == 3
    assert b.dataset_params["receive_delay"]["late"]["p"] > 0
