"""리밸런싱 실행 — 사전 점검 · 주문 · 체결 확인 · 재주문 · 원장 반영 (설계 §7, §8).

단기 매매 운영에서 실제로 겪은 사고를 그대로 막는 것이 핵심이다.

  09-30 지정가가 걸려 있는데 '전량 체결' 로 가정 → 원장 밖 물량
      주문마다 `get_order_execution` 으로 체결 · 미체결 · 취소를 확인하고, **체결 + 취소 == 주문 ∧
      미체결 == 0** 일 때만 확정한다. 확인하지 못하면 체결로 가정하지 않고 intent 를 남긴 채 멈춘다
  08-26 부분 체결을 그대로 확정 → 자금 97% 유휴
      잔량 취소가 원장에 반영된 것을 확인한 뒤 **새 호가로 재주문**(종목당 최대 3회)
  주문 후 원장 기록 전에 예외 → 체결분 누락
      주문 직전 intent write-ahead, 체결 확정과 같은 쓰기에서 지운다
  HTTP 200 + rt_cd != "0"
      `kis_api._request` 가 `KisApiError` 를 낸다. 주문 단계에서 나면 intent 를 남기고 멈춘다
      (거부인지 전송 후 응답 유실인지 호출부는 구분할 수 없다 — 다음 실행이 잔고로 정산한다)

순서: 사전 점검 → 계획 · 사용자 확인 → 매도 전부 → **매수 계획 재계산**(실제 매도 대금 반영, 매도 금지)
→ 매수 → 계좌 재대조 → 원장 · 이력 기록.

`kis_api` 는 모듈 참조(`api.xxx`)로 부른다 — 테스트가 `patch("core.kis_api.xxx")` 로 대체한다.
"""
from __future__ import annotations

import calendar
import math
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Callable

import config
from core import kis_api as api
from core.logger import log
from core.market_calendar import is_open_day
from core.rebalance import ledger as lg
from core.rebalance import strategy as rs
from core.rebalance.planner import Line, Plan, Policy, Quote, check_quote, make_plan
from core.rebalance.universe import KEYS, UNIVERSE

TAG = "[리밸런싱]"

# 체결 조회 재시도 — 즉시 체결 지정가라 대개 첫 조회에 끝난다.
SETTLE_ATTEMPTS = 3
SETTLE_DELAY_SEC = 1.0

_sleep = time.sleep   # 테스트에서 대체


def policy_from_config() -> Policy:
    return Policy(min_order=config.REBALANCE_MIN_ORDER_KRW, fee_rate=config.REBALANCE_FEE_RATE,
                  max_deviation_pct=config.REBALANCE_PRICE_DEVIATION_PCT,
                  weight_error_warn=config.REBALANCE_WEIGHT_ERROR_WARN)


# ── 사전 점검 ─────────────────────────────────────────────────────────────────

def _hm(s: str) -> tuple[int, int]:
    h, m = s.split(":")
    return int(h), int(m)


def in_window(now: datetime, window: tuple[str, str]) -> bool:
    lo, hi = _hm(window[0]), _hm(window[1])
    return lo <= (now.hour, now.minute) < hi


def market_block_reason(now: datetime) -> str:
    """주문을 낼 수 없는 시점이면 사유, 아니면 ''."""
    if not is_open_day(now):
        return f"{now:%Y-%m-%d} 은 휴장일이다"
    if not in_window(now, config.REBALANCE_WINDOW):
        lo, hi = config.REBALANCE_WINDOW
        return f"주문 시각 창 {lo}~{hi} 밖이다 (현재 {now:%H:%M}) — 개장 · 마감 동시호가 회피"
    return ""


