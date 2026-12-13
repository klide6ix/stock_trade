"""겨울 보유 · 변동성 비례 — 18년 검증 (`core/winter.py` 의 운영 함수를 그대로 돌린다).

    PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m scripts._check_seasonal_long [--extend]

시뮬레이션은 도구가 내는 주문을 사람이 그대로 냈다고 본다.
  - **주문일**: 매주 첫 거래일. 그 주에 시즌 경계(11월 · 5월 첫 거래일)가 있으면 그날 한 번만.
  - **계획**: 주문일 전날까지의 종가로 `make_plan` (σ · 목표 비율 · 밴드 · 정수 주 · 지정가).
  - **체결**: 주문일 **시가**. 매수는 시가 ≤ 지정가(전일 종가 +3%), 매도는 시가 ≥ 지정가(−5%)일 때만
    (장전 동시호가 단일가). 매수 수량은 지정가 기준으로 현금 안에서만 — 목표 100% 면 ~97% 까지.
    미체결이면 다음 주문일에 다시 계산한다.
  - 자금 400만원 · 비용 거래대금 × 0.1%(실제 수수료 약 0.015% · ETF 거래세 면제보다 보수적) · 세금 제외.
  - 현금 수익: KODEX 단기채권(153130, 2012-02-22~), 그 전 연 3%. `겨울 대기 현금 0%` 행은 시즌 중
    남는 현금을 예수금(이자 0)으로 둔 경우 — 장전 매수 주문에는 예수금이 있어야 하므로 이쪽이 실제에 가깝다.

비교 행(매수보유 · 11~4월 100% · 5~10월)도 같은 시뮬레이터로 돌린다(목표 σ 를 크게 잡아 비율 1).

데이터는 `_long_history` 캐시(2008-01-02 ~ `END`). `--extend` 는 캐시 끝 150일 전부터 오늘까지 새로 받아
겹치는 구간 종가가 모두 같을 때만 이어 붙인다 — 분배락으로 수정주가가 다시 계산됐으면 멈춘다
(그때는 `--refresh` 로 전체를 다시 받는다).
"""
from __future__ import annotations

import math
import statistics as st
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import config
from core import winter as W
from scripts._long_history import load

CAPITAL = 4_000_000
COST = 0.001
CASH_RATE = 0.03
EXTEND = "--extend" in sys.argv
ALL_MONTHS = tuple(range(1, 13))
SUMMER = (5, 6, 7, 8, 9, 10)
FULL = 10.0   # 목표 σ 를 이만큼 크게 → 비율 1 (비교 행)


def _d(s: str) -> date:
    return date(int(s[:4]), int(s[4:6]), int(s[6:]))


def extend(code: str, bars: list[dict]) -> list[dict]:
    from core.kis_api import get_daily_ohlcv_range
    lo = (_d(bars[-1]["date"]) - timedelta(days=150)).strftime("%Y%m%d")
    fresh = sorted(get_daily_ohlcv_range(code, lo), key=lambda b: b["date"])
    old = {b["date"]: b["close"] for b in bars}
    overlap = [b for b in fresh if b["date"] in old]
    bad = [b["date"] for b in overlap if abs(b["close"] - old[b["date"]]) > 1e-9]
    if not overlap or bad:
        raise SystemExit(f"{code}: 캐시와 새 일봉이 겹치는 구간에서 다르다 {bad[:3]} — 수정주가가 다시 계산됐다. "
                         f"--refresh 로 전체를 다시 받으세요")
    return bars + [b for b in fresh if b["date"] > bars[-1]["date"]]


def _week(s: str) -> tuple[int, int]:
    return _d(s).isocalendar()[:2]


def order_days(dates: list[str], months: tuple[int, ...]) -> set[int]:
    """주문일 인덱스 — 주 첫 거래일, 단 시즌 경계가 있는 주는 경계일 하나만 (`scripts/winter.py` 와 같은 규칙)."""
    boundary = {j for j in range(1, len(dates))
                if W.in_season(_d(dates[j]), months) != W.in_season(_d(dates[j - 1]), months)}
    weeks_with_boundary = {_week(dates[j]) for j in boundary}
    out = set(boundary)
    for j in range(1, len(dates)):
        if _week(dates[j]) != _week(dates[j - 1]) and _week(dates[j]) not in weeks_with_boundary:
            out.add(j)
    return out


