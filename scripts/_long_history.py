"""장기(2008~) 검증 공용 모듈 — 일봉 로더 · 방향 판정 일봉 재현 · 성과 지표.

`_bar_cache.load_daily` 는 2026-03-10 이후만 다룬다(지금까지의 검증 표본). 여기서는 KIS 가
내주는 가장 오래된 날(2008-01)부터 받는다 — `get_daily_ohlcv_range` 를 100행씩 거슬러 받으면
2008-01-02 까지 온다(2026-11-22 실측, KODEX 200 4,657일).

**캐시한다** (`data/.long_history/{code}.json`). 종목 40여 개 × 18년이면 받는 데 몇 분이
걸리기 때문이다. 시세는 수정주가라 분배락이 생기면 과거 값이 다시 계산되므로, 캐시는
'받은 날 기준의 한 벌' 로만 쓰고 다른 날 받은 값과 섞지 않는다. 새로 받으려면 `--refresh`.
기본 끝 날짜 `END` 는 README 에 기록한 수치를 재현하는 날짜다.
"""
from __future__ import annotations

import json
import math
import statistics as st
import sys
from pathlib import Path

from core.market_direction import (
    MA_LONG,
    MA_SHORT,
    MOMENTUM_DAYS,
    NORM_GAP_MULT,
    NORM_MA_TREND_MULT,
    NORM_MOMENTUM_MULT,
    NORM_PREV_DAY_MULT,
    W_GAP,
    W_MA_TREND,
    W_MOMENTUM_3D,
    W_PREV_DAY_REVERSION,
    _clip,
    _norm,
    realized_vol,
)

START = "20080101"
END = "20261120"
CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / ".long_history"

INDEX_CODE = "069500"     # KODEX 200
INVERSE_CODE = "114800"   # KODEX 인버스

REFRESH = "--refresh" in sys.argv


def load(code: str) -> list[dict]:
    """`START`~`END` 일봉. **오래된순** (`get_daily_ohlcv*` 와 반대) — 장기 루프가 앞에서부터 돈다."""
    path = CACHE_DIR / f"{code}.json"
    if path.exists() and not REFRESH:
        return json.loads(path.read_text())
    from core.kis_api import get_daily_ohlcv_range
    bars = sorted(get_daily_ohlcv_range(code, START, END), key=lambda b: b["date"])
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(bars))
    return bars


def etf_tick(price: float) -> int:
    """KRX ETF 호가단위 — 2,000원 미만 1원, 이상 5원."""
    return 1 if price < 2000 else 5


def stock_tick(price: float) -> int:
    """KRX 주식 호가단위 (2023 개편 기준). 과거 구간에도 이 표를 근사로 쓴다."""
    for limit, tick in ((2000, 1), (5000, 5), (20000, 10), (50000, 50), (200000, 100), (500000, 500)):
        if price < limit:
            return tick
    return 1000


def score_at_open(closes: list[float], open_price: float,
                  parts: tuple[str, ...] = ("gap", "rev", "ma", "mom")) -> float | None:
    """운영 `judge_direction` 의 일봉 재현 — 갭은 그날 **시가**로 계산한다.

    `scripts/_simulate_recent.judge_at_open` 과 같은 식이다(가중치·정규화 배수 모두 운영 상수).
    `parts` 로 신호 일부만 켤 수 있다 — 갭 단독 / 갭 제외 비교용.

    Args:
        closes: 그날 **이전** 확정 종가, 최신순 (index 0 = 전일 종가).
        open_price: 그날 시가.
    """
    c = closes
    if len(c) < MA_LONG + 1:
        return None
    vol = realized_vol(c)
    total = wsum = 0.0

    def add(score: float, weight: float) -> None:
        nonlocal total, wsum
        wsum += score * weight
        total += weight

    if "gap" in parts:
        add(_norm((open_price - c[0]) / c[0] * 100, NORM_GAP_MULT * vol), W_GAP)
    if "rev" in parts:
        add(-_norm((c[0] - c[1]) / c[1] * 100, NORM_PREV_DAY_MULT * vol), W_PREV_DAY_REVERSION)
    if "ma" in parts:
        ma_s, ma_l = sum(c[:MA_SHORT]) / MA_SHORT, sum(c[:MA_LONG]) / MA_LONG
        add(_norm((ma_s - ma_l) / ma_l * 100, NORM_MA_TREND_MULT * vol), W_MA_TREND)
    if "mom" in parts:
        add(_norm((c[0] - c[MOMENTUM_DAYS]) / c[MOMENTUM_DAYS] * 100, NORM_MOMENTUM_MULT * vol),
            W_MOMENTUM_3D)
    return _clip(wsum / total) if total else None


def stats(rets: list[float], per_year: int = 250) -> dict:
    """거래(또는 일)별 수익률 → 평균 · t · 적중 · 복리 · CAGR · Sharpe · MDD."""
    n = len(rets)
    if n < 2:
        return {}
    m, s = st.mean(rets), st.pstdev(rets)
    eq = peak = 1.0
    mdd = 0.0
    for r in rets:
        eq *= 1 + r
        peak = max(peak, eq)
        mdd = min(mdd, eq / peak - 1)
    years = n / per_year
    return dict(n=n, mean=m, sd=s, t=m / (s / math.sqrt(n)) if s else 0.0, total=eq - 1,
                cagr=eq ** (1 / years) - 1 if eq > 0 else -1.0,
                sharpe=m / s * math.sqrt(per_year) if s else 0.0, mdd=mdd,
                hit=sum(r > 0 for r in rets) / n)


def fmt(d: dict) -> str:
    if not d:
        return "-"
    return (f"n={d['n']:5d} 평균 {d['mean'] * 100:+.3f}% t={d['t']:+.2f} 적중 {d['hit']:.0%} "
            f"CAGR {d['cagr'] * 100:+6.1f}% Sharpe {d['sharpe']:+.2f} MDD {d['mdd'] * 100:6.1f}%")


def corr(x: list[float], y: list[float]) -> float:
    mx, my, sx, sy = st.mean(x), st.mean(y), st.pstdev(x), st.pstdev(y)
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / len(x) / sx / sy