def month_position(day: date, open_day: Callable[[date], bool] | None = None) -> tuple[bool, bool]:
    """(이달 첫 거래일인가, 이달 마지막 거래일인가) — 휴장일 달력 기준.

    달력은 조회일부터 약 24일치를 받으므로 그달 남은 날은 대개 알고 있다. 모르는 평일은 개장으로 본다
    (`is_open_day` 규칙) — 그래서 판정이 틀리면 '마지막 거래일이 아니다' 쪽으로 틀린다(안내가 하나 더 뜰 뿐).
    """
    open_day = open_day or is_open_day
    last_dom = calendar.monthrange(day.year, day.month)[1]
    earlier = (date(day.year, day.month, d) for d in range(1, day.day))
    later = (date(day.year, day.month, d) for d in range(day.day + 1, last_dom + 1))
    return not any(open_day(d) for d in earlier), not any(open_day(d) for d in later)


# ── 데이터 ────────────────────────────────────────────────────────────────────

@dataclass
class Snapshot:
    """status · plan · execute 가 공유하는 조회 결과."""
    today: date
    ledger: dict[str, Any]
    holdings: dict[str, dict]
    intent_status: str
    diffs: list[str]
    closes: dict[str, list[float]] = field(default_factory=dict)
    signal_date: str = ""
    weights: dict[str, float] = field(default_factory=dict)
    weight_error_msg: str = ""
    prev_close: dict[str, float] = field(default_factory=dict)
    quotes: dict[str, Quote | None] = field(default_factory=dict)
    plan: Plan | None = None


def fetch_bars(today: date) -> dict[str, list[dict]]:
    """신호 · 주문 종목 일봉 — 실행마다 새로 받는다(수정주가라 묵히지 않는다)."""
    start = (today - timedelta(days=config.REBALANCE_HISTORY_DAYS)).strftime("%Y%m%d")
    codes = sorted({s.signal_code for s in UNIVERSE.values()} | {s.trade_code for s in UNIVERSE.values()})
    return {code: api.get_daily_ohlcv_range(code, start) for code in codes}


def signal_inputs(bars_by_code: dict[str, list[dict]], today: date) -> tuple[dict[str, list[float]], str, dict[str, float]]:
    """(키별 신호 종가 · 비중 결정일 · 주문 종목별 직전 종가). 오늘 봉(장중 현재가)은 버린다."""
    before = today.strftime("%Y%m%d")
    closes, dates = rs.align_closes({k: bars_by_code[UNIVERSE[k].signal_code] for k in KEYS}, before)
    prev_close = {}
    for spec in UNIVERSE.values():
        past = [b for b in bars_by_code.get(spec.trade_code) or [] if b.get("date") and b["date"] < before]
        if past:
            prev_close[spec.trade_code] = float(max(past, key=lambda b: b["date"])["close"])
    return closes, (dates[-1] if dates else ""), prev_close


def fetch_quotes(prev_close: dict[str, float]) -> dict[str, Quote | None]:
    out: dict[str, Quote | None] = {}
    for spec in UNIVERSE.values():
        code = spec.trade_code
        try:
            book = api.get_orderbook(code)
        except Exception as e:
            log(f"{TAG} {spec.name}({code}) 호가 조회 실패: {e}")
            out[code] = None
            continue
        asks, bids = book.get("매도호가") or [], book.get("매수호가") or []
        out[code] = Quote(ask=asks[0][0] if asks else 0.0, bid=bids[0][0] if bids else 0.0,
                          prev_close=prev_close.get(code, 0.0))
    return out


def settle_intent(ledger: dict[str, Any], holdings: dict[str, dict], now: datetime) -> tuple[dict[str, Any], str]:
    """남은 intent 정산. 주문번호가 있으면 체결 조회로 정확히, 없으면 잔고 증감으로."""
    intent = ledger.get("intent")
    if not intent:
        return ledger, "none"
    order_no = intent.get("order_no")
    if order_no:
        try:
            at = datetime.fromisoformat(str(intent.get("at")))
        except (TypeError, ValueError):
            at = now
        info = api.get_order_execution(order_no, intent["code"], intent["side"], date=at)
        if info:
            fill = _fill_of(info, intent["side"])
            if not fill.closed:
                raise lg.LedgerError(
                    f"이전 실행의 주문 {order_no} ({intent['code']} {intent['side']})이 아직 살아 있다 — "
                    f"미체결 {fill.remaining}주. 증권 앱에서 취소하거나 체결을 기다린 뒤 다시 실행한다")
            out = lg.apply_fill(ledger, intent["code"], intent["side"], fill.qty, fill.amount)
            return lg.drop_intent(out), "adopted"
    return lg.resolve_intent(ledger, holdings, config.REBALANCE_INTENT_TTL_SEC,
                             config.REBALANCE_FEE_RATE, now=now)


