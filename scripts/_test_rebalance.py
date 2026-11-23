"""월 리밸런싱 모듈 회귀 테스트 (API 호출 없음 — kis_api 는 가짜 브로커로 대체).

  1. strategy  — 합 1 · 200일선 이탈 → C · 전부 이탈 → C 100% · 데이터 부족 예외 · 역변동성 ∝ 1/σ ·
                 정적 비중 · 오늘(장중) 봉 제외와 공통 거래일 정렬
  2. 백테스트 동일성 — `_check_alloc_long` 의 리팩터링 전 식과 `strategy.py` 가 매월 비중을 **부동소수점까지**
                 같게 내는가 (data/.long_history 캐시가 있을 때만 — 게이트 임시 트리에는 없다)
  3. planner   — 설계 §6.3 표 재현 · 현금 초과 없음(무작위 1,000건) · 매도 먼저 · 최소 주문액 생략 ·
                 비중 오차 경고 · 호가 없음/0/±5% 이상 · 매도 금지 단계 · 주문가능금액 상한
  4. ledger    — 원자적 저장 · intent 해소(편입/대기/만료) · 계좌 대조 · 같은 달 중복 거부 · 잠금
  5. executor  — 전량 체결 · 부분 체결 → 취소 확인 → 재주문 · 3회 후 포기 · 미확인 체결을 가정하지 않음
                 (09-30 재현) · 매도 대금 반영 후 매수 재계산 · KisApiError 시 intent 유지
  6. 가드      — 시각 창 · 휴장일 · 주문가 ±5%
  7. 입금      — 슬리브 현금 · 이력 · 시간가중 수익률 · 구버전 원장 · CLI 거부 조건(대조 불일치 · intent ·
                 평가 단가 없음 · 주문가능현금 초과 · 0 이하) · 같은 달 완료 후 안내
  8. 분배금    — 슬리브 현금 증가 · 총 투입액 불변(수익으로 집계) · TWR · 중복 입력 거부 · 유니버스 밖 종목 ·
                 주문가능현금 초과 · plan/execute 전 누락 안내
  9. 실행 시점 안내 — 첫/마지막 거래일 판정(휴장일 반영) · 간격 20일 미만 / 45일 초과 · 같은 달 재실행 제외 ·
                 시각 안내 없음

실행: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m scripts._test_rebalance`
"""
import json
import math
import os
import random
import sys
import tempfile
from contextlib import ExitStack
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from core import kis_api as api
from core.rebalance import executor as ex
from core.rebalance import ledger as lg
from core.rebalance import strategy as rs
from core.rebalance.planner import Policy, Quote, check_quote, make_plan
from core.rebalance.universe import KEYS, RISK_KEYS, UNIVERSE

fails = []


