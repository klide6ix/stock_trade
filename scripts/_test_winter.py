"""겨울 보유 · 변동성 비례 회귀 테스트 (API 호출 없음 — kis_api 조회 함수는 가짜로 대체).

  1. 규칙      — σ(모표준편차 × √250) · 큰 쪽 σ · min(1, 목표 ÷ σ) · 시즌 달 · ETF 호가단위 · 지정가 한도
  2. 백테스트 동일성 — 18년 일봉에서 `sizing_vol` 이 페이지 백테스트 식(prep.vt)과 부동소수점까지 같은가
                 (data/.long_history 캐시가 있을 때만)
  3. 계획      — 진입(밴드 무시) · 밴드 안 · 밴드 밖 매수/매도 · 시즌 밖 전량 매도 · 현금 초과 없음(무작위 2,000건) ·
                 목표 100% 면 ~97% · σ 데이터 부족
  4. 날짜      — 장전/장중/주말/휴장일 주문일 · 시즌 경계 · 경계 있는 주는 경계일 하나 · 오늘 미확정 봉 제외 ·
                 백테스트 주문일 규칙과 CLI 규칙 일치
  5. 원장      — 체결 병합(구간 교체 · 시작일 전 제외 · 사라지거나 줄어든 체결 거부) · 수량 · 현금 · 투입 ·
                 조정 검증 · 원자적 저장 · 지난 계획 결과
  6. 체결 조회 — 행 파싱(다른 종목 · 0주 · 매매구분) · 한 쪽(100행) 넘으면 예외
  7. CLI       — 가짜 계좌로 plan · 계좌 ≠ 원장이면 계획 없음 + 원장 그대로 · 체결 수집 후 다음 계획 ·
                 **주문 함수를 한 번도 부르지 않음**(호출되면 예외) · 소스에 주문 API 없음

실행: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m scripts._test_winter`
"""
import io
import json
import math
import os
import random
import statistics
import sys
import tempfile
from contextlib import ExitStack, redirect_stdout
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import config
from core import kis_api as api
from core import winter as W
from scripts import _check_seasonal_long as bt
from scripts import winter as cli

fails = []


def check(name, cond, detail=""):
    print(f"  {'✅' if cond else '❌'} {name}" + (f" — {detail}" if detail else ""))
    if not cond:
        fails.append(name)


def raises(fn, exc=W.WinterError) -> bool:
    try:
        fn()
    except exc:
        return True
    return False


def series(n, start, wiggle, seed):
    rnd = random.Random(seed)
    out = [start]
    for _ in range(n - 1):
        out.append(out[-1] * (1 + rnd.uniform(-wiggle, wiggle)))
    return out


# 개장일: 주말 · 지정 휴일 제외
HOLIDAYS = {date(2026, 12, 25), date(2027, 1, 1), date(2027, 5, 5), date(2026, 10, 9)}


def open_day(d):
    return d.weekday() < 5 and d not in HOLIDAYS


# ── 1. 규칙 ───────────────────────────────────────────────────────────────────
print("── 1. 규칙 ──")
cl = series(40, 10_000, 0.02, 1)
rets = [cl[i] / cl[i - 1] - 1 for i in range(len(cl) - 20, len(cl))]
check("σ20 = 마지막 20개 수익률 모표준편차 × √250",
      abs(W.annual_vol(cl, 20) - statistics.pstdev(rets) * math.sqrt(250)) < 1e-15)
check("σ 데이터 부족 → None", W.annual_vol(cl[:20], 20) is None and W.annual_vol(cl[:21], 20) is not None)
calm_then_shock = [10_000.0 * (1.001 ** i) for i in range(30)] + [9_000, 9_900, 8_900, 9_800, 8_800]
check("큰 쪽 σ — 급변 직후 5일 σ 가 20일 σ 를 이긴다",
      W.sizing_vol(calm_then_shock) == W.annual_vol(calm_then_shock, 5) > W.annual_vol(calm_then_shock, 20))
