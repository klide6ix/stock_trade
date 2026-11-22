"""리밸런싱 자산 유니버스 — 자산 키 → 신호 종목 · 주문 종목.

종목명 · 코드는 KIS `search-stock-info`(CTPF1002R) 실호출로 확인했다(2026-11-22: 5종 모두
상장 중 · 거래정지 아님. 148070 은 KOSEF → **KIWOOM 국고채10년** 으로 브랜드가 바뀌었다).

**신호와 주문 종목을 분리한다** (`signal_code` / `trade_code`). 신호는 상장 기간이 긴 백테스트
종목 일봉으로 계산해 백테스트와 같은 값을 쓰고, 주문은 같은 지수를 추종하는 더 싼 ETF 로 낼 수
있게 한다(정수 주 오차 축소). 대체 종목은 추적 지수가 같고 일봉 상관이 0.99 이상인지 확인한
뒤에만 쓴다 — v1 은 확인 전이라 둘이 같다.
"""
from __future__ import annotations

from typing import NamedTuple


class AssetSpec(NamedTuple):
    key: str
    role: str
    signal_code: str
    trade_code: str
    name: str


# 위험자산(역변동성 비중 대상)과 현금 대용. 순서는 백테스트(`_check_alloc_long.CODES`)와 같다 —
# 비중 합산 순서가 같아야 부동소수점까지 같은 값이 나온다.
RISK_KEYS: tuple[str, ...] = ("K", "N", "G", "B")
CASH_KEY = "C"
KEYS: tuple[str, ...] = RISK_KEYS + (CASH_KEY,)

UNIVERSE: dict[str, AssetSpec] = {
    "K": AssetSpec("K", "국내 주식", "069500", "069500", "KODEX 200"),
    "N": AssetSpec("N", "미국 기술주", "133690", "133690", "TIGER 미국나스닥100"),
    "G": AssetSpec("G", "금", "132030", "132030", "KODEX 골드선물(H)"),
    "B": AssetSpec("B", "장기 국채", "148070", "148070", "KIWOOM 국고채10년"),
    "C": AssetSpec("C", "현금 대용", "153130", "153130", "KODEX 단기채권"),
}


def trade_codes() -> set[str]:
    """슬리브가 주문하는 종목코드 — 계좌의 이 종목들은 전부 슬리브 소유여야 한다."""
    return {spec.trade_code for spec in UNIVERSE.values()}


def key_of_trade_code(code: str) -> str | None:
    return next((k for k, s in UNIVERSE.items() if s.trade_code == code), None)


def signal_codes() -> set[str]:
    return {spec.signal_code for spec in UNIVERSE.values()}
