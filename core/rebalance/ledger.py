"""슬리브 원장 `data/rebalance.json` — 계좌의 다른 보유와 섞이지 않는 리밸런싱 전용 장부.

  - **원자적 저장**: 임시 파일 + fsync + `os.replace` (`core/settings.py::save_settings` 와 같은 방식).
    쓰는 도중 죽어도 이전 파일이 그대로 남는다
  - **intent write-ahead**: 주문 직전 종목 · 방향 · 수량 · 주문 전 계좌 잔고 수량을 먼저 쓰고,
    체결 확정과 **같은 쓰기**에서 지운다. 주문 후 기록 전에 죽으면 다음 실행이 잔고 증감으로 정산한다
    (`core/short_term.py` 의 `entry_intent` · `resolve_entry_intent` 패턴)
  - **계좌 대조**: 유니버스 종목의 계좌 수량이 원장과 다르면 중단하고 차이를 보고한다. v1 은 자동
    보정하지 않는다 — 사용자가 같은 종목을 수동 매매했을 수 있다
  - **같은 달 중복 금지**: `last_rebalance_month` 가 이번 달이고 `last_status == "complete"` 면 거부.
    미완료면 재실행을 허용한다 — 계획은 언제나 현재 잔고에서 다시 계산되므로 재실행이 곧 이어서 하기다

함수는 원장 dict 를 받아 **새 dict** 를 돌려준다(입력은 바꾸지 않는다). 저장은 `save` 하나뿐이다.
"""
from __future__ import annotations

import contextlib
import copy
import json
import os
import tempfile
from datetime import date, datetime
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

from core.rebalance.universe import UNIVERSE, key_of_trade_code, trade_codes

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LEDGER_FILE = os.path.join(_BASE_DIR, "data", "rebalance.json")
LOCK_FILE = os.path.join(_BASE_DIR, "data", ".rebalance.lock")

STATUS_COMPLETE = "complete"
STATUS_INCOMPLETE = "incomplete"


class LedgerError(RuntimeError):
    """원장 상태 때문에 진행할 수 없다(대조 불일치 · 중복 실행 · 미정산 intent 등)."""


# ── 파일 ──────────────────────────────────────────────────────────────────────

def new_ledger(capital: float, strategy: str, today: date | None = None) -> dict[str, Any]:
    if not capital > 0:
        raise ValueError(f"운용 자금은 양수여야 한다: {capital}")
    return {
        "strategy": strategy,
        "capital_base": float(capital),
        "cash": float(capital),
        "positions": {},
        "intent": None,
        "last_rebalance_month": None,
        "last_status": None,
        "created": (today or date.today()).isoformat(),
        "deposits": [],
        "dividends": [],
        "history": [],
    }


