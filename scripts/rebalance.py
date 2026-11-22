"""월 리밸런싱 CLI — 로컬에서 월 1회 수동 실행 (설계: docs/rebalance-design.md).

    python -m scripts.rebalance init --capital 3000000 [--strategy ivol_trend|static]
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
from core.market_calendar import is_open_day
from core.rebalance import executor as ex
from core.rebalance import ledger as lg
from core.rebalance import strategy as rs
from core.rebalance.planner import Plan, current_weights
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


def timing_notes(now: datetime) -> list[str]:
    """권장 실행일 · 시각(D4: 첫 거래일 09:30~10:30)에서 벗어나면 안내. 막지는 않는다."""
    notes = []
    earlier = [date(now.year, now.month, d) for d in range(1, now.day)]
    if any(is_open_day(d) for d in earlier):
        notes.append("이번 달 첫 거래일이 아니다 — 백테스트는 월말 종가 → 다음 날 적용(며칠 늦는 것은 허용)")
    if not ex.in_window(now, config.REBALANCE_RECOMMENDED_WINDOW):
        lo, hi = config.REBALANCE_RECOMMENDED_WINDOW
        notes.append(f"권장 실행 시각 {lo}~{hi} 밖이다")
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


def cmd_status(args) -> int:
    today, now = date.today(), datetime.now()
    snap = ex.prepare(args.ledger, today, now, with_plan=False)
    L = snap.ledger
    print(f"■ 원장 {args.ledger} — 전략 {L['strategy']} · 기준 자금 {_won(L['capital_base'])}원 · "
          f"슬리브 현금 {_won(L['cash'])}원")
    print(f"  마지막 실행 {L.get('last_rebalance_month') or '-'} ({L.get('last_status') or '-'})"
          + (f" · 미정산 의도 {L['intent']}" if L.get("intent") else ""))
    print("\n■ 계좌 대조 — " + ("일치" if not snap.diffs else "불일치"))
    print_blockers(snap.diffs)
    print_signal(snap)
    pos = lg.positions_qty(L)
    cur = current_weights(pos, float(L["cash"]), snap.quotes)
    if cur:
        def px(code: str) -> float:
            q = snap.quotes.get(code)
            return q.bid if q and q.bid > 0 else (q.prev_close if q else 0.0)

        equity = float(L["cash"]) + sum(qty * px(code) for code, qty in pos.items())
        base = float(L["capital_base"])
        print(f"\n■ 현재 비중 vs 목표 — 평가액 {_won(equity)}원 (기준 대비 {(equity / base - 1) * 100:+.2f}%)")
        for k in KEYS:
            print(f"  {k} {_pad(UNIVERSE[k].name, 20)} 현재 {_pct(cur.get(k, 0.0))} · 목표 {_pct(snap.weights.get(k, 0.0))}")
        print(f"  - {_pad('슬리브 현금', 20)} 현재 {_pct(cur['cash'])} · 목표 {_pct(0.0)}")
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
    for n in timing_notes(now):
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
        for n in timing_notes(now):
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
    sub.add_parser("status", help="원장 · 대조 · 비중")
    sub.add_parser("plan", help="주문 계획 (dry-run)")
    sub.add_parser("execute", help="주문 실행 (확인 프롬프트)")
    args = p.parse_args(argv)
    try:
        return {"init": cmd_init, "status": cmd_status, "plan": cmd_plan, "execute": cmd_execute}[args.cmd](args)
    except lg.LedgerError as e:
        print(f"⛔ {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
