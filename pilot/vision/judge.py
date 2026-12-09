"""임계값 판정: class별 검출 결정과 이미지 최악값 (설계서 4.1 8항). 순수 함수, DB·모델 의존 없음."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

NG, REVIEW, OK, IGNORED = "NG", "REVIEW", "OK", "IGNORED"
NORMAL, CRITICAL = "NORMAL", "CRITICAL"
_RANK = {OK: 0, IGNORED: 0, REVIEW: 1, NG: 2}


@dataclass(frozen=True)
class Rule:
    ng_th: float
    review_th: float
    severity: str = NORMAL

    def __post_init__(self) -> None:
        if not 0 <= self.review_th <= self.ng_th <= 1:
            raise ValueError(f"임계값은 0 <= review_th <= ng_th <= 1 이어야 한다: {self}")
        if self.severity not in (NORMAL, CRITICAL):
            raise ValueError(f"severity는 NORMAL|CRITICAL: {self.severity}")


class MissingThreshold(KeyError):
    """검출 class에 대한 threshold_rule이 없다."""


def decide(score: float, rule: Rule) -> str:
    """검출 1건의 결정: NG / REVIEW / IGNORED. CRITICAL은 review_th 이상이면 바로 NG."""
    if rule.severity == CRITICAL:
        return NG if score >= rule.review_th else IGNORED
    if score >= rule.ng_th:
        return NG
    return REVIEW if score >= rule.review_th else IGNORED


def worst(decisions: Iterable[str]) -> str:
    """이미지 판정 = 가장 나쁜 결과 (NG > REVIEW > OK). 검출이 없거나 모두 무시면 OK."""
    best = OK
    for d in decisions:
        if _RANK[d] > _RANK[best]:
            best = NG if d == NG else REVIEW
    return best


def judge_image(detections: Sequence, rules: Mapping[str, Rule]) -> tuple[str, list[str]]:
    """detections: class_name, score 속성을 가진 객체. (이미지 판정, 검출별 결정) 반환."""
    decisions = []
    for det in detections:
        rule = rules.get(det.class_name)
        if rule is None:
            raise MissingThreshold(det.class_name)
        decisions.append(decide(det.score, rule))
    return worst(decisions), decisions


def missing_classes(class_names: Iterable[str], rules: Mapping[str, Rule]) -> list[str]:
    """모델 class map 중 threshold_rule이 없는 class (정렬). 비어 있어야 READY."""
    return sorted(set(class_names) - set(rules))
