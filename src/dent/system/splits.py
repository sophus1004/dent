"""분할(학습 · 평가)의 바탕 (모든 모듈이 같이 쓴다): 묶음 열쇠의 해시로 평가셋에 들지 정하고, 학습 쪽을 폴드로 나눈다.

항목(문장)마다 분할을 저장하는 것은 모듈이다(분류: classification_records.split). 여기는 규칙만 둔다:
- 열쇠 → 쪽: 열쇠(묶음 안 가장 작은 글 해시)의 해시 몫이 평가셋 몫 미만이면 평가. 같은 열쇠는 늘 같은 쪽이라
  같은 글 · 근접 중복이 학습과 평가 양쪽에 들어가 점수가 부풀지 않는다. 글로 정하므로 다시 가져와도 같다.
- 폴드: 학습 쪽 열쇠를 K-Fold 교차 검증의 폴드로 나눈다(평가를 가른 자리와 겹치지 않는 자리로).
- 원본의 분할 이름(train · test · validation …)을 학습 · 평가로 읽는다(검증도 평가로 둔다: 두 갈래만 쓴다).
"""

import hashlib
from enum import StrEnum


class Split(StrEnum):
    """항목의 분할: 학습 · 평가."""

    TRAIN = "train"
    EVAL = "eval"


# 평가셋 몫(%)의 기본값과 고를 수 있는 값
DEFAULT_EVAL_SHARE = 15
EVAL_SHARE_CHOICES = (10, 15, 20)

# 나누기 해시에 섞는 씨앗. 바꾸면 모든 데이터셋의 평가셋이 바뀌므로 그대로 둔다.
SPLIT_SEED = "dent-split-42"

# 해시 몫을 셀 때 쓰는 앞자리 수 (16진수 12자리 = 48비트, 몫이 고르게 나뉜다)
SPLIT_HASH_DIGITS = 12

# 원본 분할 이름 → 학습 · 평가 (소문자 · 앞뒤 공백을 뗀 뒤 견준다). 여기 없는 이름은 정하지 않는다(해시로 정함).
ORIGINAL_SPLIT_NAMES: dict[str, Split] = {
    **dict.fromkeys(("train", "training", "학습"), Split.TRAIN),
    **dict.fromkeys(
        (
            "test",
            "testing",
            "eval",
            "evaluation",
            "valid",
            "validation",
            "dev",
            "평가",
            "검증",
            "시험",
        ),
        Split.EVAL,
    ),
}


def split_value(key: str) -> int:
    """열쇠(글 해시)를 0 이상의 큰 정수로. 같은 열쇠는 늘 같은 값이다."""
    digest = hashlib.sha256(f"{SPLIT_SEED}:{key}".encode()).hexdigest()
    return int(digest[:SPLIT_HASH_DIGITS], 16)


def is_eval_key(key: str, share: int = DEFAULT_EVAL_SHARE) -> bool:
    """평가셋에 드는 열쇠인지 (share는 평가셋 몫 %)."""
    return split_value(key) % 100 < share


def split_of_key(key: str, share: int = DEFAULT_EVAL_SHARE) -> Split:
    """열쇠의 분할."""
    return Split.EVAL if is_eval_key(key, share) else Split.TRAIN


def fold_of(key: str, folds: int) -> int:
    """학습 쪽 열쇠의 폴드 번호 (0 ~ folds-1). 평가셋을 가른 몫과 겹치지 않는 자리로 나눈다."""
    return (split_value(key) // 100) % folds


def split_from_original(value: object) -> Split | None:
    """원본의 분할 이름을 학습 · 평가로. 모르는 이름이거나 비었으면 None."""
    if value is None:
        return None
    return ORIGINAL_SPLIT_NAMES.get(str(value).strip().lower())