def prepare(ledger_path: str, today: date, now: datetime, *, with_plan: bool = True,
            policy: Policy | None = None) -> Snapshot:
    """원장 로드 · intent 정산(저장) · 계좌 대조 · 신호 · 호가 · 계획. 주문은 내지 않는다.

    intent 정산 결과는 저장한다 — 정산은 잔고에 이미 일어난 일을 원장에 옮기는 것이라 dry-run 에서도
    안전하고, 저장하지 않으면 계좌 대조가 같은 차이를 계속 보고한다.
    """
    policy = policy or policy_from_config()
    ledger = lg.load(ledger_path)
    if ledger is None:
        raise lg.LedgerError(f"원장이 없다: {ledger_path} — 먼저 `init` 을 실행한다")
    holdings = api.get_holdings()
    ledger2, status = settle_intent(ledger, holdings, now)
    if status in ("adopted", "expired"):
        lg.save(ledger2, ledger_path)
        log(f"{TAG} 이전 주문 의도 정산: {status} ({ledger.get('intent')})")
    snap = Snapshot(today, ledger2, holdings, status, lg.reconcile(ledger2, holdings))

    bars = fetch_bars(today)
    snap.closes, snap.signal_date, snap.prev_close = signal_inputs(bars, today)
    try:
        snap.weights = rs.target_weights(ledger2["strategy"], snap.closes)
    except rs.InsufficientData as e:
        snap.weight_error_msg = f"목표 비중 판정 불가 — {e}"
    snap.quotes = fetch_quotes(snap.prev_close)
    if with_plan and snap.weights:
        snap.plan = make_plan(snap.weights, lg.positions_qty(ledger2), float(ledger2["cash"]), snap.quotes, policy)
    return snap


def blockers(snap: Snapshot, now: datetime, *, for_execute: bool) -> list[str]:
    """실행을 막는 사유 목록."""
    out = []
    if snap.intent_status == "waiting":
        out.append(f"이전 주문 의도가 아직 잔고에 반영되지 않았다 ({snap.ledger['intent']}) — "
                   f"{config.REBALANCE_INTENT_TTL_SEC // 60}분 뒤 다시 실행")
    if snap.diffs:
        out.append("계좌 · 원장 수량 불일치 — " + " / ".join(snap.diffs))
    if snap.weight_error_msg:
        out.append(snap.weight_error_msg)
    if not snap.signal_date:
        out.append("비중 결정일 종가가 없다")
    block = lg.run_block_reason(snap.ledger, snap.today)
    if block:
        out.append(block)
    if for_execute:
        m = market_block_reason(now)
        if m:
            out.append(m)
    return out


# ── 주문 1건 ──────────────────────────────────────────────────────────────────

@dataclass
class Fill:
    qty: int
    gross: float
    fee: float
    amount: float       # 현금흐름 크기
    remaining: int
    closed: bool

    @property
    def avg_price(self) -> float:
        return self.gross / self.qty if self.qty else 0.0


