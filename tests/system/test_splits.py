"""분할의 바탕 테스트: 해시 나누기(평가셋 몫 · 폴드 · 늘 같음), 원본 분할 이름 읽기."""

from dent.system import splits
from dent.system.splits import Split


def test_split_puts_about_the_share_in_eval_and_is_stable():
    # 준비
    keys = [f"g{index}" for index in range(4_000)]

    # 실행
    fifteen = sum(splits.is_eval_key(key) for key in keys) / len(keys)
    twenty = sum(splits.is_eval_key(key, 20) for key in keys) / len(keys)

    # 확인: 몫만큼 평가에 들고, 몫을 늘리면 앞의 평가 열쇠는 그대로 평가에 남는다
    assert 0.12 < fifteen < 0.18
    assert 0.17 < twenty < 0.23
    assert all(splits.is_eval_key(key, 20) for key in keys if splits.is_eval_key(key, 15))


def test_fold_of_spreads_keys_over_folds():
    # 준비
    keys = [f"g{index}" for index in range(2_000)]

    # 실행
    folds = [splits.fold_of(key, 5) for key in keys]

    # 확인
    assert set(folds) == {0, 1, 2, 3, 4}
    assert min(folds.count(fold) for fold in range(5)) > 300


def test_split_from_original_reads_common_split_names():
    # 실행 · 확인
    assert splits.split_from_original("train") == Split.TRAIN
    assert splits.split_from_original(" Test ") == Split.EVAL
    assert splits.split_from_original("validation") == Split.EVAL
    assert splits.split_from_original("평가") == Split.EVAL
    assert splits.split_from_original("unlabeled") is None
    assert splits.split_from_original(None) is None
