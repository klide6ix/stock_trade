"""월 리밸런싱 CLI — 로컬에서 월 1회 수동 실행 (설계: docs/rebalance-design.md).

    python -m scripts.rebalance init --capital 3000000 [--strategy ivol_trend|static]
    python -m scripts.rebalance deposit --amount 500000   # 슬리브에 현금 추가 (다음 execute 에 투자)
    python -m scripts.rebalance dividend --amount 41000 [--code 148070]   # ETF 분배금(세후) 재투자 기록
    python -m scripts.rebalance status     # 원장 · 계좌 대조 · 현재 비중 vs 목표
    python -m scripts.rebalance plan       # 목표 비중 · 주문 계획 · 오차 · 경고 (주문 없음)
    python -m scripts.rebalance execute    # plan 출력 → y 확인 → 매도 → 매수 → 기록

**기본은 dry-run** 이다. 주문은 `execute` + 계획 확인 프롬프트에 `y` 를 입력해야만 나간다(`--yes` 없음).
`--ledger PATH` 로 다른 원장 파일을 쓸 수 있다(검토 · 모의투자용).
"""
from __future__ import annotations

import argparse
import sys
import unicodedata
from datetime import date, datetime

import config
from core import kis_api as api
from core.logger import log
from core.rebalance import executor as ex
from core.rebalance import ledger as lg
from core.rebalance import strategy as rs
from core.rebalance.planner import Plan, current_weights, unpriced, valuation
from core.rebalance.universe import KEYS, UNIVERSE


def _pad(text: str, width: int) -> str:
    """한글(전각) 2칸으로 세어 왼쪽 정렬 — `f"{s:<20s}"` 는 한글 폭을 1칸으로 센다."""
    w = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    return text + " " * max(0, width - w)


def _won(x: float) -> str:
    return f"{x:,.0f}"


def _pct(x: float) -> str:
    return f"{x * 100:5.1f}%"


def print_signal(snap: ex.Snapshot) -> None:
    strat = snap.ledger["strategy"]
    print(f"\n■ 목표 비중 — 전략 {strat} · 비중 결정일 {snap.signal_date or '?'} 종가 (공통 거래일 {len(next(iter(snap.closes.values()), []))}개)")
    if snap.weight_error_msg:
        print(f"  ⛔ {snap.weight_error_msg}")
        return
    vols = rs.risk_vols(snap.closes) if strat == rs.IVOL_TREND else {}
    trends = rs.trend_states(snap.closes) if strat == rs.IVOL_TREND else {}
    for k in KEYS:
        spec = UNIVERSE[k]
        extra = ""
        if k in vols:
            close, ma = trends.get(k, (0, 0))
            state = "추세 이탈 → C" if close < ma else "추세 유지"
            extra = f"  σ60 {vols[k] * 100:4.1f}% · 종가 {_won(close)} / 200일선 {_won(ma)} ({state})"
        print(f"  {k} {_pad(spec.name, 20)} {_pct(snap.weights.get(k, 0.0))}{extra}")


def print_plan(plan: Plan, title: str = "주문 계획") -> None:
    print(f"\n■ {title} — 슬리브 평가액 {_won(plan.equity)}원 (현금 {_won(plan.cash)}원, 보유는 매수1호가 평가)")
    print(f"  {_pad('종목', 23)}{'목표':>6s}{'목표금액':>12s}{'보유':>6s}{'목표수량':>8s}{'매매':>7s}{'단가':>10s}{'금액':>12s}  비고")
    for l in plan.lines:
        act = {"buy": "매수", "sell": "매도"}.get(l.side, "-")
        note = l.blocked or l.skipped
        print(f"  {l.key} {_pad(l.name, 21)}{_pct(l.target_weight):>7s}{_won(l.target_amount):>12s}{l.held:>6d}"
              f"{l.target_qty:>8d}{(f'{act} {abs(l.delta)}' if l.delta else '-'):>7s}"
              f"{_won(l.price):>10s}{(_won(l.amount) if l.delta else '-'):>12s}  {note}")
    print(f"  예상 잔여 현금 {_won(plan.cash_after)}원 · 정수 주 비중 오차 {plan.weight_error * 100:.1f}%p")
    if plan.orders:
        print("  실행 순서: " + " → ".join(f"{'매도' if l.side == 'sell' else '매수'} {l.name} {abs(l.delta)}주"
                                         for l in plan.orders))
    else:
        print("  매매 없음")
    for w in plan.warnings:
        print(f"  ⚠️  {w}")