def _fill_of(info: dict, side: str) -> Fill:
    gross = float(info.get("총체결금액") or 0)
    qty = int(info.get("체결수량") or 0)
    if info.get("제비용신뢰"):
        fee = float(info.get("추정제비용") or 0)
    else:
        fee = gross * config.REBALANCE_FEE_RATE   # 귀속 불가 → 보수적 추정
    remaining = int(info.get("미체결수량") or 0)
    ordered = int(info.get("주문수량") or 0)
    cancelled = int(info.get("취소수량") or 0)
    return Fill(qty, gross, fee, gross + fee if side == "buy" else gross - fee, remaining,
                closed=remaining <= 0 and qty + cancelled == ordered)


def _poll(order_no: str, code: str, side: str) -> Fill | None:
    """체결 조회를 몇 번 반복해 확정되면 그 결과, 아니면 마지막 결과(없으면 None)."""
    last = None
    for attempt in range(1, SETTLE_ATTEMPTS + 1):
        _sleep(SETTLE_DELAY_SEC)
        info = api.get_order_execution(order_no, code, side)
        if info:
            last = _fill_of(info, side)
            if last.closed:
                return last
    return last


@dataclass
class RoundResult:
    fill: Fill | None
    confirmed: bool
    order_no: str
    error: str = ""


def place_and_confirm(code: str, side: str, qty: int, price: float) -> RoundResult:
    """지정가 1건 → 체결 확인 → 잔량 취소 → 취소 반영 확인.

    `confirmed=True` 는 이 주문이 **더 체결될 수 없음**을 체결 조회로 확인했다는 뜻이다. 아니면 호출부는
    재주문하지 않는다(살아 있을지 모르는 주문 위에 또 내면 이중 주문).
    `KisApiError` 는 주문 단계에서 그대로 올린다.
    """
    order = api.buy_limit_order if side == "buy" else api.sell_limit_order
    result = order(code, qty, price)
    output = (result or {}).get("output") or {}
    order_no, org_no = str(output.get("ODNO") or ""), str(output.get("KRX_FWDG_ORD_ORGNO") or "")
    if not order_no:
        return RoundResult(None, False, "", "주문번호 없음 — 체결 확인 불가")

    fill = _poll(order_no, code, side)
    if fill and fill.closed:
        return RoundResult(fill, True, order_no)

    # 미체결 잔량(또는 아직 체결 조회에 안 잡힌 주문)은 취소한다 — 살려두면 원장 밖 물량이 된다.
    try:
        api.cancel_order(order_no, org_no)
    except Exception as e:   # 그사이 전량 체결됐으면 취소가 거부된다 — 아래 조회가 판정한다
        log(f"{TAG} {code} 주문 {order_no} 잔량 취소 응답 오류: {e}")
    fill = _poll(order_no, code, side)
    if fill and fill.closed:
        return RoundResult(fill, True, order_no)
    return RoundResult(fill, False, order_no,
                       f"주문 {order_no} 체결 · 취소 확인 실패 (마지막 조회: {fill}) — 증권 앱에서 확인 필요")


def pick_price(book: dict, side: str, qty: int) -> float:
    """누적 잔량이 수량을 덮는 첫 호가. 매수는 매도호가에서, 매도는 매수호가에서. 없으면 0."""
    levels = book.get("매도호가" if side == "buy" else "매수호가") or []
    cum = 0
    for price, rest in levels:
        cum += rest
        if cum >= qty:
            return price
    return levels[-1][0] if levels else 0.0


# ── 종목 1개 (최대 N회 주문) ──────────────────────────────────────────────────

@dataclass
class LineOutcome:
    code: str
    side: str
    planned: int
    filled: int = 0
    amount: float = 0.0
    rounds: int = 0
    stop: str = ""        # 이 종목을 멈춘 사유
    fatal: str = ""       # 실행 전체를 멈춰야 하는 사유 (intent 가 남아 있다)

    def trade_record(self) -> dict:
        return {"code": self.code, "side": self.side, "planned": self.planned, "qty": self.filled,
                "amount": round(self.amount, 2), "avg_price": round(self.amount / self.filled, 2) if self.filled else 0.0,
                "rounds": self.rounds, "note": self.stop or self.fatal}