check("목표 비율 min(1, 0.2/σ)", W.target_ratio(0.4) == 0.5 and W.target_ratio(0.1) == 1.0)
check("σ ≤ 0 거부", raises(lambda: W.target_ratio(0.0), ValueError))
check("시즌 달 11~4", [m for m in range(1, 13) if W.in_season(date(2027, m, 1))] == [1, 2, 3, 4, 11, 12])
check("ETF 호가단위", (W.etf_tick(1999), W.etf_tick(2000), W.etf_tick(82330)) == (1, 5, 5))
check("매수 한도 = 종가×1.03 이하 유효 호가", W.limit_price(82330, "buy", 0.03) == 84795,
      f"{W.limit_price(82330, 'buy', 0.03)} (84,799.9 → 5원 단위 내림)")
check("매도 한도 = 종가×0.95 이상 유효 호가", W.limit_price(82330, "sell", 0.05) == 78215,
      f"{W.limit_price(82330, 'sell', 0.05)} (78,213.5 → 5원 단위 올림)")
check("2,000원 미만은 1원 단위", W.limit_price(1500, "buy", 0.03) == 1545 and W.limit_price(1500, "sell", 0.05) == 1425)
rnd = random.Random(7)
ok = True
for _ in range(2000):
    c = rnd.uniform(500, 150_000)
    b, s = W.limit_price(c, "buy", 0.03), W.limit_price(c, "sell", 0.05)
    ok &= b <= c * 1.03 + 1e-6 and b % W.etf_tick(b) == 0 and c * 1.03 - b < W.etf_tick(c * 1.03) + 1e-6
    ok &= s >= c * 0.95 - 1e-6 and s % W.etf_tick(s) == 0 and s - c * 0.95 < W.etf_tick(c * 0.95) + 1e-6
check("지정가 한도: 무작위 2,000건 — 한도 안 · 유효 호가 · 한 틱 이내", ok)

# ── 2. 백테스트 동일성 ────────────────────────────────────────────────────────
print("── 2. 백테스트 동일성 ──")
cache = Path(__file__).resolve().parent.parent / "data" / ".long_history" / "069500.json"
if cache.exists():
    kc = [b["close"] for b in json.loads(cache.read_text())]
    rk = [0.0] + [kc[i] / kc[i - 1] - 1 for i in range(1, len(kc))]

    def sig(i, n):   # 페이지 백테스트(prep.py) 의 식 그대로
        return statistics.pstdev(rk[i - n + 1:i + 1]) * math.sqrt(250) if i >= n else None

    diff = [i for i in range(20, len(kc))
            if W.sizing_vol(kc[:i + 1]) != max(sig(i, 20), sig(i, 5))]
    check(f"σ 큰 쪽: {len(kc) - 20}일 전부 페이지 식과 같은 값", not diff, f"다른 날 {diff[:3]}")
else:
    print("  (캐시 없음 — 건너뜀)")

# ── 3. 계획 ───────────────────────────────────────────────────────────────────
print("── 3. 계획 ──")
vol60 = series(30, 80_000, 0.06, 3)       # σ 큰 장
CLOSE = vol60[-1]
MON = date(2026, 12, 7)
p = W.make_plan(vol60, "20261204", MON, held=0, cash=4_000_000)
check("진입: 보유 0 → 밴드와 관계없이 매수", p.side == "buy" and p.forced == "진입", p.reason)
want = math.floor(p.target * 4_000_000 / CLOSE)
check("진입 수량 = 내림(목표 × 평가액 ÷ 종가)", p.qty == want, f"{p.qty} vs {want}")
check("묶이는 돈 = 지정가 × 수량 × (1+수수료) ≤ 현금",
      abs(p.reserve - p.qty * p.limit * (1 + config.WINTER_FEE_RATE)) < 1e-6 and p.reserve <= 4_000_000)

held = round(p.target * 4_000_000 / CLOSE)
cash = 4_000_000 - held * CLOSE
p2 = W.make_plan(vol60, "20261204", MON, held=held, cash=cash)
check("밴드 안 → 매매 없음", p2.side == "" and abs(p2.gap) <= config.WINTER_BAND, p2.reason)

