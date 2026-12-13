"""겨울 보유 · 변동성 비례 — KODEX 200 주간 계획과 슬리브 원장 (조회 전용, 2026-12-06 도입).

규칙 (백테스트 `scripts/_check_seasonal_long.py` 도 이 모듈의 함수를 그대로 쓴다)
  - **시즌**: 주문일이 11~4월이면 보유, 5~10월이면 0 (`config.WINTER_SEASON_MONTHS`).
  - **목표 비율** = min(1, 목표 σ ÷ σ). σ = max(20일, 5일) 일간 수익률 모표준편차 × √250.
  - **밴드**: |목표 − 지금| ≤ 10%p 면 매매하지 않는다. 시즌에 처음 들어갈 때(보유 0)와 나올 때는 밴드와
    관계없이 맞춘다.
  - **주 1회**: 주말(금요일 장 마감 뒤 ~ 월요일 08:30 전)에 `plan` 을 실행하고, 그 주 첫 거래일 장 시작
    전에 지정가로 직접 주문한다 → 장전 동시호가 단일가라 시가에 체결된다. 지정가는 전일 종가 매수 +3% ·
    매도 −5% 로 '이 이상 · 이하로는 안 한다' 는 한도일 뿐이다. 그 주에 시즌 경계가 있으면 경계일에 한 번만.

슬리브 (계좌의 다른 보유 · 예수금과 섞이므로 원장으로 몫을 나눈다)
  - 원장 `data/winter.json`: 운용 원금 · 시작일 · 조정(분배금 · 입출금) · 체결 목록 · 지난 계획.
  - 체결은 사람이 기록하지 않는다. `plan` 이 KIS 체결 내역(시작일 이후 · 이 종목)을 모아 원장에 넣는다.
  - KODEX 200 수량 = Σ매수 − Σ매도. **계좌 수량과 다르면 계획을 내지 않는다** — 원장 밖에서 이 종목을
    매매했거나 체결 수집이 빠졌다는 뜻이고, 그 상태의 계획은 틀린 수량을 낸다.
  - 현금 = 원금 + Σ조정 − Σ매수 금액 + Σ매도 금액 − 추정 수수료.

원장 함수는 dict 를 받아 **새 dict** 를 돌려준다(입력은 바꾸지 않는다). 파일 저장은 `save` 하나뿐이다.
KIS 호출은 이 모듈에 없다 — CLI(`scripts/winter.py`)가 조회해서 값으로 넘긴다.
"""
from __future__ import annotations

import copy
import json
import math
import os
import statistics
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Callable

import config

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER_FILE = os.path.join(_BASE_DIR, "data", "winter.json")

TRADING_DAYS = 250
MARKET_CLOSE = (15, 30)
PRE_OPEN_END = (9, 0)


class WinterError(RuntimeError):
    """원장 · 계좌 · 데이터 상태 때문에 계획을 낼 수 없다."""


# ── 규칙 ──────────────────────────────────────────────────────────────────────

def annual_vol(closes: list[float], n: int) -> float | None:
    """마지막 `n` 개 일간 수익률의 모표준편차 × √250. `closes` 는 **오래된순**. 부족하면 None."""
    if n < 2 or len(closes) < n + 1:
        return None
    tail = closes[-(n + 1):]
    rets = [tail[i] / tail[i - 1] - 1 for i in range(1, len(tail))]
    return statistics.pstdev(rets) * math.sqrt(TRADING_DAYS)


def sizing_vol(closes: list[float], windows: tuple[int, ...] = config.WINTER_VOL_WINDOWS) -> float | None:
    """투입 비율용 σ — 창들 중 **큰 쪽**. 20일 σ 는 급변을 늦게 따라와서 5일을 함께 본다."""
    vols = [annual_vol(closes, n) for n in windows]
    if any(v is None for v in vols):
        return None
    return max(vols)


def target_ratio(vol: float, target: float = config.WINTER_TARGET_VOL) -> float:
    """min(1, 목표 σ ÷ σ)."""
    if not vol > 0:
        raise ValueError(f"σ 는 양수여야 한다: {vol}")
    return min(1.0, target / vol)


def in_season(day: date, months: tuple[int, ...] = config.WINTER_SEASON_MONTHS) -> bool:
    return day.month in months


def etf_tick(price: float) -> int:
    """KRX ETF 호가단위 — 2,000원 미만 1원, 이상 5원."""
    return 1 if price < 2000 else 5