def execute_line(ledger: dict[str, Any], ledger_path: str, line: Line, prev_close: float,
                 now_fn: Callable[[], datetime]) -> tuple[dict[str, Any], LineOutcome]:
    side, target = line.side, abs(line.delta)
    out = LineOutcome(line.code, side, target)
    name = f"{line.name}({line.code})"
    for rnd in range(1, config.REBALANCE_MAX_ROUNDS + 1):
        remaining = target - out.filled
        if remaining <= 0:
            break
        m = market_block_reason(now_fn())
        if m:
            out.stop = m
            break
        try:
            book = api.get_orderbook(line.code)
        except Exception as e:
            out.stop = f"호가 조회 실패: {e}"
            break
        price = pick_price(book, side, remaining)
        if not price > 0:
            out.stop = "호가 없음"
            break
        dev = (price / prev_close - 1) * 100 if prev_close > 0 else float("inf")
        if abs(dev) > config.REBALANCE_PRICE_DEVIATION_PCT:
            out.stop = f"주문가 {price:,.0f}원이 직전 종가 {prev_close:,.0f}원 대비 {dev:+.1f}% — 가격 이상으로 중단"
            break

        holdings = api.get_holdings()
        acct_qty = int((holdings.get(line.code) or {}).get("qty") or 0)
        book_qty = lg.positions_qty(ledger).get(line.code, 0)
        qty = remaining
        if side == "sell":
            qty = min(qty, book_qty, acct_qty)
        else:
            cash = float(ledger["cash"])
            try:
                orderable = api.get_orderable_cash(line.code, price, market_order=False)
                cash = min(cash, float(orderable["주문가능현금"]))
                cap = int(orderable.get("최대매수수량") or 0)
            except Exception as e:
                out.stop = f"주문가능금액 조회 실패: {e}"
                break
            qty = min(qty, math.floor(cash / (price * (1 + config.REBALANCE_FEE_RATE))), cap)
        if qty <= 0:
            out.stop = "주문 가능 수량 0 (현금 · 보유 한도)"
            break

        ledger = lg.with_intent(ledger, code=line.code, side=side, qty=qty, price=price,
                                baseline_qty=acct_qty, now=now_fn())
        lg.save(ledger, ledger_path)
        log(f"{TAG} {name} {'매수' if side == 'buy' else '매도'} {qty}주 × {price:,.0f}원 (지정가 {rnd}회차)")
        try:
            res = place_and_confirm(line.code, side, qty, price)
        except api.KisApiError as e:
            out.fatal = f"주문 오류 — {e} (주문 의도를 원장에 남김: 다음 실행이 잔고로 정산)"
            log(f"{TAG} {name} {out.fatal}")
            return ledger, out
        out.rounds = rnd
        if res.order_no:
            ledger = lg.with_intent_order_no(ledger, res.order_no)
        if not res.confirmed:
            out.fatal = res.error
            lg.save(ledger, ledger_path)
            log(f"{TAG} {name} {res.error}")
            return ledger, out

        fill = res.fill
        ledger = lg.drop_intent(lg.apply_fill(ledger, line.code, side, fill.qty, fill.amount))
        lg.save(ledger, ledger_path)    # 체결 반영과 intent 해제를 한 번에
        out.filled += fill.qty
        out.amount += fill.amount
        log(f"{TAG} {name} 체결 {fill.qty}/{qty}주 · 평균 {fill.avg_price:,.0f}원 · "
            f"{'지출' if side == 'buy' else '수입'} {fill.amount:,.0f}원 (누적 {out.filled}/{target}주)")
    else:
        if out.filled < target:
            out.stop = f"{config.REBALANCE_MAX_ROUNDS}회 주문 후 {target - out.filled}주 미체결 — 다음 실행에 반영"
    if out.stop:
        log(f"{TAG} {name} 중단: {out.stop}")
    return ledger, out


# ── 전체 실행 ─────────────────────────────────────────────────────────────────