def print_blockers(items: list[str]) -> None:
    for b in items:
        print(f"  ⛔ {b}")


def dividend_notes(ledger: dict) -> list[str]:
    """`plan` · `execute` 전 안내 — 분배금은 기록하지 않으면 계좌 현금으로 조용히 남는다(오류도 안 난다)."""
    since = lg.last_run_date(ledger)
    recent = lg.dividends_since(ledger, since) if since else lg.dividends(ledger)
    if recent:
        got = ", ".join(f"{d['date']} {d.get('code') or '-'} {_won(d['amount'])}원" for d in recent)
        head = f"{since} 이후 기록된 분배금 {len(recent)}건 ({got})"
    else:
        head = f"{since or '시작'} 이후 기록된 분배금 없음"
    return [f"{head} — 증권 앱 거래내역에서 분배금 입금을 확인하고, 빠진 것은 "
            f"`dividend --amount <세후 실수령액> --code <종목>` 으로 기록한 뒤 실행한다"]


def timing_notes(ledger: dict, now: datetime, open_day=None) -> list[str]:
    """실행 시점 안내 — 막지는 않는다. 중요한 건 '매달 한 번, 간격 한 달 안팎' 이다.

    그달 안의 날짜(첫 거래일 · 마지막 거래일 · 며칠 늦게)는 성과 차이가 잡음 수준이었지만(Sharpe 1.19~1.33),
    달을 건너뛰면 200일선 판정이 늦어진다(2개월 주기: A 의 MDD -9.1% → -13.0%). 스크립트는 같은 달 두 번만
    막으므로 11-30 → 12-01(1일) · 12-01 → 1-29(59일) 같은 간격은 여기서 알린다. 실행 시점을 월초나 월말 한쪽으로
    고정하면 간격이 저절로 한 달 안팎이 된다.

    Args:
        open_day: 개장일 판정 함수(테스트용). 기본은 `is_open_day`.
    """
    notes = []
    today = now.date()
    gap = lg.run_gap(ledger, today)
    if gap:
        last, days = gap
        lo, hi = config.REBALANCE_INTERVAL_DAYS
        if days < lo:
            notes.append(f"지난 실행 {last} 후 {days}일 — 간격이 짧다(거의 같은 리밸런싱을 반복한다). "
                         f"실행 시점을 월초 또는 월말 한쪽으로 고정하면 간격이 한 달 안팎이 된다")
        elif days > hi:
            notes.append(f"지난 실행 {last} 후 {days}일 — 한 달 이상 건너뛴 셈이다(그만큼 200일선 판정이 늦었다). "
                         f"오늘 실행하고, 다음부터는 매달 같은 시점으로")
    first, last_day = ex.month_position(today, open_day)
    if not (first or last_day):
        notes.append("오늘은 이달 첫 거래일도 마지막 거래일도 아니다 — 그대로 실행해도 되지만(그달 안 날짜 차이는 "
                     "잡음 수준), 매달 같은 시점(첫 거래일 또는 마지막 거래일)으로 고정하는 것을 권한다")
    return notes


# ── 명령 ──────────────────────────────────────────────────────────────────────

def cmd_init(args) -> int:
    if lg.load(args.ledger) is not None:
        print(f"⛔ 원장이 이미 있다: {args.ledger} — 다시 만들려면 파일을 직접 옮긴 뒤 실행한다")
        return 1
    if args.strategy not in rs.STRATEGIES:
        print(f"⛔ 전략은 {rs.STRATEGIES} 중 하나")
        return 1
    holdings = api.get_holdings()
    overlap = lg.outside_holdings(holdings)
    if overlap:
        print("⛔ 계좌에 이미 유니버스 종목이 있다 — 슬리브와 평단이 섞이므로 시작하지 않는다: " + ", ".join(overlap))
        return 1
    orderable = float(api.get_orderable_cash(UNIVERSE["K"].trade_code)["주문가능현금"])
    if args.capital > orderable:
        print(f"⛔ 운용 자금 {_won(args.capital)}원 > 계좌 주문가능현금 {_won(orderable)}원")
        return 1
    ledger = lg.new_ledger(args.capital, args.strategy)
    lg.save(ledger, args.ledger)
    log(f"[리밸런싱] 원장 생성 — 자금 {_won(args.capital)}원 · 전략 {args.strategy} ({args.ledger})")
    print(f"✅ 원장 생성: {args.ledger} — 자금 {_won(args.capital)}원 · 전략 {args.strategy} "
          f"(계좌 주문가능현금 {_won(orderable)}원)")
    return 0