def limit_price(prev_close: float, side: str, buffer: float) -> int:
    """전일 종가 ±buffer 안쪽의 유효 호가. 매수는 위 한도를 내림, 매도는 아래 한도를 올림.

    장전 동시호가는 단일가라 시가가 한도 안이면 **시가로** 체결된다 — 한도는 체결가가 아니라 상한 · 하한이다.
    """
    if side == "buy":
        raw = prev_close * (1 + buffer)
        tick = etf_tick(raw)
        return int(math.floor(raw / tick + 1e-9) * tick)
    if side == "sell":
        raw = prev_close * (1 - buffer)
        tick = etf_tick(raw)
        return int(math.ceil(raw / tick - 1e-9) * tick)
    raise ValueError(f"side 는 buy · sell: {side}")


# ── 날짜 ──────────────────────────────────────────────────────────────────────

def next_open_day(after: date, open_day: Callable[[date], bool], limit: int = 30) -> date:
    d = after
    for _ in range(limit):
        d += timedelta(days=1)
        if open_day(d):
            return d
    raise WinterError(f"{after} 이후 {limit}일 안에 거래일이 없다 — 휴장일 달력을 확인하세요")


def order_day_for(now: datetime, open_day: Callable[[date], bool]) -> date:
    """이번 계획으로 주문할 거래일. 오늘이 거래일이고 09:00 전이면 오늘(장전 동시호가), 아니면 다음 거래일."""
    today = now.date()
    if open_day(today) and (now.hour, now.minute) < PRE_OPEN_END:
        return today
    return next_open_day(today, open_day)


def season_boundary(after: date, open_day: Callable[[date], bool],
                    months: tuple[int, ...] = config.WINTER_SEASON_MONTHS) -> tuple[date, bool]:
    """`after` 다음으로 시즌 여부가 바뀌는 첫 거래일과, 그날 시즌인지(True = 진입, False = 청산)."""
    cur = in_season(after, months)
    d = after
    for _ in range(400):
        d += timedelta(days=1)
        if in_season(d, months) != cur and open_day(d):
            return d, not cur
    raise WinterError("1년 안에 시즌 경계가 없다 — WINTER_SEASON_MONTHS 를 확인하세요")


def usable_closes(bars: list[dict], now: datetime) -> tuple[list[float], str]:
    """일봉(아무 순서) → (오래된순 확정 종가, 마지막 종가 날짜). 장 마감 전 오늘 봉은 버린다(종가가 아니다)."""
    bars = sorted(bars, key=lambda b: b["date"])
    today = now.strftime("%Y%m%d")
    if bars and bars[-1]["date"] == today and (now.hour, now.minute) < MARKET_CLOSE:
        bars = bars[:-1]
    closes = [float(b["close"]) for b in bars if float(b.get("close") or 0) > 0]
    if not closes:
        raise WinterError("확정 종가가 없다")
    return closes, bars[-1]["date"]


# ── 계획 ──────────────────────────────────────────────────────────────────────

@dataclass
class Plan:
    order_day: date
    close_date: str
    close: float
    vol_by_window: dict[int, float | None]
    vol: float | None
    season: bool
    target: float           # 목표 비율 (시즌 밖이면 0)
    held: int
    cash: float
    equity: float
    current: float          # 지금 비율 (종가 평가)
    gap: float              # 목표 − 지금
    forced: str             # "" | "진입" | "청산" — 밴드와 관계없이 맞추는 경우
    side: str               # "buy" | "sell" | ""
    qty: int
    limit: int
    amount: float           # 종가 기준 예상 금액
    reserve: float          # 매수 주문이 묶는 돈 = 지정가 × 수량 × (1 + 수수료율)
    reason: str
    warnings: list[str] = field(default_factory=list)