calm = [10_000 * (1.0005 ** i) for i in range(30)]   # σ 작은 장 → 목표 100%
p3 = W.make_plan(calm, "20261204", MON, held=100, cash=3_000_000)
check("밴드 밖 + → 매수", p3.side == "buy" and p3.target == 1.0 and p3.gap > config.WINTER_BAND, p3.reason)
p4 = W.make_plan(vol60, "20261204", MON, held=45, cash=400_000)
exp_sell = int((45 * CLOSE - p4.target * p4.equity) / CLOSE + 0.5)
check("밴드 밖 − → 매도(반올림)", p4.side == "sell" and p4.qty == exp_sell and p4.forced == "", f"{p4.qty} vs {exp_sell}")
check("매도 지정가 = 종가 −5% 한도", p4.limit == W.limit_price(CLOSE, "sell", config.WINTER_SELL_BUFFER))

for cur, side_ in ((0.85, "buy"), (0.92, ""), (1.0, "")):     # 목표 100%: 차이 15%p · 8%p · 0
    eq_ = 4_000_000
    h_ = round(cur * eq_ / calm[-1])
    pb = W.make_plan(calm, "20261204", MON, held=h_, cash=eq_ - h_ * calm[-1])
    check(f"밴드 경계: 지금 {cur:.0%} → {'매수' if side_ else '그대로'}", pb.side == side_, f"차이 {pb.gap:.3f} · {pb.reason}")

MAY = date(2027, 5, 3)
p5 = W.make_plan(calm, "20270430", MAY, held=37, cash=10_000)
check("시즌 밖 + 보유 → 전량 매도", p5.side == "sell" and p5.qty == 37 and p5.forced == "청산", p5.reason)
p6 = W.make_plan(calm, "20270430", MAY, held=0, cash=4_000_000)
check("시즌 밖 + 보유 0 → 할 일 없음", p6.side == "" and p6.target == 0.0)
p6b = W.make_plan(calm[:3], "20270430", MAY, held=0, cash=4_000_000)
check("시즌 밖은 σ 데이터가 없어도 계획 가능", p6b.side == "" and p6b.vol is None)
check("시즌 중 σ 데이터 부족 → 예외", raises(lambda: W.make_plan(calm[:10], "20261204", MON, 0, 4_000_000)))

p7 = W.make_plan(calm, "20261204", MON, held=0, cash=4_000_000)
invested_ratio = p7.qty * calm[-1] / 4_000_000
check("목표 100% → 지정가 한도 때문에 ~97% 까지만", p7.target == 1.0 and 0.96 < invested_ratio < 0.975,
      f"{invested_ratio:.3%}")

rnd = random.Random(11)
bad = []
for k in range(2000):
    cl_ = series(30, rnd.uniform(1_000, 120_000), rnd.uniform(0.001, 0.08), k)
    held_ = rnd.randint(0, 200)
    cash_ = rnd.uniform(-1, 1) * 2_000_000 + 2_000_000
    if held_ * cl_[-1] + cash_ <= 0:
        continue
    pp = W.make_plan(cl_, "20261204", MON, held_, cash_)
    if pp.side == "buy" and pp.reserve > cash_ + 1e-6:
        bad.append(("현금 초과", k))
    if pp.side == "sell" and not 0 < pp.qty <= held_:
        bad.append(("보유 초과 매도", k))
    if pp.side == "" and not pp.forced and abs(pp.gap) > config.WINTER_BAND and pp.qty:
        bad.append(("밴드 밖 무시", k))
    if pp.side == "buy" and pp.gap <= 0:
        bad.append(("부호", k))
check("무작위 2,000건: 현금 초과 없음 · 보유 초과 매도 없음 · 방향 일치", not bad, f"{bad[:3]}")

# ── 4. 날짜 ───────────────────────────────────────────────────────────────────
print("── 4. 날짜 ──")
check("거래일 08:59 → 오늘(장전 동시호가)", W.order_day_for(datetime(2026, 12, 7, 8, 59), open_day) == date(2026, 12, 7))
check("거래일 09:00 → 다음 거래일", W.order_day_for(datetime(2026, 12, 7, 9, 0), open_day) == date(2026, 12, 8))
check("토요일 → 월요일", W.order_day_for(datetime(2026, 12, 5, 15, 0), open_day) == date(2026, 12, 7))
check("휴장일 건너뜀 (12-24 목 저녁 → 12-26 토·27 일 지나 12-28 월)",
      W.order_day_for(datetime(2026, 12, 24, 18, 0), open_day) == date(2026, 12, 28))