def cmd_deposit(args) -> int:
    """슬리브에 현금을 더한다 — 원장 기록만 하고 주문은 내지 않는다(투자는 다음 execute).

    계좌에 돈을 넣는 것만으로는 슬리브가 쓰지 않는다(`execute` 는 min(슬리브 현금, 주문가능현금) 까지만 산다).
    입금 직전 평가액을 함께 남겨 시간가중 수익률의 구간 경계로 쓴다 — 그래서 원장이 계좌와 맞고 보유 종목
    평가 단가가 있을 때만 받는다.
    """
    if not args.amount > 0:
        print(f"⛔ 입금액은 양수여야 한다: {args.amount}")
        return 1
    with lg.run_lock():
        today, now = date.today(), datetime.now()
        snap = ex.prepare(args.ledger, today, now, with_plan=False)
        L = snap.ledger
        pos = lg.positions_qty(L)
        problems = []
        if snap.intent_status == "waiting" or L.get("intent"):
            problems.append(f"미정산 주문 의도가 있다 ({L.get('intent')}) — 정산된 뒤 입금한다")
        if snap.diffs:
            problems.append("계좌 · 원장 수량 불일치 — " + " / ".join(snap.diffs))
        if unpriced(pos, snap.quotes):
            problems.append(f"보유 종목 평가 단가 없음 {unpriced(pos, snap.quotes)} — 입금 직전 평가액을 잴 수 없다")
        if problems:
            print("■ 입금 거부")
            print_blockers(problems)
            return 1
        orderable = float(api.get_orderable_cash(UNIVERSE["K"].trade_code)["주문가능현금"])
        new_cash = float(L["cash"]) + args.amount
        if new_cash > orderable:
            print(f"⛔ 입금 후 슬리브 현금 {_won(new_cash)}원 > 계좌 주문가능현금 {_won(orderable)}원 — "
                  f"계좌에 먼저 입금한 뒤 실행한다")
            return 1
        equity = valuation(pos, float(L["cash"]), snap.quotes)
        L2 = lg.deposit(L, args.amount, equity, now=now)
        lg.save(L2, args.ledger)
        log(f"[리밸런싱] 입금 {_won(args.amount)}원 — 직전 평가액 {_won(equity)}원 · 슬리브 현금 "
            f"{_won(L['cash'])} → {_won(L2['cash'])}원 ({args.ledger})")
        print(f"✅ 입금 {_won(args.amount)}원 — 슬리브 현금 {_won(L['cash'])} → {_won(L2['cash'])}원 · "
              f"평가액 {_won(equity)} → {_won(equity + args.amount)}원 · 총 투입 {_won(lg.total_contributed(L2))}원")
        block = lg.run_block_reason(L2, today)
        if block:
            print(f"  ℹ️  {block} — 이 돈은 다음 달 execute 때 투자된다")
        else:
            print("  다음: plan 으로 계획 확인 → execute 로 투자")
        return 0