@dataclass
class Result:
    equity: list[float]        # 날마다 종가 평가 (인덱스 = 일봉 인덱스, 0 은 시작 전)
    exposure: list[float]
    trades: int
    missed: int
    turnover: float            # Σ 거래대금 / 평가액


def simulate(dates, opens, closes, cash_ret, *, months, target_vol, band=config.WINTER_BAND,
             buy_buffer=config.WINTER_BUY_BUFFER, idle_zero=False, first=1) -> Result:
    days = order_days(dates, months)
    need = max(config.WINTER_VOL_WINDOWS) + 1
    cash, held = float(CAPITAL), 0
    equity, expo = [float(CAPITAL)] * len(dates), [0.0] * len(dates)
    trades = missed = 0
    turnover = 0.0
    for j in range(first, len(dates)):
        if j in days and j >= need:
            p = W.make_plan(closes[:j], dates[j - 1], _d(dates[j]), held, cash, target_vol=target_vol,
                            band=band, buy_buffer=buy_buffer, fee_rate=COST, months=months)
            o = opens[j]
            if p.side == "buy" and o <= p.limit:
                cash -= p.qty * o * (1 + COST)
                held += p.qty
                trades += 1
                turnover += p.qty * o / (held * o + cash)
            elif p.side == "sell" and o >= p.limit:
                cash += p.qty * o * (1 - COST)
                held -= p.qty
                trades += 1
                turnover += p.qty * o / (held * o + cash)
            elif p.side:
                missed += 1
        r = cash_ret[j]
        if idle_zero and W.in_season(_d(dates[j]), months) and months != ALL_MONTHS:
            r = 0.0
        cash *= 1 + r
        equity[j] = held * closes[j] + cash
        expo[j] = held * closes[j] / equity[j]
    return Result(equity, expo, trades, missed, turnover)


def metrics(res: Result, lo: int, hi: int, years: float) -> dict:
    eq = res.equity[lo:hi + 1]
    rets = [eq[k] / eq[k - 1] - 1 for k in range(1, len(eq))]
    peak, peak_at, mdd, span = eq[0], 0, 0.0, (0, 0)
    for k, v in enumerate(eq):
        if v > peak:
            peak, peak_at = v, k
        if v / peak - 1 < mdd:
            mdd, span = v / peak - 1, (lo + peak_at, lo + k)
    return dict(cagr=(eq[-1] / eq[0]) ** (W.TRADING_DAYS / len(rets)) - 1,
                sharpe=st.mean(rets) / st.pstdev(rets) * math.sqrt(W.TRADING_DAYS), mdd=mdd, mdd_span=span,
                expo=st.mean(res.exposure[lo + 1:hi + 1]), trades=res.trades / years,
                turn=res.turnover / years, missed=res.missed)


