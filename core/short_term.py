"""일 단위 단기 매매 (단타) — 장 전 시장 방향 판정 → 지수/인버스 ETF 1종 자동 매매.

전략 요약
  1. **장 전 준비(개장 30분 전)** 에 `market_direction.judge_direction()` 으로 오늘 시장이
     오를지 내릴지 판정한다 (지수 프록시 일봉 추세 + 장전 예상체결가).
  2. 상승이면 코스피200 정방향 ETF, 하락이면 인버스 ETF 를 후보로 세운다. 1순위 ETF 를
     일반 매수 슬롯이 이미 보유 중이면 같은 지수를 추종하는 **대체 ETF** 로 자동 회피한다.
  3. **개장(09:00) 과 동시에 시장가 매수**한다 (지연은 사이드바에서 조절 가능, 기본 0분).
  4. 청산은 아래 4가지 — 먼저 충족되는 것으로 나간다.
       ① 손절: 매수가 대비 -stop_loss_pct (기본 10%)
       ② 최고가 청산: 매수 이후 최고가 대비 -peak_drop_pct (기본 10%)
       ③ 보유기간 만료: 매수 다음 거래일 개장 시 전량 청산 → 그날 방향으로 재진입
       ④ (옵션) 당일 마감 강제청산: `close_at_market_end` ON 이면 15:15 전량 청산

왜 ETF 인가: 개별주는 하루 안에 종목 고유 악재(실적·공시·수급)가 터질 수 있지만, 지수
ETF 는 '오늘 시장이 오르냐 내리냐' 라는 단일 베팅으로 리스크가 단순화된다. 하락장에서도
인버스로 같은 논리를 그대로 적용할 수 있어 방향에 관계없이 전략이 성립한다.

자체 원장(ledger) — 일반 매수 슬롯과의 분리
  증권사 잔고는 같은 종목코드를 하나의 평균단가로 합쳐서 보여준다. 일반 매수로 KODEX 200
  을 들고 있는데 단기 매매가 또 KODEX 200 을 사면 평단이 섞여 **양쪽 수익률이 모두 왜곡**된다.
  그래서 단기 매매 슬롯은 자기 진입가·수량·진입시각·최고가를 `settings.json` 에 직접 기록하고
  (`entry_price`/`qty`/`entry_at`/`peak`), 손익 판단과 매도 수량을 전부 이 원장 기준으로 한다.
  트레이더는 일반 매도 루프에서 원장 수량만큼을 잔고에서 차감해(`split_holdings`) 일반 슬롯이
  단기 매매 물량을 건드리지 못하게 한다. 종목 겹침 자체는 대체 ETF 로 우선 회피한다.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, NamedTuple

from config import (
    SHORT_TERM_EXIT_MAX_PCT,
    SHORT_TERM_EXIT_MIN_PCT,
    SHORT_TERM_EXIT_MODE,
    SHORT_TERM_PEAK_DROP_MULT,
    SHORT_TERM_PEAK_DROP_PCT,
    SHORT_TERM_STOP_LOSS_MULT,
    SHORT_TERM_STOP_LOSS_PCT,
)
from core.etf_universe import (
    DIRECTION_DOWN,
    DIRECTION_NEUTRAL,
    DIRECTION_UP,
    INDEX_PROXY,
    EtfSpec,
    direction_of,
    pick_etfs,
)
from core.kis_api import get_quote_snapshot
from core.logger import log
from core.market_direction import direction_label, judge_direction

# 대시보드에 노출할 후보 ETF 최대 개수 (같은 방향의 대체 ETF 포함).
SHORT_TERM_CANDIDATE_COUNT = 3

# 당일 마감 강제청산 시각 — 종가 동시호가(15:20) 진입 전에 시장가로 정리한다.
FORCE_CLOSE_TIME = "15:15"

# 정규장 개장 시각 — 보유기간 만료 청산은 개장 이후에만 판정한다.
MARKET_OPEN_TIME = "09:00"


# ── 청산 사유 ─────────────────────────────────────────────────────────────────
SELL_STOP_LOSS = "stop_loss"
SELL_PEAK_DROP = "peak_drop"
SELL_HOLDING_PERIOD = "holding_period"
SELL_MARKET_END = "market_end"

# 청산 후 **같은 날 재진입을 허용**하는 사유. 보유기간 만료는 '어제 포지션을 정리하고
# 오늘 방향으로 새로 들어간다' 는 정상 회전이므로 재진입한다. 반대로 손절·최고가 청산은
# 오늘 판단이 틀렸다는 신호라 같은 날 다시 들어가지 않는다(재진입 차단 → 다음 거래일 재개).
# 단, 차단은 **오늘 진입한 포지션**에만 건다 — 판정은 사유 하나가 아니라 `blocks_reentry`.
REENTRY_ALLOWED_KINDS = {SELL_HOLDING_PERIOD}


class SellDecision(NamedTuple):
    sell: bool
    reason: str = ""
    kind: str = ""

    @property
    def allows_reentry_today(self) -> bool:
        return self.kind in REENTRY_ALLOWED_KINDS


def _parse_time(value: str):
    return datetime.strptime(value, "%H:%M").time()


class EtfDayTradeStrategy:
    """일 단위 ETF 방향 매매 — 상승이면 지수 ETF, 하락이면 인버스 ETF.

    Args:
        stop_loss_pct: 매수가 대비 손절 하락률 % (기본 `config.SHORT_TERM_STOP_LOSS_PCT`).
        peak_drop_pct: 매수 이후 최고가 대비 청산 하락률 % (기본 `config.SHORT_TERM_PEAK_DROP_PCT`).
        hold_days: 보유 기간(일). 진입일 + 이 일수가 지난 거래일 개장 시 청산 (기본 1).
        close_at_market_end: True 면 당일 `FORCE_CLOSE_TIME` 에 전량 청산 (오버나이트 미보유).
        neutral_band: |방향 점수| 가 이 값 이하이면 중립 → 당일 진입 보류 (기본 0 = 항상 진입).
        proxy: 방향 판정에 쓸 지수 프록시 ETF.
    """

    def __init__(
        self,
        stop_loss_pct: float = SHORT_TERM_STOP_LOSS_PCT,
        peak_drop_pct: float = SHORT_TERM_PEAK_DROP_PCT,
        hold_days: int = 1,
        close_at_market_end: bool = False,
        neutral_band: float = 0.0,
        proxy: EtfSpec = INDEX_PROXY,
        exit_mode: str = SHORT_TERM_EXIT_MODE,
        stop_loss_mult: float = SHORT_TERM_STOP_LOSS_MULT,
        peak_drop_mult: float = SHORT_TERM_PEAK_DROP_MULT,
        exit_min_pct: float = SHORT_TERM_EXIT_MIN_PCT,
        exit_max_pct: float = SHORT_TERM_EXIT_MAX_PCT,
    ) -> None:
        self.stop_loss_pct = stop_loss_pct
        self.peak_drop_pct = peak_drop_pct
        self.hold_days = max(0, int(hold_days))
        self.close_at_market_end = close_at_market_end
        self.neutral_band = neutral_band
        self.proxy = proxy
        self.exit_mode = exit_mode
        self.stop_loss_mult = stop_loss_mult
        self.peak_drop_mult = peak_drop_mult
        self.exit_min_pct = exit_min_pct
        self.exit_max_pct = exit_max_pct

    @property
    def display_name(self) -> str:
        hold = "당일 마감 청산" if self.close_at_market_end else f"{self.hold_days}일 보유"
        if self.exit_mode == "vol":
            exits = (f"손절 {self.stop_loss_mult:g}σ · 최고가 {self.peak_drop_mult:g}σ "
                     f"({self.exit_min_pct:g}~{self.exit_max_pct:g}%)")
        else:
            exits = f"손절 -{self.stop_loss_pct:g}% · 최고가 -{self.peak_drop_pct:g}%"
        return f"지수/인버스 ETF 방향매매 · {hold} · {exits}"

    # ── 청산선 산출 ────────────────────────────────────────────────────────────

    def exit_thresholds(self, slot: dict[str, Any] | None) -> tuple[float, float, str]:
        """이 포지션에 적용할 (손절%, 트레일링%, 근거 라벨).

        `exit_mode == "vol"` 이면 **진입 시점에 기록된 일간 실현변동성**(`slot["vol"]`)의
        배수로 산출하고 하한·상한으로 자른다. 진입 후 σ 가 변해도 청산선이 흔들리지
        않도록 슬롯에 박제된 값을 쓴다 — 보유 중에 기준선이 움직이면 같은 가격이 어제는
        청산, 오늘은 유지가 되어 판단을 재현할 수 없다.

        σ 를 못 구했으면(판정 실패·구버전 슬롯) 고정 % 로 되돌아간다. 청산은 안전장치라
        근거가 없다고 비워둘 수 없기 때문이다.
        """
        if self.exit_mode != "vol":
            return self.stop_loss_pct, self.peak_drop_pct, "고정"

        vol = slot_vol(slot)
        if vol is None:
            return self.stop_loss_pct, self.peak_drop_pct, "고정(변동성 없음)"

        def clamp(value: float) -> float:
            return max(self.exit_min_pct, min(self.exit_max_pct, value))

        return (
            clamp(self.stop_loss_mult * vol),
            clamp(self.peak_drop_mult * vol),
            f"σ {vol:.2f}%",
        )

    # ── 종목 선정 ──────────────────────────────────────────────────────────────

    def find_targets(
        self,
        n: int = SHORT_TERM_CANDIDATE_COUNT,
        exclude_codes: set[str] | None = None,
        now: datetime | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """시장 방향을 판정하고 그 방향의 ETF 후보를 우선순위대로 반환.

        Args:
            n: 최대 후보 수 (1순위 + 대체 ETF).
            exclude_codes: 일반 매수 슬롯이 보유 중이라 평단 혼입을 피해야 하는 종목코드.
            now: 판정 기준 시각 (테스트 주입용).

        Returns:
            (후보 리스트, 방향 판정 결과). 중립 판정이거나 가용 ETF 가 없으면 후보는 빈 리스트.

        호출 수: 방향 판정 2회 + 후보 ETF 수만큼 시세 조회 (기본 최대 3회) ≈ 5회.
        """
        now = now or datetime.now()
        verdict = judge_direction(self.proxy, neutral_band=self.neutral_band, now=now)
        direction = verdict["direction"]

        if direction == DIRECTION_NEUTRAL:
            log(f"[단기매매] 방향 중립 — 진입 보류 ({verdict['summary']})")
            return [], verdict

        specs = pick_etfs(direction, exclude_codes=exclude_codes, limit=max(1, n))
        if not specs:
            log(
                f"[단기매매] {direction_label(direction)} 판정이나 매수 가능한 ETF 없음 "
                f"(제외 {sorted(exclude_codes or ())})"
            )
            return [], verdict

        score = verdict["score"]
        signal_score = round(abs(score) * 100, 1)
        candidates: list[dict[str, Any]] = []

        for rank, spec in enumerate(specs, start=1):
            try:
                snap = get_quote_snapshot(spec.code)
            except Exception as e:
                log(f"[단기매매] {spec.name}({spec.code}) 시세 조회 실패 — 후보 제외: {e}")
                continue
            price = float(snap.get("현재가", 0) or 0)
            if price <= 0:
                log(f"[단기매매] {spec.name}({spec.code}) 현재가 0 — 후보 제외")
                continue

            alt = "" if rank == 1 else " · 대체 ETF"
            candidates.append({
                "종목코드": spec.code,
                "종목명": spec.name,
                "현재가": price,
                "등락률(%)": round(float(snap.get("전일대비등락률(%)", 0) or 0), 2),
                "방향": direction,
                "방향라벨": direction_label(direction),
                "시그널점수": signal_score,
                # 청산선 기준 σ — 정규화용 `vol` 이 아니라 청산 전용 `exit_vol` 을 쓴다
                # (구버전 판정 결과에는 없으므로 `vol` 로 fallback).
                "변동성(%)": round(
                    float(verdict.get("exit_vol") or verdict.get("vol") or 0), 3),
                # 진입 금액 기준 σ — max(20일, 5일). 구버전 판정에는 없다(→ 사이징 생략).
                "사이징변동성(%)": round(float(verdict.get("size_vol") or 0), 3),
                "우선순위": rank,
                "선정사유": (
                    f"{direction_label(direction)} 판정 (점수 {score:+.2f}) · "
                    f"{spec.note}{alt} · {verdict['summary']}"
                ),
            })

        if not candidates:
            log("[단기매매] 방향은 정해졌으나 시세 조회 가능한 ETF 가 없음")
            return [], verdict

        names = ", ".join(f"{c['종목명']}({c['종목코드']})" for c in candidates)
        log(
            f"[단기매매] {direction_label(direction)} → ETF 후보 {len(candidates)}종: {names} "
            f"(방향 점수 {score:+.3f})"
        )
        return candidates, verdict

    # ── 매수 트리거 ────────────────────────────────────────────────────────────

    def should_buy(
        self,
        target: dict[str, Any],
        snapshot: dict[str, Any],
    ) -> tuple[bool, str]:
        """진입 판정 — 방향 판정이 곧 진입 신호이므로 시세 유효성만 확인한다.

        개별주 단타처럼 과열·눌림 게이트를 두지 않는 이유: 이 전략의 전제는 '장 전에 정한
        방향대로 개장과 함께 들어간다' 이고, 진입 시점에 추가 필터를 걸면 방향이 맞은 날
        오히려 못 들어가는 경우가 생긴다. 리스크는 진입이 아니라 청산(-5% 손절 / 최고가
        -5% / 1일 보유)에서 관리한다.

        Args:
            target: 활성 단기 매매 슬롯.
            snapshot: `get_quote_snapshot()` 결과.
        """
        price = float(snapshot.get("현재가", 0) or 0)
        if price <= 0:
            return False, "현재가 조회 실패"

        code = target.get("code") or ""
        direction = direction_of(code)
        label = {
            DIRECTION_UP: "지수 추종 ETF",
            DIRECTION_DOWN: "인버스 ETF",
        }.get(direction, "ETF")
        return True, f"{label} 진입 (현재가 {price:,.0f}원)"

    # ── 매도 트리거 ────────────────────────────────────────────────────────────

    def should_sell(
        self,
        slot: dict[str, Any],
        current_price: float,
        now: datetime | None = None,
    ) -> SellDecision:
        """4중 청산 판정 — 손절 / 최고가 하락 / 보유기간 만료 / (옵션) 마감 강제청산.

        모두 **자체 원장의 진입가**(`slot["entry_price"]`) 기준이다. 증권사 평균단가는
        같은 종목을 일반 매수로도 들고 있으면 섞이므로 쓰지 않는다.

        Args:
            slot: 활성 단기 매매 슬롯 (entry_price / entry_at / peak 참조).
            current_price: 현재가.
            now: 판정 기준 시각 (테스트 주입용).
        """
        now = now or datetime.now()
        entry = entry_price(slot)
        if not entry or entry <= 0 or current_price <= 0:
            return SellDecision(False)

        stop_pct, peak_pct, basis = self.exit_thresholds(slot)

        # 1. 하드 손절 — 매수가 대비 하락
        #
        # ⚠️ `peak_drop_pct <= stop_loss_pct` 인 한(현행 2.0σ < 2.5σ) 이 분기는 **정상
        # 경로에서 발동하지 않는다**. peak 은 진입가로 초기화돼 위로만 갱신되므로
        # `peak >= entry` 이고, 따라서
        #     트레일링 발동가 = peak × (1 - p) >= entry × (1 - p) >= entry × (1 - s) = 손절 발동가
        # 즉 트레일링이 항상 먼저(또는 동시에) 걸린다. 실측에서도 손절 배수를 2.5 → 10.0
        # 으로 바꿔 사실상 비활성화해도 수익률이 한 푼도 달라지지 않았고, 청산 사유
        # 라벨만 '손절' → '최고가' 로 바뀌었다(갭으로 두 선을 한 번에 통과한 경우).
        #
        # 그래도 남겨 두는 이유는 **원장의 `peak` 이 비었을 때의 유일한 안전장치**이기
        # 때문이다(아래 2번은 `peak > 0` 을 요구한다). 외부 체결·파일 손상으로 peak 이
        # 유실되면 이 분기만 남는다. 즉 손절 배수는 성능 파라미터가 아니라 fallback 이다.
        drop_from_entry = (entry - current_price) / entry * 100
        if drop_from_entry >= stop_pct:
            return SellDecision(
                True,
                f"손절: 매수가 {entry:,.0f}원 대비 -{drop_from_entry:.2f}% "
                f"(기준 -{stop_pct:.2f}% · {basis})",
                SELL_STOP_LOSS,
            )

        # 2. 최고가 대비 하락 — 매수 이후 고점에서 되밀린 폭
        peak = float(slot.get("peak") or 0)
        if peak > 0:
            drop_from_peak = (peak - current_price) / peak * 100
            if drop_from_peak >= peak_pct:
                return SellDecision(
                    True,
                    f"최고가 청산: 최고가 {peak:,.0f}원 대비 -{drop_from_peak:.2f}% "
                    f"(기준 -{peak_pct:.2f}% · {basis})",
                    SELL_PEAK_DROP,
                )

        # 3. 당일 마감 강제청산 (옵션) — 오버나이트 갭 리스크 회피
        if self.close_at_market_end and now.time() >= _parse_time(FORCE_CLOSE_TIME):
            return SellDecision(
                True,
                f"마감 강제청산 ({FORCE_CLOSE_TIME} 경과, 오버나이트 미보유 설정)",
                SELL_MARKET_END,
            )

        # 4. 보유기간 만료 — 진입일 + hold_days 가 지난 거래일의 개장 이후
        entry_day = entry_date(slot)
        if entry_day is not None and now.time() >= _parse_time(MARKET_OPEN_TIME):
            elapsed = (now.date() - entry_day).days
            if elapsed >= self.hold_days:
                return SellDecision(
                    True,
                    f"보유기간 만료: {entry_day.isoformat()} 매수 후 {elapsed}일 경과 "
                    f"(기준 {self.hold_days}일) — 개장 청산 후 오늘 방향으로 재진입",
                    SELL_HOLDING_PERIOD,
                )

        return SellDecision(False)


# ── 활성 슬롯 (자체 원장) ─────────────────────────────────────────────────────
#
# 단기 매매 슬롯은 증권사 잔고와 별개로 자기 포지션을 기록한다. 같은 종목을 일반 매수로도
# 보유하면 잔고의 평균단가·수량이 합쳐지므로, 손익 판단과 매도 수량은 이 원장을 신뢰한다.

EMPTY_TARGET: dict[str, Any] = {
    "code": None,
    "name": None,
    "selected_at": None,
    "selection_reason": None,
    "direction": None,              # "up" | "down" — 선정 당시 시장 방향
    "vol": None,                    # 선정 시점 일간 실현변동성(%) — 청산선 배수의 기준
    "size_vol": None,               # 선정 시점 진입 금액 기준 σ(%) — max(20일, 5일)
    "auto_enabled": False,
    # ── 자체 원장 (포지션) ──
    "entry_price": None,            # 단기 매매가 실제로 진입한 체결 평균가 (증권사 평단과 독립)
    "qty": 0,                       # 단기 매매가 보유 중인 수량 — 매도 시 이 수량만 판다
    "invested": None,               # 진입에 실제로 나간 현금 (체결금액 + 매수 제비용)
    "entry_at": None,               # 진입 시각(ISO) — 보유기간 만료 판정 기준
    "peak": None,                   # 진입 이후 최고가 — 최고가 대비 청산 기준
    # ── 진입 차단 ──
    # 손절·최고가 청산이 난 날짜(ISO date). 같은 날에는 재진입하지 않는다.
    "blocked_date": None,
    # ── 종목 교체 예약 ──
    "pending_target": None,         # 보유 중 다른 후보 선택 시 대기 (find_targets 항목)
    "pending_action": None,         # "switch" → 트레이더가 전량 매도 후 전환
}


def target_to_settings(
    target: dict[str, Any] | None,
    auto_enabled: bool,
    blocked_date: str | None = None,
) -> dict[str, Any]:
    """후보(`find_targets()` 항목) 를 활성 슬롯 저장 포맷으로 변환.

    항상 원장·pending 필드를 초기화한 새 슬롯을 반환하므로, 활성 종목이 바뀌면 이전
    포지션 기록과 교체 예약이 함께 정리된다. 진입 차단 날짜(`blocked_date`)는 슬롯이
    바뀌어도 '오늘은 더 진입하지 않는다' 는 판단이 유지되어야 하므로 명시적으로 이월한다.

    자금은 슬롯이 아니라 별도 자금 풀(`settings.json::short_term_pool`)이 들고 있으므로
    종목이 바뀌어도 예산은 영향을 받지 않는다.
    """
    base = {
        **EMPTY_TARGET,
        "auto_enabled": auto_enabled,
        "blocked_date": blocked_date,
    }
    if target is None:
        return base
    return {
        **base,
        "code": target.get("종목코드"),
        "name": target.get("종목명"),
        "selected_at": datetime.now().isoformat(),
        "selection_reason": target.get("선정사유"),
        "direction": target.get("방향"),
        "vol": target.get("변동성(%)"),
        "size_vol": target.get("사이징변동성(%)"),
    }


# ── 원장 조작 헬퍼 ────────────────────────────────────────────────────────────


def position_qty(slot: dict[str, Any] | None) -> int:
    """단기 매매가 보유 중인 수량 (원장 기준). 없으면 0."""
    if not isinstance(slot, dict):
        return 0
    try:
        return max(0, int(slot.get("qty") or 0))
    except (TypeError, ValueError):
        return 0


def has_position(slot: dict[str, Any] | None) -> bool:
    return position_qty(slot) > 0 and bool(slot.get("code"))


def slot_vol(slot: dict[str, Any] | None) -> float | None:
    """슬롯에 기록된 일간 실현변동성(%). 없거나 비정상이면 None (→ 고정 % fallback)."""
    if not isinstance(slot, dict):
        return None
    try:
        value = float(slot.get("vol") or 0)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def entry_size_ratio(slot: dict[str, Any] | None, target_pct: float) -> tuple[float, str]:
    """변동성 타깃 사이징 — 자금 풀 중 이번 진입에 쓸 비율과 그 근거 라벨.

    `비율 = min(1, 타깃 ÷ σ)`, σ 는 슬롯의 `size_vol`(max(20일, 5일) 일간 실현변동성).
    시장이 거칠수록 덜 사서 방향이 틀린 날의 손실 크기를 국면과 무관하게 비슷하게 맞춘다
    (근거는 `config.SHORT_TERM_VOL_TARGET_PCT` 주석).

    **σ 를 모르면 전액(1.0)** 으로 진입한다 — 이 기능 이전 동작과 같다. 배포 직전에 저장된
    슬롯이나 구버전 판정 결과에는 `size_vol` 이 없으므로, 그 경우 수량이 갑자기 0 이 되거나
    임의의 값으로 줄어드는 대신 기존 동작을 유지하고 라벨로 사유를 남긴다.

    Args:
        slot: 활성 슬롯 (`size_vol` 사용).
        target_pct: 타깃 일간 변동성(%). 0 이하이면 사이징을 끈다(전액).

    Returns:
        (0 초과 1 이하 비율, 로그·화면용 라벨).
    """
    try:
        target = float(target_pct)
    except (TypeError, ValueError):
        target = 0.0
    if target <= 0:
        return 1.0, "변동성 사이징 꺼짐 — 자금 풀 전액"
    try:
        sigma = float((slot or {}).get("size_vol") or 0)
    except (TypeError, ValueError):
        sigma = 0.0
    if sigma <= 0:
        return 1.0, "사이징 σ 없음 — 자금 풀 전액"
    ratio = min(1.0, target / sigma)
    return ratio, f"투입 {ratio * 100:.0f}% (타깃 {target:.1f}% ÷ σ {sigma:.2f}%)"


def entry_price(slot: dict[str, Any] | None) -> float | None:
    if not isinstance(slot, dict):
        return None
    try:
        value = float(slot.get("entry_price") or 0)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def entry_date(slot: dict[str, Any] | None) -> date | None:
    """진입 시각의 날짜 부분. 기록이 없거나 파싱 실패면 None."""
    if not isinstance(slot, dict):
        return None
    raw = slot.get("entry_at")
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw)).date()
    except ValueError:
        return None


def mark_entry(
    slot: dict[str, Any],
    price: float,
    qty: int,
    invested: float | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """매수 체결 직후 원장에 포지션 기록 (진입가·수량·투입액·진입시각·최고가 초기화).

    Args:
        price: 체결 평균가 (체결 조회로 확인한 실제 가격).
        qty: 체결 수량.
        invested: 실제로 나간 현금 (체결금액 + 매수 제비용). None 이면 `price × qty` 로 둔다.
    """
    now = now or datetime.now()
    return {
        **slot,
        "entry_price": float(price),
        "qty": int(qty),
        "invested": float(invested) if invested is not None else float(price) * int(qty),
        "entry_at": now.isoformat(),
        "peak": float(price),
    }


def clear_position(
    slot: dict[str, Any],
    blocked_date: str | None = None,
) -> dict[str, Any]:
    """청산 후 원장 비우기. 진입 차단일은 선택적으로 갱신한다.

    실현손익 반영은 자금 풀(`trader.apply_short_term_pnl`)이 따로 담당한다 — 슬롯은
    '무엇을 얼마나 들고 있나' 만, 풀은 '얼마를 굴리고 있나' 만 책임진다.
    """
    return {
        **slot,
        "entry_price": None,
        "qty": 0,
        "invested": None,
        "entry_at": None,
        "peak": None,
        "blocked_date": blocked_date if blocked_date is not None else slot.get("blocked_date"),
    }


# ── 진입 의도 기록(write-ahead) ─────────────────────────────────────────────
#
# 주문을 낸 **뒤에** 원장에 쓰면, 그 사이(주문 응답 타임아웃·체결 조회 실패·이력 저장 예외)
# 에서 끊겼을 때 체결된 수량이 원장 밖으로 빠진다. 다음 주기는 '미보유' 로 보고 다시
# 사고, 잔고 대조(`_reconcile_short_term_ledger`)는 수량을 **낮추기만** 하므로 아무도
# 그 물량을 회수하지 못한다.
#
# 2026-09-30 실측: 09:05:46 TIGER 200 28주 전량 체결이 원장에 남지 않았고, 09:06:50 에
# 남은 현금으로 2주를 다시 사 원장이 2주로 기록됐다. 이후 청산은 2주만 팔았고 28주는
# '일반 보유' 로 분류돼, 대체 ETF(RISE 200) 회피까지 겹치며 열흘간 30만원 안팎의 현금
# 으로만 매매가 돌았다.
#
# 그래서 주문 직전에 의도(종목 · 주문 전 잔고 수량 · 계획 수량)를 먼저 남기고, 체결 확정과
# **같은 쓰기**에서 지운다. 의도가 남아 있으면 다음 주기가 새 주문보다 먼저 잔고 증가분을
# 원장에 편입한다.

# 의도가 남아 있는데 잔고가 늘지 않았을 때 '미체결' 로 보고 정리하기까지의 대기(초).
# 체결이 잔고에 반영되는 지연을 넉넉히 덮되, 진짜 미체결이면 몇 주기 안에 재시도하게 한다.
ENTRY_INTENT_TTL_SEC = 180


def with_entry_intent(
    slot: dict[str, Any],
    *,
    baseline_qty: int,
    planned_qty: int,
    price: float,
    now: datetime | None = None,
) -> dict[str, Any]:
    """주문 직전 원장에 남기는 진입 의도. 종목은 슬롯의 `code` 를 따른다."""
    return {
        **slot,
        "entry_intent": {
            "code": slot.get("code"),
            "baseline_qty": int(baseline_qty),
            "planned_qty": int(planned_qty),
            "price": float(price),
            "at": (now or datetime.now()).isoformat(),
        },
    }


def entry_intent(slot: dict[str, Any] | None) -> dict[str, Any] | None:
    intent = slot.get("entry_intent") if isinstance(slot, dict) else None
    return intent if isinstance(intent, dict) and intent.get("code") else None


def drop_entry_intent(slot: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in slot.items() if k != "entry_intent"}


def resolve_entry_intent(
    slot: dict[str, Any],
    holdings: dict[str, dict],
    now: datetime | None = None,
) -> tuple[dict[str, Any], str]:
    """남아 있는 진입 의도를 실제 잔고로 정산한다.

    Returns:
        (새 슬롯, 상태). 상태는
          - "none"     의도 없음 (또는 이미 원장에 포지션이 있어 의도만 정리)
          - "adopted"  잔고가 주문 전보다 늘었다 → 그 증가분을 원장에 편입
          - "waiting"  아직 늘지 않았다 — TTL 전까지 새 주문을 막고 기다린다
          - "expired"  TTL 이 지나도록 늘지 않았다 → 미체결로 보고 의도 정리
    """
    intent = entry_intent(slot)
    if intent is None:
        return slot, "none"
    if has_position(slot):
        return drop_entry_intent(slot), "none"

    now = now or datetime.now()
    code = intent["code"]
    held = holdings.get(code) or {}
    try:
        held_qty = int(held.get("qty") or 0)
    except (TypeError, ValueError):
        held_qty = 0
    delta = held_qty - int(intent.get("baseline_qty") or 0)

    try:
        intent_at = datetime.fromisoformat(str(intent.get("at")))
    except (TypeError, ValueError):
        intent_at = now

    if delta > 0:
        # 주문 전 잔고가 0 이었으면 증권사 평단이 곧 이 체결의 평균가다. 일반 보유와 섞여
        # 있으면 평단을 믿을 수 없으므로 주문 당시 단가로 근사한다.
        avg = float(held.get("avg_price") or 0)
        price = avg if int(intent.get("baseline_qty") or 0) == 0 and avg > 0 \
            else float(intent.get("price") or avg or 0)
        adopted = mark_entry({**slot, "code": code}, price, delta, now=intent_at)
        return drop_entry_intent(adopted), "adopted"

    if (now - intent_at).total_seconds() >= ENTRY_INTENT_TTL_SEC:
        return drop_entry_intent(slot), "expired"
    return slot, "waiting"


def invested_amount(slot: dict[str, Any] | None) -> float:
    """현재 포지션에 투입된 실제 현금. 포지션이 없으면 0.

    청산 시 `회수액 - 투입액 = 실현손익` 으로 자금 풀을 갱신하는 데 쓴다. 매수 체결 조회로
    확인한 `invested`(체결금액 + 제비용)를 우선 쓰고, 그 기록이 없으면 `진입가 × 수량` 으로
    근사한다 — 체결 조회가 실패했거나 외부 매수로 잡힌 포지션의 fallback 경로다.
    """
    if isinstance(slot, dict):
        try:
            value = float(slot.get("invested") or 0)
        except (TypeError, ValueError):
            value = 0.0
        if value > 0:
            return value
    entry = entry_price(slot)
    qty = position_qty(slot)
    return float(entry) * qty if (entry and qty > 0) else 0.0


def update_peak(slot: dict[str, Any] | None, current_price: float) -> dict[str, Any] | None:
    """보유 중 현재가로 진입 이후 최고가를 상향 갱신.

    갱신된 새 슬롯을 반환하고, 갱신할 게 없으면 None 을 반환한다 (None 이면 트레이더가
    settings 쓰기를 생략 → 불필요한 디스크 I/O 회피).
    """
    if not isinstance(slot, dict) or not current_price or current_price <= 0:
        return None
    peak = float(slot.get("peak") or 0)
    if current_price > peak:
        return {**slot, "peak": float(current_price)}
    return None


def set_position_qty(slot: dict[str, Any], qty: int) -> dict[str, Any]:
    """원장 수량을 실제 잔고에 맞춰 보정한 새 슬롯 반환 (부분 체결·외부 매도 대응).

    투입액도 같은 비율로 줄인다 — 절반이 외부에서 팔렸다면 남은 포지션의 투입액도
    절반이어야 청산 시 실현손익이 맞는다.
    """
    new_qty = max(0, int(qty))
    old_qty = position_qty(slot)
    updated = {**slot, "qty": new_qty}
    if old_qty > 0 and new_qty != old_qty:
        invested = invested_amount(slot)
        if invested > 0:
            updated["invested"] = invested * new_qty / old_qty
    return updated


# ── 진입 차단 (같은 날 재진입 금지) ───────────────────────────────────────────


def block_today(slot: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """오늘은 더 이상 진입하지 않도록 표시 (손절·최고가 청산 후)."""
    now = now or datetime.now()
    return {**slot, "blocked_date": now.date().isoformat()}


def blocks_reentry(
    decision: SellDecision,
    slot: dict[str, Any] | None,
    now: datetime | None = None,
) -> bool:
    """이 청산 뒤 오늘 재진입을 막을지.

    차단의 근거는 '오늘 판단이 틀렸다' 이므로 **오늘 진입한 포지션**의 손절·최고가 청산만
    해당한다. 전 거래일에 산 포지션이 개장 갭으로 청산선을 넘은 것은 어제 판단의 결과이고
    오늘 방향은 아직 시험받지 않았다 — 그런 날 막으면 오늘 판정이 맞아도 들어가지 못한다.

    2026-10-19: 10-16 상승 판정으로 산 TIGER 200 이 개장 갭 -3.14% 로 최고가 대비 -5.55%
    (청산선 -5.41%) 가 되어 09:00 에 청산됐다. 보유기간 만료와 동시에 참이었지만
    `should_sell` 이 최고가 청산을 먼저 판정해 '손실성' 으로 분류됐고, 하락 판정이 맞은
    그날 인버스 진입이 통째로 막혔다. 청산선에 0.14%p 걸쳤느냐가 진입 여부를 갈랐다.

    진입일을 모르면(구버전·외부 편입 슬롯) 예전처럼 차단한다 — 오늘 진입이 아니라는 근거가
    없으면 보수적으로 둔다.
    """
    if decision.allows_reentry_today:
        return False
    now = now or datetime.now()
    entry_day = entry_date(slot)
    return entry_day is None or entry_day >= now.date()


def clear_block(slot: dict[str, Any]) -> dict[str, Any]:
    return {**slot, "blocked_date": None}


def is_blocked(slot: dict[str, Any] | None, now: datetime | None = None) -> bool:
    """오늘 진입이 차단된 상태인지 (손절·최고가 청산이 오늘 발생했는지)."""
    if not isinstance(slot, dict):
        return False
    raw = slot.get("blocked_date")
    if not raw:
        return False
    now = now or datetime.now()
    return str(raw) == now.date().isoformat()


# ── 진입 마감 예외 (사용자 교체) ──────────────────────────────────────────────
#
# 신규 진입은 마감 시각(`trader.SHORT_TERM_ENTRY_UNTIL`) 이후 막힌다. 다만 대시보드의
# '교체' 는 사용자가 그 시각에 직접 고른 것이라 마감과 무관하게 진입시킨다. 날짜로
# 표시하므로 다음 날에는 저절로 풀린다.


def allow_late_entry(slot: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """오늘에 한해 진입 마감 이후에도 진입을 허용하도록 표시."""
    now = now or datetime.now()
    return {**slot, "late_entry_date": now.date().isoformat()}


def late_entry_allowed(slot: dict[str, Any] | None, now: datetime | None = None) -> bool:
    if not isinstance(slot, dict) or not slot.get("late_entry_date"):
        return False
    now = now or datetime.now()
    return str(slot["late_entry_date"]) == now.date().isoformat()


# ── 일반 슬롯과의 보유 분리 ───────────────────────────────────────────────────


def split_holdings(
    holdings: dict[str, dict],
    slot: dict[str, Any] | None,
) -> tuple[dict[str, dict], dict[str, dict]]:
    """증권사 잔고를 (일반 보유, 단기 매매 보유) 로 분리.

    단기 매매 원장 수량만큼을 잔고에서 차감해 일반 슬롯의 몫을 계산한다. 차감 결과가
    0 이하이면 그 종목은 일반 보유에서 제외된다 — 일반 매도 전략이 단기 매매 물량을
    팔아버리는 것을 막는 핵심 장치다.

    수량이 원장보다 적으면(외부 매도 등) 잔고 수량까지만 단기 매매 몫으로 인정한다.

    Returns:
        (일반 보유 dict, 단기 매매 보유 dict) — 둘 다 `get_holdings()` 와 같은 형태.
    """
    general = {code: dict(info) for code, info in holdings.items()}
    short_term: dict[str, dict] = {}

    code = slot.get("code") if isinstance(slot, dict) else None
    reserved = position_qty(slot)
    if not code or reserved <= 0 or code not in general:
        return general, short_term

    info = general[code]
    held_qty = int(info.get("qty") or 0)
    st_qty = min(reserved, held_qty)
    if st_qty <= 0:
        return general, short_term

    short_term[code] = {**info, "qty": st_qty}
    remain = held_qty - st_qty
    if remain > 0:
        general[code] = {**info, "qty": remain}
    else:
        del general[code]
    return general, short_term


# ── 종목 교체(switch) 예약 ────────────────────────────────────────────────────


def has_pending(slot: dict[str, Any] | None) -> bool:
    """교체 예약(pending_target) 이 등록되어 있는지."""
    return (
        isinstance(slot, dict)
        and isinstance(slot.get("pending_target"), dict)
        and bool(slot["pending_target"].get("종목코드"))
    )


def request_switch(slot: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    """보유 중 종목을 `target` 으로 교체 예약 (이전 보유 전량 매도는 트레이더가 처리)."""
    return {**slot, "pending_target": target, "pending_action": "switch"}


def clear_pending(slot: dict[str, Any]) -> dict[str, Any]:
    """교체 예약을 취소하고 현재 활성 종목을 그대로 유지."""
    return {**slot, "pending_target": None, "pending_action": None}


# ── 후보 목록(container) ──────────────────────────────────────────────────────
#
# 오늘 방향에 맞는 ETF 후보(1순위 + 대체)를 `selected_at` + `items` + `direction` 컨테이너로
# 관리한다. selected_at 의 날짜가 오늘과 다르면 트레이더가 일단위로 재선정한다.


def candidates_to_settings(
    items: list[dict[str, Any]],
    direction: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """`find_targets()` 결과를 후보 컨테이너 저장 포맷으로 변환.

    방향 판정 결과(`direction`)를 함께 저장해, 대시보드가 어떤 근거로 오늘 방향이
    정해졌는지 트레이더 재조회 없이 보여줄 수 있게 한다.
    """
    return {
        "selected_at": datetime.now().isoformat(),
        "items": list(items or []),
        "direction": direction,
    }


def today_gap_source(
    container: dict[str, Any] | None,
    now: datetime | None = None,
) -> str:
    """저장된 **오늘자** 방향 판정이 실제로 쓴 갭 출처 라벨. 없으면 빈 문자열.

    두 곳에서 같은 질문을 한다.
      - `keeps_previous_verdict` — "덮어도 되는가" (오늘 갭 판정이 있으면 지킨다)
      - `trader.run()` 의 개장 직후 재판정 — "실측 갭이 반영됐는가"
        (`GAP_SOURCE_LIVE` 인지까지 따진다 — 장전 예상체결가는 추정이라 불충분)

    어제 판정은 오늘 방향의 근거가 아니므로 날짜가 다르면 없는 것으로 본다.

    Args:
        container: 저장된 후보 컨테이너 (`short_term_candidates`).
        now: 판정 기준 시각 (테스트 주입용).

    Returns:
        `market_direction.GAP_SOURCE_*` 중 하나, 또는 "" (갭 없음·어제 판정·형식 불량).
    """
    if not isinstance(container, dict):
        return ""
    verdict = container.get("direction")
    if not isinstance(verdict, dict):
        return ""
    source = str(verdict.get("gap_source") or "")
    if not source:
        return ""
    try:
        stored = datetime.fromisoformat(str(container.get("selected_at"))).date()
    except (TypeError, ValueError):
        return ""
    return source if stored == (now or datetime.now()).date() else ""


def keeps_previous_verdict(
    container: dict[str, Any] | None,
    verdict: dict[str, Any] | None,
    now: datetime | None = None,
) -> bool:
    """새 판정을 버리고 저장된 판정을 유지해야 하면 True.

    장전 창에서는 1분마다 방향을 다시 판정한다. 그런데 갭 신호(가중치 0.50)는 예상체결가
    조회 실패·stale·동시호가 미형성으로 빠질 수 있고, 그렇게 나온 **갭 없는 판정이 이미
    갭을 반영한 판정을 덮으면** 그날 정보량의 절반을 스스로 버리는 셈이 된다.

    그래서 규칙은 하나다 — **갭을 쓴 판정이 갭을 못 쓴 판정보다 우선한다.** 오늘 이미 갭을
    반영한 판정이 저장돼 있는데 새 판정이 갭 없이 나왔다면 새 판정을 버린다. 새 판정이 갭을
    썼다면(장전 예상체결가든 개장 후 실시간 등락률이든) 항상 최신 값으로 갱신한다.

    Args:
        container: 저장된 후보 컨테이너 (`short_term_candidates`).
        verdict: 방금 나온 방향 판정 결과.
        now: 판정 기준 시각 (테스트 주입용).
    """
    if isinstance(verdict, dict) and verdict.get("gap_source"):
        return False        # 새 판정이 갭을 썼다 → 항상 갱신
    return bool(today_gap_source(container, now))


def candidates_need_refresh(
    container: dict[str, Any] | None,
    today: datetime | None = None,
) -> bool:
    """후보 목록이 비어 있거나 다른 날짜에 선정됐으면 재선정 필요 (일단위 초기화).

    후보가 0개여도 `selected_at` 이 오늘이면 재선정하지 않는다 — 중립 판정으로 후보가
    비는 것은 정상 상태이고, 매 주기 방향 판정 API 를 다시 때릴 이유가 없기 때문이다.
    (같은 날 강제 재판정이 필요하면 대시보드의 '방향 재판정' 버튼을 쓴다.)
    """
    if not isinstance(container, dict):
        return True
    selected_at = container.get("selected_at")
    if not selected_at:
        return True
    try:
        selected_date = datetime.fromisoformat(str(selected_at)).date()
    except ValueError:
        return True
    now = today or datetime.now()
    return selected_date != now.date()