def make_plan(closes: list[float], close_date: str, order_day: date, held: int, cash: float, *,
              target_vol: float = config.WINTER_TARGET_VOL, band: float = config.WINTER_BAND,
              buy_buffer: float = config.WINTER_BUY_BUFFER, sell_buffer: float = config.WINTER_SELL_BUFFER,
              fee_rate: float = config.WINTER_FEE_RATE,
              windows: tuple[int, ...] = config.WINTER_VOL_WINDOWS,
              months: tuple[int, ...] = config.WINTER_SEASON_MONTHS) -> Plan:
    """한 번의 주문 계획. 순수 함수 — 조회는 호출부가 한다.

    매수 수량은 내림이고 **지정가 × 수량 × (1 + 수수료율) ≤ 슬리브 현금** 이다 — 증권사가 주문 때 지정가
    기준으로 돈을 묶기 때문이다. 그래서 목표가 100% 여도 약 97%(매수 한도 +3%)까지만 들어간다.
    매도 수량은 반올림(시즌 밖이면 전량).
    """
    if not closes:
        raise WinterError("일봉이 없다")
    if held < 0:
        raise WinterError(f"보유 수량이 음수다: {held}")
    close = closes[-1]
    by_window = {n: annual_vol(closes, n) for n in windows}
    vol = sizing_vol(closes, windows)
    season = in_season(order_day, months)
    if season and vol is None:
        raise WinterError(f"σ 계산에 일봉이 부족하다 ({len(closes)}개, 필요 {max(windows) + 1}개)")
    tgt = target_ratio(vol, target_vol) if season else 0.0
    equity = held * close + cash
    if not equity > 0:
        raise WinterError(f"슬리브 평가액이 0 이하다 (보유 {held}주 · 현금 {cash:,.0f}원)")
    cur = held * close / equity
    gap = tgt - cur
    forced = "진입" if season and held == 0 and tgt > 0 else ("청산" if not season and held > 0 else "")
    warnings: list[str] = []
    side, qty, lim, reason = "", 0, 0, ""

    if not season and held == 0:
        reason = "쉬는 기간이고 보유가 없습니다 — 할 일 없음"
    elif not forced and abs(gap) <= band:
        reason = f"차이 {abs(gap) * 100:.1f}%p ≤ 밴드 {band * 100:.0f}%p — 그대로 둡니다"
    elif gap > 0:
        lim = limit_price(close, "buy", buy_buffer)
        want = int(math.floor((tgt * equity - held * close) / close + 1e-9))
        afford = int(math.floor(max(0.0, cash) / (lim * (1 + fee_rate)) + 1e-9))
        qty = max(0, min(want, afford))
        if afford < want:
            warnings.append(f"슬리브 현금으로는 지정가 기준 {afford}주까지만 살 수 있어 목표({want}주)보다 적게 삽니다")
        side = "buy" if qty else ""
        reason = (f"{forced} — 밴드와 관계없이 맞춥니다" if forced
                  else f"차이 {gap * 100:.1f}%p > 밴드 {band * 100:.0f}%p")
        if not qty:
            reason += " · 살 수 있는 수량이 0주"
    else:
        lim = limit_price(close, "sell", sell_buffer)
        qty = held if not season else min(held, int((held * close - tgt * equity) / close + 0.5))
        side = "sell" if qty else ""
        reason = (f"{forced} — 쉬는 기간이라 전량 팝니다" if forced
                  else f"차이 {gap * 100:.1f}%p < −밴드 {band * 100:.0f}%p")
        if not qty:
            reason += " · 팔 수량이 0주"

    amount = qty * close
    reserve = qty * lim * (1 + fee_rate) if side == "buy" else 0.0
    return Plan(order_day=order_day, close_date=close_date, close=close, vol_by_window=by_window, vol=vol,
                season=season, target=tgt, held=held, cash=cash, equity=equity, current=cur, gap=gap,
                forced=forced, side=side, qty=qty, limit=lim, amount=amount, reserve=reserve,
                reason=reason, warnings=warnings)


# ── 원장 ──────────────────────────────────────────────────────────────────────

def new_ledger(capital: float, start: date, today: date | None = None,
               code: str = config.WINTER_CODE) -> dict[str, Any]:
    if not capital > 0:
        raise WinterError(f"운용 원금은 양수여야 한다: {capital}")
    return {
        "version": 1,
        "code": code,
        "capital": float(capital),
        "start": start.strftime("%Y%m%d"),
        "created": (today or date.today()).isoformat(),
        "adjustments": [],
        "fills": [],
        "synced": None,
        "last_plan": None,
    }


def load(path: str = LEDGER_FILE) -> dict[str, Any] | None:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    if not isinstance(data, dict) or "capital" not in data or "fills" not in data:
        raise WinterError(f"원장 형식이 아니다: {path}")
    return data


