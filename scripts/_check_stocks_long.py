"""개별 대형주 장기 검증 — 같은 방향 판정을 종목 자신의 일봉에 롱 온리로 적용한다.

점수 > 0 인 날 시가 매수 → 다음 거래일 시가 매도, 아니면 현금. 비용은 수수료 왕복 0.03% +
거래세 0.20% + 1호가. 종목 목록은 **현재** 대형주라 생존 편향이 있다 — 결과를 낙관 쪽으로
기울이므로 실제는 이보다 나쁠 가능성이 크다.

실행: `.venv/bin/python -m scripts._check_stocks_long` (처음엔 일봉 수집에 수 분)
"""
import math
import statistics as st

from scripts._long_history import MA_LONG, fmt, load, score_at_open, stats, stock_tick

STOCKS = ("005930 000660 005380 035420 051910 006400 068270 105560 055550 035720 000270 "
          "012330 028260 066570 017670 015760 034730 003550 096770 009150 010950 011200 "
          "086790 033780 010130 042660 012450 009540 034020 005490 000810 030200 090430").split()
TAX = 0.0020


def cost(price: float) -> float:
    return 0.0003 + TAX + stock_tick(price) / price


def main() -> None:
    gross_by, net_by = {}, {}
    overnight, intraday = [], []
    for code in STOCKS:
        bars = load(code)
        g, n = {}, {}
        on = intr = 0.0
        for i in range(MA_LONG + 2, len(bars) - 1):
            d, nxt = bars[i], bars[i + 1]
            if d["open"] <= 0 or nxt["open"] <= 0:
                continue
            past = [b["close"] for b in reversed(bars[:i])]
            on += math.log(d["open"] / past[0])
            intr += math.log(d["close"] / d["open"])
            score = score_at_open(past, d["open"])
            if score is None or score <= 0:
                continue
            r = nxt["open"] / d["open"] - 1
            g[d["date"]], n[d["date"]] = r, r - cost(d["open"])
        gross_by[code], net_by[code] = g, n
        overnight.append(on)
        intraday.append(intr)

    pooled = lambda by: [x for c in STOCKS for x in by[c].values()]
    print(f"{len(STOCKS)}종 풀링 — 롱 진입일만 (거래당 평균·t 만 의미 있음, CAGR/MDD 는 풀링이라 무의미)")
    print(" 비용 전:", fmt(stats(pooled(gross_by))))
    print(" 비용 후:", fmt(stats(pooled(net_by))))
    print(f" 종목 평균 누적 로그수익 — 오버나이트 {st.mean(overnight):+.2f} / 장중 {st.mean(intraday):+.2f}, "
          f"오버나이트 > 장중 {sum(a > b for a, b in zip(overnight, intraday))}/{len(STOCKS)}종")

    def sub(dct: dict, lo: str, hi: str) -> list[float]:
        return [v for k, v in dct.items() if lo <= k[:4] <= hi]

    ranked = sorted(STOCKS, key=lambda c: -st.mean(sub(net_by[c], "2009", "2017") or [0]))
    top = ranked[:5]
    print("\n표본 내(2009~2017) 비용 후 상위 5:", top)
    print(" 표본 외(2018~2026) 비용 후:", fmt(stats([x for c in top for x in sub(net_by[c], "2018", "2026")])))
    print(" 표본 외(2018~2026) 비용 전:", fmt(stats([x for c in top for x in sub(gross_by[c], "2018", "2026")])))
    positive = [c for c in STOCKS if st.mean(list(net_by[c].values())) > 0]
    print(f"\n전 기간 비용 후 평균이 양수인 종목: {len(positive)}/{len(STOCKS)} {positive}")


if __name__ == "__main__":
    main()
