"""주문 계획 — 순수 함수 (API 호출 없음).

계산 (설계 §6.2)
  1. 슬리브 평가액 E = 슬리브 현금 + Σ(보유 수량 × **매수 1호가**) — 팔 때 받는 가격으로 보수 평가
  2. 목표 금액 T_k = E × w_k
  3. 목표 수량 q_k = floor(T_k / **매도 1호가**) — 살 때 내는 가격 기준
  4. 남은 현금으로 **탐욕적 보정** — 1주를 더 사도 현금이 남는 종목 중 부족분(T_k − q_k × 매도호가)이
     가장 큰 종목에 1주씩. 부족분이 양수인 종목만 고른다(잔여 현금도 목표 0 인 '자산' 으로 보면
     부족분이 양수일 때만 1주 추가가 오차를 줄인다 — 0 이하면 오차가 그대로이고 현금만 준다)
  5. 매매 금액이 최소 주문액 미만이면 생략(그 종목은 현재 수량으로 고정하고 나머지를 다시 배분)
  6. 매도를 먼저, 매수를 나중에 배치

현금 제약: 계획 후 현금 = 현금 + Σ매도 × 매수호가 − Σ매수 × 매도호가 ≥ 매수 금액 × 수수료 여유.
floor 만으로도 '계획 후 현금 ≥ E − Σq×매도호가 ≥ 0' 이 성립하지만(스프레드만큼 여유), 수수료 여유를
빼면 음수가 될 수 있어 가장 초과된 매수 종목부터 1주씩 덜어 낸다.

비중 오차 = Σ_k |q_k × 가격 − T_k| / E + 잔여 현금 / E. 잔여 현금도 목표 0 의 자리로 센다.
(설계 §6.3 표의 300만 · 전략 B 예에서 탐욕 보정 후 3.9%p — `_test_rebalance` 가 재현한다.)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from core.rebalance.universe import KEYS, UNIVERSE


@dataclass(frozen=True)
class Policy:
    min_order: float = 50_000
    fee_rate: float = 0.0005
    max_deviation_pct: float = 5.0
    weight_error_warn: float = 0.05


@dataclass(frozen=True)
class Quote:
    """종목 호가. ask = 매도 1호가(살 때), bid = 매수 1호가(팔 때), prev_close = 직전 거래일 종가."""
    ask: float
    bid: float
    prev_close: float = 0.0


@dataclass
class Line:
    key: str
    code: str
    name: str
    held: int
    target_qty: int
    target_weight: float
    target_amount: float
    price: float          # 예상 단가 — 매수는 매도호가, 매도는 매수호가, 유지는 매수호가(평가)
    blocked: str = ""     # 주문 불가 사유 (호가 없음 · 가격 이상). 있으면 수량 고정
    skipped: str = ""     # 생략 사유 (최소 주문액 미만 · 매도 금지 단계)

    @property
    def delta(self) -> int:
        return self.target_qty - self.held

    @property
    def side(self) -> str:
        return "buy" if self.delta > 0 else "sell" if self.delta < 0 else ""

    @property
    def amount(self) -> float:
        return abs(self.delta) * self.price


@dataclass
class Plan:
    equity: float
    cash: float
    weights: dict[str, float]
    lines: list[Line]
    cash_after: float
    weight_error: float
    warnings: list[str] = field(default_factory=list)

    @property
    def sells(self) -> list[Line]:
        return [l for l in self.lines if l.side == "sell"]

    @property
    def buys(self) -> list[Line]:
        return [l for l in self.lines if l.side == "buy"]

    @property
    def orders(self) -> list[Line]:
        """매도 먼저, 매수 나중."""
        return self.sells + self.buys

    @property
    def blocked(self) -> list[Line]:
        return [l for l in self.lines if l.blocked]


def check_quote(q: Quote | None, max_deviation_pct: float) -> str:
    """주문 가능한 호가인지. 문제가 있으면 사유 문자열, 없으면 ''."""
    if q is None or not (q.ask > 0) or not (q.bid > 0):
        return "호가 없음"
    if q.ask < q.bid:
        return f"호가 역전 (매도 {q.ask:,.0f} < 매수 {q.bid:,.0f})"
    if q.prev_close > 0:
        for label, p in (("매도호가", q.ask), ("매수호가", q.bid)):
            dev = (p / q.prev_close - 1) * 100
            if abs(dev) > max_deviation_pct:
                return f"{label} {p:,.0f}원이 직전 종가 {q.prev_close:,.0f}원 대비 {dev:+.1f}% (한도 ±{max_deviation_pct:g}%)"
    else:
        return "직전 종가 없음 — 가격 이상 판별 불가"
    return ""


def make_plan(
    weights: dict[str, float],
    positions: dict[str, int],
    cash: float,
    quotes: dict[str, Quote | None],
    policy: Policy = Policy(),
    *,
    cash_limit: float | None = None,
    allow_sells: bool = True,
) -> Plan:
    """목표 비중 → 정수 주 주문 계획.

    Args:
        weights: 자산 키 → 목표 비중 (합 1).
        positions: **주문 종목코드** → 슬리브 보유 수량.
        cash: 슬리브 현금.
        quotes: 주문 종목코드 → 호가.
        cash_limit: 매수에 실제로 쓸 수 있는 현금 상한(계좌 주문가능금액). 평가액 E 에는 영향이 없고
            현금 제약에만 `min(cash, cash_limit)` 로 쓴다.
        allow_sells: False 면 매도하지 않는다 — 매도 체결 후 매수만 다시 계산할 때.
    """
    warnings: list[str] = []
    w_sum = sum(weights.get(k, 0.0) for k in KEYS)
    if abs(w_sum - 1) > 1e-9:
        raise ValueError(f"목표 비중 합이 1 이 아니다: {w_sum}")
    unknown = set(positions) - {UNIVERSE[k].trade_code for k in KEYS}
    if unknown:
        raise ValueError(f"유니버스 밖 보유: {sorted(unknown)}")

    lines: list[Line] = []
    for k in KEYS:
        spec = UNIVERSE[k]
        q = quotes.get(spec.trade_code)
        held = int(positions.get(spec.trade_code, 0))
        reason = check_quote(q, policy.max_deviation_pct)
        if reason and (held > 0 or weights.get(k, 0.0) > 0):
            warnings.append(f"{spec.name}({spec.trade_code}) 주문 중단 — {reason}")
        lines.append(Line(k, spec.trade_code, spec.name, held, held, weights.get(k, 0.0), 0.0,
                          (q.bid if q and q.bid > 0 else (q.prev_close if q else 0.0)), blocked=reason))

    for l in lines:
        if l.blocked and l.held > 0 and not l.price > 0:
            raise ValueError(f"{l.name}({l.code}) 보유 {l.held}주를 평가할 가격이 없다")

    equity = cash + sum(l.held * l.price for l in lines)
    if not equity > 0:
        raise ValueError(f"슬리브 평가액이 0 이하: {equity}")
    for l in lines:
        l.target_amount = equity * l.target_weight

    spendable = cash if cash_limit is None else min(cash, cash_limit)

    def ask(l: Line) -> float:
        return quotes[l.code].ask

    def bid(l: Line) -> float:
        return quotes[l.code].bid

    def cash_after(qty: dict[str, int]) -> tuple[float, float]:
        """(계획 후 현금, 매수 금액)."""
        c, buy = spendable, 0.0
        for l in lines:
            d = qty[l.key] - l.held
            if d > 0:
                c -= d * ask(l)
                buy += d * ask(l)
            elif d < 0:
                c += -d * bid(l)
        return c, buy

    def feasible(qty: dict[str, int]) -> bool:
        c, buy = cash_after(qty)
        return c >= buy * policy.fee_rate - 1e-6

    def value(l: Line, n: int) -> float:
        return n * ask(l)

    frozen: dict[str, str] = {l.key: "" for l in lines if l.blocked}
    frozen_sell = not allow_sells

    for _ in range(len(lines) + 1):
        qty: dict[str, int] = {}
        for l in lines:
            if l.key in frozen:
                qty[l.key] = l.held
            else:
                qty[l.key] = math.floor(l.target_amount / ask(l) + 1e-9)
                if frozen_sell and qty[l.key] < l.held:
                    qty[l.key] = l.held
        movable = [l for l in lines if l.key not in frozen]

        # 수수료 여유를 못 지키면 가장 초과된(부족분이 가장 작은) 매수 종목부터 1주씩 덜어 낸다.
        while not feasible(qty):
            over = [l for l in movable if qty[l.key] > l.held]
            if not over:
                break
            l = min(over, key=lambda x: x.target_amount - value(x, qty[x.key]))
            qty[l.key] -= 1

        # 탐욕 보정 — 1주 더 사도 현금이 남는 종목 중 부족분이 가장 큰 종목.
        while True:
            best, best_gap = None, 0.0
            for l in movable:
                if l.target_weight <= 0:
                    continue
                gap = l.target_amount - value(l, qty[l.key])
                if gap <= best_gap:
                    continue
                qty[l.key] += 1
                ok = feasible(qty)
                qty[l.key] -= 1
                if ok:
                    best, best_gap = l, gap
            if best is None:
                break
            qty[best.key] += 1

        # 최소 주문액 미만 매매는 생략하고, 그 종목을 고정한 채 다시 배분한다.
        small = [l for l in movable
                 if qty[l.key] != l.held
                 and abs(qty[l.key] - l.held) * (ask(l) if qty[l.key] > l.held else bid(l)) < policy.min_order]
        if not small:
            break
        for l in small:
            frozen[l.key] = f"최소 주문액 {policy.min_order:,.0f}원 미만"

    for l in lines:
        l.target_qty = qty[l.key]
        if l.key in frozen and frozen[l.key]:
            l.skipped = frozen[l.key]
        elif frozen_sell and not l.blocked and math.floor(l.target_amount / ask(l) + 1e-9) < l.held:
            l.skipped = "매도 단계 아님"
        if l.side == "buy":
            l.price = ask(l)
        elif l.side == "sell":
            l.price = bid(l)

    c_after, _ = cash_after(qty)
    # 계좌 주문가능금액 상한을 썼다면 슬리브 현금 기준으로 되돌려 표시한다.
    c_after += cash - spendable
    error = (sum(abs(l.target_qty * l.price - l.target_amount) for l in lines) + max(c_after, 0.0)) / equity
    if error > policy.weight_error_warn:
        warnings.append(f"정수 주 비중 오차 {error * 100:.1f}%p > {policy.weight_error_warn * 100:g}%p — "
                        f"자금 증액 또는 저가 대체 ETF 검토 (설계 §6.3)")
    return Plan(equity, cash, dict(weights), lines, c_after, error, warnings)


def mark_price(q: Quote | None) -> float:
    """평가 단가 — 매수 1호가(팔 때 받는 가격), 없으면 직전 종가, 그것도 없으면 0."""
    if q and q.bid > 0:
        return q.bid
    return q.prev_close if q and q.prev_close > 0 else 0.0


def unpriced(positions: dict[str, int], quotes: dict[str, Quote | None]) -> list[str]:
    """보유 중인데 평가 단가가 없는 종목코드 — 평가액을 믿을 수 없다."""
    return sorted(c for c, n in positions.items() if int(n) > 0 and not mark_price(quotes.get(c)) > 0)


def valuation(positions: dict[str, int], cash: float, quotes: dict[str, Quote | None]) -> float:
    """슬리브 평가액 = 현금 + Σ 보유 × 평가 단가 (`make_plan` 의 E 와 같은 기준)."""
    return cash + sum(int(n) * mark_price(quotes.get(c)) for c, n in positions.items())


def current_weights(positions: dict[str, int], cash: float, quotes: dict[str, Quote | None]) -> dict[str, float]:
    """표시용 — 현재 슬리브 비중(`valuation` 과 같은 평가 단가). 'cash' 키는 슬리브 현금."""
    vals = {k: int(positions.get(UNIVERSE[k].trade_code, 0)) * mark_price(quotes.get(UNIVERSE[k].trade_code))
            for k in KEYS}
    total = cash + sum(vals.values())
    if not total > 0:
        return {}
    out = {k: v / total for k, v in vals.items()}
    out["cash"] = cash / total
    return out