check("시즌 끝 경계: 12월 → 2027-05-03(월) 청산",
      W.season_boundary(date(2026, 12, 7), open_day) == (date(2027, 5, 3), False))
check("시즌 시작 경계: 휴일이면 다음 거래일",
      W.season_boundary(date(2026, 10, 20), lambda d: open_day(d) and d != date(2026, 11, 2)) == (date(2026, 11, 3), True))
# 2027-11-01 은 월요일 → 주초가 곧 경계. 2028-11-01 은 수요일 → 그 주는 수요일 하나.
check("CLI: 경계가 주 중간이면 그날로 (2028-10-28 토 → 11-01 수)",
      cli.choose_order_day(datetime(2028, 10, 28, 12, 0), open_day)[0] == date(2028, 11, 1))
check("CLI: 경계 없는 주는 주초 (2026-12-05 토 → 12-07 월)",
      cli.choose_order_day(datetime(2026, 12, 5, 12, 0), open_day) == (date(2026, 12, 7), ""))
check("CLI: 시즌 끝 주 (2027-04-29 목 저녁 → 04-30 금, 경계 05-03 은 다음 주)",
      cli.choose_order_day(datetime(2027, 4, 29, 18, 0), open_day)[0] == date(2027, 4, 30))
days = [d for d in (date(2028, 10, 1) + timedelta(n) for n in range(60)) if open_day(d)]
ds = [d.strftime("%Y%m%d") for d in days]
od = {days[j] for j in bt.order_days(ds, config.WINTER_SEASON_MONTHS)}
# 백테스트 주문일은 CLI 가 주말에 실행했을 때 고르는 날과 같아야 한다
fridays = [d for d in days if d.weekday() == 4]
cli_days = {cli.choose_order_day(datetime(f.year, f.month, f.day, 18, 0), open_day)[0] for f in fridays}
bt_days = {d for d in od if days[0] < d <= max(cli_days)}
check("백테스트 주문일 = CLI 가 금요일 저녁에 고르는 날 (2028-10 ~ 11)", bt_days == cli_days,
      f"bt {sorted(bt_days - cli_days)} cli {sorted(cli_days - bt_days)}")
check("경계 있는 주(2028-10-30 주)는 11-01 하나", date(2028, 11, 1) in od and date(2028, 10, 30) not in od)

bars = [{"date": "20261203", "close": 80_000}, {"date": "20261204", "close": 82_330},
        {"date": "20261207", "close": 81_000}]
check("장중 오늘 봉 제외", W.usable_closes(bars, datetime(2026, 12, 7, 15, 29)) == ([80_000.0, 82_330.0], "20261204"))
check("마감 뒤 오늘 봉 포함", W.usable_closes(bars, datetime(2026, 12, 7, 15, 30))[1] == "20261207")
check("최신순 입력도 정렬", W.usable_closes(list(reversed(bars)), datetime(2026, 12, 8, 8, 0))[0][-1] == 81_000)

# ── 5. 원장 ───────────────────────────────────────────────────────────────────
print("── 5. 원장 ──")
L0 = W.new_ledger(4_000_000, date(2026, 12, 7), date(2026, 12, 6))
check("원금 0 이하 거부", raises(lambda: W.new_ledger(0, MON)))


def fill(d, odno, side, qty, avg):
    return {"date": d, "odno": odno, "side": side, "qty": qty, "amount": qty * avg, "avg": avg}


f1 = fill("20261207", "001", "buy", 15, 82_000)
f_old = fill("20261204", "000", "buy", 5, 82_330)          # 시작일 전 — 단기 매매 시절 체결
L1 = W.merge_fills(L0, [f_old, f1], ("20261207", "20261207"))
check("시작일 전 체결 제외 · 구간 체결 편입", L1["fills"] == [f1] and L1["synced"] == "20261207")
check("입력 원장은 바뀌지 않는다", L0["fills"] == [])
check("구간이 시작일 앞까지 넓어도 시작일 전 체결은 제외",
      W.merge_fills(L0, [f_old, f1], ("20261201", "20261207"))["fills"] == [f1])
