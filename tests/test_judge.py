from dataclasses import dataclass

import pytest

from pilot.vision.judge import (CRITICAL, NG, NORMAL, OK, REVIEW, IGNORED, MissingThreshold, Rule,
                                decide, judge_image, missing_classes, worst)


@dataclass(frozen=True)
class D:
    class_name: str
    score: float


N = Rule(0.5, 0.3, NORMAL)
C = Rule(0.5, 0.3, CRITICAL)


@pytest.mark.parametrize("score,exp", [(0.9, NG), (0.5, NG), (0.49, REVIEW), (0.3, REVIEW),
                                       (0.29, IGNORED), (0.0, IGNORED)])
def test_normal_bands(score, exp):
    assert decide(score, N) == exp


@pytest.mark.parametrize("score,exp", [(0.3, NG), (0.4, NG), (0.99, NG), (0.29, IGNORED)])
def test_critical_has_no_review_band(score, exp):
    assert decide(score, C) == exp


def test_worst_order():
    assert worst([]) == OK
    assert worst([IGNORED, IGNORED]) == OK
    assert worst([IGNORED, REVIEW]) == REVIEW
    assert worst([REVIEW, NG, REVIEW]) == NG
    assert worst([NG, REVIEW]) == NG


def test_image_is_worst_detection():
    rules = {"a": N, "b": C}
    v, dec = judge_image([D("a", 0.4), D("b", 0.35), D("a", 0.1)], rules)
    assert (v, dec) == (NG, [REVIEW, NG, IGNORED])
    assert judge_image([D("a", 0.4)], rules)[0] == REVIEW
    assert judge_image([D("a", 0.1)], rules)[0] == OK
    assert judge_image([], rules) == (OK, [])


def test_unknown_class_raises():
    with pytest.raises(MissingThreshold):
        judge_image([D("zzz", 0.9)], {"a": N})


def test_missing_classes_and_rule_validation():
    assert missing_classes(["a", "b", "c"], {"a": N}) == ["b", "c"]
    assert missing_classes(["a"], {"a": N, "x": N}) == []
    with pytest.raises(ValueError):
        Rule(0.3, 0.5)


def test_pick_threshold_prefers_highest_th_meeting_recall():
    from pilot.vision.train import pick_threshold
    curve = [(0.2, 0.98), (0.3, 0.95), (0.4, 0.91), (0.5, 0.85)]
    assert pick_threshold(curve, 0.90) == 0.4
    assert pick_threshold([(0.2, 0.7), (0.3, 0.8), (0.4, 0.6)], 0.90) == 0.3
