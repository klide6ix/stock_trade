"""변동성 타깃 사이징 검증 (API 호출 없음).

진입 금액 = 자금 풀 × min(1, 타깃 ÷ σ), σ = max(20일, 5일) 일간 실현변동성.

검증 대상
  1. `realized_vol_upper` — 두 창 중 큰 쪽 · 청산선용 `realized_vol_adaptive` 와 반대 방향 · 하한
  2. `judge_direction` 이 `size_vol` 을 돌려주는가 (판정 불가 결과에도 키가 있는가)
  3. σ 가 후보 → 슬롯(`target_to_settings`)으로 전달되는가
  4. `entry_size_ratio` — 비율 산출 · 1 상한 · 끔(0) · σ 없음/비정상은 전액(이전 동작)
  5. `short_term_vol_target_pct` — 0 은 '끔' 으로 허용, 음수·문자열은 기본값
  6. `_short_term_enter` — 주문 수량이 비율만큼 줄고, **부분 체결 재주문이 남긴 몫을
     끌어다 쓰지 않으며**, 원장 투입액이 예산을 넘지 않는가
"""
import sys
from contextlib import ExitStack
from unittest.mock import patch

from config import SHORT_TERM_VOL_TARGET_PCT
from core import market_direction as md
from core import short_term as stm
from core import trader as tr
from core.short_term import entry_size_ratio, invested_amount, position_qty, target_to_settings

fails = []


