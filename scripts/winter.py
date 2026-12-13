"""겨울 보유 · 변동성 비례 — 주간 계획 CLI. **조회 전용**: KIS 에 주문을 내지 않는다, 주문은 사람이 앱에서.

    python -m scripts.winter init --capital 4000000 [--start 2026-12-07]
    python -m scripts.winter plan [--day 2026-12-07] [--no-save]   # 매주 주말 — 다음 주문 한 건
    python -m scripts.winter status                                 # 슬리브 평가 · 체결 기록
    python -m scripts.winter adjust --amount 41000 --kind dividend --reason "1월 분배금"

쓰는 KIS API 는 전부 조회(GET)다: 일봉 · 잔고 · 매수가능 · 일별주문체결 · 휴장일.
규칙과 원장 계산은 `core/winter.py`, 근거는 `scripts/_check_seasonal_long.py` 와 config 의 WINTER_* 주석.
`--ledger PATH` 로 다른 원장 파일을 쓸 수 있다(검토용).
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timedelta

import config
from core import kis_api as api
from core import winter as W
from core.market_calendar import is_open_day

CODE = config.WINTER_CODE
NAME = "KODEX 200"
WEEKDAY = "월화수목금토일"


def _won(x: float) -> str:
    return f"{x:,.0f}"


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _day(d: date) -> str:
    return f"{d:%Y-%m-%d}({WEEKDAY[d.weekday()]})"


def _ymd(s: str) -> date:
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def _parse_day(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def prev_open_day(d: date, open_day) -> date:
    for _ in range(30):
        d -= timedelta(days=1)
        if open_day(d):
            return d
    raise W.WinterError(f"{d} 이전 30일 안에 거래일이 없다")


def choose_order_day(now: datetime, open_day, explicit: date | None = None) -> tuple[date, str]:
    """(주문일, 비고). 기본은 다음 주문 가능 거래일. 그 주 안에 시즌 경계가 있으면 경계일 하나로 옮긴다.

    백테스트(`_check_seasonal_long.order_days`)와 같은 규칙이다 — 경계가 있는 주에는 주초 조정을 건너뛰고
    경계일에 한 번만 주문한다(청산 직전에 사고팔지 않게).
    """
    if explicit:
        return explicit, "지정한 날"
    d = W.order_day_for(now, open_day)
    boundary, entering = W.season_boundary(d, open_day)
    if boundary.isocalendar()[:2] == d.isocalendar()[:2]:
        return boundary, f"이번 주 시즌 {'시작' if entering else '끝'} — 주초 대신 이날 한 번만 주문합니다"
    return d, ""


class Context:
    """plan · status 가 공유하는 조회 결과."""

    def __init__(self, ledger: dict, now: datetime, order_day: date, note: str, open_day):
        self.now, self.order_day, self.note = now, order_day, note
        today = now.date()
        lo, hi = W.sync_window(ledger, today)
        if lo <= hi:
            ledger = W.merge_fills(ledger, api.get_daily_fills(CODE, lo, hi), (lo, hi))
        self.ledger = ledger
        self.held, self.cash = W.position(ledger)
        holdings = api.get_holdings()
        self.account_qty = int(holdings.get(CODE, {}).get("qty", 0))
        bars = api.get_daily_ohlcv_range(CODE, (today - timedelta(days=config.WINTER_HISTORY_DAYS)).strftime("%Y%m%d"))
        self.closes, self.close_date = W.usable_closes(bars, now)
        self.expected_close = prev_open_day(order_day, open_day)
        self.open_day = open_day

    def check_account(self) -> None:
        if self.account_qty != self.held:
            raise W.WinterError(
                f"계좌의 {NAME} {self.account_qty}주 ≠ 원장 {self.held}주 — 계획을 내지 않았습니다.\n"
                f"     원장은 시작일({self.ledger['start']}) 이후 이 계좌의 {CODE} 체결만 셉니다. 원장 밖에서 이 종목을\n"
                f"     사고팔았거나(다른 용도 보유는 다른 계좌로), 시작일 전에 산 수량이 남아 있으면 이렇게 됩니다.\n"
                f"     `status` 로 원장 체결 목록을 앱 체결 내역과 대조해 보세요")


# ── 출력 ──────────────────────────────────────────────────────────────────────

def print_sleeve(ctx: Context) -> None:
    lg = ctx.ledger
    close = ctx.closes[-1]
    equity = ctx.held * close + ctx.cash
    inv = W.invested(lg)
    print(f"\n■ 슬리브 — 원금 {_won(lg['capital'])}원 · 시작 {_day(_ymd(lg['start']))} · 원장 {len(lg['fills'])}건 체결")
    print(f"  {NAME} {ctx.held}주 × {_won(close)} = {_won(ctx.held * close)}원 · 현금 {_won(ctx.cash)}원 · "
          f"평가 {_won(equity)}원 (투입 {_won(inv)}원 대비 {(equity / inv - 1) * 100:+.1f}%)")
    print(f"  계좌 {NAME} {ctx.account_qty}주 {'= 원장 ✓' if ctx.account_qty == ctx.held else '≠ 원장 ✗'}")
    res = W.last_plan_result(lg, ctx.now.date())
    if res:
        print(f"  {res}")


def print_signal(plan: W.Plan) -> None:
    v20, v5 = (plan.vol_by_window.get(n) for n in config.WINTER_VOL_WINDOWS)
    print(f"\n■ 신호 — {_day(_ymd(plan.close_date))} 종가 {_won(plan.close)}원")
    if plan.vol is not None:
        print(f"  σ 20일 {_pct(v20)} · 5일 {_pct(v5)} → σ {_pct(plan.vol)} (큰 쪽)")
    months = "~".join(str(m) for m in (config.WINTER_SEASON_MONTHS[0], config.WINTER_SEASON_MONTHS[-1]))
    if plan.season:
        print(f"  목표 비율 = min(1, {_pct(config.WINTER_TARGET_VOL)} ÷ {_pct(plan.vol)}) = {_pct(plan.target)}"
              f"   (주문일 {_day(plan.order_day)} → {months}월 보유 기간)")
    else:
        print(f"  목표 비율 0%   (주문일 {_day(plan.order_day)} → {months}월 밖, 쉬는 기간)")
    print(f"  지금 비율 {_pct(plan.current)} → 차이 {plan.gap * 100:+.1f}%p (밴드 ±{config.WINTER_BAND * 100:.0f}%p)")


def print_order(plan: W.Plan, ctx: Context, orderable: dict | None) -> None:
    print(f"\n■ 주문 — {_day(plan.order_day)} 장 시작 전" + (f"  ({ctx.note})" if ctx.note else ""))
    if not plan.side:
        print(f"  매매 없음 — {plan.reason}")
        return
    act = "매수" if plan.side == "buy" else "매도"
    buf = config.WINTER_BUY_BUFFER if plan.side == "buy" else -config.WINTER_SELL_BUFFER
    print(f"  ▶ {act}  {NAME} ({CODE})  {plan.qty}주  지정가 {_won(plan.limit)}원   [{plan.reason}]")
    print(f"  · 넣는 때: {_day(plan.order_day)} 08:20~09:00 일반 주문(08:20 접수 시작 · 08:30~09:00 동시호가 · 09:00 시가 체결),"
          f" 또는 예약주문(15:40 ~ 다음 영업일 07:30, 23:40~00:10 불가 · 08:20 에 본주문으로 전환)."
          f" 주문 구분은 '지정가'(장전 시간외 · 시간외 종가가 아님)")
    print(f"  · 지정가 = {_ymd(plan.close_date):%m-%d} 종가 {_won(plan.close)}원 {buf * 100:+.0f}% 한도입니다. 시가가 이 안이면 "
          f"시가로 체결됩니다(동시호가는 한 가격).")
    print(f"  · 시가가 한도 밖이면 체결되지 않습니다 — 그대로 두면 장 마감 때 자동 취소, 다음 plan 이 다시 계산합니다."
          f" 예약주문은 체결 여부를 앱에서 한 번 확인하세요")
    if plan.side == "buy":
        line = f"  · 예상 금액 {_won(plan.amount)}원(종가 기준) · 주문 때 묶이는 돈 {_won(plan.reserve)}원"
        if orderable is not None:
            ok = orderable["최대매수수량"] >= plan.qty
            line += f" · 계좌 최대 매수 {orderable['최대매수수량']}주 {'✓' if ok else '✗'}"
        print(line)
        if orderable is not None and orderable["최대매수수량"] < plan.qty:
            print(f"  ⚠️  지금 계좌 예수금으로는 {orderable['최대매수수량']}주까지만 주문할 수 있습니다 — 파킹 상품(단기채권 ETF ·"
                  f" CMA 등)에 있는 돈은 **하루 전까지** 현금화하세요. 장전 동시호가에는 같은 날 매도 대금을 쓸 수 없습니다.")
    else:
        print(f"  · 예상 금액 {_won(plan.amount)}원(종가 기준) · 매도 대금은 같은 계좌 예수금으로 남습니다")
    for w in plan.warnings:
        print(f"  ⚠️  {w}")


def print_schedule(plan: W.Plan, ctx: Context) -> None:
    od = plan.order_day
    nxt = W.next_open_day(od, ctx.open_day)
    while nxt.isocalendar()[:2] == od.isocalendar()[:2]:
        nxt = W.next_open_day(nxt, ctx.open_day)
    boundary, entering = W.season_boundary(od, ctx.open_day)
    print("\n■ 다음 일정")
    print(f"  다음 plan: {_day(prev_open_day(nxt, ctx.open_day))} 장 마감(15:30) 뒤 ~ {_day(nxt)} 08:30 전")
    if entering:
        print(f"  시즌 시작: {_day(boundary)} 장 전에 진입 매수 — 그 주에는 그날 한 번만 주문합니다."
              f" 파킹해 둔 돈은 하루 전까지 예수금으로.")
    else:
        print(f"  시즌 끝: {_day(boundary)} 장 전에 전량 매도 — 그 주에는 그날 한 번만 주문합니다."
              f" 이후 10월까지 이 돈은 쉽니다(단기채권 ETF · CMA 등은 직접, 이자는 `adjust --kind dividend`).")
    print("  (휴장일은 약 3주 앞까지만 반영됩니다 — 날짜가 멀면 평일 기준 추정)")


# ── 명령 ──────────────────────────────────────────────────────────────────────

def _load(path: str) -> dict:
    lg = W.load(path)
    if lg is None:
        raise W.WinterError(f"원장이 없습니다 ({path}) — 먼저 `init --capital 4000000`")
    return lg


def cmd_init(args, now: datetime) -> int:
    if W.load(args.ledger) is not None:
        raise W.WinterError(f"원장이 이미 있습니다 ({args.ledger}) — 새로 시작하려면 파일을 옮긴 뒤 다시 실행하세요")
    start = _parse_day(args.start) if args.start else now.date()
    held = int(api.get_holdings().get(CODE, {}).get("qty", 0))
    if held:
        raise W.WinterError(f"계좌에 {NAME} {held}주가 이미 있습니다 — 원장은 시작일 이후 체결만 세므로 대조가 맞지 않습니다. "
                            f"이 계좌에서 먼저 정리하거나 다른 계좌를 쓰세요")
    bal = api.get_cash_balance()
    ledger = W.new_ledger(args.capital, start, now.date())
    W.save(ledger, args.ledger)
    print(f"원장 생성: {args.ledger}")
    print(f"  원금 {_won(args.capital)}원 · 시작일 {_day(start)} (이날부터의 {CODE} 체결을 원장에 넣습니다)")
    print(f"  계좌 예수금 {_won(bal['예수금'])}원 · 주문가능 {_won(bal['주문가능금액'])}원")
    if bal["주문가능금액"] < args.capital:
        print(f"  ⚠️  계좌 주문가능금액이 원금보다 적습니다 — 파킹 상품에 있다면 매수 전날까지 현금화하세요")
    print("  다음: `python -m scripts.winter plan`")
    return 0


def cmd_plan(args, now: datetime) -> int:
    ledger = _load(args.ledger)
    order_day, note = choose_order_day(now, is_open_day, _parse_day(args.day) if args.day else None)
    ctx = Context(ledger, now, order_day, note, is_open_day)
    print(f"겨울 보유 · 변동성 비례 — {NAME} ({CODE}) · 조회 전용 · {now:%Y-%m-%d %H:%M}")
    ctx.check_account()
    plan = W.make_plan(ctx.closes, ctx.close_date, order_day, ctx.held, ctx.cash)
    orderable = api.get_orderable_cash(CODE, price=plan.limit, market_order=False) if plan.side == "buy" else None
    print_sleeve(ctx)
    print_signal(plan)
    if _ymd(ctx.close_date) != ctx.expected_close:
        print(f"  ⚠️  가장 최근 종가가 {_day(_ymd(ctx.close_date))} 입니다 — 주문일 전 거래일 "
              f"{_day(ctx.expected_close)} 장 마감(15:30) 뒤에 다시 실행하면 그날 종가로 계산합니다")
    print_order(plan, ctx, orderable)
    print_schedule(plan, ctx)
    if args.no_save:
        print("\n(--no-save: 원장을 저장하지 않았습니다)")
    else:
        W.save(W.record_plan(ctx.ledger, plan, now.date()), args.ledger)
    return 0


def cmd_status(args, now: datetime) -> int:
    ledger = _load(args.ledger)
    ctx = Context(ledger, now, W.order_day_for(now, is_open_day), "", is_open_day)
    print(f"겨울 보유 · 변동성 비례 — {NAME} ({CODE}) · {now:%Y-%m-%d %H:%M} · {_day(_ymd(ctx.close_date))} 종가 평가")
    print_sleeve(ctx)
    lg = ctx.ledger
    print(f"\n■ 체결 (원장 · KIS 일별주문체결에서 자동 수집, 마지막 수집 {lg.get('synced') or '-'})")
    for f in lg["fills"]:
        print(f"  {_ymd(f['date'])}  {'매수' if f['side'] == 'buy' else '매도'} {f['qty']:>4d}주 × {_won(f['avg']):>7s}"
              f" = {_won(f['amount']):>10s}원  주문 {f['odno']}")
    if not lg["fills"]:
        print("  (없음)")
    if lg["adjustments"]:
        print("\n■ 현금 조정")
        for a in lg["adjustments"]:
            print(f"  {a['date']}  {a['kind']:8s} {a['amount']:+12,.0f}원  {a['reason']}")
    if ctx.account_qty != ctx.held:
        print("\n  ⛔ 계좌 수량과 원장 수량이 다릅니다 — plan 은 이 상태에서 계획을 내지 않습니다")
        return 1
    if not args.no_save:
        W.save(ctx.ledger, args.ledger)
    return 0


def cmd_adjust(args, now: datetime) -> int:
    ledger = _load(args.ledger)
    out = W.add_adjustment(ledger, args.amount, args.reason, args.kind, now.date())
    W.save(out, args.ledger)
    held, cash = W.position(out)
    print(f"조정 기록: {args.kind} {args.amount:+,.0f}원 ({args.reason}) → 슬리브 현금 {_won(cash)}원")
    return 0


def main(argv: list[str] | None = None, now: datetime | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.winter", description="겨울 보유 · 변동성 비례 (조회 전용)")
    p.add_argument("--ledger", default=W.LEDGER_FILE)
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", help="원장 생성")
    i.add_argument("--capital", type=float, required=True)
    i.add_argument("--start", help="이날부터의 체결을 원장에 넣는다 (YYYY-MM-DD, 기본 오늘)")
    pl = sub.add_parser("plan", help="다음 주문 한 건 (주문은 내지 않는다)")
    pl.add_argument("--day", help="주문일 지정 (YYYY-MM-DD)")
    pl.add_argument("--no-save", action="store_true")
    st = sub.add_parser("status", help="슬리브 평가 · 체결 기록")
    st.add_argument("--no-save", action="store_true")
    a = sub.add_parser("adjust", help="슬리브 현금 조정 (분배금 · 입출금 · 수수료 차이)")
    a.add_argument("--amount", type=float, required=True)
    a.add_argument("--kind", choices=("dividend", "deposit", "fix"), required=True)
    a.add_argument("--reason", required=True)
    args = p.parse_args(argv)
    now = now or datetime.now()
    try:
        return {"init": cmd_init, "plan": cmd_plan, "status": cmd_status, "adjust": cmd_adjust}[args.cmd](args, now)
    except W.WinterError as e:
        print(f"\n  ⛔ {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