def cmd_dividend(args) -> int:
    """분배금(세후 실수령액) 재투자 기록 — 슬리브 현금 증가, 총 투입액은 그대로(수익으로 집계). 주문 없음."""
    if not args.amount > 0:
        print(f"⛔ 분배금은 양수여야 한다: {args.amount}")
        return 1
    if args.code and args.code not in {s.trade_code for s in UNIVERSE.values()}:
        print(f"⛔ 유니버스 밖 종목: {args.code} (가능: {', '.join(s.trade_code for s in UNIVERSE.values())})")
        return 1
    with lg.run_lock():
        now = datetime.now()
        L = lg.load(args.ledger)
        if L is None:
            raise lg.LedgerError(f"원장이 없다: {args.ledger} — 먼저 `init` 을 실행한다")
        dup = lg.duplicate_dividend(L, args.amount, args.code, now=now)
        if dup and not args.allow_duplicate:
            print(f"⛔ 같은 종목 · 같은 금액이 {dup['date']} 에 이미 기록됐다 — 중복 입력 의심. "
                  f"실제로 두 번 받았다면 --allow-duplicate 로 다시 실행한다")
            return 1
        orderable = float(api.get_orderable_cash(UNIVERSE["K"].trade_code)["주문가능현금"])
        new_cash = float(L["cash"]) + args.amount
        if new_cash > orderable:
            print(f"⛔ 기록 후 슬리브 현금 {_won(new_cash)}원 > 계좌 주문가능현금 {_won(orderable)}원 — "
                  f"분배금이 계좌에 들어온 뒤 기록한다(금액 확인)")
            return 1
        L2 = lg.record_dividend(L, args.amount, args.code, now=now)
        lg.save(L2, args.ledger)
        name = next((s.name for s in UNIVERSE.values() if s.trade_code == args.code), "종목 미지정")
        log(f"[리밸런싱] 분배금 기록 {_won(args.amount)}원 ({name}) — 슬리브 현금 {_won(L['cash'])} → "
            f"{_won(L2['cash'])}원 ({args.ledger})")
        print(f"✅ 분배금 {_won(args.amount)}원 기록 ({name}) — 슬리브 현금 {_won(L['cash'])} → {_won(L2['cash'])}원 · "
              f"누적 분배금 {_won(lg.dividends_total(L2))}원 (총 투입액은 그대로 — 수익으로 집계)")
        block = lg.run_block_reason(L2, date.today())
        print(f"  ℹ️  {block} — 다음 달 execute 때 재투자된다" if block else "  다음: plan 으로 확인 → execute 로 재투자")
        return 0


def cmd_status(args) -> int:
    today, now = date.today(), datetime.now()
    snap = ex.prepare(args.ledger, today, now, with_plan=False)
    L = snap.ledger
    print(f"■ 원장 {args.ledger} — 전략 {L['strategy']} · 시작 자금 {_won(L['capital_base'])}원 · "
          f"슬리브 현금 {_won(L['cash'])}원")
    print(f"  마지막 실행 {L.get('last_rebalance_month') or '-'} ({L.get('last_status') or '-'})"
          + (f" · 미정산 의도 {L['intent']}" if L.get("intent") else ""))
    print("\n■ 계좌 대조 — " + ("일치" if not snap.diffs else "불일치"))
    print_blockers(snap.diffs)
    print_signal(snap)
    pos = lg.positions_qty(L)
    cur = current_weights(pos, float(L["cash"]), snap.quotes)
    if cur:
        equity = valuation(pos, float(L["cash"]), snap.quotes)
        invested = lg.total_contributed(L)
        n_dep = len(lg.deposits(L))
        print(f"\n■ 성과 — 평가액 {_won(equity)}원 · 총 투입 {_won(invested)}원 "
              f"(시작 {_won(L['capital_base'])} + 입금 {n_dep}회 {_won(invested - float(L['capital_base']))})")
        n_div = len(lg.dividends(L))
        print(f"  평가손익 {equity - invested:+,.0f}원 (분배금 {n_div}회 {_won(lg.dividends_total(L))}원 포함) · "
              f"시간가중 수익률 {lg.time_weighted_return(L, equity) * 100:+.2f}%"
              + (f"  ⚠️ 평가 단가 없음: {unpriced(pos, snap.quotes)}" if unpriced(pos, snap.quotes) else ""))
        print("\n■ 현재 비중 vs 목표")
        for k in KEYS:
            print(f"  {k} {_pad(UNIVERSE[k].name, 20)} 현재 {_pct(cur.get(k, 0.0))} · 목표 {_pct(snap.weights.get(k, 0.0))}")
        print(f"  - {_pad('슬리브 현금', 20)} 현재 {_pct(cur['cash'])} · 목표 {_pct(0.0)}")
    for d in lg.deposits(L)[-3:]:
        print(f"  입금 {d['date']} {_won(d['amount'])}원 (직전 평가액 {_won(d['equity_before'])}원)")
    for d in lg.dividends(L)[-3:]:
        print(f"  분배금 {d['date']} {d.get('code') or '-'} {_won(d['amount'])}원")
    for h in (L.get("history") or [])[-3:]:
        print(f"  이력 {h['date']} {h['status']} · 거래 {len(h['trades'])}건 · 오차 {h['weight_error'] * 100:.1f}%p")
    return 0