def check(name, cond, detail=""):
    print(f"  {'✅' if cond else '❌'} {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        fails.append(name)


def series(n: int, start: float, drift: float, wiggle: float, seed: int) -> list[float]:
    rnd = random.Random(seed)
    out = [start]
    for _ in range(n - 1):
        out.append(out[-1] * (1 + drift + rnd.uniform(-wiggle, wiggle)))
    return out


CODE = {k: UNIVERSE[k].trade_code for k in KEYS}

# ── 1. strategy ───────────────────────────────────────────────────────────────
print("── 1. strategy ──")
up = {k: series(260, 10_000, 0.002, w, i) for i, (k, w) in enumerate(zip(RISK_KEYS, (0.02, 0.015, 0.01, 0.004)))}
up["C"] = series(260, 10_000, 0.0001, 0.0002, 9)
w = rs.target_weights(rs.IVOL_TREND, up)
check("합 1", abs(sum(w.values()) - 1) < 1e-12, f"{sum(w.values())}")
check("전 키 포함", set(w) == set(KEYS))
check("모두 상승 추세 → C 0", w["C"] == 0.0, f"{w}")
vols = {k: rs.annual_vol(up[k]) for k in RISK_KEYS}
ratios = [w[k] * vols[k] for k in RISK_KEYS]
check("역변동성: w_k × σ_k 가 모두 같다(∝ 1/σ)", max(ratios) - min(ratios) < 1e-12, f"{ratios}")
check("변동성 작은 자산이 더 큰 비중", w["B"] > w["G"] > w["N"] > w["K"])

down_n = dict(up)
down_n["N"] = up["N"][:-1] + [up["N"][-1] * 0.5]    # 마지막 종가 급락 → 200일선 아래
w2 = rs.target_weights(rs.IVOL_TREND, down_n)
w2_raw = rs.inverse_vol_weights(down_n)
check("200일선 이탈 자산 비중 → C", w2["N"] == 0.0 and abs(w2["C"] - w2_raw["N"]) < 1e-15, f"C {w2['C']:.4f}")
check("다른 자산 비중은 그대로", all(w2[k] == w2_raw[k] for k in ("K", "G", "B")))

all_down = {k: series(260, 10_000, -0.003, 0.005, i) for i, k in enumerate(KEYS)}
w3 = rs.target_weights(rs.IVOL_TREND, all_down)
check("전부 이탈 → C 100%", abs(w3["C"] - 1) < 1e-12 and all(w3[k] == 0 for k in RISK_KEYS), f"{w3}")

short = {k: v[-200:] for k, v in up.items()}
try:
    rs.target_weights(rs.IVOL_TREND, short)
    check("종가 200개 → InsufficientData", False)
except rs.InsufficientData:
    check("종가 200개 → InsufficientData (현금 전량으로 바꾸지 않음)", True)
check("종가 201개면 판정", sum(rs.target_weights(rs.IVOL_TREND, {k: v[-201:] for k, v in up.items()}).values()) > 0.999)
flat = dict(up)
flat["G"] = [10_000.0] * 260
try:
    rs.target_weights(rs.IVOL_TREND, flat)
    check("변동성 0 → InsufficientData", False)
except rs.InsufficientData:
    check("변동성 0(거래정지 의심) → InsufficientData", True)
s = rs.target_weights(rs.STATIC)
check("정적 30/30/20/20 · C 0", s == {"K": .3, "N": .3, "G": .2, "B": .2, "C": 0.0}, f"{s}")
try:
    rs.target_weights("dual_momentum", up)
    check("알 수 없는 전략 → ValueError", False)
except ValueError:
    check("알 수 없는 전략 → ValueError", True)

bars = {"K": [{"date": "20261118", "close": 1}, {"date": "20261119", "close": 2}, {"date": "20261120", "close": 3},
              {"date": "20261123", "close": 99}],
        "N": [{"date": "20261119", "close": 5}, {"date": "20261120", "close": 6}, {"date": "20261123", "close": 99}]}
closes, dates = rs.align_closes(bars, "20261123")
check("오늘(장중) 봉 제외 · 공통 거래일만", dates == ["20261119", "20261120"] and closes == {"K": [2.0, 3.0], "N": [5.0, 6.0]},
      f"{dates} {closes}")

# ── 2. 백테스트 동일성 ────────────────────────────────────────────────────────
print("── 2. 백테스트 동일성 (_check_alloc_long 리팩터링 전 식 vs strategy.py) ──")
cache = Path(__file__).resolve().parent.parent / "data" / ".long_history"
codes = dict(K="069500", N="133690", G="132030", B="148070", C="153130")
if all((cache / f"{c}.json").exists() for c in codes.values()):
    import statistics as st
    raw = {k: {b["date"]: b for b in json.loads((cache / f"{c}.json").read_text())} for k, c in codes.items()}
    ds = [d for d in sorted(set.intersection(*[set(v) for v in raw.values()])) if d >= "20120301"]
    px = {k: [raw[k][d]["close"] for d in ds] for k in codes}
    ret = {k: [0.0] + [px[k][i] / px[k][i - 1] - 1 for i in range(1, len(ds))] for k in codes}

    def legacy_ivol(i):     # 리팩터링 전 원문 그대로
        vs = {k: (st.pstdev(ret[k][i - 59:i + 1]) * math.sqrt(250) if i >= 60 else None) for k in "KNGB"}
        if any(v is None for v in vs.values()):
            return {"C": 1}
        inv = {k: 1 / v for k, v in vs.items()}
        s_ = sum(inv.values())
        return {k: x / s_ for k, x in inv.items()}

    def legacy_trend(i):
        w_ = legacy_ivol(i)
        for k in list(w_):
            m = (sum(px[k][i - 199:i + 1]) / 200 if i >= 200 else None) if k != "C" else None
            if m and px[k][i] < m:
                w_["C"] = w_.get("C", 0) + w_.pop(k)
        return w_

    month_ends = [i for i in range(1, len(ds) - 1) if ds[i + 1][:6] != ds[i][:6] and i >= rs.MA_WINDOW]
    mism = 0
    for i in month_ends:
        new = rs.target_weights(rs.IVOL_TREND, {k: px[k][:i + 1] for k in codes})
        old = legacy_trend(i)
        if any(new[k] != old.get(k, 0.0) for k in KEYS):
            mism += 1
    check(f"역변동성+200일선 월말 비중 {len(month_ends)}회 완전 일치(==)", mism == 0 and len(month_ends) > 150,
          f"불일치 {mism}")
    check("정적 비중 일치", rs.target_weights(rs.STATIC) == {**{"K": .3, "N": .3, "G": .2, "B": .2}, "C": 0.0})
else:
    print("  ⏭  data/.long_history 캐시 없음 — 건너뜀 (게이트 임시 트리)")

# ── 3. planner ────────────────────────────────────────────────────────────────
print("── 3. planner ──")
P0 = Policy(min_order=0, fee_rate=0.0)
px620 = {"K": 76_210, "N": 155_220, "G": 19_815, "B": 109_480, "C": 113_270}
q620 = {CODE[k]: Quote(p, p, p) for k, p in px620.items()}
plan = make_plan(rs.target_weights(rs.STATIC), {}, 3_000_000, q620, P0)
got = {l.key: l.target_qty for l in plan.lines}
check("§6.3 표 재현: K12 · N6 · G30 · B5", got == {"K": 12, "N": 6, "G": 30, "B": 5, "C": 0}, f"{got}")
check("§6.3 남는 현금 12,310원", abs(plan.cash_after - 12_310) < 1e-6, f"{plan.cash_after:,.0f}")
check("§6.3 비중 오차 3.9%p (잔여 현금 포함)", abs(plan.weight_error - 0.03877) < 1e-4, f"{plan.weight_error * 100:.2f}%p")
check("오차 5%p 이하 → 경고 없음", not plan.warnings, f"{plan.warnings}")

plan_small = make_plan(rs.target_weights(rs.STATIC), {}, 1_000_000, q620, P0)
check("100만이면 오차 5%p 초과 경고", plan_small.weight_error > 0.05 and any("비중 오차" in x for x in plan_small.warnings),
      f"{plan_small.weight_error * 100:.1f}%p")

q_wide = dict(q620)
q_wide[CODE["K"]] = Quote(100_000, 90_000, 95_000)
p_wide = make_plan(rs.target_weights(rs.STATIC), {}, 3_000_000, q_wide, Policy(min_order=0, fee_rate=0.0, max_deviation_pct=50))
k_wide = next(l for l in p_wide.lines if l.key == "K")
check("목표 수량은 매도호가(살 때 가격) 기준 floor — 스프레드 10%", k_wide.target_qty == 9 and k_wide.price == 100_000,
      f"{k_wide.target_qty}주 × {k_wide.price:,.0f}")

# 무작위 — 현금 제약(수수료 여유 포함)을 절대 넘지 않는다
rnd = random.Random(7)
viol = 0
for _ in range(1000):
    pos = {CODE[k]: rnd.choice([0, 0, rnd.randint(1, 40)]) for k in KEYS}
    quotes = {}
    for k in KEYS:
        mid = rnd.uniform(5_000, 200_000)
        quotes[CODE[k]] = Quote(round(mid * 1.001), round(mid * 0.999), mid)
    raw_w = [rnd.random() for _ in KEYS]
    ws = {k: x / sum(raw_w) for k, x in zip(KEYS, raw_w)}
    pol = Policy(min_order=rnd.choice([0, 50_000]), fee_rate=0.0005)
    p = make_plan(ws, {c: q for c, q in pos.items() if q}, rnd.uniform(0, 3_000_000), quotes, pol)
    buy_amt = sum(l.amount for l in p.buys)
    if p.cash_after < buy_amt * pol.fee_rate - 1e-6 or any(l.target_qty < 0 for l in p.lines):
        viol += 1
check("무작위 1,000건: 계획 후 현금 ≥ 수수료 여유 · 음수 수량 없음", viol == 0, f"위반 {viol}")

# 매도 먼저 · 최소 주문액 생략
pos = {CODE["K"]: 30, CODE["G"]: 3}
plan = make_plan(rs.target_weights(rs.STATIC), pos, 500_000, q620, Policy(min_order=50_000, fee_rate=0.0))
order_sides = [l.side for l in plan.orders]
check("매도가 매수보다 먼저", order_sides and order_sides == sorted(order_sides, key=lambda s: s != "sell")
      and plan.orders[0].key == "K", f"{[(l.key, l.side, l.delta) for l in plan.orders]}")
small_ok = all(l.amount >= 50_000 for l in plan.orders)
check("최소 주문액 미만 매매 없음", small_ok, f"{[(l.key, l.amount) for l in plan.orders]}")
p_tiny = make_plan(rs.target_weights(rs.STATIC), {CODE["K"]: 12, CODE["N"]: 6, CODE["G"]: 30, CODE["B"]: 5},
                   12_310 + 40_000, q620, Policy(min_order=50_000, fee_rate=0.0))
check("드리프트가 작으면 생략 사유가 붙고 매매 없음",
      not p_tiny.orders and any(l.skipped for l in p_tiny.lines), f"{[(l.key, l.delta, l.skipped) for l in p_tiny.lines]}")

# 호가 이상
q_bad = dict(q620)
q_bad[CODE["N"]] = None
q_bad[CODE["G"]] = Quote(0, 0, 19_815)
q_bad[CODE["B"]] = Quote(109_480 * 1.06, 109_480 * 1.059, 109_480)
p_bad = make_plan(rs.target_weights(rs.STATIC), {CODE["G"]: 10}, 3_000_000, q_bad, P0)
by = {l.key: l for l in p_bad.lines}
check("호가 없음(None) → 주문 중단 · 수량 고정", by["N"].blocked == "호가 없음" and by["N"].delta == 0)
check("호가 0 + 보유 → 직전 종가로 평가 · 수량 고정", by["G"].blocked and by["G"].delta == 0 and by["G"].price == 19_815)
check("직전 종가 대비 +6% → 중단", "직전 종가" in by["B"].blocked and by["B"].delta == 0, by["B"].blocked)
check("중단 종목마다 경고", sum("주문 중단" in x for x in p_bad.warnings) == 3, f"{p_bad.warnings}")
over = {l.key: l.target_qty * l.price - l.target_amount for l in p_bad.lines if not l.blocked}
check("중단 종목 몫을 다른 종목으로 몰지 않는다(각자 목표 + 1주 미만)",
      all(v < p_bad.lines[KEYS.index(k)].price for k, v in over.items()),
      f"{ {k: round(v) for k, v in over.items()} }")
check("중단 종목 몫은 현금으로 남는다", p_bad.cash_after > 0.3 * p_bad.equity, f"{p_bad.cash_after:,.0f}")
check("check_quote 정상", check_quote(Quote(100, 99, 100), 5.0) == "")
check("check_quote 역전", "역전" in check_quote(Quote(99, 100, 100), 5.0))
check("check_quote 직전 종가 없음", "직전 종가" in check_quote(Quote(100, 99, 0), 5.0))

# 매도 금지 단계 · 주문가능금액 상한
p_ns = make_plan(rs.target_weights(rs.STATIC), {CODE["K"]: 30}, 500_000, q620, P0, allow_sells=False)
check("allow_sells=False → 매도 없음", not p_ns.sells and any(l.key == "K" and l.delta == 0 for l in p_ns.lines))
p_cap = make_plan(rs.target_weights(rs.STATIC), {}, 3_000_000, q620, P0, cash_limit=100_000)
check("cash_limit → 매수 금액 ≤ 상한", sum(l.amount for l in p_cap.buys) <= 100_000,
      f"{sum(l.amount for l in p_cap.buys):,.0f}")
check("cash_limit 는 평가액에 영향 없음", p_cap.equity == 3_000_000)
try:
    make_plan({"K": 0.5}, {}, 1, q620)
    check("비중 합 ≠ 1 → ValueError", False)
except ValueError:
    check("비중 합 ≠ 1 → ValueError", True)

# ── 4. ledger ─────────────────────────────────────────────────────────────────
print("── 4. ledger ──")
tmp = tempfile.mkdtemp(prefix="rebal_test_")
path = os.path.join(tmp, "rebalance.json")
L0 = lg.new_ledger(3_000_000, rs.IVOL_TREND, today=date(2026, 11, 22))
lg.save(L0, path)
check("저장 → 로드 동일", lg.load(path) == L0)
check("없는 파일 → None", lg.load(os.path.join(tmp, "none.json")) is None)
L1 = lg.apply_fill(L0, "069500", "buy", 10, 762_100.0)
try:
    with patch("core.rebalance.ledger.json.dump", side_effect=RuntimeError("디스크 오류")):
        lg.save(L1, path)
except RuntimeError:
    pass
check("쓰기 도중 예외 → 이전 파일 유지", lg.load(path) == L0)
check("임시 파일 남지 않음", [f for f in os.listdir(tmp) if f.endswith(".tmp")] == [])
with open(os.path.join(tmp, "broken.json"), "w") as f:
    f.write("{not json")
try:
    lg.load(os.path.join(tmp, "broken.json"))
    check("깨진 파일 → 예외 (빈 원장으로 대체 안 함)", False)
except (ValueError, lg.LedgerError):
    check("깨진 파일 → 예외 (빈 원장으로 대체 안 함)", True)

check("매수 반영: 수량 · 평단 · 현금", L1["positions"]["069500"] == {"qty": 10, "avg_cost": 76_210.0}
      and L1["cash"] == 3_000_000 - 762_100)
L2 = lg.apply_fill(L1, "069500", "sell", 10, 770_000.0)
check("전량 매도 → 포지션 삭제 · 현금 증가", "069500" not in L2["positions"] and L2["cash"] == 3_000_000 - 762_100 + 770_000)
check("입력 원장 불변", L0["cash"] == 3_000_000 and not L0["positions"])

t0 = datetime(2026, 12, 1, 9, 40)
Li = lg.with_intent(L0, code="069500", side="buy", qty=12, price=76_210, baseline_qty=0, now=t0)
r, st_ = lg.resolve_intent(Li, {"069500": {"qty": 12}}, ttl_sec=600, now=t0 + timedelta(minutes=1))
check("intent 편입: 잔고 증가분 → 원장 · intent 해제",
      st_ == "adopted" and r["positions"]["069500"]["qty"] == 12 and r["intent"] is None, st_)
r, st_ = lg.resolve_intent(Li, {}, ttl_sec=600, now=t0 + timedelta(minutes=1))
check("intent 대기: 잔고 미변화 · TTL 전", st_ == "waiting" and r["intent"] is not None)
r, st_ = lg.resolve_intent(Li, {}, ttl_sec=600, now=t0 + timedelta(minutes=11))
check("intent 만료: TTL 경과 → 정리 · 원장 불변", st_ == "expired" and r["intent"] is None and not r["positions"])
Ls = lg.with_intent(L1, code="069500", side="sell", qty=10, price=77_000, baseline_qty=10, now=t0)
r, st_ = lg.resolve_intent(Ls, {"069500": {"qty": 4}}, ttl_sec=600, now=t0)
check("매도 intent 편입: 감소분 6주", st_ == "adopted" and r["positions"]["069500"]["qty"] == 4)

check("대조 일치", lg.reconcile(L1, {"069500": {"qty": 10}, "005930": {"qty": 3}}) == [])
diffs = lg.reconcile(L1, {"069500": {"qty": 11}})
check("대조 불일치 → 차이 보고", len(diffs) == 1 and "+1" in diffs[0], f"{diffs}")
check("init 시 유니버스 보유 감지", lg.outside_holdings({"133690": {"name": "TIGER", "qty": 1}, "005930": {"qty": 5}})
      == ["TIGER(133690) 1주"])

done = lg.record_run(L0, today=date(2026, 12, 1), status=lg.STATUS_COMPLETE, equity_before=3e6, weights={}, trades=[],
                     weight_error=0.04)
check("같은 달 완료 → 거부", lg.run_block_reason(done, date(2026, 12, 15)) != "")
check("다음 달 → 허용", lg.run_block_reason(done, date(2027, 1, 4)) == "")
part = lg.record_run(L0, today=date(2026, 12, 1), status=lg.STATUS_INCOMPLETE, equity_before=3e6, weights={},
                     trades=[], weight_error=0.04)
check("같은 달 미완료 → 재실행 허용", lg.run_block_reason(part, date(2026, 12, 2)) == "")

lock = os.path.join(tmp, ".lock")
with lg.run_lock(lock):
    try:
        with lg.run_lock(lock):
            check("동시 실행 잠금", False)
    except lg.LedgerError:
        check("동시 실행 잠금 → LedgerError", True)
with lg.run_lock(lock):
    check("잠금 해제 후 재획득", True)


# ── 5. executor (가짜 브로커) ─────────────────────────────────────────────────
print("── 5. executor ──")


class FakeBroker:
    def __init__(self, prices: dict[str, float], holdings: dict[str, int] | None = None, depth: int = 10_000):
        self.prices = dict(prices)
        self.depth = depth
        self.holdings = dict(holdings or {})
        self.orders: dict[str, dict] = {}
        self.fill_plan: list[float] = []     # 주문별 즉시 체결 비율 (앞에서부터 소비, 없으면 1.0)
        self.hidden: set[str] = set()        # 체결 조회에 안 잡히는 주문
        self.raise_on_order = False
        self.cancels: list[str] = []
        self.orderable = 10 ** 9
        self.orderable_fn = None            # 호출 순번 → 주문가능현금 (계획 이후 변화 재현)
        self.orderable_calls = 0
        self.max_qty = None                 # 최대매수수량 고정 (주문가능현금 상한만 따로 검증)
        self.cancel_row_hidden = False      # 원주문 잔량은 0 인데 취소 행이 아직 안 보인다
        self.n = 0

    def book(self, code, depth=5):
        p = self.prices[code]
        return {"매도호가": [(p + 5, self.depth)], "매수호가": [(p - 5, self.depth)]}

    def _order(self, side):
        def place(code, qty, price):
            if self.raise_on_order:
                raise api.KisApiError("APBK0919 주문 거부 (가짜)")
            self.n += 1
            no = f"{self.n:010d}"
            frac = self.fill_plan.pop(0) if self.fill_plan else 1.0
            filled = int(qty * frac)
            self.orders[no] = {"code": code, "side": side, "qty": qty, "price": price, "filled": filled, "cancelled": 0}
            self.holdings[code] = self.holdings.get(code, 0) + (filled if side == "buy" else -filled)
            return {"rt_cd": "0", "output": {"ODNO": no, "KRX_FWDG_ORD_ORGNO": "91252"}}
        return place

    def late_fill(self, no):
        """취소가 듣지 않은 주문이 뒤늦게 체결된다 (09-30)."""
        o = self.orders[no]
        rest = o["qty"] - o["filled"] - o["cancelled"]
        o["filled"] += rest
        self.holdings[o["code"]] = self.holdings.get(o["code"], 0) + (rest if o["side"] == "buy" else -rest)

    def cancel(self, order_no, org_no, qty=0, all_remaining=True):
        o = self.orders[order_no]
        self.cancels.append(order_no)
        if order_no in self.hidden:
            return {}       # 취소 요청은 받았지만 원장 반영이 안 보인다
        rest = o["qty"] - o["filled"] - o["cancelled"]
        if rest <= 0:
            raise api.KisApiError("APBK1234 취소 가능 수량 없음 (가짜)")
        o["cancelled"] += rest
        return {"rt_cd": "0"}

    def execution(self, order_no, code, side, date=None):
        if order_no in self.hidden:
            return None
        o = self.orders.get(order_no)
        if not o:
            return None
        rest = o["qty"] - o["filled"] - o["cancelled"]
        return {"주문번호": order_no, "주문수량": o["qty"], "체결수량": o["filled"],
                "체결평균가": o["price"] if o["filled"] else 0.0, "총체결금액": o["filled"] * o["price"],
                "미체결수량": rest, "취소수량": 0 if self.cancel_row_hidden else o["cancelled"],
                "추정제비용": 0.0, "제비용신뢰": False}

    def get_holdings(self):
        return {c: {"name": c, "qty": q, "avg_price": 0.0} for c, q in self.holdings.items() if q > 0}

    def orderable_cash(self, stock_code="005930", price=0, market_order=True):
        self.orderable_calls += 1
        if self.orderable_fn:
            self.orderable = self.orderable_fn(self.orderable_calls)
        return {"주문가능현금": self.orderable, "최대매수금액": self.orderable,
                "최대매수수량": self.max_qty if self.max_qty is not None else int(self.orderable // max(price, 1)),
                "계산단가": price}

    def patches(self):
        return [patch.object(api, "buy_limit_order", self._order("buy")),
                patch.object(api, "sell_limit_order", self._order("sell")),
                patch.object(api, "cancel_order", self.cancel),
                patch.object(api, "get_order_execution", self.execution),
                patch.object(api, "get_orderbook", self.book),
                patch.object(api, "get_holdings", self.get_holdings),
                patch.object(api, "get_orderable_cash", self.orderable_cash),
                patch.object(ex, "is_open_day", lambda d, **k: True),
                patch.object(ex, "_sleep", lambda s: None),
                patch.object(ex, "log", lambda m: None)]


NOW = datetime(2026, 12, 1, 9, 40)
PRICES = {CODE[k]: p for k, p in px620.items()}
PREV = dict(PRICES)


def quotes_of(fb):
    return {c: Quote(p + 5, p - 5, PREV[c]) for c, p in fb.prices.items()}


def snapshot(ledger, weights, fb, policy):
    plan = make_plan(weights, lg.positions_qty(ledger), float(ledger["cash"]), quotes_of(fb), policy)
    return ex.Snapshot(date(2026, 12, 1), ledger, fb.get_holdings(), "none", [], weights=weights,
                       signal_date="20261130", prev_close=PREV, quotes=quotes_of(fb), plan=plan)


POL = Policy(min_order=50_000, fee_rate=0.0005)


def run_case(ledger, weights, fb, *, now=NOW):
    path_ = os.path.join(tempfile.mkdtemp(prefix="rebal_ex_"), "rebalance.json")
    lg.save(ledger, path_)
    with ExitStack() as stack:
        for p_ in fb.patches():
            stack.enter_context(p_)
        res = ex.execute(snapshot(ledger, weights, fb, POL), path_, now_fn=lambda: now, policy=POL)
    return res, lg.load(path_), path_


# 5-1 전량 체결
fb = FakeBroker(PRICES)
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
qty = lg.positions_qty(saved)
check("전량 체결 → complete", res.status == lg.STATUS_COMPLETE, f"{res.status} {res.notes}")
check("원장 수량 == 계좌 수량", qty == {c: q for c, q in fb.holdings.items() if q}, f"{qty} vs {fb.holdings}")
spent = sum(o["filled"] * o["price"] for o in fb.orders.values())
check("현금 = 자금 − 체결금액 − 추정 수수료", abs(saved["cash"] - (3_000_000 - spent * (1 + POL.fee_rate))) < 0.05,
      f"{saved['cash']:,.2f}")
check("intent 남지 않음 · 이력 1건", saved["intent"] is None and len(saved["history"]) == 1
      and saved["last_rebalance_month"] == "2026-12")

# 5-2 부분 체결 → 잔량 취소 확인 → 재주문
fb = FakeBroker(PRICES)
fb.fill_plan = [0.25, 1.0]          # 첫 주문(매수 K) 25% 만 체결, 재주문은 전량
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
first = fb.orders["0000000001"]
check("부분 체결 잔량을 취소했다", "0000000001" in fb.cancels and first["cancelled"] == first["qty"] - first["filled"])
k_oc = next(o for o in res.outcomes if o.code == CODE["K"])
check("재주문으로 목표 수량 채움 (2회)", k_oc.filled == k_oc.planned and k_oc.rounds == 2, f"{k_oc}")
check("재주문은 남은 수량만", fb.orders["0000000002"]["qty"] == first["qty"] - first["filled"])
check("부분 체결 후에도 원장 == 계좌", lg.positions_qty(saved) == {c: q for c, q in fb.holdings.items() if q})

# 5-3 3회 후 포기 → incomplete (같은 달 재실행 허용)
fb = FakeBroker(PRICES)
fb.fill_plan = [0.0, 0.0, 0.0]
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
k_oc = next(o for o in res.outcomes if o.code == CODE["K"])
check("3회 미체결 → 포기 · 다음 종목 진행", k_oc.rounds == 3 and k_oc.filled == 0 and "3회" in k_oc.stop
      and any(o.filled for o in res.outcomes if o.code != CODE["K"]), f"{k_oc}")
check("→ incomplete · 같은 달 재실행 허용", saved["last_status"] == lg.STATUS_INCOMPLETE
      and lg.run_block_reason(saved, date(2026, 12, 1)) == "")
check("미체결 주문은 원장에 없다", CODE["K"] not in saved["positions"] and fb.holdings.get(CODE["K"], 0) == 0)

# 5-4 09-30 재현 — 체결 조회에 안 잡히는 주문을 체결로 가정하지 않는다
fb = FakeBroker(PRICES)
fb.fill_plan = [0.0]
orig_place = fb._order("buy")


def place_hidden(code, qty, price):
    r_ = orig_place(code, qty, price)
    fb.hidden.add(r_["output"]["ODNO"])
    return r_


with patch.object(fb, "_order", lambda side: place_hidden if side == "buy" else FakeBroker._order(fb, side)):
    res, saved, lpath = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
k_oc = res.outcomes[0]
check("미확인 주문 → 체결 가정 안 함 · 실행 중단", k_oc.filled == 0 and k_oc.fatal and len(res.outcomes) == 1,
      f"{k_oc}")
check("잔량 취소를 시도했다", "0000000001" in fb.cancels)
check("intent(주문번호 포함)를 남겼다", saved["intent"] and saved["intent"]["order_no"] == "0000000001"
      and not saved["positions"], f"{saved['intent']}")
check("→ incomplete", saved["last_status"] == lg.STATUS_INCOMPLETE)
# 뒤늦게 체결된 뒤 다음 실행 — 주문번호로 정확히 정산
fb.hidden.clear()
fb.late_fill("0000000001")
with ExitStack() as stack:
    for p_ in fb.patches():
        stack.enter_context(p_)
    L_next, st_ = ex.settle_intent(saved, fb.get_holdings(), NOW + timedelta(minutes=3))
check("다음 실행: 늦은 체결을 주문번호로 편입", st_ == "adopted"
      and lg.positions_qty(L_next) == {c: q for c, q in fb.holdings.items() if q}, f"{st_} {lg.positions_qty(L_next)}")
check("편입 후 대조 일치", lg.reconcile(L_next, fb.get_holdings()) == [])
# 아직 살아 있는 주문이면 막는다
fb2 = FakeBroker(PRICES)
with ExitStack() as stack:
    for p_ in fb2.patches():
        stack.enter_context(p_)
    api.buy_limit_order(CODE["K"], 10, 76_215)
    fb2.orders["0000000001"]["filled"] = 0
    live = lg.with_intent_order_no(lg.with_intent(lg.new_ledger(3e6, rs.STATIC), code=CODE["K"], side="buy", qty=10,
                                                  price=76_215, baseline_qty=0, now=NOW), "0000000001")
    try:
        ex.settle_intent(live, fb2.get_holdings(), NOW)
        check("살아 있는 이전 주문 → 실행 거부", False)
    except lg.LedgerError:
        check("살아 있는 이전 주문 → 실행 거부", True)

# 5-5 매도 대금 반영 후 매수 재계산
fb = FakeBroker(PRICES, holdings={CODE["K"]: 40})
L_sell = lg.apply_fill(lg.new_ledger(1_000, rs.STATIC), CODE["K"], "buy", 40, 0.0)   # 현금 1,000원 + K 40주
res, saved, _ = run_case(L_sell, rs.target_weights(rs.STATIC), fb)
sells = [o for o in fb.orders.values() if o["side"] == "sell"]
buys = [o for o in fb.orders.values() if o["side"] == "buy"]
proceeds = sum(o["filled"] * o["price"] for o in sells) * (1 - POL.fee_rate)
check("매도 먼저 실행", sells and min(int(n) for n, o in fb.orders.items() if o["side"] == "sell")
      < min(int(n) for n, o in fb.orders.items() if o["side"] == "buy"))
check("매수 계획이 실제 매도 대금 기준", res.buy_plan and abs(res.buy_plan.cash - (1_000 + proceeds)) < 0.05,
      f"{res.buy_plan.cash if res.buy_plan else None:,.2f} vs {1_000 + proceeds:,.2f}")
check("매수 총액 ≤ 매도 대금 + 기존 현금", sum(o["filled"] * o["price"] for o in buys) * (1 + POL.fee_rate) <= 1_000 + proceeds)
check("슬리브 현금 음수 아님", saved["cash"] >= 0, f"{saved['cash']:,.2f}")
check("완료 · 원장 == 계좌", res.status == lg.STATUS_COMPLETE
      and lg.positions_qty(saved) == {c: q for c, q in fb.holdings.items() if q}, f"{res.status} {res.notes}")

# 5-6 주문가능금액이 슬리브 현금보다 작으면 그 안에서만
fb = FakeBroker(PRICES)
fb.orderable = 500_000
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
check("매수 총액 ≤ 계좌 주문가능금액", sum(o["filled"] * o["price"] for o in fb.orders.values()) <= 500_000)

# 5-7 KisApiError → intent 유지 · 실행 중단
fb = FakeBroker(PRICES)
fb.raise_on_order = True
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
check("KisApiError → intent 유지", saved["intent"] and saved["intent"]["code"] == CODE["K"] and saved["intent"]["order_no"] == "")
check("KisApiError → 이후 주문 없음 · incomplete", len(res.outcomes) == 1 and saved["last_status"] == lg.STATUS_INCOMPLETE)
r, st_ = lg.resolve_intent(saved, {}, ttl_sec=600, now=datetime.now())
check("거부된 주문 intent 는 TTL 후 만료(잔고 불변)", st_ in ("waiting", "expired") and not r["positions"])

# 5-7b 잔량 0 이지만 취소 행이 안 보이면 확정하지 않는다 (체결 + 취소 == 주문 등식)
fb = FakeBroker(PRICES)
fb.fill_plan = [0.5]
fb.cancel_row_hidden = True
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
check("미체결 0 이어도 체결 + 취소 ≠ 주문 → 미확정 · intent 유지",
      res.outcomes[0].fatal and saved["intent"] and saved["intent"]["order_no"] and not saved["positions"],
      f"{res.outcomes[0]}")

# 5-7c 계획 후 가격이 튀면 주문 직전에 멈춘다 (매도 — 계획 단계 호가 검사를 이미 통과한 종목)
fb = FakeBroker(PRICES, holdings={CODE["N"]: 10})
L_n = lg.apply_fill(lg.new_ledger(1_562_200, rs.STATIC), CODE["N"], "buy", 10, 1_552_200.0)   # 현금 1만 + N 10주
w_k = {k: (1.0 if k == "K" else 0.0) for k in KEYS}
snap_n = snapshot(L_n, w_k, fb, POL)                  # 계획은 정상 호가로
fb.prices[CODE["N"]] = PRICES[CODE["N"]] * 0.92       # 주문 직전 -8%
path_n = os.path.join(tempfile.mkdtemp(prefix="rebal_ex_"), "rebalance.json")
lg.save(L_n, path_n)
with ExitStack() as stack:
    for p_ in fb.patches():
        stack.enter_context(p_)
    res = ex.execute(snap_n, path_n, now_fn=lambda: NOW, policy=POL)
n_sells = [o for o in fb.orders.values() if o["code"] == CODE["N"]]
check("주문 직전 ±5% 이탈 → 그 종목 주문 없음", not n_sells and "가격 이상" in res.outcomes[0].stop, f"{res.outcomes[0]}")

# 5-7d 계획 후 주문가능금액이 줄면 주문 직전 값으로 다시 자른다
fb = FakeBroker(PRICES)
spent = lambda: sum(o["filled"] * o["price"] for o in fb.orders.values() if o["side"] == "buy")
fb.orderable_fn = lambda n: 10 ** 9 if n == 1 else max(0.0, 300_000 - spent())
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
check("주문 직전 주문가능금액으로 수량 제한", spent() <= 300_000, f"매수 {spent():,.0f}원")
fb = FakeBroker(PRICES)
fb.max_qty = 10 ** 6                 # 최대매수수량 상한이 없다고 보고 주문가능현금 상한만
fb.orderable_fn = lambda n: 10 ** 9 if n == 1 else max(0.0, 300_000 - spent())
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
check("주문가능현금 상한 단독으로도 제한", spent() <= 300_000, f"매수 {spent():,.0f}원")

# 5-8 원장 밖 체결(사용자 수동 매매)이 생기면 실행 후 대조에서 잡는다
fb = FakeBroker(PRICES)
orig_get = fb.get_holdings
calls = {"n": 0}


def drifting():
    calls["n"] += 1
    h = orig_get()
    if len(fb.orders) >= 4:     # 매수 4건이 다 나간 뒤(실행 후 재대조 시점)
        h.setdefault(CODE["G"], {"name": "g", "qty": 0, "avg_price": 0})
        h[CODE["G"]] = {**h[CODE["G"]], "qty": h[CODE["G"]]["qty"] + 1}
    return h


with patch.object(fb, "get_holdings", drifting):
    res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
check("실행 후 대조 불일치 → incomplete + 보고", saved["last_status"] == lg.STATUS_INCOMPLETE
      and any("대조 불일치" in n for n in res.notes), f"{res.notes}")

# ── 6. 가드 ───────────────────────────────────────────────────────────────────
print("── 6. 가드 ──")
with patch.object(ex, "is_open_day", lambda d, **k: True):
    check("09:04 거부", ex.market_block_reason(datetime(2026, 12, 1, 9, 4)) != "")
    check("09:05 허용", ex.market_block_reason(datetime(2026, 12, 1, 9, 5)) == "")
    check("15:09 허용", ex.market_block_reason(datetime(2026, 12, 1, 15, 9)) == "")
    check("15:10 거부(마감 동시호가)", ex.market_block_reason(datetime(2026, 12, 1, 15, 10)) != "")
with patch.object(ex, "is_open_day", lambda d, **k: False):
    check("휴장일 거부", "휴장일" in ex.market_block_reason(datetime(2026, 12, 25, 10, 0)))

fb = FakeBroker(PRICES)
fb.prices[CODE["N"]] = PRICES[CODE["N"]] * 1.08      # 장중 +8% — 분배락 · 호가 공백 의심
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb)
n_oc = [o for o in res.outcomes if o.code == CODE["N"]]
n_orders = [o for o in fb.orders.values() if o["code"] == CODE["N"]]
check("주문가 ±5% 초과 종목은 주문하지 않는다", not n_orders and (not n_oc or "가격 이상" in n_oc[0].stop),
      f"{n_oc}")
check("→ incomplete", saved["last_status"] == lg.STATUS_INCOMPLETE)

fb = FakeBroker(PRICES)
res, saved, _ = run_case(lg.new_ledger(3_000_000, rs.STATIC), rs.target_weights(rs.STATIC), fb,
                         now=datetime(2026, 12, 1, 15, 30))
check("시각 창 밖 → 주문 없음", not fb.orders and saved["last_status"] == lg.STATUS_INCOMPLETE)

snap_b = snapshot(lg.new_ledger(3e6, rs.STATIC), rs.target_weights(rs.STATIC), FakeBroker(PRICES), POL)
snap_b.diffs = ["KODEX 200(069500) 계좌 1주 ≠ 원장 0주 (차이 +1)"]
with patch.object(ex, "is_open_day", lambda d, **k: True):
    bl = ex.blockers(snap_b, NOW, for_execute=True)
check("계좌 · 원장 불일치 → 실행 차단", any("불일치" in b for b in bl), f"{bl}")
snap_b.diffs = []
snap_b.ledger = done
with patch.object(ex, "is_open_day", lambda d, **k: True):
    bl = ex.blockers(snap_b, NOW, for_execute=True)
check("같은 달 완료 → 실행 차단", any("이미 완료" in b for b in bl), f"{bl}")

# ── 7. 입금 ───────────────────────────────────────────────────────────────────
print("── 7. 입금 ──")
from scripts import rebalance as cli
from core.rebalance.planner import mark_price, unpriced, valuation

check("평가 단가: 매수호가 → 직전 종가 → 0", mark_price(Quote(101, 100, 99)) == 100 and mark_price(Quote(0, 0, 99)) == 99
      and mark_price(None) == 0.0)
check("평가액 = 현금 + Σ 보유 × 평가 단가", valuation({"069500": 10}, 5_000, {"069500": Quote(101, 100, 99)}) == 6_000)
check("평가 단가 없는 보유 감지", unpriced({"069500": 10, "133690": 0}, {"069500": None}) == ["069500"])

L = lg.new_ledger(3_000_000, rs.IVOL_TREND)
check("새 원장 deposits = [] · 총 투입 = 시작 자금", L["deposits"] == [] and lg.total_contributed(L) == 3_000_000)
check("입금 없으면 TWR = 평가액 / 시작 자금 − 1", abs(lg.time_weighted_return(L, 3_300_000) - 0.10) < 1e-12)
t_dep = datetime(2027, 1, 4, 9, 40)
L_d = lg.deposit(L, 500_000, 3_300_000, now=t_dep)
check("입금 → 슬리브 현금 증가 · 이력", L_d["cash"] == 3_500_000 and L_d["deposits"] == [
    {"date": "2027-01-04", "at": "2027-01-04T09:40:00", "amount": 500_000.0, "equity_before": 3_300_000.0}])
check("입금 → 총 투입 350만 · 입력 원장 불변", lg.total_contributed(L_d) == 3_500_000 and L["cash"] == 3_000_000
      and L["deposits"] == [])
# 300만 → +10% (330만) → 50만 입금 (380만) → +10% (418만): TWR 21% · 단순 (418−350)/350 = 19.4%
check("TWR = 구간 수익률의 곱 (1.1 × 1.1 − 1 = 21%)", abs(lg.time_weighted_return(L_d, 4_180_000) - 0.21) < 1e-12,
      f"{lg.time_weighted_return(L_d, 4_180_000) * 100:.4f}%")
check("입금액은 수익으로 세지 않는다 (입금 직후 TWR = 직전까지 수익)",
      abs(lg.time_weighted_return(L_d, 3_800_000) - 0.10) < 1e-12)
L_d2 = lg.deposit(L_d, 200_000, 3_610_000, now=t_dep + timedelta(days=31))   # 380만 → -5% → 20만 입금
check("두 번 입금 TWR (1.1 × 0.95 × 1.02 − 1)", abs(lg.time_weighted_return(L_d2, 3_810_000 * 1.02)
                                              - (1.1 * 0.95 * 1.02 - 1)) < 1e-12)
for bad in (0, -1):
    try:
        lg.deposit(L, bad, 3e6)
        check(f"입금액 {bad} → ValueError", False)
    except ValueError:
        check(f"입금액 {bad} → ValueError", True)
old = {k: v for k, v in L.items() if k != "deposits"}       # deposits 키 없는 구버전 원장
check("구버전 원장(deposits 없음) 호환", lg.total_contributed(old) == 3_000_000
      and lg.deposit(old, 1, 3e6)["deposits"][0]["amount"] == 1.0)


def run_deposit(ledger, amount, *, orderable=10 ** 9, diffs=(), intent_status="none", quotes=None,
                today=date(2027, 1, 4)):
    d = tempfile.mkdtemp(prefix="rebal_dep_")
    path_ = os.path.join(d, "rebalance.json")
    lg.save(ledger, path_)
    snap_ = ex.Snapshot(today, ledger, {}, intent_status, list(diffs),
                        quotes=quotes if quotes is not None else {c: Quote(p + 5, p - 5, p) for c, p in PRICES.items()})
    calls = {"orderable": 0}

    def orderable_cash(*a, **k):
        calls["orderable"] += 1
        return {"주문가능현금": orderable}

    with ExitStack() as stack:
        stack.enter_context(patch.object(ex, "prepare", lambda *a, **k: snap_))
        stack.enter_context(patch.object(api, "get_orderable_cash", orderable_cash))
        stack.enter_context(patch.object(lg, "LOCK_FILE", os.path.join(d, ".lock")))
        stack.enter_context(patch.object(cli, "log", lambda m: None))
        stack.enter_context(patch.object(cli, "date", type("D", (), {"today": staticmethod(lambda: today)})))
        stack.enter_context(patch("builtins.print", lambda *a, **k: None))
        rc = cli.main(["--ledger", path_, "deposit", "--amount", str(amount)])
    return rc, lg.load(path_), calls


# 12월 실행 후 상태: 국채 16주 + 단기채 11주 + 현금 2,030원 (시작 300만)
L_dec = lg.new_ledger(3_000_000, rs.IVOL_TREND)
L_dec = lg.apply_fill(L_dec, CODE["B"], "buy", 16, 1_752_000.0)
L_dec = lg.apply_fill(L_dec, CODE["C"], "buy", 11, 1_245_970.0)
rc, saved, _ = run_deposit(L_dec, 500_000)
eq_dec = 2_030 + 16 * (PRICES[CODE["B"]] - 5) + 11 * (PRICES[CODE["C"]] - 5)
check("CLI 입금 성공 → 원장 저장", rc == 0 and saved["cash"] == L_dec["cash"] + 500_000
      and saved["deposits"][0]["amount"] == 500_000, f"rc={rc}")
check("CLI 입금 직전 평가액 = 매수호가 평가", abs(saved["deposits"][0]["equity_before"] - eq_dec) < 0.01,
      f"{saved['deposits'][0]['equity_before']:,.2f} vs {eq_dec:,.2f}")
check("입금은 보유 · 이력 · 실행 월을 건드리지 않는다", saved["positions"] == L_dec["positions"]
      and saved["history"] == L_dec["history"] and saved["last_rebalance_month"] == L_dec["last_rebalance_month"])

qd = {c: Quote(p_ + 5, p_ - 5, p_) for c, p_ in PRICES.items()}
w_now = {"K": 0, "N": 0, "G": 0, "B": 0.581163, "C": 0.418837}
p_before = make_plan(w_now, lg.positions_qty(L_dec), float(L_dec["cash"]), qd, POL)
p_after = make_plan(w_now, lg.positions_qty(saved), float(saved["cash"]), qd, POL)
check("입금 후 계획: 평가액 +50만 · 추가분을 매수에 쓴다 · 매도 없음",
      abs(p_after.equity - p_before.equity - 500_000) < 1e-6 and not p_after.sells
      and sum(l.amount for l in p_after.buys) > 400_000, f"매수 {sum(l.amount for l in p_after.buys):,.0f}원")

rc, saved, _ = run_deposit(L_dec, 500_000, orderable=L_dec["cash"] + 499_999)
check("입금 후 슬리브 현금 > 계좌 주문가능현금 → 거부 · 원장 불변", rc == 1 and saved == L_dec)
rc, saved, _ = run_deposit(L_dec, 500_000, orderable=L_dec["cash"] + 500_000)
check("주문가능현금이 딱 맞으면 허용", rc == 0 and saved["cash"] == L_dec["cash"] + 500_000)
rc, saved, calls = run_deposit(L_dec, 500_000, diffs=["KODEX 단기채권(153130) 계좌 12주 ≠ 원장 11주 (차이 +1)"])
check("계좌 · 원장 불일치 → 거부 · 원장 불변", rc == 1 and saved == L_dec)
L_int = lg.with_intent(L_dec, code=CODE["K"], side="buy", qty=1, price=76_215, baseline_qty=0)
rc, saved, _ = run_deposit(L_int, 500_000, intent_status="waiting")
check("미정산 intent → 거부", rc == 1 and saved == L_int)
q_none = {c: Quote(p + 5, p - 5, p) for c, p in PRICES.items()}
q_none[CODE["B"]] = None
rc, saved, _ = run_deposit(L_dec, 500_000, quotes=q_none)
check("보유 종목 평가 단가 없음 → 거부 (TWR 경계를 잴 수 없음)", rc == 1 and saved == L_dec)
rc, saved, calls = run_deposit(L_dec, 0)
check("입금액 0 → 거부 · 조회 없음", rc == 1 and saved == L_dec and calls["orderable"] == 0)
L_done = lg.record_run(L_dec, today=date(2027, 1, 4), status=lg.STATUS_COMPLETE, equity_before=3e6, weights={},
                       trades=[], weight_error=0.0)
rc, saved, _ = run_deposit(L_done, 500_000)
check("같은 달 완료 후 입금도 기록은 된다 (투자는 다음 달)", rc == 0 and saved["cash"] == L_done["cash"] + 500_000
      and lg.run_block_reason(saved, date(2027, 1, 4)) != "")

# ── 8. 분배금 ─────────────────────────────────────────────────────────────────
print("── 8. 분배금 ──")
t_div = datetime(2027, 1, 31, 10, 0)
L_v = lg.record_dividend(L_dec, 41_000, CODE["B"], now=t_div)
check("분배금 → 슬리브 현금 증가 · 이력", L_v["cash"] == L_dec["cash"] + 41_000 and L_v["dividends"] == [
    {"date": "2027-01-31", "at": "2027-01-31T10:00:00", "amount": 41_000.0, "code": CODE["B"]}])
check("분배금은 총 투입액에 넣지 않는다", lg.total_contributed(L_v) == lg.total_contributed(L_dec) == 3_000_000)
check("입력 원장 불변", not L_dec.get("dividends"))
L0v = lg.record_dividend(lg.new_ledger(3_000_000, rs.STATIC), 30_000, None, now=t_div)
check("분배금은 수익으로 집계 (TWR +1%, 입금이면 0%)", abs(lg.time_weighted_return(L0v, 3_030_000) - 0.01) < 1e-12
      and abs(lg.time_weighted_return(lg.deposit(lg.new_ledger(3e6, rs.STATIC), 30_000, 3e6, now=t_div), 3_030_000)) < 1e-12)
L0vd = lg.deposit(L0v, 500_000, 3_030_000, now=t_div + timedelta(days=1))
check("분배금 후 입금 — 분배 수익은 TWR 에 남는다", abs(lg.time_weighted_return(L0vd, 3_530_000) - 0.01) < 1e-12)
check("누적 분배금", lg.dividends_total(lg.record_dividend(L_v, 9_000, CODE["C"], now=t_div)) == 50_000)
for bad in (0, -5):
    try:
        lg.record_dividend(L_dec, bad)
        check(f"분배금 {bad} → ValueError", False)
    except ValueError:
        check(f"분배금 {bad} → ValueError", True)
try:
    lg.record_dividend(L_dec, 1_000, "005930")
    check("유니버스 밖 종목 → ValueError", False)
except ValueError:
    check("유니버스 밖 종목 → ValueError", True)
check("구버전 원장(dividends 없음) 호환", lg.dividends_total(old) == 0 and lg.record_dividend(old, 1)["dividends"][0]["amount"] == 1.0)

check("중복: 같은 종목 · 금액 · 60일 안 → 감지", lg.duplicate_dividend(L_v, 41_000, CODE["B"], now=t_div + timedelta(days=59)))
check("중복 아님: 61일 뒤 (다음 분기 같은 금액)", lg.duplicate_dividend(L_v, 41_000, CODE["B"], now=t_div + timedelta(days=61)) is None)
check("중복 아님: 다른 종목 · 다른 금액", lg.duplicate_dividend(L_v, 41_000, CODE["C"], now=t_div) is None
      and lg.duplicate_dividend(L_v, 41_001, CODE["B"], now=t_div) is None)


def run_dividend(ledger, args_, *, orderable=10 ** 9, today=date(2027, 2, 1)):
    d = tempfile.mkdtemp(prefix="rebal_div_")
    path_ = os.path.join(d, "rebalance.json")
    lg.save(ledger, path_)
    with ExitStack() as stack:
        stack.enter_context(patch.object(api, "get_orderable_cash", lambda *a, **k: {"주문가능현금": orderable}))
        stack.enter_context(patch.object(lg, "LOCK_FILE", os.path.join(d, ".lock")))
        stack.enter_context(patch.object(cli, "log", lambda m: None))
        stack.enter_context(patch.object(cli, "date", type("D", (), {"today": staticmethod(lambda: today)})))
        stack.enter_context(patch("builtins.print", lambda *a, **k: None))
        rc = cli.main(["--ledger", path_, "dividend"] + args_)
    return rc, lg.load(path_)


rc, saved = run_dividend(L_dec, ["--amount", "41000", "--code", CODE["B"]])
check("CLI 분배금 기록 성공", rc == 0 and saved["cash"] == L_dec["cash"] + 41_000 and saved["dividends"][0]["code"] == CODE["B"]
      and saved["positions"] == L_dec["positions"] and lg.total_contributed(saved) == lg.total_contributed(L_dec))
rc, saved2 = run_dividend(saved, ["--amount", "41000", "--code", CODE["B"]])
check("CLI 같은 분배금 재입력 → 거부 · 원장 불변", rc == 1 and saved2 == saved)
rc, saved3 = run_dividend(saved, ["--amount", "41000", "--code", CODE["B"], "--allow-duplicate"])
check("--allow-duplicate → 기록", rc == 0 and len(saved3["dividends"]) == 2)
rc, saved = run_dividend(L_dec, ["--amount", "41000"], orderable=L_dec["cash"] + 40_999)
check("기록 후 슬리브 현금 > 주문가능현금 → 거부", rc == 1 and saved == L_dec)
rc, saved = run_dividend(L_dec, ["--amount", "41000", "--code", "005930"])
check("CLI 유니버스 밖 종목 → 거부", rc == 1 and saved == L_dec)
rc, saved = run_dividend(L_dec, ["--amount", "0"])
check("CLI 분배금 0 → 거부", rc == 1 and saved == L_dec)

L_run = lg.record_run(L_dec, today=date(2027, 1, 4), status=lg.STATUS_COMPLETE, equity_before=3e6, weights={},
                      trades=[], weight_error=0.0)
notes_none = cli.dividend_notes(L_run)
check("안내: 지난 실행 이후 기록 없음 → 확인 요청", len(notes_none) == 1 and "2027-01-04 이후 기록된 분배금 없음" in notes_none[0]
      and "dividend --amount" in notes_none[0], notes_none[0][:60])
L_run_v = lg.record_dividend(L_run, 41_000, CODE["B"], now=t_div)
L_run_v = lg.record_dividend(L_run_v, 7_000, CODE["C"], now=datetime(2026, 12, 20))   # 지난 실행 전 기록은 제외
notes_some = cli.dividend_notes(L_run_v)
check("안내: 지난 실행 이후 기록만 보인다", "1건" in notes_some[0] and "41,000원" in notes_some[0] and "7,000" not in notes_some[0],
      notes_some[0][:80])
check("이력 없으면 원장 생성일 기준", lg.last_run_date(lg.new_ledger(1, rs.STATIC, today=date(2026, 12, 1))) == "2026-12-01")

# ── 9. 실행 시점 안내 ─────────────────────────────────────────────────────────
print("── 9. 실행 시점 안내 ──")
HOLIDAYS = {date(2026, 12, 25), date(2026, 12, 31), date(2027, 1, 1)}     # KIS 달력 실조회와 같은 연말연시


def fake_open(d):
    return d.weekday() < 5 and d not in HOLIDAYS


pos = lambda y, m, d_: ex.month_position(date(y, m, d_), fake_open)
check("11-30(월) = 11월 마지막 거래일", pos(2026, 11, 30) == (False, True))
check("12-01(화) = 12월 첫 거래일", pos(2026, 12, 1) == (True, False))
check("12-30(수) = 마지막 거래일 (12-31 연말 휴장)", pos(2026, 12, 30) == (False, True))
check("1-04(월) = 첫 거래일 (1-01 휴장 · 주말)", pos(2027, 1, 4) == (True, False))
check("1-29(금) = 마지막 거래일 (뒤가 주말)", pos(2027, 1, 29) == (False, True))
check("1-15 = 어느 쪽도 아님", pos(2027, 1, 15) == (False, False))


def ran(day, status=lg.STATUS_COMPLETE):
    return lg.record_run(lg.new_ledger(3e6, rs.IVOL_TREND, today=date(2026, 11, 23)), today=day, status=status,
                         equity_before=3e6, weights={}, trades=[], weight_error=0.0)


def notes_at(ledger, y, m, d_, hh=9, mm=6):
    return cli.timing_notes(ledger, datetime(y, m, d_, hh, mm), open_day=fake_open)


has = lambda ns, word: any(word in n for n in ns)
fresh = lg.new_ledger(3e6, rs.IVOL_TREND, today=date(2026, 11, 23))
check("첫 실행(이력 없음) · 월말 09:06 → 안내 없음", notes_at(fresh, 2026, 11, 30) == [], f"{notes_at(fresh, 2026, 11, 30)}")
n = notes_at(ran(date(2026, 11, 30)), 2026, 12, 30)
check("월말 → 다음 월말(30일 · 12-30) → 안내 없음 · 시각 안내 없음", n == [], f"{n}")
n = notes_at(ran(date(2026, 11, 30)), 2026, 12, 1)
check("11-30 → 12-01 (1일) → 간격 짧음 안내만", len(n) == 1 and has(n, "1일 — 간격이 짧다"), f"{n}")
n = notes_at(ran(date(2026, 12, 1)), 2027, 1, 29)
check("12-01 → 1-29 (59일) → 건너뜀 안내만", len(n) == 1 and has(n, "59일 — 한 달 이상 건너뛴"), f"{n}")
n = notes_at(ran(date(2026, 12, 15)), 2027, 1, 15)
check("월 중순 → 월 중순 (31일) → 시점 고정 권장만", len(n) == 1 and has(n, "첫 거래일도 마지막 거래일도 아니다"), f"{n}")
n = notes_at(ran(date(2026, 12, 30), lg.STATUS_INCOMPLETE), 2026, 12, 30, 14, 0)
check("같은 달 미완료 재실행(0일) → 간격 안내 없음", n == [], f"{n}")
check("run_gap: 같은 달 → None · 이력 없음 → None",
      lg.run_gap(ran(date(2026, 12, 1)), date(2026, 12, 20)) is None and lg.run_gap(fresh, date(2026, 12, 1)) is None)
base = ran(date(2026, 11, 30))
for days, word in ((19, "간격이 짧다"), (20, None), (45, None), (46, "건너뛴")):
    d_ = date(2026, 11, 30) + timedelta(days=days)
    n = cli.timing_notes(base, datetime(d_.year, d_.month, d_.day, 10, 0), open_day=fake_open)
    got = [w for w in ("간격이 짧다", "건너뛴") if has(n, w)]
    check(f"간격 경계 {days}일 → {word or '간격 안내 없음'}", got == ([word] if word else []), f"{got}")
check("09:30~10:30 밖이어도 시각 안내 없음 (D4: 장중 아무 때나)",
      notes_at(ran(date(2026, 11, 30)), 2026, 12, 30, 14, 50) == [])

print()
if fails:
    print(f"❌ 실패 {len(fails)}건: {fails}")
    sys.exit(1)
print("✅ 전부 통과")
