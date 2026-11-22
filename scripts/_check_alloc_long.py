"""복리 운용 대안 비교 — 저회전 자산배분 · 추세 필터 · 변동성 타기팅 (2012-03 ~ 2026-11).

자산: K=KODEX 200 · N=TIGER 미국나스닥100 · G=KODEX 골드선물(H) · B=국고채10년 ETF ·
C=KODEX 단기채권(현금 대용). 공통 상장일 이후만 쓴다.
일간 종가 수익률, 그날 종가로 정한 비중은 **다음 날** 수익률부터 적용(1일 지연).
비용은 회전율 × 0.1%(수수료 + 스프레드, 보수적). 세금 미반영.

**한계** — 나스닥·금은 이 구간의 결과적 승자라 자산 선정에 사후 편향이 있다. 한 자산에
몰아주는 듀얼 모멘텀이 이 편향에 가장 취약하다.

실행: `.venv/bin/python -m scripts._check_alloc_long`
"""
import math
import statistics as st

from core.rebalance import strategy as rstrat
from scripts._long_history import load, stats

CODES = dict(K="069500", N="133690", G="132030", B="148070", C="153130")
COST = 0.001
FIRST = "20120301"
SPLIT = "20190101"


def main() -> None:
    raw = {k: {b["date"]: b for b in load(c)} for k, c in CODES.items()}
    dates = sorted(set.intersection(*[set(v) for v in raw.values()]))
    dates = [d for d in dates if d >= FIRST]
    px = {k: [raw[k][d]["close"] for d in dates] for k in CODES}
    ret = {k: [0.0] + [px[k][i] / px[k][i - 1] - 1 for i in range(1, len(dates))] for k in CODES}
    T = len(dates)

    def run(weight_fn, rebalance: str = "M") -> list[float]:
        w = {k: 0.0 for k in CODES}
        w["C"] = 1.0
        out = []
        for i in range(1, T):
            r = sum(w[k] * ret[k][i] for k in CODES)
            tot = sum(w[k] * (1 + ret[k][i]) for k in CODES)
            w = {k: w[k] * (1 + ret[k][i]) / tot for k in CODES}
            if rebalance == "D":
                due = True
            elif rebalance == "W":
                due = i % 5 == 0
            else:   # 월말 종가에 다음 달 비중 확정
                due = i + 1 < T and dates[i + 1][:6] != dates[i][:6]
            if due:
                tgt = {k: weight_fn(i).get(k, 0.0) for k in CODES}
                r -= sum(abs(tgt[k] - w[k]) for k in CODES) * COST
                w = tgt
            out.append(r)
        return out

    def mom(k, i, n):
        return px[k][i] / px[k][i - n] - 1 if i >= n else None

    def ma(k, i, n):
        return sum(px[k][i - n + 1:i + 1]) / n if i >= n else None

    def vol(k, i, n=20):
        return st.pstdev(ret[k][i - n + 1:i + 1]) * math.sqrt(250) if i >= n else None

    def trend(n):
        return lambda i: ({"K": 1} if px["K"][i] > ma("K", i, n) else {"C": 1}) if ma("K", i, n) else {"C": 1}

    def vol_target(i):
        v = vol("K", i)
        if not v:
            return {"C": 1}
        f = min(1.0, 0.15 / v)
        return {"K": f, "C": 1 - f}

    def dual_momentum(n):
        def fn(i):
            a, b, c = mom("K", i, n), mom("N", i, n), mom("C", i, n)
            if a is None:
                return {"C": 1}
            best = "K" if a > b else "N"
            return {best: 1} if max(a, b) > c else {"B": 1}
        return fn

    # 운용 후보 두 전략(역변동성 + 200일선 · 정적)은 실거래 모듈 `core/rebalance/strategy.py` 를
    # 그대로 부른다 — 백테스트와 실거래가 다른 코드를 쓰면 검증이 실거래를 대변하지 못한다.
    # 리팩터링 전후 출력이 소수점까지 같다(`_test_rebalance` 가 확인).
    def closes_at(i):
        return {k: px[k][:i + 1] for k in CODES}

    def inverse_vol(i):
        try:
            return rstrat.inverse_vol_weights(closes_at(i))
        except rstrat.InsufficientData:
            return {"C": 1}

    def inverse_vol_trend(i):
        # 200일선 판정 전(warm-up)에는 필터 없이 역변동성만 — 백테스트 전용 처리다.
        # 실거래는 이 구간에서 `InsufficientData` 로 실행을 거부한다.
        if i < rstrat.MA_WINDOW:
            return inverse_vol(i)
        return rstrat.target_weights(rstrat.IVOL_TREND, closes_at(i))

    S = {"코스피200 매수보유": run(lambda i: {"K": 1})}
    for n in (60, 120, 200):
        S[f"코스피200 + {n}일선 필터(일간)"] = run(trend(n), "D")
    S["코스피200 변동성 타기팅 15%(주간)"] = run(vol_target, "W")
    S["정적 4자산 K30/N30/G20/B20"] = run(lambda i: rstrat.target_weights(rstrat.STATIC))
    for n in (126, 189, 252):
        S[f"듀얼 모멘텀 K/N→B, {n}일"] = run(dual_momentum(n))
    S["역변동성 4자산"] = run(inverse_vol)
    S["역변동성 4자산 + 200일선"] = run(inverse_vol_trend)

    half = next(i for i, d in enumerate(dates) if d >= SPLIT)
    print(f"표본 {dates[0]}~{dates[-1]} ({T}일) · 비용 회전율×{COST * 100:.1f}% · 세금 미반영 · 리밸런싱 월간(표기 외)\n")
    for name, rs in S.items():
        a, p1, p2 = stats(rs), stats(rs[:half - 1]), stats(rs[half - 1:])
        eq = peak = 1.0
        worst = (0.0, "", "")
        peak_date = dates[1]
        for d, r in zip(dates[1:], rs):
            eq *= 1 + r
            if eq > peak:
                peak, peak_date = eq, d
            if eq / peak - 1 < worst[0]:
                worst = (eq / peak - 1, peak_date, d)
        print(f"{name:28s} CAGR {a['cagr'] * 100:+5.1f}% · Sharpe {a['sharpe']:+.2f} · MDD {a['mdd'] * 100:6.1f}% "
              f"({worst[1]}→{worst[2]}) · 연변동성 {a['sd'] * math.sqrt(250) * 100:4.1f}% | "
              f"2012-18 {p1['cagr'] * 100:+5.1f}% / 2019-26 {p2['cagr'] * 100:+5.1f}%")


if __name__ == "__main__":
    main()