def cmd_plan(args) -> int:
    today, now = date.today(), datetime.now()
    snap = ex.prepare(args.ledger, today, now)
    print_signal(snap)
    if snap.plan:
        print_plan(snap.plan)
    b = ex.blockers(snap, now, for_execute=False)
    m = ex.market_block_reason(now)
    if b or m:
        print("\n■ 실행 전 해결할 것")
        print_blockers(b)
        if m:
            print(f"  ℹ️  지금 execute 하면 거부된다: {m} (호가가 장중 값이 아닐 수 있다)")
    for n in timing_notes(snap.ledger, now) + dividend_notes(snap.ledger):
        print(f"  ℹ️  {n}")
    print("\n(dry-run — 주문 없음)")
    return 0


def cmd_execute(args) -> int:
    with lg.run_lock():
        today, now = date.today(), datetime.now()
        snap = ex.prepare(args.ledger, today, now)
        print_signal(snap)
        if snap.plan:
            print_plan(snap.plan)
        b = ex.blockers(snap, now, for_execute=True)
        if b:
            print("\n■ 실행 거부")
            print_blockers(b)
            return 1
        for n in timing_notes(snap.ledger, now) + dividend_notes(snap.ledger):
            print(f"  ℹ️  {n}")
        mode = "모의투자" if config.IS_MOCK else "🔴 실전투자"
        answer = input(f"\n[{mode}] 위 계획대로 주문할까요? 매도 → 매수 계획 재계산 → 매수 순서입니다. (y/N) ").strip()
        if answer != "y":
            print("취소했다 — 주문 없음")
            return 1
        log(f"[리밸런싱] 실행 시작 ({mode}) — 평가액 {_won(snap.plan.equity)}원 · 주문 {len(snap.plan.orders)}건")
        res = ex.execute(snap, args.ledger, on_buy_plan=lambda p: print_plan(p, "매수 계획 (매도 체결 반영)"))
        print(f"\n■ 결과 — {res.status}")
        for oc in res.outcomes:
            act = "매수" if oc.side == "buy" else "매도"
            print(f"  {oc.code} {act} {oc.filled}/{oc.planned}주 · {_won(oc.amount)}원 · 주문 {oc.rounds}회"
                  + (f" · {oc.stop or oc.fatal}" if (oc.stop or oc.fatal) else ""))
        for n in res.notes:
            print(f"  ⚠️  {n}")
        print(f"  슬리브 현금 {_won(res.ledger['cash'])}원 · 보유 {lg.positions_qty(res.ledger)}")
        if res.status != lg.STATUS_COMPLETE:
            print("  미완료 — 원인을 해결한 뒤 같은 달에 다시 execute 하면 현재 잔고에서 이어서 계산한다")
        return 0 if res.status == lg.STATUS_COMPLETE else 2


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.rebalance", description="월 리밸런싱 (슬리브 원장)")
    p.add_argument("--ledger", default=lg.LEDGER_FILE, help="원장 파일 (기본 data/rebalance.json)")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", help="원장 생성")
    i.add_argument("--capital", type=float, required=True)
    i.add_argument("--strategy", default=config.REBALANCE_STRATEGY, choices=rs.STRATEGIES)
    d = sub.add_parser("deposit", help="슬리브에 현금 추가 (주문 없음)")
    d.add_argument("--amount", type=float, required=True)
    v = sub.add_parser("dividend", help="ETF 분배금(세후) 재투자 기록 (주문 없음)")
    v.add_argument("--amount", type=float, required=True, help="세후 실수령액")
    v.add_argument("--code", default=None, help="분배한 종목코드 (선택)")
    v.add_argument("--allow-duplicate", action="store_true", help="같은 종목 · 금액 60일 내 재기록 허용")
    sub.add_parser("status", help="원장 · 대조 · 비중 · 성과")
    sub.add_parser("plan", help="주문 계획 (dry-run)")
    sub.add_parser("execute", help="주문 실행 (확인 프롬프트)")
    args = p.parse_args(argv)
    try:
        return {"init": cmd_init, "deposit": cmd_deposit, "dividend": cmd_dividend, "status": cmd_status, "plan": cmd_plan, "execute": cmd_execute}[args.cmd](args)
    except lg.LedgerError as e:
        print(f"⛔ {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