def save(ledger: dict[str, Any], path: str = LEDGER_FILE) -> None:
    """임시 파일 + fsync + `os.replace` — 쓰는 도중 죽어도 이전 파일이 남는다."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".winter.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(ledger, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def sync_window(ledger: dict[str, Any], today: date, days: int = config.WINTER_SYNC_DAYS) -> tuple[str, str]:
    """체결을 다시 받을 구간(YYYYMMDD, 양끝 포함) — 시작일과 최근 `days` 일 중 늦은 쪽부터 오늘까지."""
    lo = max(ledger["start"], (today - timedelta(days=days)).strftime("%Y%m%d"))
    return lo, today.strftime("%Y%m%d")


def merge_fills(ledger: dict[str, Any], fresh: list[dict], window: tuple[str, str]) -> dict[str, Any]:
    """구간 안의 기존 체결을 `fresh` 로 바꾼다(그날 늦게 체결된 수량도 반영). 시작일 이전 체결은 버린다.

    구간 안에 있던 체결이 `fresh` 에 없거나 수량이 줄었으면 **원장을 줄이지 않고** 예외 — 조회 오류일 수
    있고, 체결은 사라지지 않는다.
    """
    lo, hi = window
    fresh = [dict(f) for f in fresh if f["date"] >= ledger["start"] and lo <= f["date"] <= hi]
    by_key = {(f["date"], f["odno"]): f for f in fresh}
    for old in ledger["fills"]:
        if lo <= old["date"] <= hi:
            new = by_key.get((old["date"], old["odno"]))
            if new is None or new["qty"] < old["qty"] or new["side"] != old["side"]:
                raise WinterError(f"원장에 있던 체결({old['date']} 주문 {old['odno']} {old['side']} {old['qty']}주)이 "
                                  f"KIS 조회 결과에 없거나 줄었다 — 원장을 바꾸지 않았습니다. 다시 실행해 보세요")
    kept = [f for f in ledger["fills"] if not (lo <= f["date"] <= hi)]
    out = copy.deepcopy(ledger)
    out["fills"] = sorted(kept + fresh, key=lambda f: (f["date"], f["odno"]))
    out["synced"] = hi
    return out


def position(ledger: dict[str, Any], fee_rate: float = config.WINTER_FEE_RATE) -> tuple[int, float]:
    """(KODEX 200 수량, 슬리브 현금)."""
    qty = 0
    cash = float(ledger["capital"]) + sum(float(a["amount"]) for a in ledger["adjustments"])
    for f in ledger["fills"]:
        if f["side"] == "buy":
            qty += int(f["qty"])
            cash -= float(f["amount"]) * (1 + fee_rate)
        elif f["side"] == "sell":
            qty -= int(f["qty"])
            cash += float(f["amount"]) * (1 - fee_rate)
        else:
            raise WinterError(f"알 수 없는 매매구분: {f}")
    return qty, cash


def invested(ledger: dict[str, Any]) -> float:
    """총 투입 = 원금 + 입출금 조정. 분배금 조정은 수익이라 넣지 않는다."""
    return float(ledger["capital"]) + sum(float(a["amount"]) for a in ledger["adjustments"]
                                          if a.get("kind") != "dividend")


def add_adjustment(ledger: dict[str, Any], amount: float, reason: str, kind: str, today: date) -> dict[str, Any]:
    """슬리브 현금 조정. kind: "dividend"(분배금 — 수익) · "deposit"(입금 · 음수면 출금) · "fix"(수수료 차이 등)."""
    if kind not in ("dividend", "deposit", "fix"):
        raise WinterError(f"조정 종류는 dividend · deposit · fix: {kind}")
    if amount == 0:
        raise WinterError("조정 금액이 0 이다")
    if kind == "dividend" and amount < 0:
        raise WinterError("분배금은 양수다")
    out = copy.deepcopy(ledger)
    out["adjustments"].append({"date": today.isoformat(), "amount": float(amount), "kind": kind, "reason": reason})
    return out


def record_plan(ledger: dict[str, Any], plan: Plan, today: date) -> dict[str, Any]:
    out = copy.deepcopy(ledger)
    out["last_plan"] = {
        "made": today.isoformat(),
        "order_day": plan.order_day.strftime("%Y%m%d"),
        "side": plan.side,
        "qty": plan.qty,
        "limit": plan.limit,
        "target": round(plan.target, 4),
    }
    return out


def last_plan_result(ledger: dict[str, Any], today: date) -> str | None:
    """지난 계획의 주문일이 지났으면 체결 결과 한 줄. 매매 없던 계획 · 아직 주문일 전이면 None."""
    lp = ledger.get("last_plan")
    if not lp or not lp.get("side") or not lp.get("qty"):
        return None
    if lp["order_day"] > today.strftime("%Y%m%d"):
        return None
    got = sum(f["qty"] for f in ledger["fills"] if f["date"] == lp["order_day"] and f["side"] == lp["side"])
    act = "매수" if lp["side"] == "buy" else "매도"
    d = f"{lp['order_day'][:4]}-{lp['order_day'][4:6]}-{lp['order_day'][6:]}"
    if got >= lp["qty"]:
        return f"지난 계획 {d} {act} {lp['qty']}주 → 체결 {got}주 ✓"
    return (f"지난 계획 {d} {act} {lp['qty']}주 → 체결 {got}주"
            f"{' (미체결 — 시가가 지정가 밖이었거나 주문이 들어가지 않았습니다)' if got == 0 else ' (일부 체결)'}")
