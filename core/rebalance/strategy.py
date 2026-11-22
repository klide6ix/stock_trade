"""목표 비중 — 순수 함수. 백테스트(`scripts/_check_alloc_long.py`)가 **이 함수를 그대로 import** 한다.

백테스트와 실거래가 다른 코드를 쓰면 검증이 실거래를 대변하지 못한다. 그래서 계산 순서
(자산 순회 · 합산 순서)까지 백테스트 원본과 같게 두었고, 리팩터링 전후 출력이 소수점까지 같은지
`scripts/_test_rebalance.py` 가 확인한다.

입력: 자산 키별 일봉 종가 리스트(**오래된순**, 비중 결정일 종가까지). 출력: `{키: 비중}`, 합 1.

  ivol_trend  역변동성 4자산 + 200일선
      1. 위험자산 k ∈ {K, N, G, B} 의 σ_k = 최근 60거래일 일간 수익률 pstdev × √250
      2. w_k = (1/σ_k) / Σ(1/σ_j)
      3. 종가 < 200일 단순이동평균인 자산은 w_k 를 C 로 옮긴다
      4. 종가가 201개 미만이면 판정 불가 → `InsufficientData` (현금 전량으로 바꾸지 않는다)
  static      K 0.30 · N 0.30 · G 0.20 · B 0.20 (C 미사용)
"""
from __future__ import annotations

import math
import statistics as st
from collections.abc import Mapping, Sequence

from core.rebalance.universe import CASH_KEY, KEYS, RISK_KEYS

IVOL_TREND = "ivol_trend"
STATIC = "static"
STRATEGIES = (IVOL_TREND, STATIC)

VOL_WINDOW = 60
MA_WINDOW = 200
# 백테스트의 `ma(k, i, 200)` 은 `i >= 200` 일 때만 값이 있다 — 종가 201개.
MIN_CLOSES = MA_WINDOW + 1

STATIC_WEIGHTS: dict[str, float] = {"K": .3, "N": .3, "G": .2, "B": .2}


class InsufficientData(ValueError):
    """비중을 판정할 만큼 일봉이 없다. 호출부는 실행을 거부해야 한다(현금 전량으로 바꾸지 않는다)."""


def annual_vol(closes: Sequence[float], window: int = VOL_WINDOW) -> float:
    """최근 `window` 거래일 일간 수익률의 pstdev × √250."""
    if len(closes) < window + 1:
        raise InsufficientData(f"σ 계산에 종가 {window + 1}개 필요 — {len(closes)}개")
    tail = closes[-(window + 1):]
    rets = [tail[j] / tail[j - 1] - 1 for j in range(1, len(tail))]
    return st.pstdev(rets) * math.sqrt(250)


def moving_average(closes: Sequence[float], window: int = MA_WINDOW) -> float:
    if len(closes) < window + 1:
        raise InsufficientData(f"{window}일선에 종가 {window + 1}개 필요 — {len(closes)}개")
    return sum(closes[-window:]) / window


def inverse_vol_weights(closes_by_key: Mapping[str, Sequence[float]],
                        window: int = VOL_WINDOW) -> dict[str, float]:
    """위험자산 역변동성 비중 (C 미포함)."""
    vs = {k: annual_vol(closes_by_key[k], window) for k in RISK_KEYS}
    bad = [k for k, v in vs.items() if not v > 0]
    if bad:
        raise InsufficientData(f"변동성 0 — {bad} (가격이 움직이지 않음: 거래정지·데이터 오류 의심)")
    inv = {k: 1 / v for k, v in vs.items()}
    s = sum(inv.values())
    return {k: x / s for k, x in inv.items()}


def apply_trend_filter(weights: Mapping[str, float], closes_by_key: Mapping[str, Sequence[float]],
                       window: int = MA_WINDOW) -> dict[str, float]:
    """종가 < `window` 일선인 위험자산의 비중을 C 로 옮긴다."""
    w = dict(weights)
    for k in list(w):
        if k == CASH_KEY:
            continue
        if closes_by_key[k][-1] < moving_average(closes_by_key[k], window):
            w[CASH_KEY] = w.get(CASH_KEY, 0) + w.pop(k)
    return w


def target_weights(strategy: str, closes_by_key: Mapping[str, Sequence[float]] | None = None) -> dict[str, float]:
    """전략별 목표 비중. 반환값은 유니버스 전 키(K N G B C)를 담고 합이 1 이다."""
    if strategy == STATIC:
        raw = dict(STATIC_WEIGHTS)
    elif strategy == IVOL_TREND:
        if closes_by_key is None:
            raise InsufficientData("일봉 없음")
        short = {k: len(closes_by_key.get(k) or ()) for k in RISK_KEYS
                 if len(closes_by_key.get(k) or ()) < MIN_CLOSES}
        if short:
            raise InsufficientData(f"종가 {MIN_CLOSES}개 미만 — {short}")
        raw = apply_trend_filter(inverse_vol_weights(closes_by_key), closes_by_key)
    else:
        raise ValueError(f"알 수 없는 전략: {strategy!r} (가능: {', '.join(STRATEGIES)})")
    return {k: raw.get(k, 0.0) for k in KEYS}


def trend_states(closes_by_key: Mapping[str, Sequence[float]]) -> dict[str, tuple[float, float]]:
    """표시용 — 위험자산별 (종가, 200일선). 판정 불가 자산은 빠진다."""
    out = {}
    for k in RISK_KEYS:
        c = closes_by_key.get(k) or ()
        if len(c) >= MIN_CLOSES:
            out[k] = (c[-1], moving_average(c))
    return out


def risk_vols(closes_by_key: Mapping[str, Sequence[float]]) -> dict[str, float]:
    """표시용 — 위험자산별 연율 σ."""
    out = {}
    for k in RISK_KEYS:
        c = closes_by_key.get(k) or ()
        if len(c) >= VOL_WINDOW + 1:
            out[k] = annual_vol(c)
    return out


def align_closes(bars_by_key: Mapping[str, Sequence[dict]], before: str) -> tuple[dict[str, list[float]], list[str]]:
    """자산별 일봉(dict: date · close) → **공통 거래일**만 남긴 종가(오래된순).

    백테스트는 다섯 자산 공통 상장일의 교집합으로 돈다. 실거래도 같게 맞추고, 비중 결정일 이후
    봉(`before` 이상 — 실행일 장중 봉)은 버린다. 장중 봉의 종가는 현재가라 아직 확정이 아니다.

    Args:
        before: YYYYMMDD. 이 날짜 **미만** 의 봉만 쓴다(보통 실행일 = 오늘).

    Returns:
        (키별 종가, 공통 날짜 오래된순).
    """
    by_date = {k: {b["date"]: float(b["close"]) for b in bars if b.get("date") and b["date"] < before}
               for k, bars in bars_by_key.items()}
    common = sorted(set.intersection(*(set(v) for v in by_date.values()))) if by_date else []
    return {k: [by_date[k][d] for d in common] for k in by_date}, common
