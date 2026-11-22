"""방향 매매 장기 검증 — 현행 4신호 판정을 2008~2026 KODEX 200 일봉에 적용한다.

지금까지의 검증은 전부 2026-03 이후(일간 σ 4% 의 단일 고변동 국면)였고, 가중치·정규화 배수도
그 표본으로 정했다. 그래서 **2009~2025 는 이 파라미터의 깨끗한 표본 외 구간**이다.

규칙: 시가 진입 → 다음 거래일 시가 청산(1일 보유), 점수 > 0 이면 KODEX 200, 아니면 KODEX 인버스.
청산선(장중 손절·트레일링)은 넣지 않았다 — 운영에서도 70거래 중 64건이 보유만료였다.
비용: 수수료 왕복 0.03% + 1호가 스프레드. 인버스 상장(2009-09) 전에는 -1 × 지수 + 0.05%.

재현성 점검: 2026-04-07~07-24 를 같은 규칙으로 돌리면 +66.8% 로, 분봉 시뮬레이터
(`_simulate_recent`, 09:00 진입 +47.34%)보다 낙관적이다 — 이 재현이 전략에 불리하게 치우치지 않았다.

실행: `.venv/bin/python -m scripts._check_direction_long` (처음엔 일봉 수집에 수십 초)
"""
import collections
import math
import statistics as st

from scripts._long_history import (
    INDEX_CODE, INVERSE_CODE, MA_LONG, corr, etf_tick, fmt, load, score_at_open, stats,
)

FEE = 0.00015 * 2


def build_rows() -> list[dict]:
    idx = load(INDEX_CODE)
    inv = {b["date"]: b for b in load(INVERSE_CODE)}
    rows = []
    for i in range(MA_LONG + 2, len(idx) - 1):
        d, nxt = idx[i], idx[i + 1]
        past = [b["close"] for b in reversed(idx[:i])]
        o2o = nxt["open"] / d["open"] - 1
        up_cost = FEE + etf_tick(d["open"]) / d["open"]
        if d["date"] in inv and nxt["date"] in inv:
            a, b = inv[d["date"]], inv[nxt["date"]]
            dn_gross, dn_cost = b["open"] / a["open"] - 1, FEE + etf_tick(a["open"]) / a["open"]
        else:
            dn_gross, dn_cost = -o2o, FEE + 0.0005
        rows.append(dict(
            date=d["date"], o2o=o2o,
            up=o2o - up_cost, dn=dn_gross - dn_cost, up_g=o2o, dn_g=dn_gross,
            cost_up=up_cost, cost_dn=dn_cost,
            sc=score_at_open(past, d["open"]),
            gap_only=score_at_open(past, d["open"], ("gap",)),
            no_gap=score_at_open(past, d["open"], ("rev", "ma", "mom")),
            gap=d["open"] / past[0] - 1, intraday=d["close"] / d["open"] - 1,
            cc=d["close"] / past[0] - 1,
        ))
    return rows


def pick(r: dict, key: str = "sc", gross: bool = False, reverse: bool = False) -> float:
    long_side = (r[key] > 0) != reverse
    if gross:
        return r["up_g"] if long_side else r["dn_g"]
    return r["up"] if long_side else r["dn"]


def main() -> None:
    rows = build_rows()
    # 표본 외 = 2026 이전 전체(2008-02~2025). 2008 금융위기를 뺀 2009~2025 도 함께 본다.
    hist = [r for r in rows if r["date"][:4] <= "2025"]
    hist09 = [r for r in hist if r["date"][:4] >= "2009"]
    y26 = [r for r in rows if r["date"][:4] == "2026"]

    print("== 신호 구성별 (2008~2026, 비용 후) ==")
    for label, key in (("현행 4신호", "sc"), ("갭 단독", "gap_only"), ("갭 제외 3신호", "no_gap")):
        print(f"{label:12s}", fmt(stats([pick(r, key) for r in rows])))
    print(f"{'매수보유':12s}", fmt(stats([r["o2o"] for r in rows])))

    print("\n== 표본 외(2008-02~2025) vs 튜닝 국면(2026) ==")
    print("2008~2025 비용 후 :", fmt(stats([pick(r) for r in hist])))
    print("2008~2025 비용 전 :", fmt(stats([pick(r, gross=True) for r in hist])))
    print("2008~2025 신호 반대:", fmt(stats([pick(r, gross=True, reverse=True) for r in hist])))
    print("2009~2025 비용 후 :", fmt(stats([pick(r) for r in hist09])))
    print("2009~2025 비용 전 :", fmt(stats([pick(r, gross=True) for r in hist09])))
    cost = st.mean(r["cost_up"] if r["sc"] > 0 else r["cost_dn"] for r in hist)
    print(f"거래당 평균 비용 {cost * 100:.3f}% → 매일 회전 시 연 {(1 - (1 - cost) ** 250) * 100:.1f}% (복리)")
    print("2026      비용 후 :", fmt(stats([pick(r) for r in y26])))

    print("\n== 연도별 (비용 후 연간 수익률) ==")
    by, bh = collections.defaultdict(list), collections.defaultdict(list)
    for r in rows:
        by[r["date"][:4]].append(pick(r))
        bh[r["date"][:4]].append(r["o2o"])
    for y in sorted(by):
        print(f"{y}  방향 매매 {stats(by[y])['total'] * 100:+6.1f}%   지수 {stats(bh[y])['total'] * 100:+6.1f}%")

    print("\n== 갭 이후에도 움직임이 이어지는가: corr(갭, 시가 이후 수익) ==")
    for lo, hi in (("2009", "2014"), ("2015", "2019"), ("2020", "2025"), ("2026", "2026")):
        rs = [r for r in rows if lo <= r["date"][:4] <= hi]
        g = [r["gap"] for r in rs]
        share = st.pvariance(g) / st.pvariance([r["cc"] for r in rs])
        print(f"{lo}~{hi}  시가→종가 {corr(g, [r['intraday'] for r in rs]):+.3f} · "
              f"시가→익일시가 {corr(g, [r['o2o'] for r in rs]):+.3f} · 일간 분산 중 갭 비중 {share:.0%}")

    print("\n== KODEX 200 오버나이트 vs 장중 누적 ==")
    k = load(INDEX_CODE)
    for lo, hi in (("2009", "2025"), ("2026", "2026")):
        span = [i for i in range(1, len(k)) if lo <= k[i]["date"][:4] <= hi]
        on = sum(math.log(k[i]["open"] / k[i - 1]["close"]) for i in span)
        intr = sum(math.log(k[i]["close"] / k[i]["open"]) for i in span)
        print(f"{lo}~{hi}  오버나이트(종가→시가) {math.exp(on) - 1:+.0%} · 장중(시가→종가) {math.exp(intr) - 1:+.0%}")

    print("\n== 오버나이트만 보유 (종가 단일가 매수 → 익일 시가 매도) ==")
    for c in (0.0, 0.0003, 0.0005):
        rs = [k[i]["open"] / k[i - 1]["close"] - 1 - c for i in range(1, len(k))]
        print(f"왕복 비용 {c * 100:.2f}%:", fmt(stats(rs)))

    print("\n== 재현성 점검: 2026-04-07~07-24 (README 분봉 시뮬 09:00 진입 +47.34%) ==")
    win = [r for r in rows if "20260407" <= r["date"] <= "20260724"]
    print(f"일봉 재현(비용 전, 청산선 없음): {len(win)}거래 · 누적 "
          f"{stats([pick(r, gross=True) for r in win])['total'] * 100:+.1f}%")


if __name__ == "__main__":
    main()