q, c = W.position(L1)
check("수량 · 현금 (수수료 추정 포함)", q == 15 and abs(c - (4_000_000 - 15 * 82_000 * (1 + config.WINTER_FEE_RATE))) < 1e-6,
      f"{q} {c:,.1f}")
f2 = fill("20261214", "002", "sell", 3, 85_000)
L2 = W.merge_fills(L1, [f1, f2], ("20261207", "20261214"))
q2, c2 = W.position(L2)
check("매도 반영", q2 == 12 and abs(c2 - (c + 3 * 85_000 * (1 - config.WINTER_FEE_RATE))) < 1e-6)
check("구간 밖 기존 체결은 유지", W.merge_fills(L2, [], ("20261215", "20261216"))["fills"] == L2["fills"])
check("구간 안 체결이 조회에서 사라지면 거부", raises(lambda: W.merge_fills(L2, [f1], ("20261207", "20261214"))))
check("수량이 줄면 거부",
      raises(lambda: W.merge_fills(L2, [f1, dict(f2, qty=2, amount=170_000)], ("20261207", "20261214"))))
grown = W.merge_fills(L2, [f1, dict(f2, qty=4, amount=340_000)], ("20261214", "20261214"))
check("같은 주문 수량이 늘면(늦은 체결) 갱신", W.position(grown)[0] == 11)
check("투입 = 원금 + 입출금 (분배금 제외)",
      W.invested(W.add_adjustment(W.add_adjustment(L2, 41_000, "1월 분배금", "dividend", MON),
                                  500_000, "추가 입금", "deposit", MON)) == 4_500_000)
check("분배금 조정은 현금에 더해진다",
      abs(W.position(W.add_adjustment(L2, 41_000, "x", "dividend", MON))[1] - (c2 + 41_000)) < 1e-6)
check("조정 검증 (0 · 음수 분배금 · 알 수 없는 종류)",
      raises(lambda: W.add_adjustment(L2, 0, "x", "fix", MON))
      and raises(lambda: W.add_adjustment(L2, -1, "x", "dividend", MON))
      and raises(lambda: W.add_adjustment(L2, 1, "x", "bonus", MON)))

with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "w.json")
    W.save(L2, path)
    check("저장 → 읽기 동일", W.load(path) == L2)
    with patch("json.dump", side_effect=RuntimeError("디스크")):
        try:
            W.save(L0, path)
        except RuntimeError:
            pass
    check("쓰다 실패하면 이전 파일 유지 · 임시 파일 없음", W.load(path) == L2 and os.listdir(tmp) == ["w.json"])
    check("없는 원장 → None", W.load(os.path.join(tmp, "none.json")) is None)

plan_buy = W.make_plan(vol60, "20261204", MON, 0, 4_000_000)
LP = W.record_plan(L0, plan_buy, date(2026, 12, 6))
check("지난 계획: 주문일 전이면 결과 없음", W.last_plan_result(LP, date(2026, 12, 6)) is None)
check("지난 계획: 미체결", "미체결" in W.last_plan_result(LP, MON))
LPf = W.merge_fills(LP, [fill("20261207", "009", "buy", plan_buy.qty, 82_000)], ("20261207", "20261207"))
check("지난 계획: 전량 체결 ✓", "✓" in W.last_plan_result(LPf, MON))
LPp = W.merge_fills(LP, [fill("20261207", "009", "buy", plan_buy.qty - 1, 82_000)], ("20261207", "20261207"))
check("지난 계획: 일부 체결", "일부" in W.last_plan_result(LPp, MON))