def load(path: str = LEDGER_FILE) -> dict[str, Any] | None:
    """원장. 파일이 없으면 None. **깨진 파일은 예외** — 빈 원장으로 대신하면 그 상태로 저장돼 덮인다."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    if not isinstance(data, dict) or not isinstance(data.get("positions"), dict):
        raise LedgerError(f"원장 형식 오류: {path}")
    return data


def save(ledger: dict[str, Any], path: str = LEDGER_FILE) -> None:
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".rebalance.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(ledger, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


@contextlib.contextmanager
def run_lock(path: str | None = None):
    """동시 실행 잠금. 이미 잡혀 있으면 기다리지 않고 `LedgerError`."""
    path = path or LOCK_FILE
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    f = open(path, "a+")
    try:
        if fcntl is not None:
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise LedgerError("다른 리밸런싱 실행이 진행 중이다 (data/.rebalance.lock)") from None
        yield
    finally:
        if fcntl is not None:
            with contextlib.suppress(OSError):
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
        f.close()


# ── 보유 · 현금 ───────────────────────────────────────────────────────────────

def positions_qty(ledger: dict[str, Any]) -> dict[str, int]:
    return {code: int(p.get("qty") or 0) for code, p in ledger["positions"].items() if int(p.get("qty") or 0) > 0}


def apply_fill(ledger: dict[str, Any], code: str, side: str, qty: int, amount: float) -> dict[str, Any]:
    """체결 반영. amount 는 현금흐름 크기(매수 = 체결금액 + 제비용, 매도 = 체결금액 − 제비용)."""
    if qty <= 0:
        return ledger
    out = copy.deepcopy(ledger)
    pos = out["positions"].get(code) or {"qty": 0, "avg_cost": 0.0}
    old_qty, old_avg = int(pos.get("qty") or 0), float(pos.get("avg_cost") or 0.0)
    if side == "buy":
        new_qty = old_qty + qty
        pos = {"qty": new_qty, "avg_cost": round((old_qty * old_avg + amount) / new_qty, 4)}
        out["cash"] = round(float(out["cash"]) - amount, 2)
    elif side == "sell":
        if qty > old_qty:
            raise LedgerError(f"{code} 원장 보유 {old_qty}주보다 많이 팔렸다: {qty}주")
        new_qty = old_qty - qty
        pos = {"qty": new_qty, "avg_cost": old_avg}
        out["cash"] = round(float(out["cash"]) + amount, 2)
    else:
        raise ValueError(side)
    if pos["qty"] > 0:
        out["positions"][code] = pos
    else:
        out["positions"].pop(code, None)
    return out


# ── 입금 · 수익률 ─────────────────────────────────────────────────────────────
#
# 입금이 섞이면 '평가액 ÷ 시작 자금' 은 수익률이 아니다(입금액이 수익처럼 보인다). 입금마다 **직전
# 평가액**을 남겨 두고 구간별 수익률을 곱하는 시간가중 수익률(TWR)로 운용 성과를 잰다 — 언제 얼마를
# 넣었는지와 무관하게 전략 자체의 성과다. 실제 손익(원)은 평가액 − 총 투입액으로 따로 본다.

def deposits(ledger: dict[str, Any]) -> list[dict]:
    """입금 이력 (init 이전 버전 원장에는 키가 없다)."""
    return list(ledger.get("deposits") or [])


def total_contributed(ledger: dict[str, Any]) -> float:
    """총 투입액 = 시작 자금 + Σ 입금."""
    return float(ledger["capital_base"]) + sum(float(d["amount"]) for d in deposits(ledger))


def deposit(ledger: dict[str, Any], amount: float, equity_before: float,
            now: datetime | None = None) -> dict[str, Any]:
    """슬리브에 현금 입금. `equity_before` 는 입금 **직전** 슬리브 평가액(TWR 구간 경계)."""
    if not amount > 0:
        raise ValueError(f"입금액은 양수여야 한다: {amount}")
    if not equity_before > 0:
        raise ValueError(f"입금 직전 평가액이 0 이하: {equity_before}")
    now = now or datetime.now()
    out = copy.deepcopy(ledger)
    out["cash"] = round(float(out["cash"]) + float(amount), 2)
    out.setdefault("deposits", []).append({
        "date": now.date().isoformat(),
        "at": now.isoformat(timespec="seconds"),
        "amount": float(amount),
        "equity_before": round(float(equity_before), 2),
    })
    return out


def time_weighted_return(ledger: dict[str, Any], equity_now: float) -> float:
    """시작부터 지금까지 TWR. 구간 = 시작(또는 직전 입금 직후) → 다음 입금 직전(또는 지금)."""
    growth, base = 1.0, float(ledger["capital_base"])
    for d in deposits(ledger):
        growth *= float(d["equity_before"]) / base
        base = float(d["equity_before"]) + float(d["amount"])
    return growth * (equity_now / base) - 1


# ── 분배금 ────────────────────────────────────────────────────────────────────
#
# ETF 분배금은 계좌 현금으로 들어오고 슬리브 원장은 모른다. 기록하지 않으면 재투자되지 않아 복리가 샌다
# (2023-11~2026-11 분배금 효과: 국고채10년 연 3.36% · 단기채권 1.14% · KODEX 200 1.80%). 백테스트는
# 수정주가라 세전 즉시 재투자를 가정한다 — 실제는 세후 실수령액을 다음 리밸런싱에 함께 넣는다.
# 입금(`deposit`)과 달리 **총 투입액에 넣지 않는다** — 그래서 평가액이 늘어난 만큼 수익으로 잡히고,
# 시간가중 수익률도 구간을 나누지 않는다(분배락으로 깎인 평가액을 되돌리는 것이다).

DUPLICATE_DIVIDEND_DAYS = 60


def dividends(ledger: dict[str, Any]) -> list[dict]:
    return list(ledger.get("dividends") or [])


def dividends_total(ledger: dict[str, Any]) -> float:
    return sum(float(d["amount"]) for d in dividends(ledger))


def duplicate_dividend(ledger: dict[str, Any], amount: float, code: str | None,
                       now: datetime | None = None, days: int = DUPLICATE_DIVIDEND_DAYS) -> dict | None:
    """같은 종목 · 같은 금액이 `days` 일 안에 이미 기록돼 있으면 그 기록 (중복 입력 의심)."""
    now = now or datetime.now()
    for d in reversed(dividends(ledger)):
        try:
            at = datetime.fromisoformat(str(d.get("at")))
        except (TypeError, ValueError):
            continue
        if (now - at).days < days and float(d["amount"]) == float(amount) and (d.get("code") or None) == (code or None):
            return d
    return None


def record_dividend(ledger: dict[str, Any], amount: float, code: str | None = None,
                    now: datetime | None = None) -> dict[str, Any]:
    """분배금(세후 실수령액)을 슬리브 현금에 더한다. `code` 는 분배한 종목(선택)."""
    if not amount > 0:
        raise ValueError(f"분배금은 양수여야 한다: {amount}")
    if code is not None and code not in trade_codes():
        raise ValueError(f"유니버스 밖 종목: {code}")
    now = now or datetime.now()
    out = copy.deepcopy(ledger)
    out["cash"] = round(float(out["cash"]) + float(amount), 2)
    out.setdefault("dividends", []).append({
        "date": now.date().isoformat(), "at": now.isoformat(timespec="seconds"),
        "amount": float(amount), "code": code,
    })
    return out


def last_run_date(ledger: dict[str, Any]) -> str:
    """마지막 실행일(이력이 없으면 원장 생성일) — 분배금 누락 확인 기준."""
    hist = ledger.get("history") or []
    return hist[-1].get("date", "") if hist else str(ledger.get("created") or "")


def run_gap(ledger: dict[str, Any], today: date) -> tuple[date, int] | None:
    """(지난 실행일, 오늘까지 달력 일수). 실행 이력이 없거나 **같은 달**이면 None.

    같은 달이면 미완료를 이어서 하는 재실행이다(완료면 `run_block_reason` 이 막는다) — 간격을 따질 대상이 아니다.
    """
    hist = ledger.get("history") or []
    if not hist:
        return None
    try:
        last = date.fromisoformat(str(hist[-1].get("date")))
    except (TypeError, ValueError):
        return None
    if month_of(last) == month_of(today):
        return None
    return last, (today - last).days


def dividends_since(ledger: dict[str, Any], since: str) -> list[dict]:
    return [d for d in dividends(ledger) if str(d.get("date", "")) >= since]


# ── intent (write-ahead) ──────────────────────────────────────────────────────

def with_intent(ledger: dict[str, Any], *, code: str, side: str, qty: int, price: float,
                baseline_qty: int, now: datetime | None = None) -> dict[str, Any]:
    """주문 직전에 저장할 의도. `baseline_qty` 는 **계좌** 잔고 수량(주문 전)."""
    out = copy.deepcopy(ledger)
    out["intent"] = {"code": code, "side": side, "qty": int(qty), "price": float(price),
                     "baseline_qty": int(baseline_qty), "order_no": "",
                     "at": (now or datetime.now()).isoformat(timespec="seconds")}
    return out


def with_intent_order_no(ledger: dict[str, Any], order_no: str) -> dict[str, Any]:
    out = copy.deepcopy(ledger)
    if out.get("intent"):
        out["intent"]["order_no"] = str(order_no or "")
    return out


def drop_intent(ledger: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(ledger)
    out["intent"] = None
    return out


def resolve_intent(ledger: dict[str, Any], holdings: dict[str, dict], ttl_sec: float,
                   fee_rate: float = 0.0, now: datetime | None = None) -> tuple[dict[str, Any], str]:
    """남은 intent 를 계좌 잔고로 정산한다.

    주문 전 계좌 수량(baseline) 대비 지금 잔고의 증감이 그 주문의 체결분이다. 단가는 주문 당시
    단가로 근사하고 추정 수수료를 반영한다 — 체결 조회로 정확히 정산할 수 있으면 executor 가 먼저
    그렇게 한다(`order_no` 가 있을 때).

    Returns:
        (새 원장, 상태). 상태:
          "none"     intent 없음
          "adopted"  잔고가 의도 방향으로 움직였다 → 증감분을 원장에 반영하고 intent 정리
          "waiting"  아직 안 움직였다 — TTL 전이면 실행을 막는다(늦은 체결이 올 수 있다)
          "expired"  TTL 이 지나도록 안 움직였다 → 미체결로 보고 intent 정리
    """
    intent = ledger.get("intent")
    if not intent:
        return ledger, "none"
    now = now or datetime.now()
    code, side = intent["code"], intent["side"]
    held = int((holdings.get(code) or {}).get("qty") or 0)
    delta = held - int(intent.get("baseline_qty") or 0)
    price = float(intent.get("price") or 0)
    filled = delta if side == "buy" else -delta
    if filled > 0:
        filled = min(filled, int(intent.get("qty") or filled))
        gross = filled * price
        amount = gross * (1 + fee_rate) if side == "buy" else gross * (1 - fee_rate)
        return drop_intent(apply_fill(ledger, code, side, filled, amount)), "adopted"
    try:
        at = datetime.fromisoformat(str(intent.get("at")))
    except (TypeError, ValueError):
        at = now
    if (now - at).total_seconds() >= ttl_sec:
        return drop_intent(ledger), "expired"
    return ledger, "waiting"


# ── 대조 · 실행 가능 여부 ─────────────────────────────────────────────────────

def reconcile(ledger: dict[str, Any], holdings: dict[str, dict]) -> list[str]:
    """유니버스 종목의 계좌 수량 vs 원장 수량. 차이가 있으면 사람이 읽을 문장 목록(없으면 [])."""
    mine = positions_qty(ledger)
    diffs = []
    for code in sorted(trade_codes()):
        acct = int((holdings.get(code) or {}).get("qty") or 0)
        book = mine.get(code, 0)
        if acct != book:
            key = key_of_trade_code(code)
            name = UNIVERSE[key].name if key else code
            diffs.append(f"{name}({code}) 계좌 {acct}주 ≠ 원장 {book}주 (차이 {acct - book:+d})")
    return diffs


def outside_holdings(holdings: dict[str, dict]) -> list[str]:
    """init 전용 — 슬리브가 없는데 계좌에 이미 유니버스 종목이 있으면 그 목록(평단 혼입 차단)."""
    return [f"{h.get('name', code)}({code}) {int(h.get('qty') or 0)}주"
            for code, h in sorted(holdings.items())
            if code in trade_codes() and int(h.get("qty") or 0) > 0]


def month_of(day: date) -> str:
    return day.strftime("%Y-%m")


def run_block_reason(ledger: dict[str, Any], today: date) -> str:
    """이번 달 실행을 막아야 하면 사유, 아니면 ''."""
    if ledger.get("last_rebalance_month") == month_of(today) and ledger.get("last_status") == STATUS_COMPLETE:
        return f"{month_of(today)} 리밸런싱은 이미 완료됐다 ({_last_date(ledger)})"
    return ""


def _last_date(ledger: dict[str, Any]) -> str:
    hist = ledger.get("history") or []
    return hist[-1].get("date", "?") if hist else "?"


def record_run(ledger: dict[str, Any], *, today: date, status: str, equity_before: float,
               weights: dict[str, float], trades: list[dict], weight_error: float,
               notes: list[str] | None = None) -> dict[str, Any]:
    out = copy.deepcopy(ledger)
    out["last_rebalance_month"] = month_of(today)
    out["last_status"] = status
    out.setdefault("history", []).append({
        "date": today.isoformat(),
        "status": status,
        "strategy": out.get("strategy"),
        "equity_before": round(equity_before, 2),
        "cash_after": round(float(out["cash"]), 2),
        "weights": {k: round(v, 6) for k, v in weights.items()},
        "trades": trades,
        "weight_error": round(weight_error, 6),
        "notes": list(notes or []),
    })
    return out