@dataclass
class RunResult:
    status: str
    outcomes: list[LineOutcome]
    ledger: dict[str, Any]
    notes: list[str]
    buy_plan: Plan | None = None


def execute(snap: Snapshot, ledger_path: str, now_fn: Callable[[], datetime] = datetime.now,
            policy: Policy | None = None, on_buy_plan: Callable[[Plan], None] | None = None) -> RunResult:
    """확인된 계획을 실행한다 — 매도 → 매수 계획 재계산 → 매수 → 재대조 → 기록.

    호출 전에 `blockers(snap, for_execute=True)` 가 비어 있어야 하고, 사용자가 `snap.plan` 을 확인했어야 한다.
    """
    policy = policy or policy_from_config()
    plan = snap.plan
    assert plan is not None
    ledger, outcomes, notes = snap.ledger, [], []
    equity_before = plan.equity
    fatal = ""

    for line in plan.sells:
        ledger, oc = execute_line(ledger, ledger_path, line, snap.prev_close.get(line.code, 0.0), now_fn)
        outcomes.append(oc)
        if oc.fatal:
            fatal = oc.fatal
            break

    buy_plan = None
    if not fatal:
        quotes = fetch_quotes(snap.prev_close)
        try:
            orderable = float(api.get_orderable_cash(UNIVERSE["K"].trade_code)["주문가능현금"])
        except Exception as e:
            orderable = 0.0
            notes.append(f"주문가능금액 조회 실패 — 매수 생략: {e}")
        try:
            buy_plan = make_plan(snap.weights, lg.positions_qty(ledger), float(ledger["cash"]), quotes, policy,
                                 cash_limit=orderable, allow_sells=False)
        except ValueError as e:
            # 매도는 이미 체결 · 기록됐다. 매수만 건너뛰고 이력은 미완료로 남긴다(같은 달 재실행 가능).
            fatal = f"매수 계획 재계산 실패 — 매수 생략: {e}"
            log(f"{TAG} {fatal}")
        if buy_plan and on_buy_plan:
            on_buy_plan(buy_plan)
        for line in (buy_plan.buys if buy_plan else []):
            ledger, oc = execute_line(ledger, ledger_path, line, snap.prev_close.get(line.code, 0.0), now_fn)
            outcomes.append(oc)
            if oc.fatal:
                fatal = oc.fatal
                break

    incomplete = [oc for oc in outcomes if oc.fatal or oc.stop or oc.filled < oc.planned]
    blocked = [l for l in plan.blocked if l.held > 0 or l.target_weight > 0]
    if blocked:
        notes += [f"{l.name}({l.code}) 주문 중단 — {l.blocked}" for l in blocked]
    if fatal:
        notes.append(fatal)

    # 계좌 재대조 — 어긋나면 자동 보정하지 않고 보고한다(다음 실행이 막힌다).
    try:
        diffs = lg.reconcile(ledger, api.get_holdings()) if not ledger.get("intent") else []
    except Exception as e:
        diffs = [f"재대조 조회 실패: {e}"]
    notes += [f"실행 후 대조 불일치 — {d}" for d in diffs]

    status = lg.STATUS_COMPLETE if not (incomplete or blocked or fatal or diffs) else lg.STATUS_INCOMPLETE
    final_error = buy_plan.weight_error if buy_plan else plan.weight_error
    ledger = lg.record_run(ledger, today=snap.today, status=status, equity_before=equity_before,
                           weights=snap.weights, trades=[oc.trade_record() for oc in outcomes],
                           weight_error=final_error, notes=notes)
    lg.save(ledger, ledger_path)
    log(f"{TAG} 실행 종료 — {status} · 거래 {sum(1 for o in outcomes if o.filled)}건 · "
        f"슬리브 현금 {float(ledger['cash']):,.0f}원" + (f" · 메모: {' / '.join(notes)}" if notes else ""))
    return RunResult(status, outcomes, ledger, notes, buy_plan)