# ── 6. 체결 조회 ──────────────────────────────────────────────────────────────
print("── 6. 체결 조회 ──")
rows = [
    {"ord_dt": "20261207", "odno": "0000002", "sll_buy_dvsn_cd": "02", "pdno": "069500", "tot_ccld_qty": "15",
     "tot_ccld_amt": "1230000", "avg_prvs": "82000"},
    {"ord_dt": "20261207", "odno": "0000001", "sll_buy_dvsn_cd": "01", "pdno": "069500", "tot_ccld_qty": "2",
     "tot_ccld_amt": "164000", "avg_prvs": "82000"},
    {"ord_dt": "20261207", "odno": "0000003", "sll_buy_dvsn_cd": "02", "pdno": "114800", "tot_ccld_qty": "9",
     "tot_ccld_amt": "9000", "avg_prvs": "1000"},
    {"ord_dt": "20261207", "odno": "0000004", "sll_buy_dvsn_cd": "02", "pdno": "069500", "tot_ccld_qty": "0",
     "tot_ccld_amt": "0", "avg_prvs": "0"},
]
parsed = api.parse_fill_rows(rows, "069500")
check("다른 종목 · 0주 제외, 매매구분 · 주문번호순",
      [(f["odno"], f["side"], f["qty"]) for f in parsed] == [("0000001", "sell", 2), ("0000002", "buy", 15)], f"{parsed}")
with patch.object(api, "_request", return_value={"output1": [rows[0]] * 100}):
    check("100행(한 쪽) 이상이면 잘린 결과를 쓰지 않고 예외",
          raises(lambda: api.get_daily_fills("069500", "20261201", "20261207"), api.KisApiError))
with patch.object(api, "_request", return_value={"output1": rows}) as rq:
    api.get_daily_fills("069500", "20261201", "20261207")
    check("조회는 GET · 체결분만(CCLD_DVSN 01) · 전체 매매구분",
          rq.call_args.args[0] == "GET" and rq.call_args.kwargs["params"]["CCLD_DVSN"] == "01"
          and rq.call_args.kwargs["params"]["SLL_BUY_DVSN_CD"] == "00")

# ── 7. CLI ────────────────────────────────────────────────────────────────────
print("── 7. CLI ──")