def check(name, cond, detail=""):
    print(f"  {'✅' if cond else '❌'} {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        fails.append(name)


def closes_from_returns(rets_newest_first: list[float], start: float = 100_000.0) -> list[float]:
    """일간 수익률(%, 최신순)로 종가 시계열(최신순)을 만든다."""
    closes = [start]
    for r in reversed(rets_newest_first):      # 오래된 날부터 쌓는다
        closes.append(closes[-1] * (1 + r / 100))
    return list(reversed(closes))


# ── 1. realized_vol_upper ─────────────────────────────────────────────────────
print("── 1. 사이징용 σ = max(20일, 5일) ──")
# 최근 5일이 격하고 그 전 15일이 조용한 국면 전환 — 2026-10 초의 모양
calm_then_wild = [6.0, -5.0, 4.0, -6.0, 5.0] + [0.5, -0.5] * 8
c = closes_from_returns(calm_then_wild)
s20, s5 = md.realized_vol(c, 20), md.realized_vol(c, 5)
up = md.realized_vol_upper(c)
check("격한 최근 5일 → 5일 σ 가 더 크다(시나리오 전제)", s5 > s20, f"σ5 {s5:.2f}% · σ20 {s20:.2f}%")
check("upper = max(σ20, σ5)", abs(up - max(s20, s5)) < 1e-12, f"{up:.3f}%")
check("adaptive(청산선) 는 반대로 작은 쪽", abs(md.realized_vol_adaptive(c) - min(s20, s5)) < 1e-12)

wild_then_calm = [0.3, -0.3, 0.2, -0.2, 0.3] + [6.0, -6.0] * 8
c2 = closes_from_returns(wild_then_calm)
check("조용한 최근 5일이어도 upper 는 20일 σ 를 놓지 않는다",
      abs(md.realized_vol_upper(c2) - md.realized_vol(c2, 20)) < 1e-12,
      f"{md.realized_vol_upper(c2):.2f}% (σ5 {md.realized_vol(c2, 5):.2f}%)")
check("표본 부족 → 하한", md.realized_vol_upper([100.0]) == md.VOL_FLOOR_PCT)


# ── 2. judge_direction 결과에 size_vol ────────────────────────────────────────
print("── 2. 방향 판정 결과에 size_vol ──")
bars = [{"date": f"2026{11 - i // 28:02d}{28 - i % 28:02d}", "close": cl, "open": cl,
         "high": cl, "low": cl, "volume": 1000} for i, cl in enumerate(c)]
with ExitStack() as stack:
    stack.enter_context(patch.object(md, "get_daily_ohlcv", lambda code, days=0: bars))
    stack.enter_context(patch.object(md, "_gap_signal", lambda *a, **kw: (None, "테스트", "")))
    stack.enter_context(patch.object(md, "log", lambda *a, **kw: None))
    verdict = md.judge_direction(now=md.datetime(2026, 11, 30, 8, 40))
expected = round(md.realized_vol_upper([b["close"] for b in bars]), 3)
check("size_vol 이 realized_vol_upper 와 같다", verdict.get("size_vol") == expected,
      f"{verdict.get('size_vol')} vs {expected}")
check("size_vol ≥ exit_vol (max ≥ min)", verdict["size_vol"] >= verdict["exit_vol"])
with patch.object(md, "log", lambda *a, **kw: None):
    na = md._unavailable("테스트", md.datetime(2026, 11, 30))
check("판정 불가 결과에도 size_vol 키(0)", na.get("size_vol") == 0.0)


# ── 3. 후보 → 슬롯 ────────────────────────────────────────────────────────────
print("── 3. σ 가 후보 → 슬롯으로 전달 ──")
fake_verdict = {**verdict, "direction": "up", "score": 0.4, "summary": "테스트",
                "exit_vol": 2.1, "size_vol": 4.25}
with ExitStack() as stack:
    stack.enter_context(patch.object(stm, "judge_direction", lambda *a, **kw: fake_verdict))
    stack.enter_context(patch.object(stm, "get_quote_snapshot",
                                     lambda code: {"현재가": 90_000, "전일대비등락률(%)": 1.0}))
    stack.enter_context(patch.object(stm, "log", lambda *a, **kw: None))
    cands, _ = stm.EtfDayTradeStrategy().find_targets(n=1)
check("후보에 사이징변동성(%)", cands and cands[0].get("사이징변동성(%)") == 4.25,
      str(cands[0].get("사이징변동성(%)") if cands else None))
check("청산선 σ 는 그대로 exit_vol", cands and cands[0].get("변동성(%)") == 2.1)
slot = target_to_settings(cands[0], auto_enabled=True)
check("슬롯 size_vol 로 복사", slot.get("size_vol") == 4.25, str(slot.get("size_vol")))
check("슬롯 vol(청산선) 은 섞이지 않음", slot.get("vol") == 2.1)
check("빈 슬롯에도 size_vol 키", "size_vol" in target_to_settings(None, auto_enabled=False))


# ── 4. entry_size_ratio ──────────────────────────────────────────────────────
print("── 4. 투입 비율 ──")
r, why = entry_size_ratio({"size_vol": 6.0}, 3.0)
check("σ 6% · 타깃 3% → 50%", abs(r - 0.5) < 1e-12, why)
r, why = entry_size_ratio({"size_vol": 2.0}, 3.0)
check("σ 가 타깃보다 작으면 1 로 상한 (레버리지 없음)", r == 1.0, why)
r, why = entry_size_ratio({"size_vol": 3.0}, 3.0)
check("경계: σ == 타깃 → 100%", r == 1.0)
r, why = entry_size_ratio({"size_vol": 6.0}, 0)
check("타깃 0 → 끔(전액)", r == 1.0 and "꺼짐" in why, why)
for bad, label in ((None, "None"), ({}, "키 없음"), ({"size_vol": 0}, "0"),
                   ({"size_vol": -2}, "음수"), ({"size_vol": "abc"}, "문자열")):
    r, why = entry_size_ratio(bad, 3.0)
    check(f"σ {label} → 전액(이전 동작)", r == 1.0 and "없음" in why, why)
r, _ = entry_size_ratio({"size_vol": 6.0}, "abc")
check("타깃 문자열 → 끔(전액)", r == 1.0)
check("라벨에 비율·타깃·σ", "50%" in entry_size_ratio({"size_vol": 6.0}, 3.0)[1]
      and "3.0%" in entry_size_ratio({"size_vol": 6.0}, 3.0)[1])


# ── 5. 설정 파싱 ─────────────────────────────────────────────────────────────
print("── 5. short_term_vol_target_pct ──")
for raw, want, label in ((2.5, 2.5, "정상값"), (0, 0.0, "0 = 끔 허용"), (-1, SHORT_TERM_VOL_TARGET_PCT, "음수"),
                         ("x", SHORT_TERM_VOL_TARGET_PCT, "문자열"), (None, SHORT_TERM_VOL_TARGET_PCT, "미설정")):
    with patch.object(tr, "get_setting", lambda key, _r=raw: _r):
        got = tr.short_term_vol_target_pct()
    check(f"{label} → {want}", got == want, str(got))


# ── 6. _short_term_enter 배선 ────────────────────────────────────────────────
print("── 6. 진입 주문에 비율 적용 ──")
CODE = "069500"


class Broker:
    """주문마다 plan 의 체결 수량을 소비하고, 미체결분은 취소로 닫는 최소한의 가짜 증권사."""

    def __init__(self, fills):
        self.fills = list(fills)
        self.orders = []
        self.held = 0

    def buy(self, code, qty, price=None):
        n = min(qty, self.fills[len(self.orders)] if len(self.orders) < len(self.fills) else qty)
        self.orders.append({"odno": f"{len(self.orders) + 1:010d}", "qty": qty, "price": price,
                            "filled": n, "cancelled": 0})
        self.held += n
        return {"output": {"ODNO": self.orders[-1]["odno"], "KRX_FWDG_ORD_ORGNO": "91252"}}

    def execution(self, odno, code, side, date=None):
        o = next(x for x in self.orders if x["odno"] == odno)
        return {"주문번호": odno, "주문수량": o["qty"], "체결수량": o["filled"],
                "체결평균가": o["price"] if o["filled"] else 0.0,
                "총체결금액": float(o["filled"] * o["price"]),
                "미체결수량": o["qty"] - o["filled"] - o["cancelled"],
                "취소수량": o["cancelled"], "추정제비용": 0.0, "제비용신뢰": False}

    def cancel(self, odno, org_no, **kwargs):
        o = next(x for x in self.orders if x["odno"] == odno)
        o["cancelled"] = o["qty"] - o["filled"]

    def holdings(self):
        return {CODE: {"qty": self.held, "avg_price": 100_000}} if self.held else {}


def enter(size_vol, target, fills=(), pool=3_000_000, price=100_000):
    broker = Broker(fills)
    store = {"short_term_trade": {}, "short_term_vol_target_pct": target}
    logs = []
    slot = {"code": CODE, "name": "KODEX 200", "auto_enabled": True, "qty": 0,
            "entry_price": None, "invested": None, "entry_at": None, "peak": None,
            "size_vol": size_vol}
    trader = tr.Trader.__new__(tr.Trader)
    trader.log_trade = lambda *a, **kw: None
    # 호가 잔량이 넉넉해 첫 호가가 곧 주문 단가가 되게 한다.
    book = {"매도호가": [(price, 10_000), (price + 5, 10_000)]}
    with ExitStack() as stack:
        for target_obj, attr, value in [
            (tr, "get_setting", lambda key: store.get(key)),
            (tr, "set_setting", lambda key, v: store.__setitem__(key, v)),
            (tr, "log", lambda msg, *a, **kw: logs.append(msg)),
            (tr, "short_term_pool", lambda: pool),
            (tr, "use_limit_buy", lambda: True),
            (tr, "get_holdings", broker.holdings),
            (tr, "get_orderbook", lambda code, depth=5: book),
            (tr, "get_orderable_cash", lambda code, price=0, market_order=True: {
                "최대매수수량": 10_000, "주문가능현금": 100_000_000, "계산단가": price}),
            (tr, "buy_limit_order", broker.buy),
            (tr, "buy_market_order", broker.buy),
            (tr, "get_order_execution", broker.execution),
            (tr, "cancel_order", broker.cancel),
            (tr.time, "sleep", lambda s: None),
        ]:
            stack.enter_context(patch.object(target_obj, attr, value))
        trader._short_term_enter(slot, price, "상승 판정")
    LAST_STORE.clear()
    LAST_STORE.update(store)
    return broker, store["short_term_trade"], logs


LAST_STORE: dict = {}


b, led, logs = enter(size_vol=6.0, target=3.0)
check("σ 6% · 타깃 3% → 예산 150만원 → 15주", b.orders[0]["qty"] == 15,
      f"주문 {b.orders[0]['qty']}주")
check("원장 수량 15주", position_qty(led) == 15)
check("원장 투입액 ≤ 예산(150만)", invested_amount(led) <= 1_500_000, f"{invested_amount(led):,.0f}")
check("진입 로그에 투입 비율", any("투입 50%" in m for m in logs),
      next((m for m in logs if "★ 진입" in m), ""))

b, led, _ = enter(size_vol=2.0, target=3.0)
check("σ 가 타깃 미만 → 전액 30주 (이전 동작)", b.orders[0]["qty"] == 30, f"{b.orders[0]['qty']}주")

b, led, _ = enter(size_vol=6.0, target=0)
check("타깃 0(끔) → 전액 30주", b.orders[0]["qty"] == 30, f"{b.orders[0]['qty']}주")

b, led, _ = enter(size_vol=None, target=3.0)
check("슬롯에 σ 없음(배포 전 저장 슬롯) → 전액 30주", b.orders[0]["qty"] == 30)

# 핵심 회귀: 부분 체결 재주문은 '남은 예산' 만 쓴다 — 사이징으로 남긴 몫까지 사면 안 된다.
# 재주문은 한 호가 위(`pick_reorder_price`, 여기선 100,005원)로 나가므로 남은 100만원으로는 9주다.
# 사이징이 없던 시절처럼 풀 전액을 기준으로 남은 예산을 잡으면 (300만 - 50만) ÷ 100,005 = 24주가 된다.
b, led, _ = enter(size_vol=6.0, target=3.0, fills=[5])
qtys = [o["qty"] for o in b.orders]
reorder_price = b.orders[1]["price"] if len(b.orders) > 1 else 0
check("부분 체결(15주 중 5주) → 재주문은 남은 예산 100만원 기준",
      len(qtys) >= 2 and qtys[1] == int(1_000_000 // reorder_price),
      f"주문 {qtys} · 재주문가 {reorder_price:,.0f}원")
check("재주문이 사이징으로 남긴 몫을 쓰지 않음 (24주 아님)", len(qtys) >= 2 and qtys[1] < 20, str(qtys))
check("재주문 후 원장 투입 ≤ 예산 150만", invested_amount(led) <= 1_500_000,
      f"{position_qty(led)}주 · {invested_amount(led):,.0f}원")

enter(size_vol=6.0, target=3.0)
check("진입이 자금 풀을 쓰지 않음 (남긴 몫은 풀에 그대로, 정산은 청산 때)",
      "short_term_pool" not in LAST_STORE, str(sorted(LAST_STORE)))

print()
if fails:
    print(f"❌ 실패 {len(fails)}건: {fails}")
    sys.exit(1)
print("✅ 변동성 타깃 사이징 검증 전부 통과")