def main() -> None:
    kb, cb = load(config.WINTER_CODE), load("153130")
    if EXTEND:
        kb, cb = extend(config.WINTER_CODE, kb), extend("153130", cb)
    dates = [b["date"] for b in kb]
    opens = [float(b["open"]) for b in kb]
    closes = [float(b["close"]) for b in kb]
    cmap = {b["date"]: float(b["close"]) for b in cb}
    daily_cash = (1 + CASH_RATE) ** (1 / W.TRADING_DAYS) - 1
    cash_ret = [0.0] + [cmap[dates[j]] / cmap[dates[j - 1]] - 1 if dates[j] in cmap and dates[j - 1] in cmap
                        else daily_cash for j in range(1, len(dates))]

    lo = next(j for j, d in enumerate(dates) if d >= "20080201") - 1
    split = next(j for j, d in enumerate(dates) if d >= "20170101") - 1
    hi = len(dates) - 1
    yrs = (hi - lo) / W.TRADING_DAYS
    print(f"KODEX 200 {dates[lo + 1]} ~ {dates[hi]} ({hi - lo}거래일 · {yrs:.1f}년) · 자금 {CAPITAL:,}원 · "
          f"비용 {COST:.1%} · 세금 제외")

    rows = [
        ("매수보유", dict(months=ALL_MONTHS, target_vol=FULL)),
        ("11~4월만 100%", dict(months=config.WINTER_SEASON_MONTHS, target_vol=FULL)),
        ("(대조) 5~10월만 100%", dict(months=SUMMER, target_vol=FULL)),
        ("11~4월 + σ 15%", dict(months=config.WINTER_SEASON_MONTHS, target_vol=0.15)),
        ("11~4월 + σ 20%  ← 운영", dict(months=config.WINTER_SEASON_MONTHS, target_vol=0.20)),
        ("11~4월 + σ 25%", dict(months=config.WINTER_SEASON_MONTHS, target_vol=0.25)),
        ("σ 20% · 겨울 대기 현금 0%", dict(months=config.WINTER_SEASON_MONTHS, target_vol=0.20, idle_zero=True)),
        ("σ 20% · 매수 한도 +5%", dict(months=config.WINTER_SEASON_MONTHS, target_vol=0.20, buy_buffer=0.05)),
        ("σ 20% · 밴드 0 (매주 맞춤)", dict(months=config.WINTER_SEASON_MONTHS, target_vol=0.20, band=0.0)),
    ]
    print(f"\n{'':32s}{'CAGR':>7s}{'Sharpe':>7s}{'MDD':>8s}{'평균비율':>8s}{'매매/년':>7s}{'회전/년':>7s}{'미체결':>6s}"
          f"  {'08~16 CAGR/MDD':>16s}  {'17~ CAGR/MDD':>16s}")
    results = {}
    for name, kw in rows:
        res = simulate(dates, opens, closes, cash_ret, first=lo + 1, **kw)
        results[name] = res
        a, p1, p2 = metrics(res, lo, hi, yrs), metrics(res, lo, split, yrs), metrics(res, split, hi, yrs)
        print(f"  {name:30s}{a['cagr'] * 100:+6.1f}%{a['sharpe']:7.2f}{a['mdd'] * 100:+7.1f}%{a['expo'] * 100:7.0f}%"
              f"{a['trades']:7.1f}{a['turn']:7.1f}{a['missed']:6d}"
              f"  {p1['cagr'] * 100:+6.1f}% / {p1['mdd'] * 100:+5.1f}%  {p2['cagr'] * 100:+6.1f}% / {p2['mdd'] * 100:+5.1f}%")

    for name in ("11~4월만 100%", "11~4월 + σ 20%  ← 운영"):
        a, b = metrics(results[name], lo, hi, yrs)["mdd_span"]
        print(f"  MDD 구간 {name.split('←')[0].strip()}: {dates[a]} 고점 → {dates[b]} 저점")

    # 겨울(11~4월)별 — 100% 보유 vs σ 20%
    print("\n겨울별 수익 (11월 첫 거래일 전 종가 → 4월 마지막 거래일 종가)")
    full, vt = results["11~4월만 100%"], results["11~4월 + σ 20%  ← 운영"]
    starts = [j for j in range(lo + 1, hi + 1) if dates[j][4:6] == "11" and dates[j - 1][4:6] == "10"]
    for s in starts:
        e = next((j for j in range(s, hi + 1) if dates[j][4:6] == "05"), hi + 1) - 1
        tag = "" if e < hi else " (진행 중)"
        print(f"  {dates[s][:4]}/{int(dates[s][:4]) + 1 - 2000:02d}{tag:8s} 100% {(full.equity[e] / full.equity[s - 1] - 1) * 100:+6.1f}%"
              f"   σ20% {(vt.equity[e] / vt.equity[s - 1] - 1) * 100:+6.1f}%  (평균 비율 "
              f"{st.mean(vt.exposure[s:e + 1]) * 100:3.0f}%)")


if __name__ == "__main__":
    main()