class Broker:
    """조회 함수만 있는 가짜 계좌. 주문 함수는 호출되면 실패로 기록한다."""

    def __init__(self, closes, start_day):
        self.qty, self.fills, self.order_calls = 0, [], []
        d, self.bars = start_day, []
        for c_ in closes:
            while not open_day(d):
                d -= timedelta(1)
            self.bars.append({"date": d.strftime("%Y%m%d"), "open": c_, "high": c_, "low": c_, "close": c_, "volume": 1})
            d -= timedelta(1)

    def patches(self):
        def order(*a, **k):
            self.order_calls.append(a)
            raise AssertionError("주문 함수 호출")
        p_ = [patch.object(api, "get_daily_ohlcv_range", lambda code, start, end=None: list(self.bars)),
              patch.object(api, "get_holdings", lambda: {"069500": {"name": "KODEX 200", "qty": self.qty, "avg_price": 1}}
                           if self.qty else {}),
              patch.object(api, "get_daily_fills", lambda code, lo, hi: [f for f in self.fills if lo <= f["date"] <= hi]),
              patch.object(api, "get_orderable_cash", lambda code, price, market_order: {
                  "주문가능현금": 4_892_697, "최대매수금액": 4_892_697, "최대매수수량": int(4_892_697 // price), "계산단가": price}),
              patch.object(api, "get_cash_balance", lambda: {"예수금": 4_892_697.0, "주문가능금액": 4_892_697.0,
                                                             "총평가금액": 0, "순자산": 0}),
              patch.object(cli, "is_open_day", open_day)]
        p_ += [patch.object(api, n, order) for n in dir(api)
               if n.startswith(("buy_", "sell_", "cancel_", "place_", "modify_")) and callable(getattr(api, n))]
        return p_


def run(argv, now, broker):
    out = io.StringIO()
    with ExitStack() as es:
        for p_ in broker.patches():
            es.enter_context(p_)
        with redirect_stdout(out):
            rc = cli.main(argv, now=now)
    return rc, out.getvalue()


newest_first = list(reversed(vol60))      # 가짜 일봉: 12-04(금) 가 마지막
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "winter.json")
    br = Broker(newest_first, date(2026, 12, 4))
    sat = datetime(2026, 12, 5, 10, 0)
    rc, out = run(["--ledger", path, "init", "--capital", "4000000"], sat, br)
    check("init", rc == 0 and W.load(path)["start"] == "20261205", out.strip().splitlines()[0])
    rc, out = run(["--ledger", path, "init", "--capital", "4000000"], sat, br)
    check("init 두 번 거부", rc == 1 and "이미" in out)

    rc, out = run(["--ledger", path, "plan"], sat, br)
    exp = W.make_plan(vol60, "20261204", MON, 0, 4_000_000)
    check("plan: 월요일 진입 매수 수량 · 지정가 출력",
          rc == 0 and f"매수  KODEX 200 (069500)  {exp.qty}주  지정가 {exp.limit:,}원" in out, out[-400:] if rc else "")
    lp = W.load(path)["last_plan"]
    check("plan: 지난 계획 저장", lp["order_day"] == "20261207" and lp["qty"] == exp.qty and lp["side"] == "buy")
    check("plan: 금요일 종가 = 전 거래일 → 종가 경고 없음", "가장 최근 종가" not in out)

    # 월요일 체결 → 화요일 장 마감 뒤 plan
    br.fills = [fill("20261207", "0000777", "buy", exp.qty, round(vol60[-1]))]
    br.qty = exp.qty
    br.bars = [dict(br.bars[0], date="20261208"), dict(br.bars[0], date="20261207")] + br.bars
    rc, out = run(["--ledger", path, "plan"], datetime(2026, 12, 8, 18, 0), br)
    check("체결 자동 수집 → 원장 수량 = 계좌", rc == 0 and W.position(W.load(path))[0] == exp.qty, out[-300:] if rc else "")
    check("지난 계획 결과 ✓ 표시", "체결 " + str(exp.qty) + "주 ✓" in out)

    # 원장 밖 매매 — 계좌만 1주 더
    before = Path(path).read_text()
    br.qty = exp.qty + 1
    rc, out = run(["--ledger", path, "plan"], datetime(2026, 12, 8, 18, 0), br)
    check("계좌 ≠ 원장 → 계획 없음 · 종료코드 1", rc == 1 and "계획을 내지 않았습니다" in out and "▶" not in out)
    check("계좌 ≠ 원장 → 원장 파일 그대로", Path(path).read_text() == before)
    br.qty = exp.qty

    br.bars = [dict(br.bars[0], date="20261209")] + br.bars    # 하루 뒤 → 저장했다면 last_plan 이 바뀐다
    rc, out = run(["--ledger", path, "plan", "--no-save"], datetime(2026, 12, 9, 18, 0), br)
    check("--no-save 는 원장을 바꾸지 않는다", rc == 0 and Path(path).read_text() == before)
    rc, out = run(["--ledger", path, "plan"], datetime(2026, 12, 9, 18, 0), br)
    check("(대조) 저장하면 지난 계획 주문일이 바뀐다", W.load(path)["last_plan"]["order_day"] == "20261210")
    rc, out = run(["--ledger", path, "status"], datetime(2026, 12, 8, 18, 0), br)
    check("status: 체결 목록", rc == 0 and "0000777" in out)
    rc, out = run(["--ledger", path, "adjust", "--amount", "41000", "--kind", "dividend", "--reason", "분배금"],
                  datetime(2026, 12, 8, 18, 0), br)
    check("adjust: 분배금 → 현금 증가", rc == 0 and W.load(path)["adjustments"][0]["amount"] == 41_000)
    check("어떤 명령도 주문 함수를 부르지 않았다", br.order_calls == [], f"{br.order_calls}")

src = "\n".join(Path(f).read_text() for f in (cli.__file__, W.__file__))
banned = [n for n in ("buy_market_order", "sell_market_order", "buy_limit_order", "sell_limit_order", "cancel_order",
                      '"POST"', "order-cash", "order-rvsecncl") if n in src]
check("소스에 주문 API 이름이 없다 (조회 전용)", not banned, f"{banned}")

print()
if fails:
    print(f"❌ 실패 {len(fails)}건: {fails}")
    sys.exit(1)
print("✅ 전부 통과")
