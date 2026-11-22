"""실계좌 단기 매매 실측 손익 — KIS 체결 내역(`inquire-daily-ccld`)을 매수→매도 쌍으로 묶는다.

조회 전용(주문 없음). 로컬 `.env` 가 실전 키여야 한다.

- 체결 조회는 한 번에 100행까지만 오고, 이어받기에는 `tr_cont` 헤더가 필요해 `_request` 로는
  다음 페이지를 못 받는다(같은 첫 페이지가 반복된다). 그래서 **14일 창**으로 나눠 조회한다.
- 3개월보다 오래된 구간은 `TTTC8001R` 이 거부하므로 `CTSC9215R` 로 다시 부른다.
- 알고리즘 매매만 고른다: 단기 매매 ETF 유니버스 종목 중 **09:00~09:31 에 들어간 매수**만
  포지션으로 보고, 그 뒤의 매도와 FIFO 로 짝짓는다. 수동·일반 슬롯 매매(6~7월의 장중 매수,
  07-02 KODEX 200 일반 보유분 등)는 짝에서 빠진다.
- 수수료는 체결금액 × 0.015% 로 근사한다(ETF 는 거래세 면제).

실행: `.venv/bin/python -m scripts._check_live_pnl [시작 YYYYMMDD] [끝 YYYYMMDD]`
(기본 20260803~20261120 — README 기록 수치)
"""
import collections
import math
import statistics as st
import sys
from datetime import datetime, timedelta

from core import kis_api as k
from core.etf_universe import DOWN_ETFS, UP_ETFS

URL = f"{k.BASE_URL}/uapi/domestic-stock/v1/trading/inquire-daily-ccld"
SEED = 3_000_000
FEE = 0.00015
ETF_CODES = {e.code for e in UP_ETFS + DOWN_ETFS}


def fetch_window(start: str, end: str) -> list[dict]:
    params = {"CANO": k.ACCT_PREFIX, "ACNT_PRDT_CD": k.ACCT_SUFFIX,
              "INQR_STRT_DT": start, "INQR_END_DT": end, "SLL_BUY_DVSN_CD": "00",
              "INQR_DVSN": "01", "PDNO": "", "CCLD_DVSN": "01", "ORD_GNO_BRNO": "",
              "ODNO": "", "INQR_DVSN_3": "00", "INQR_DVSN_1": "",
              "CTX_AREA_FK100": "", "CTX_AREA_NK100": ""}
    try:
        rows = k._request("GET", URL, "TTTC8001R", params=params).get("output1", [])
    except k.KisApiError:
        rows = k._request("GET", URL, "CTSC9215R", params=params).get("output1", [])
    if len(rows) >= 100:
        raise RuntimeError(f"{start}~{end} 가 100행 이상 — 창을 줄여야 한다")
    return rows


def fetch(start: str, end: str) -> list[dict]:
    cur, last = datetime.strptime(start, "%Y%m%d"), datetime.strptime(end, "%Y%m%d")
    seen: dict[tuple, dict] = {}
    while cur <= last:
        stop = min(cur + timedelta(days=13), last)
        for r in fetch_window(cur.strftime("%Y%m%d"), stop.strftime("%Y%m%d")):
            if float(r.get("tot_ccld_qty") or 0) > 0:
                seen[(r["ord_dt"], r["odno"])] = r
        cur = stop + timedelta(days=1)
    return sorted(seen.values(), key=lambda r: (r["ord_dt"], r["ord_tmd"]))


def pair(fills: list[dict]) -> tuple[list[dict], dict]:
    """알고리즘 매수 로트와 이후 매도를 FIFO 로 짝짓는다. (청산된 거래, 아직 열린 로트)."""
    lots: dict[str, list[list]] = collections.defaultdict(list)
    trades = []
    for f in fills:
        code, qty, price = f["pdno"], int(f["tot_ccld_qty"]), float(f["avg_prvs"])
        if code not in ETF_CODES:
            continue
        if f["sll_buy_dvsn_cd"] == "02":
            if "090000" <= f["ord_tmd"] <= "093100":
                lots[code].append([qty, price, f["ord_dt"]])
            continue
        remain, cost, entry = qty, 0.0, None
        while remain and lots[code]:
            lot = lots[code][0]
            take = min(remain, lot[0])
            cost += take * lot[1]
            entry = entry or lot[2]
            lot[0] -= take
            remain -= take
            if lot[0] == 0:
                lots[code].pop(0)
        sold = qty - remain
        if sold:
            proceeds = sold * price
            trades.append(dict(buy=entry, sell=f["ord_dt"], name=f["prdt_name"], invested=cost,
                               pnl=proceeds - cost - (cost + proceeds) * FEE))
    return trades, {c: l for c, l in lots.items() if l}


def main() -> None:
    start = sys.argv[1] if len(sys.argv) > 1 else "20260803"
    end = sys.argv[2] if len(sys.argv) > 2 else "20261120"
    trades, open_lots = pair(fetch(start, end))
    if not trades:
        print("청산된 거래 없음")
        return
    rets = [t["pnl"] / t["invested"] for t in trades]
    pool, curve = SEED, [SEED]
    for t in trades:
        pool += t["pnl"]
        curve.append(pool)
    peak, mdd = curve[0], 0.0
    for v in curve:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    n, m, s = len(rets), st.mean(rets), st.pstdev(rets)
    geo = math.exp(st.mean(math.log1p(r) for r in rets)) - 1
    wins, losses = [r for r in rets if r > 0], [r for r in rets if r <= 0]
    print(f"{trades[0]['buy']}~{trades[-1]['sell']} · {n}거래 · 실현 {sum(t['pnl'] for t in trades):+,.0f}원 "
          f"· 풀 {SEED:,} → {pool:,.0f} · MDD {mdd * 100:.1f}%")
    print(f"거래당 산술 {m * 100:+.3f}% · σ {s * 100:.2f}% · t {m / (s / math.sqrt(n)):+.2f} · "
          f"기하 {geo * 100:+.3f}% (근사 μ−σ²/2 = {(m - s * s / 2) * 100:+.3f}%)")
    print(f"승률 {len(wins) / n:.0%} · 평균이익 {st.mean(wins) * 100:+.2f}% · 평균손실 {st.mean(losses) * 100:+.2f}%")
    monthly = collections.defaultdict(list)
    for t in trades:
        monthly[t["sell"][:6]].append(t["pnl"])
    for ym, v in sorted(monthly.items()):
        print(f"  {ym}  {len(v):2d}거래  {sum(v):+,.0f}원")
    for code, lots in open_lots.items():
        print(f"미청산 로트 {code}: {[(q, p, d) for q, p, d in lots]}")


if __name__ == "__main__":
    main()
