# 자동 주식 트레이더

## 개요

한국투자증권 KIS REST API를 이용해 보유 주식이 **최고점 대비 10% 하락** 시 자동으로 시장가 매도하는 프로그램.

---

## 진행 상태

- [x] 프로젝트 구조 설계
- [x] KIS API 연동 코드 작성 (인증, 잔고조회, 현재가, 매도주문)
- [x] 트레이딩 로직 작성 (최고가 추적 + 손절 조건 확인)
- [x] 한국투자증권 계좌 개설 및 API 키 발급
- [x] `.env` 파일에 API 키 입력
- [x] 모의투자로 테스트
- [x] 실전투자 전환
- [x] Streamlit 대시보드 추가 (보유 종목, 수익률, 손절 상태 시각화)
- [x] `main.py` 단일 실행으로 트레이더 + 대시보드 동시 구동
- [x] 장 마감/주말에도 대시보드 조회 가능 (캐시 기반 마지막 가격 표시)
- [x] `trader.py` 로그 파일(`logs/trader.log`) 기록 추가
- [x] 매수 후보 탐색 로직 추가 (시작 시 1회 실행, `data/buy_candidates.json` 저장)
- [x] 대시보드에 매수 후보 목록 표시 (거래량 상위 5종목 위에)
- [x] 매수/매도 거래 이력 저장 (`data/trade_history.json`) 및 대시보드 표시
- [x] 프로그램 재시작 시 최고가 복원 (`data/peak_prices.json`)
- [x] 로그/데이터 파일을 `logs/`, `data/` 폴더로 분리
- [x] 매수/매도 로직을 Strategy 패턴으로 리팩터링 (`core/strategy/`)
- [x] Strategy 디렉터리 `buy/` · `sell/` 로 분리, `SellStrategy` 인터페이스 범용화 (최고가 상태는 전략 내부로 이전)
- [x] `get_market_cap_rank` KIS 엔드포인트 수정 (`ranking/market-cap`, tr_id `FHPST01740000`) — 404 해결
- [x] KIS 접근토큰 디스크 캐싱 (`data/.kis_token_{mock|real}.json`) — 재시작 시 1분 rate limit 회피
- [x] 매수 후보 전략에 PER·EPS 기반 가치 평가 추가 (`get_per_eps` API, EPS 음수 종목 제외, PER*EPS + 주간등락률 순위 합산 정렬)
- [x] 실제 매수 주문 자동화: 시작 시 예수금을 후보 수로 균등 분할하여 시장가 매수 (슬롯 < 주가여도 최소 1주), 매도 발생 시 후보 재탐색 후 미보유 최상위 1종목을 남은 예수금으로 재매수 (`buy_market_order` 추가)
- [x] 매수 계획 로직을 순수 함수 `plan_initial_buy` 로 분리, 장 마감 시 대시보드에 "매수 예정 미리보기" 표시 (예수금 · 슬롯 · 예상 총액 + 종목별 수량/금액)
- [x] 매수 활성화 옵션 추가 (`data/settings.json`에 영속화, 대시보드 사이드바 토글로 on/off, 기본값 OFF) — 초기매수·매도후재매수 모두 이 플래그를 검사
- [x] 대시보드 자동 새로고침 on/off · 주기(초)도 `data/settings.json`에 영속화, 앱 재시작 시 이전 값 복원
- [x] 대시보드 매수 후보 섹션에 수동 새로고침 버튼 추가 (클릭 시 후보 재탐색 → 파일 저장 → UI 갱신)
- [x] 매수 주문 시 `예수금`(총액) 대신 `주문가능금액`(`nxdy_excc_amt`) 사용하도록 수정 — 이미 매수한 금액을 제외한 실제 주문 가능 금액 기준
- [x] 대시보드 상단에 예수금·주문가능금액 분리 표시
- [x] 매수 후보 선정 기준 변경: `종합순위점수` → `종합티어`로 리네임
- [x] 종합티어 산식 보정: PER*EPS(=주가) 제거 → PER 오름차순 + EPS 내림차순 + 주간등락률 내림차순 3개 순위 합산, PER ≤ 0 종목 제외
- [x] 매수 후보를 종합티어 상위 4종목으로 고정 (`pick_n=4`)
- [x] 대시보드 "거래량 상위 5종목" 섹션 제거 (테스트용 항목 정리), `get_volume_rank` API 함수도 함께 삭제
- [x] 종합티어 가중치 적용: 주간등락률 50%, PER 25%, EPS 25%
- [x] 매수 후보 거래량 상위 20 사전 필터 제거 — 시가총액 상위 100 전체에 종합티어 적용
- [x] 매수 후보 일간등락률 사전 필터 도입 (`get_fluctuation_rank`): 시총 100 ∩ 일간등락률 상위 → 풀 20개에 대해서만 weekly+PER/EPS 조회 (API 호출 200 → 약 42회)
- [x] 일간등락률 교집합 부족 시 시총 상위로 풀 보충 (KIS 일간 상위 상승률 ≒ 중·소형주 → 시총 100 교집합이 비는 케이스 대응) + 진단 로그 추가
- [x] 매수 전략 2종 추가: `HighProximityBuyStrategy`(52주 신고가 근접도 + PER/EPS) / `TechnicalMomentumBuyStrategy`(이평선 정배열·RSI(14)·거래량폭증·20일수익률)
- [x] KIS API 추가: `get_quote_snapshot`(52주 고/저 + PER/EPS/PBR 일괄), `get_daily_ohlcv`(일봉 OHLCV 시계열, `inquire-daily-itemchartprice`)
- [x] 모멘텀 전략 공통 풀 선정 헬퍼 `_pool.select_momentum_universe` 로 추출 (시총 ∩ 일간등락률 + 보충)
- [x] `main.py` · 대시보드 매수 후보 새로고침을 `HighProximityBuyStrategy` 로 전환 (TechnicalMomentum 은 정배열·RSI 필터에서 후보 0개로 통과 종목이 없어 일단 비활성)
- [x] `HighProximityBuyStrategy` 단순화: PER/EPS 가중 제거 → **PER ≤ 30 하한 필터 + EPS≥0** 만 유지, 정렬은 52주 신고가 근접도 단일 기준 (모멘텀 + 가치 신호 미스매치 회피)
- [x] `TechnicalMomentumBuyStrategy` 조건 완화: 정배열 `5MA>20MA>60MA` → `5MA>20MA`, RSI 상한 75 → 80, 최소 일봉 요구 60 → 21 (필터 통과 종목 0개 문제 대응)
- [x] 매수 후보를 전략별로 분리 표시: `Trader(view_strategies=[...])` 인자로 보조 전략 추가 가능, `BuyStrategy.display_name` property 도입, 후보 dict에 `_strategy`/`_strategy_label` 메타 필드 주입, 대시보드는 그룹별 테이블 + "매수 실행" / "view-only" 라벨 표시 (현재 primary=`HighProximity`, view=`TechnicalMomentum`)
- [x] 대시보드 후보 테이블을 컬럼 유연 렌더링으로 변경 (`*(%)` 컬럼 자동 포맷/색상)
- [x] `buy_candidates.json` 에 `status` 필드 도입 (`refreshing` / `ready`) — trader 시작 시·새로고침 시 즉시 갱신 마커를 써서 대시보드가 직전 세션의 stale 후보 대신 "🔄 매수 후보 탐색 중..." 안내 표시
- [x] `HighProximityBuyStrategy` 신고가 기준 52주 → 4주(20영업일)로 단축 (`window_days` 파라미터, `get_daily_ohlcv` 일봉으로 직접 계산) — 텀이 너무 길어 모멘텀 신호가 둔해지는 문제 대응
- [x] 매수 후보 1차 풀 사이즈 20 → 50 으로 확대 (`select_momentum_universe`·두 전략 기본값), 일간등락률 호출 `top_n` 도 풀 사이즈의 2배 자동 산정 — 후보가 신고가 종목으로만 쏠리는 다양성 부족 문제 대응
- [x] 우량+우상향 결합 전략 `QualityTrendBuyStrategy` 추가: EPS≥0 ∧ 0<PER≤50 ∧ 0<PBR≤5 ∧ 20MA>60MA ∧ 현재가>20MA ∧ RSI(14)≤70 필터 → 4주 신고가 근접도 정렬 상위 4. 탈락 카운트(가치/추세/RSI) 로그
  - PER 컷 30 → 50 완화: 한국시장 시총상위 100 중 반도체·2차전지·바이오 성장주 PER 30~50 다수 → 모멘텀 종목 누락 방지
  - PBR ≤ 5 추가: PER 만으로는 EPS 일시 급감 종목이 PER 비정상 통과할 수 있어 자산 기준 거품 차단 보강
- [x] 매수 실행 전략 `HighProximityBuyStrategy` → `QualityTrendBuyStrategy` 로 교체. HighProximity·TechnicalMomentum 은 view-only 보조 전략으로 비교 표시 (`main.py` + `ui/dashboard.py` 수동 새로고침 버튼 양쪽 모두)
- [x] 활성 매수 전략 구성을 `core/strategy/_activate.py` 로 추출 (`primary_buy_strategy()` / `view_buy_strategies()`) — `main.py`·`ui/dashboard.py` 가 동일 모듈을 import 하므로 전략 교체 시 한 곳만 수정
- [x] 기술 지표 헬퍼(`sma`, `rsi`)를 `_indicators.py` 로 추출 (`technical_momentum`·`quality_trend` 공유)
- [x] Python 3.14 기반 `.venv` 가상환경으로 실행 환경 통일 — `start.sh` 가 `.venv/bin/python` 으로 `main.py` 실행, 부재 시 안내 메시지 후 종료. 시스템 Python(3.9)/Homebrew Python(3.11) 혼용으로 인한 의존성 불일치 회피
- [x] 손절 기준(`stop_loss_pct`) 옵션화 — 대시보드 사이드바 number_input(1.0~50.0%, step 0.5)으로 변경 가능, `data/settings.json` 영속화. 기본값은 `config.STOP_LOSS_PCT`(10%) 사용. 트레이더는 매 확인 주기 시작 시 settings 재읽기 → `TrailingStopSellStrategy.stop_loss_pct` 갱신(변경 시 로그)
- [x] 매수 전략 3종 추가: `GoldenCrossBuyStrategy`(5MA가 최근 N일 내 20MA 상향 돌파, 교차 후 일수 오름차순) / `LowPerBuyStrategy`(시총 100 ∩ EPS≥0·PER≤per_max·PBR≤pbr_max → PER 오름차순) / `OversoldReboundBuyStrategy`(직전 RSI≤30 + 오늘 종가>직전 종가 + RSI 회복)
- [x] 매도 전략 2종 추가: `RsiSellStrategy`(RSI(14)≥`rsi_max` 시 매도, 과열 회피) / `MaDeadCrossSellStrategy`(5MA<20MA 시 매도, 데드크로스). 매 주기 `observe()` 에서 일봉 조회 → 캐시; 영속화 없음. `SellStrategy.display_name` 도입(사이드바·헤더 라벨용)
- [x] 전략 레지스트리 구조 도입 (`_activate.py`의 `BUY_STRATEGY_FACTORIES` / `SELL_STRATEGY_FACTORIES`) — 키→팩토리 dict, 옵션 헬퍼(`buy_strategy_options`/`sell_strategy_options`), 클래스→키 역인덱스(`sell_strategy_key_of`)
- [x] view 매수 전략을 사이드바 multiselect 로 사용자 선택 가능 (`data/settings.json::view_buy_strategies`, primary 키는 자동 제외). 트레이더는 `scan_buy_candidates()` 시작 시 매번 settings 재읽기
- [x] 매도 전략을 사이드바 selectbox 로 변경 가능 (`data/settings.json::sell_strategy`) — 트레이더 `_sync_sell_settings()` 가 키 변경 감지 시 새 인스턴스로 교체 + `load()` + 보유 종목으로 `on_buy()` priming. 헤더 metric `손절 기준 → 매도 전략`(전략 `display_name` 표시), 트레일링 스탑 외 선택 시 손절 기준 입력 숨김
- [x] 활성 매수 전략(primary)도 사이드바 selectbox 로 변경 가능 (`data/settings.json::primary_buy_strategy`) — `view_buy_strategy_options()` 가 현재 primary 키를 자동 제외해 multiselect 와 중복 표시 방지. 트레이더 `scan_buy_candidates()` 시작 시 primary·view 모두 settings 재읽기 → 변경 즉시 다음 스캔/재매수에 반영. 헤더 metric 에 "매수 전략" 추가 (5컬럼)
- [x] 사이드바 widget 영속화 race condition 수정: 모든 widget(toggle/selectbox/multiselect/number_input/slider) 에 명시적 `key=` 부여 + `on_change` 콜백으로 사용자 변경 시점에만 `set_setting()` 호출. auto-refresh rerun 마다 widget default 가 settings.json 을 덮어쓰던 문제 해결. session_state 1회 시드(`_init_sidebar_state`) 후 widget 자체가 상태를 유지하도록 변경
- [x] 팩토리 함수의 `or DEFAULT` 패턴이 빈 리스트(`[]`)를 default 로 오해석하던 버그 수정 — `_activate.py::primary_buy_key`/`view_buy_strategies`/`primary_sell_strategy` 와 `trader._sync_sell_settings` 모두 `isinstance` 기반 명시적 검증으로 전환. 빈 view 리스트도 사용자 의도대로 보존되며, 알 수 없는 키는 default 로 일관 fallback
- [x] `stop.sh` 가 main.py PID 만 종료하고 streamlit 자식 프로세스를 orphan 으로 남기던 문제 수정 — `pgrep -f` 로 streamlit/main.py 잔존 인스턴스를 SIGTERM 후 1초 grace period 거쳐 SIGKILL. 좀비 누적으로 인한 settings.json 동시 쓰기 race 재발 방지
- [x] 동시 보유 종목 한도(`max_holdings`) 도입 (기본 5, 1~20) — 사이드바 number_input 으로 변경 가능, `data/settings.json` 영속화. `plan_initial_buy(max_holdings)` 인자가 잔여 슬롯(`max_holdings - len(owned)`) 만큼만 상위 후보 선택. 매도 후 재매수도 한도 미만일 때만 실행 (`execute_post_sell_buy`), 잔고 반영 지연 대비해 방금 매도한 종목은 보유 카운트에서 제외. 매수 예정 미리보기에 "보유/한도" metric 추가
- [x] 매수 후보 전략 전체에 통일 `시그널점수` 컬럼 도입 (0~100, 100=최상위) — 단일 기준 전략은 정렬 기준의 절대 척도 기반 정규화(`HighProximity`/`QualityTrend` proximity×100, `LowPer` 1-PER/per_max, `GoldenCross` 1-(교차일수-1)/max_days, `OversoldRebound` 1-직전RSI/rsi_oversold), 다중 기준 (`TechnicalMomentum`/`VolumeMomentum`)은 기존 `종합티어`(낮을수록 상위) 를 `100×(1-가중rank합/(N-1))` 로 역변환·교체. 대시보드 후보 테이블에 시그널점수 그라데이션(Greens) 배경 적용
- [x] 시그널점수 그라데이션을 matplotlib 비의존 방식으로 전환 — `Styler.background_gradient(cmap="Greens")` 가 matplotlib import 오류를 내던 문제 해결. `_signal_score_bg` 헬퍼가 0~100 값을 (247,252,245)→(0,68,27) 선형 보간한 inline CSS 로 변환, `Styler.map()` 으로 적용. 50 이상은 글자색 흰색으로 가독성 보강
- [x] 후보 테이블 컬럼 순서 고정: `순위` 바로 옆에 `시그널점수` 위치 (전략별 컬럼 셋이 달라도 일관 비교 가능)
- [x] primary 매수 전략이 0개 후보를 반환할 때도 대시보드에 그룹 표시 — 빈 placeholder ("⚠️ 조건 통과 종목 없음") 노출로 "전략이 활성화돼 있으나 시장 조건이 맞지 않음" 을 명시. `buy_candidates.json` 에 `primary_strategy_label` 추가 저장 (trader/대시보드 새로고침 양쪽). 직전까지는 primary 가 0개면 그룹 자체가 사라져 사용자가 "선택은 했는데 안 보인다" 로 오해할 여지가 있었음
- [x] `GoldenCrossBuyStrategy` 풀 사이즈 50 → 100 으로 확대 (`_activate.py` 팩토리에서 `pool_size=100`) — 시총 100 ∩ 일간등락률 상위로 추린 풀 30 내에서 골든크로스 조건 통과 종목이 0개로 떨어지던 문제 대응. `get_daily_ohlcv` 호출 회수는 약 3배(30→100)로 증가
- [x] 매수 예정 미리보기 버그 수정 — primary 전략 후보가 0개일 때 view-only 후보로 fallback 되어 실제 매수 계획에 새어 들어가던 문제. `render_buy_plan_preview` 가 `json_loaded` 플래그를 두어 JSON 자체 로드 실패 시에만 세션 캐시로 fallback 하고, 정상 로드 후 primary 필터 결과가 비면 "조건 통과 종목 없음" 안내 표시
- [x] **종목별 자동매도 토글** 도입 — 보유 종목 테이블을 `st.data_editor` 로 전환해 "자동매도" 체크박스 컬럼 추가 (다른 컬럼은 disabled). 체크된 종목만 매도 조건 충족 시 실제 시장가 매도가 실행되고, 미체크 종목은 조건이 충족돼도 로그만 남기고 보류 (`[name(code)] 매도 조건 충족 (reason) — 자동매도 OFF 로 매도 보류`). `data/settings.json::auto_sell_enabled_codes` (기본 `[]` — 신규 매수 종목은 OFF 시작) 에 영속화, 트레이더가 매 매도 판단 시점에 settings 재읽기. 매도 성공 시 해당 코드를 enabled 리스트에서 자동 제거 → 재매수 시 다시 OFF 기본값으로 시작. 기존 행 색상 스타일(🟡주의/🟠임박/🔴손절)은 data_editor 제약으로 제거, "상태" 컬럼 이모지로 대체
- [x] 자동매도 체크박스 실시간 반영 버그 수정 — 두 가지 원인을 함께 해결: (1) `st.data_editor` 의 `edited_rows` 누적·재해석으로 settings 기반 input df 와 충돌하는 편집이 잘못 폐기되던 문제 → `on_change` 콜백 안에서 `session_state.holdings_editor.edited_rows` 를 직접 읽어 즉시 settings 에 반영, returned df 의존 제거. (2) auto-refresh 의 `time.sleep(refresh_interval) + st.rerun()` 이 Python 스크립트를 잠재워 그 사이 발생한 위젯 클릭이 큐잉만 되고 처리되지 않던 문제 → `streamlit-autorefresh` 의 `st_autorefresh()` 로 교체(JS 기반 비블로킹 새로고침). 의존성 `streamlit-autorefresh` 를 `requirements.txt` 에 추가
- [x] **단기 매매 (단타) 골격 추가** — 보유 종목 테이블 아래에 단일 종목 추적용 별도 테이블 도입 (단일 행 `st.data_editor` + 통합 "자동매매" 체크박스). `core/short_term.py::ShortTermStrategy` 가 `find_target()` / `should_buy()` / `should_sell()` 3개 메서드로 종목 선정 · 매수 · 매도 트리거를 통합 관리하는 stub 클래스로 추가 (조건은 모두 비어있어 실주문 미발생). 영속화는 `settings.json::short_term_trade` 단일 dict (`code` / `name` / `selected_at` / `auto_enabled`). 대시보드 "🔄 종목 선정" 버튼으로 `find_target()` 호출 → 결과를 settings 에 저장. 트레이더 메인 루프가 매 주기 `check_short_term()` 호출 — 자동매매 ON + 종목 지정 시 보유 여부에 따라 매수/매도 분기, 매도 후 슬롯 자동 비움. `auto_sell_enabled_codes` 와는 독립된 단타 전용 슬롯이므로 일반 매도 흐름과 간섭 없음
- [x] **단타 종목 선정 로직 구현** — 코스피200 근사(시가총액 상위 200) 풀에서 **N일(default 5) 연속 종가 상승** 통과 종목 중 **N영업일 누적 상승률 최대** 종목 1개 자동 선정. KIS API 에 코스피200 직접 조회가 없어 시총 상위 200 으로 근사 (시총 200 ≒ 코스피200 + 일부 코스닥 대형주). 호출 수: 시총 1 + 일봉 N+1개 × 200종목 ≈ 약 201회/일단위 1회. 호출 최적화 옵션 `prefilter_positive` (default OFF) 추가 — 일간 등락률 양수 종목으로 사전 필터링 시 일봉 호출 절감 가능하나 KIS ranking API 응답 한도로 누락 위험. `select_kospi200_universe()` 헬퍼로 분리해 추후 다른 단타 전략에서도 재사용 가능
- [x] **단타 매수·매도 트리거 + 수량 정책 구현** — 매수: 종목 선정 자체가 신호 (`should_buy` 항상 True), 주문가능금액의 `SHORT_TERM_BUDGET_RATIO=50%` 로 시장가 매수 (남은 50%는 일반 매수와 자금 경합 회피용). 매도: 매수 평균가 대비 `stop_loss_pct=5%` 이상 하락 시 전량 시장가 매도. **일단위 초기화** — `selected_at` 의 날짜가 오늘과 다르면 트레이더가 `needs_reselection()` 으로 감지해 자동 재선정. **같은 날 재매수 방지** — 매도 시 `sold=True` 플래그 마크, 다음 날 재선정 시 리셋. 대시보드 단타 테이블에 선정사유·매도 완료 안내 표시
- [x] 단타 default 값 조정: `pool_top_n` 200 → **100** (스캔 시간 약 10초 → 약 5초로 단축, 코스피200 의 시총 상위 절반에 집중), 매수 예산을 비율 기반(`SHORT_TERM_BUDGET_RATIO=0.5`) → 고정 상한액(`SHORT_TERM_BUDGET_MAX=3,000,000원`)으로 교체 — 주문가능금액과 300만원 중 작은 쪽으로 매수. 단발성 단타 특성상 비율보다 절대 상한이 자금 관리에 명확
- [x] **단타 선정 로직을 ranking 결합으로 교체** — 이전 "N일 연속 상승" 조건은 시총 상위에서 통과 종목이 0개로 떨어지는 경우가 잦아 폐기. 새 방식: 시총 상위 100 풀 ∩ KIS 등락률 ranking(양봉만) ∩ KIS 거래량 ranking → 두 ranking 모두 등장 종목에 대해 `등락률순위 + 거래량순위` 합산이 작을수록 상위(=양쪽에서 동시에 상위인 종목 선호). 최상위 1종목 선정. **호출 수 약 101회/일 → 3회/일로 절감** (시총 + 등락률 + 거래량, 일봉 조회 완전 제거). [core/kis_api.py](core/kis_api.py) 에 `get_volume_rank()` 복구(`quotations/volume-rank`, tr_id `FHPST01710000`). `ShortTermStrategy` 인자 정리: `consecutive_days`/`prefilter_positive` 제거, `ranking_fetch_n` 추가 (각 ranking API top_n 상한, default 100). 선정사유 포맷도 `"등락률 N위 · 거래량 M위 · +X.XX%"` 로 변경
- [x] 단타 후보 0개 버그 수정 — KIS 시총 API 응답이 30개로 한도 + 거래량 ranking 이 "주식 수 거래량" 기준이라 KOSPI 시총 상위 대형주가 KOSDAQ 저가 소형주에 밀려 시총 ∩ ranking 교집합이 0개로 떨어지던 문제. **시총 풀 fallback 도입** — 시총 풀 ∩ ranking 교집합이 있으면 그것을 우선 사용(코스피200), 없으면 두 ranking 의 시장 전체 교집합으로 fallback. 선정사유 끝에 `· 코스피200` 또는 `· 시장전체` 명시해 사용자가 어느 풀에서 선정됐는지 확인 가능. 종목명/현재가는 두 ranking 응답에서 추출하므로 시총 풀 밖 종목도 정상 표시
- [x] 단타 ranking 시장 구분을 KOSPI 로 한정 — KIS ranking 3종(`get_market_cap_rank`/`get_volume_rank`/`get_fluctuation_rank`)에 `market` 인자 추가 (`"all"`/`"kospi"`/`"kosdaq"` → `FID_INPUT_ISCD` 매핑: 0000/0001/1001). 다른 전략 영향 없도록 default 는 `"all"` 유지(backward compat), `ShortTermStrategy.find_target` 만 세 ranking 모두 `market="kospi"` 호출. KOSDAQ 저가 소형주가 거래량/등락률 상위를 채우는 문제를 ranking 응답 단계에서 차단. fallback 라벨도 `KOSPI 시총상위` / `KOSPI` 로 변경해 의미 명확화
- [x] 단타 ranking 을 **KOSPI200 지수 구성종목 한정**으로 더 좁힘 — `_MARKET_ISCD` 에 `"kospi200": "2001"` 추가, ranking 3종이 모두 `FID_INPUT_ISCD=2001` 응답을 정상 반환하는 것을 실 KIS 호출로 검증 완료. `select_kospi200_universe()` default 도 `market="kospi200"` 으로 갱신해 함수명과 의미 일치. 실 검증 결과: 이전 "양봉등락률∩풀 0 / 거래량∩풀 1 / 교집합 0" → "시총 30 / 양봉등락률 30 / 거래량 30 / 시총교집합 2" 로 후보 안정 확보 (한화오션 등 KOSPI200 종목 선정). fallback 라벨 `KOSPI200 시총상위` / `KOSPI200` 로 갱신
- [x] **단타 매도 후 실시간 재선정 + 독립 자금 풀** — 기존 `sold` 플래그 폐기, 매도 직후 즉시 `find_target(exclude_codes={매도종목})` 호출해 다음 단타 종목 선정 (같은 사이클에서 매도→재선정, 매수는 다음 사이클). 직전 매도 종목은 후보에서 제외해 매도 즉시 같은 종목 재진입 차단. **단타 자금 풀 독립 추적** — `short_term_trade.last_realized_amount` 에 직전 매도 회수 금액(체결가×수량) 저장, 다음 매수 예산은 `min(last_realized_amount, SHORT_TERM_BUDGET_MAX, 주문가능금액)`. 이익(330만 회수)은 상한(300만)으로 캡되어 일반 자금으로 풀려나가고, 손실(250만 회수)은 단타 풀에서 그대로 흡수 — **일반 자금에서 손실분을 보충하지 않음**. `target_to_settings(..., last_realized_amount=...)` 시그니처 변경, `find_target(exclude_codes=...)` 인자 추가. 대시보드에도 "다음 진입 예산 상한" caption 표시
- [x] **단타 개장 직후 매수 지연** — 시초가 변동성에 휩쓸려 '진짜 오르는 종목'을 못 잡는 문제 대응. 종목 탐색·선정은 9시부터 진행하되, 실제 시장가 매수는 **개장 후 지연(분) 경과 이후**에만 실행. `core/trader.py::short_term_buy_window_open(now)` 헬퍼가 `now ≥ 09:00 + delay` 를 판정, `check_short_term` 의 미보유 매수 분기에서 지연 시간 이전이면 로그만 남기고 보류. 매도·재선정은 시간 제약 없이 정상 동작 (지연 이후엔 종일 매수 허용이므로 장중 재매수에는 영향 없음)
- [x] **단타 매수 지연 사이드바 조절** — `settings.json::short_term_buy_delay_min` (기본 10, 0~60분, 0=개장 즉시) 영속화 + 사이드바 "🎯 단기 매매 (단타)" 섹션 number_input. `short_term_buy_window_open`/`short_term_buy_start_label`/`short_term_buy_delay_min(헬퍼)` 가 매 판정 시 settings 재읽기 → 변경 즉시 반영. 잘못된 타입/음수는 기본값 fallback. 대시보드 동작 안내에 실제 매수 시작 시각(예: 09:10) 동적 표시
- [x] **단타 보유 중 재선정 시 유지/교체 사용자 승인** — 활성 단타 종목을 **보유 중**일 때 일단위/수동 재선정으로 새 종목이 잡히면 즉시 덮어쓰지 않고 `short_term_trade.pending_target`(대기 후보, find_target 원형 보관)으로 staging 하고 활성 슬롯은 유지. 대시보드에 **[이전 종목 유지] / [새 종목으로 교체]** 버튼 노출 — 유지 시 대기 후보 폐기, 교체 시 `pending_action="switch"` 마킹 → 트레이더가 다음 주기에 **이전 보유 전량 시장가 매도(회수 금액을 다음 매수 예산 상한으로 이월) 후 전환**(장 시간 외면 개장 후 재시도). 미보유 슬롯은 기존처럼 즉시 자동 갱신. `reselect_checked_date` 로 같은 날 재선정 API 3회 중복 호출 차단. _(아래 다중 후보 모델 도입으로 '유지/교체 버튼'은 콤보 박스 선택으로 대체됨 — switch 메커니즘은 유지)_
- [x] **주문 `rt_cd` 검증 — HTTP 200·rt_cd≠"0" 거부를 유령 체결로 기록하던 버그 수정** — KIS 는 주문 거부도 **HTTP 200 + `rt_cd:"1"`** 로 보내는데(예: `"모의투자 영업일이 아닙니다"` msg_cd 40100000, 초당 거래건수 초과 EGW00201), `_request` 가 HTTP 상태만 검사해 거부를 '성공' 으로 처리 → 거래 이력에 체결되지 않은 유령 매수가 기록되고 잔고와 불일치하던 문제. `_request` 가 본문 `rt_cd != "0"` 이면 `KisApiError(msg_cd·msg1 포함)` 를 raise 하도록 보강 — 트레이더 except 가 잡아 `매수 실패: 모의투자 영업일이 아닙니다.` 로 정확히 로깅하고 `log_trade` 미호출(유령 이력 차단). 단, `EGW00201`(초당 거래건수 초과)은 일시 제한이라 backoff 후 재시도. 기존 유령 매수 이력 1건(LG전자) 정리. **모의서버는 영업일(평일)에만 체결**하므로 주말·시간외 주문은 이 경로로 거부됨 — 실거래 검증은 평일 장중 필요
- [x] **모의투자 상시거래 — 장 시간 게이트를 모의 모드에서 우회** — 주말·시간외에 매수가 일어나지 않는 게 정상(장 마감)인데 모의 테스트가 불편하다는 요구 대응. `core/trader.py` 에 `is_trading_time()` 추가 (`IS_MOCK or is_market_open()`) — 실전은 정규장(평일 09:00~15:30)에만 매매(오발주 방지), 모의는 장 시간 무관 상시 매매. 트레이더 매매 게이트 4곳(초기매수·메인 루프·단타 교체)을 `is_market_open()` → `is_trading_time()` 로 교체, `is_market_open()` 은 실제 시장 상태 표시(대시보드 '장 상태' 배지) 전용으로 유지. 대시보드 `market_open=is_trading_time()` 로 매매 활성 판정, 헤더는 `실제마감 ∧ 모의` 시 "🟢 운영 중 (모의)" + "모의 상시거래" 안내 배너 표시. 시작 로그에도 `[모의] 상시거래 모드` 명시. **주의(코드 주석·UI 에 명시)**: KIS 모의서버는 정규장 시간에만 체결하므로 시간외 시장가 주문은 서버에서 거부될 수 있음(주문 응답 msg1 로 확인) — 우회는 어디까지나 매매 '로직' 검증용
- [x] **단타 매매 종목 선택 UI 를 콤보 박스 → 라디오 목록으로 교체** — 후보 중 1종을 별도 콤보 박스(`st.selectbox`)로 고르던 방식이 직관적이지 않아, 후보 목록에서 직접 라디오 버튼으로 1종을 선택하는 방식(`st.radio`)으로 전환. 라디오 라벨에 `순위·종목명·[코드]·(등락률%)` 을 담아 목록 자체가 선택지 역할(상세 현재가·거래량·선정사유는 위 읽기전용 표가 보완). `key="short_term_select"`/`on_change=_on_short_term_select_change` 그대로라 선택 처리·교체 예약(`request_switch`)·자동매매 토글 로직은 무변경. 관련 docstring·help·안내 문구의 "콤보 박스" → "라디오 목록" 일괄 갱신
- [x] **KIS REST 호출 공용 헬퍼 `_request()` 도입 — 일시적 5xx 재시도 + 에러 본문 노출** — KIS 모의투자 서버가 잔고/주문 API 에서 간헐적으로 500 Internal Server Error 를 반환해 대시보드가 죽던 문제 대응. `core/kis_api.py` 의 모든 GET/POST 호출(13곳)을 `requests.X → raise_for_status → json()` 직접 패턴에서 `_request(method, url, tr_id, params=/json_body=)` 단일 헬퍼 경유로 전환. 헬퍼는 (1) 5xx·네트워크 오류를 지수 backoff(`_RETRY_BACKOFF=1s × attempt`)로 최대 `_MAX_ATTEMPTS=3`회 재시도, (2) 4xx·재시도 소진 시 KIS 가 본문에 담는 `msg_cd`/`msg1` 을 폐기하지 않고 로그·`KisApiError` 메시지에 노출(`raise_for_status()` 는 URL 만 보여주고 본문을 버림), (3) `_REQUEST_TIMEOUT=10s` 로 무한 대기 방지. 토큰 발급(`get_token`)은 인증 전용 헤더라 의도적으로 직접 호출 유지. 모의투자 실호출로 검증 중 실제 500 발생 → 재시도로 자동 복구 확인
- [x] **대시보드 '단타' 표현 중복 정리 — 대표 명칭을 '단기 매매'로 통일** — 단타 섹션 제목이 `🎯 단기 매매 (단타) — 단타 (코스피200···)` 처럼 같은 의미를 한 줄에 3번(병기 `(단타)` + `display_name` 접두사 `단타 `) 노출하던 중복 제거. `ShortTermStrategy.display_name` 에서 `단타 ` 접두사 삭제(→ `코스피200·등락률+거래량 ranking·5%손절`), 대시보드 화면 텍스트 7곳에서 '단타' 제거: 섹션/사이드바 제목 병기 `(단타)` 제거, `단타 후보→후보`, expander `단타 매매 동작 안내→동작 안내`, `단타 자금 풀→이 매매 자금 풀`, help `단타 실매수→실매수`. 코드 docstring 의 '단타'는 화면 비표시라 가독성용으로 유지. `display_name` 소비처는 대시보드 1곳뿐이라 영향 국소
- [x] **가격 확인 주기 `CHECK_INTERVAL` 10분 → 1분(600→60초) 단축** — 매도 판단이 polling 방식이라 조건 충족~실제 매도 사이 최대 1주기 지연이 발생하는데, 10분은 손절 반응성이 너무 둔하다는 판단. 한 사이클 호출량(`get_holdings` 1 + 보유 종목당 `get_current_price`, 매도 전략 `trailing_stop`은 추가 일봉 호출 없음)이 분당 수회 수준이라 KIS rate limit 에 여유 → 10배 잦아져도 안전. 손절 최대 지연 10분 → 1분. `config.py` 상수 유지(사이드바 노출은 별도 "다음 작업 후보" 로 보류)
- [x] **대시보드에서 모의/실전 모드 표시 일괄 제거** — 모의투자는 매매 로직 검증용으로만 쓰고 실사용은 안 해 view 의 모드 표시가 불필요하다는 판단. `ui/dashboard.py` 에서 (1) 탭 제목 `트레이더 [모의]/[실전]` → `트레이더`, (2) `🟢 모의투자(MOCK)` / `🔵 실전투자(LIVE)` 모드 배지, (3) `🟢 모의 상시거래` 안내 배너, (4) 장 상태 metric 의 `운영 중 (모의)` 분기를 모두 제거 — 장 상태는 `is_market_open()` 기준 `운영 중`/`마감` 만 표시. 미사용이던 `MODE_LABEL` import 와 `IS_MOCK` import 도 함께 정리. **로직은 무변경** — `config.IS_MOCK` · `core/trader.py::is_trading_time()`(모의 상시거래 게이트) 는 그대로 유지되므로 실제 모의/실전 동작·키 분리·상시거래는 코드 레벨에서 계속 작동. 대시보드 `market_open=is_trading_time()` 매매 활성 판정도 유지
- [x] **재매수 시 최고가(peak) stale 버그 수정** — 매도 후 `peak_prices` 에서 종목 항목이 제거되지 않아, 재매수 시 `on_buy` 가드(`code not in peak_prices`)가 통과하지 못해 이전 보유 구간의 (대개 더 높은) 최고가가 그대로 남던 문제. 매수가보다 낮게 재진입해도 옛 최고가 기준으로 하락률이 과대 계산돼 즉시 손절되는 오작동 발생. `SellStrategy` 에 **`on_sell(code)` 훅** 추가(기본 no-op), `TrailingStopSellStrategy.on_sell` 이 해당 종목 peak 제거 후 영속화. 트레이더 `check_and_sell` 가 매 주기 신규 매수 감지와 **대칭으로 사라진 종목(`_known_holdings - current_codes`)을 청산으로 감지**해 `on_sell` 호출(자동·수동·외부 체결 모두 포괄). 재매수 시 가드가 정상 통과 → `on_buy` 가 매수가를 새 최고가로 세팅 → `observe` 가 1분마다 상향 갱신. 더불어 대시보드를 peak_prices.json **읽기 전용 소비자**로 전환(`_load_peak_prices()` 가 매 새로고침 파일 재읽기, 자체 write 제거) — 트레이더 단일 소유로 dual-writer 가 stale 최고가를 파일에 재오염시키던 문제 차단
- [x] **VolumeMomentumBuyStrategy 가치 신호 EPS → ROE 교체** — PER=주가/EPS 라 PER·EPS 를 함께 비교하면 같은 축(주가 대비 이익)을 중복 평가해 무의미하던 문제. EPS 를 **ROE(자기자본이익률)** 로 교체해 PER(밸류에이션)·주간등락률(모멘텀)과 직교하는 자본 효율성 신호를 추가. ROE 는 높을수록 무조건 좋은 게 아니므로(과도한 레버리지·일회성 이익으로 부풀 수 있음) **적정 범위 근접도로 점수화**: 10~20% 만점, <10% 선형 감점, >20% 완만한 감점(50%↑ 잔여 0.3). 가중은 주간등락률 50% · PER 25% · ROE밴드 25%. KIS 재무비율 API(`get_roe`, `finance/financial-ratio`, tr_id `FHKST66430300`, `roe_val`) 추가. PER≤0·ROE 없음/적자(≤0) 종목 제외. `display_name` 의 `(legacy)` 제거 → `거래량+주간등락·PER·ROE`. 후보 dict EPS→ROE(%) 컬럼 교체(대시보드 `(%)` 자동 포맷 적용, 적자 배제로 양수만 표시)
- [x] **외부 툴 매매로 인한 stale 최고가(peak) 오염 차단** — 트레이더가 내려가 있는 동안(또는 외부 툴로) 매도된 종목은 `on_sell` 정리가 누락되어 `peak_prices.json` 에 orphan 최고가가 남고, 같은 종목 재매수 시 `on_buy` 가드(`code not in peak_prices`)에 막혀 이전 구간의 (대개 더 높은) 최고가가 그대로 남아 매수가 대비 과도 하락으로 즉시 손절되던 문제. **두 갈래로 차단**: (1) `SellStrategy.on_buy(code, buy_price, reset=False)` 에 `reset` 인자 추가 — `check_and_sell` 의 신규 편입 감지(`current_codes - _known_holdings`)는 `reset=True` 로 호출해 orphan 이 있어도 평균단가로 **강제 재설정**, 시작 priming 경로는 `reset=False`(기본)로 누적된 정상 최고가 보존. (2) `SellStrategy.reconcile(held_codes)` 훅 신설(기본 no-op, `TrailingStop` 구현) — 시작 시·매도 전략 교체 시 실제 보유하지 않는 종목의 orphan 최고가를 일괄 폐기. 외부 툴 매수/매도여도 다음 사이클 보유 갱신에서 평균단가가 최고가로 정상 세팅됨
- [x] **단타 다중 후보(최대 5종) + 콤보 박스 선택 모델** — 단일 자동 선정 → **상위 N종(`SHORT_TERM_CANDIDATE_COUNT`=5) 후보 선정**으로 전환. `ShortTermStrategy.find_targets(n, exclude_codes)` 가 ranking 결합 상위 N종 리스트 반환(`find_target` 은 n=1 wrapper). 후보는 `settings.json::short_term_candidates`(`{selected_at, items}`) 컨테이너에 일단위 보관. 대시보드: **읽기 전용 후보 테이블**(순위/종목명/현재가/등락률/거래량/선정사유) + **콤보 박스(selectbox)로 매매할 1종 선택** + 단일 `자동매매` 토글. 실거래는 한 번에 1종(활성 슬롯)만 진행. 재선정 시 **보유 종목은 유지**(보호), 미보유 슬롯만 새 후보 #1로 자동 지정(Q2). 보유 중 콤보로 다른 종목 선택 시 `request_switch` → 트레이더가 이전 보유 전량 매도 후 전환(`_short_term_switch` 재사용). `check_short_term` 의 reselect 로직을 `_short_term_refresh_candidates` 로 교체, `core/short_term.py` 에 `find_targets`/`candidates_to_settings`/`candidates_need_refresh`/`empty_candidates`/`request_switch` 추가, 단일-슬롯 전용 헬퍼(`stage_pending`/`mark_switch`/`mark_reselect_checked`/`reselect_checked_today`/`needs_reselection`/`reselect_checked_date` 필드) 제거. 대시보드 data_editor(체크박스) → dataframe + selectbox + toggle 로 교체
- [x] **초당 거래건수 초과(EGW00215) 대응 — 한도 코드 재시도 일반화 + 잔고 단기 캐시** — 실거래 중 `inquire-balance` 가 `rt_cd:1 / msg_cd:EGW00215`("원장에서 허용 가능한 초당 거래건수 초과") 를 HTTP 500 본문으로 반환하며 보유 조회가 실패하던 문제. EGW00215 는 게이트웨이(EGW00201)와 별개인 **원장(브로커리지 백엔드) 레벨** 한도라 trader 루프(매도점검·단타가 `get_holdings`/`get_cash_balance` 다회 호출)와 Streamlit 대시보드 subprocess 의 독립 호출이 합쳐져 초당 한도를 burst 로 초과. **(1) 한도 코드 재시도 일반화** — `_RATE_LIMIT_CODES={EGW00201,EGW00215}` 집합 도입, `_request` 가 본문 JSON 을 먼저 파싱해 HTTP 200·4xx·**500** 어느 상태로 오든 `msg_cd` 가 한도 코드면 `_RATE_LIMIT_BACKOFF(1s)×attempt + jitter(0~0.5s)` 후 재시도(다음 1초 창으로 이월). 기존엔 EGW00201 만, 그것도 200 응답 경로에서만 처리돼 500 본문 한도는 누락됐음. **(2) 잔고 단기 캐시** — `_inquire_balance` 에 `_BALANCE_CACHE_TTL=3.0s` 캐시 도입, 한 사이클 내 `get_holdings`+`get_cash_balance`+`get_holdings` 중복 원장 호출(EGW00215 의 직접 원인)을 1회로 합침(TTL≪`CHECK_INTERVAL`=60s 이라 판단 granularity 무영향). 자기 `buy_market_order`/`sell_market_order` 직후 `_invalidate_balance_cache()` 로 무효화해 stale 보유 방지. mock 검증 3종(500+EGW00215 재시도 성공 / 3회 호출→원장 1회 / 주문 후 무효화) 통과.
- [x] **KIS 호출 cross-process throttle — 두 프로세스 합산 burst 사전 차단 (계층 2)** — trader 프로세스와 Streamlit 대시보드 subprocess([main.py](main.py))가 같은 app key 의 초당 한도를 독립 소모해, in-process 캐시/재시도(계층 1·3)만으로는 두 프로세스 호출이 합쳐진 burst 를 못 막던 한계 해소. `data/.kis_throttle_{mock|real}.lock` 파일에 '다음 호출 허용 시각'을 기록하고 `fcntl.flock(LOCK_EX)` 으로 직렬화하는 **'슬롯 예약' 패턴** `_throttle()` 도입 — flock 진입 → 저장된 `prev` 읽기 → `slot=max(now,prev)` 계산 → 다음 호출자용 `slot+_MIN_INTERVAL` 기록 → flock 해제 후 슬롯까지 sleep(lock 쥔 채 자지 않아 상대 프로세스 불필요 차단 방지). 같은 머신 wall clock(`time.time()`) 공유라 프로세스 간에도 슬롯이 단조 증가. `_request()` 의 매 호출 직전(재시도 포함) 호출. 초당 한도 `_MAX_CALLS_PER_SEC`=실전 10/모의 2 (KIS 공식 상한 20·2 대비 보수적 — 원장 한도 + 2프로세스 분담 고려). `fcntl` 부재(비 Unix)·파일/flock 오류 시 throttle 없이 진행(가용성 우선, 거래 안 막음). 검증: 2프로세스×10호출 동시 기동 → 20건이 ~50ms 간격으로 직렬화(위반 0건, 총 ~950ms), 재시도+throttle 통합 동작 정상
- [x] **로그 파일 일별 분리** — 단일 `logs/trader.log` 무한 누적 → `logs/trader-YYYY-MM-DD.log` 일별 파일로 전환. `core/logger.py::log()` 가 **매 호출 시점의 날짜**로 경로를 산출하므로 트레이더가 자정을 넘겨 계속 실행돼도 재시작 없이 다음 날 파일로 자동 분리(`log_path_for(dt)` 헬퍼). 대시보드는 `current_log_file()`(오늘) 우선, 자정 직후·기동 직후처럼 오늘 파일이 아직 없으면 `latest_log_file()`(가장 최근 수정 일별 로그)로 폴백 — 표시 중인 파일명을 caption 으로 노출. glob 패턴 `trader-*.log` 는 하이픈 없는 레거시 `trader.log` 를 매칭하지 않아 과거 누적 파일과 깔끔히 분리(레거시 파일은 보존, 신규 로그만 일별). `start.sh` 의 `logs/startup.log`(nohup 콘솔 캡처)는 별개 메커니즘이라 무관
- [x] **오래된 로그 자동 정리(보존 5일)** — `core/logger.py::cleanup_old_logs(retention_days=RETENTION_DAYS=5)` 추가. **파일명 날짜**(mtime 아님 — touch 돼도 '기록된 날' 기준 일관 판정) 기준 `(오늘 - 파일날짜).days >= 5` 인 일별 로그 삭제. 예) 오늘 6/12 → 6/7(5일 전) 이전 삭제, 6/8~6/12(5일치) 보존. 트리거 2곳: **(1) 새 일별 파일 생성 직후** — `log()` 가 당일 첫 기록(=자정 경과/당일 첫 호출)을 `is_new_file` 로 감지해 호출, **(2) 프로세스 기동 시** — `main.py` 진입부에서 1회 호출. 삭제 실패(권한·동시 삭제 race)는 무시(`OSError` catch — 로그 정리가 본 로직·거래를 막지 않음). 레거시 `trader.log` 및 무관 파일(`startup.log`)은 정규식 `trader-\d{4}-\d{2}-\d{2}\.log` 에 안 잡혀 보존. 검증: 경계(0~7일 전) 정확 삭제·5일치 보존·레거시 보존, 새 파일 생성 트리거 동작 확인
- [x] **단타 매수·매도 조건 리팩토링 (진입 게이트 + 트레일링 청산)** — 기존 "선정 즉시 무조건 시장가 추격 매수 + 매수가 대비 -5% 손절만" 구조는 ① 진입 필터 부재로 급등 고점에 물리고 ② 익절 없이 손절 일변도라 "올라도 못 팔고 결국 -5%에서만 청산" → 기대값이 구조적으로 음수였던 문제 대응. **진입(`should_buy(target, snapshot)`)**: 선정은 후보일 뿐, 진입 시점 당일 시세로 게이트 검사 — (1) 과열 컷(전일대비등락률 ≤ `entry_max_chg_pct`=15%) (2) 반등 확인 컷(현재가 ≥ 당일 저가 × (1+`entry_min_rebound_pct`/100), 기본 +1% — 저점에서 흘러내리는 '떨어지는 칼날' 회피, 갭하락 시작 종목도 저점 반등 중이면 통과. 기존 "현재가 ≥ 시가" 기준을 교체) (3) 옵션 고점 추격 컷(`entry_min_pullback_pct`=0 비활성). 미충족 시 매수 보류·다음 주기 재평가(슬롯·후보 유지). **청산(`should_sell`)**: 3중 구조 — ① 하드 손절 매수가 대비 -`stop_loss_pct`(5%→**3%**) ② **트레일링 스탑** 수익 +`trail_arm_pct`(3%) 도달 무장 후 진입 후 최고가(peak) 대비 -`trail_drop_pct`(2%) 하락 시 청산 ③ 옵션 하드 익절(`take_profit_pct`=0 비활성, 트레일링 위임). peak 는 단타 슬롯(`short_term_trade.peak`)에 저장 — 트레이더가 매 주기 현재가로 상향 갱신(`update_peak`), 매수 직후 체결가로 초기화(`set_peak`), 매도/교체/재선정 시 `EMPTY_TARGET` 으로 자동 리셋(일반 보유 `peak_prices.json` 과 독립). **추가 API 호출 0** — `get_quote_snapshot` 에 당일 `시가/고가/저가` 필드 추가, 트레이더 단타 경로를 `get_current_price` → `get_quote_snapshot` 으로 교체(같은 `inquire-price` 1회). 대시보드 동작 안내 문구도 진입 게이트·3중 청산으로 갱신

- [x] **장 전 준비(pre-market) 시간 도입 — 개장 전 매수·단타 후보 사전 선정** — 정규장은 09:00 시작이지만 장외(시간외) 거래가 8:00/8:30 부터 먼저 열리는 경우가 있어, 매매 불가하지만 조회 가능한 이 구간에 매수/매도 항목을 미리 정해두고 싶다는 요구 대응. `config.PRE_MARKET_OPEN`(기본 `"08:30"`) + `settings.json::pre_market_open_time`(사이드바 `st.time_input` 30분 단위로 변경, "HH:MM" 영속화) 도입. `core/trader.py` 에 `is_pre_market(now)`(평일 설정시각~09:00 직전) · `pre_market_open_time()` · `Trader.prepare_market_open()`(=`scan_buy_candidates` + `_prepare_short_term`, **주문 없이 조회·후보 선정만**) 추가. `run()` 메인 루프에 **장전 준비 분기** 신설 — 정규장도 모의 상시거래도 아닌 시간에 `is_pre_market` 면 하루 1회(`prep_date` 가드) 매수·단타 후보를 사전 선정하고 `did_initial_buy=False` 리셋해 개장(09:00)과 동시에 신선한 후보로 초기매수·단타 진입. 새벽(장전 시작 이전)에 기동 시엔 `prep_date=None` 으로 두어 08:30 도달 시 신선한 데이터로 재선정. 매도 측은 `fetch_price` 가 `market_open` 무관하게 실시간 조회를 시도하므로 장전에도 보유 종목 현재가·하락률(매도 예상)이 이미 표시됨. 대시보드 헤더에 `🕗 장 전 준비` 장 상태 + 안내 배너 추가

- [x] **일 단위 단기 매매를 ETF 방향 매매로 전면 교체** — 개별주 ranking 방식(`ShortTermStrategy`) 폐기, **장 전 시장 방향 판정 → 상승이면 코스피200 지수 ETF · 하락이면 인버스 ETF** 를 개장과 함께 매수하는 `EtfDayTradeStrategy` 로 대체. 상세는 아래 4개 축.
  - **방향 판정** ([core/market_direction.py](core/market_direction.py)): 지수 프록시(KODEX 200) 일봉의 ① 이평선 추세(5MA vs 20MA, 가중 0.35) ② 전일 등락률(0.25) ③ 최근 3일 수익률(0.20) 에, ④ **장전 예상체결가 갭**(0.20) 을 가중 합산해 [-1, +1] 점수를 만들고 부호로 상승/하락을 가른다. 각 신호는 정규화 기준(추세 1.5% · 전일 1.5% · 3일 3% · 갭 1.0%)에서 ±1 로 포화. 갭을 못 쓰면 남은 가중치로 재정규화해 점수가 0 쪽으로 끌려가지 않게 한다. `neutral_band`(기본 0) 이내면 중립 → 당일 진입 보류.
  - **예상체결가 stale 판정**: KIS `inquire-asking-price-exp-ccn`(tr_id `FHKST01010200`, `get_expected_open_quote` 신규) 은 **장 시간 외에도 직전 세션 잔존값을 그대로 반환**한다(일요일 호출 시 금요일 데이터 확인 — 기준가 113,230 ≠ 전일 종가 106,365). 응답의 `기준가(stck_sdpr)` 가 일봉 기준 전일 종가와 일치할 때만 오늘 세션 데이터로 인정하고, `예상거래량 > 0` 도 함께 검사. 장중에는 실시간 등락률로 갭 신호를 대체(오늘 일봉 존재 여부로 분기).
  - **ETF 유니버스 + 대체 ETF** ([core/etf_universe.py](core/etf_universe.py)): 정방향 5종(KODEX 200 → TIGER 200 → RISE 200 → PLUS 200 → KIWOOM 200) · 인버스 3종(KODEX 인버스 → TIGER 인버스 → ACE 인버스) 을 유동성 순으로 정의. **1순위 ETF 를 일반 매수 슬롯이 이미 보유 중이면 같은 지수를 추종하는 대체 ETF 로 자동 회피**해 종목코드 레벨에서 포지션을 분리한다. 종목코드·종목명은 KIS `search-stock-info`(CTPF1002R) 실호출로 확인. 레버리지/인버스2X 는 제외(2배 상품은 지수 2.5% 변동만으로 -5% 손절에 걸려 전략 의도와 불일치).
  - **4중 청산**: ① 손절 매수가 대비 -5% ② 매수 이후 **최고가 대비 -5%** ③ **보유기간 만료** — 매수 다음 거래일 개장 시 전량 청산 후 그날 방향으로 재진입 ④ (옵션) 당일 15:15 마감 강제청산. **손절·최고가·마감 청산이 나면 그날은 재진입 차단**(`blocked_date`), 보유기간 만료만 같은 날 재진입 — 판단이 틀린 날 같은 자리에 다시 들어가는 것을 막는다.
- [x] **단기 매매 자체 원장(ledger) 도입 — 일반 슬롯과 손익·수량 완전 분리** — 증권사 잔고는 같은 종목코드를 하나의 평균단가로 합치므로, 일반 매수로 KODEX 200 을 보유한 상태에서 단기 매매가 같은 종목을 사면 양쪽 수익률이 모두 왜곡된다. 단기 매매 슬롯이 `entry_price`/`qty`/`entry_at`/`peak` 를 `settings.json` 에 직접 기록하고 **손익 판단·매도 수량을 전부 원장 기준**으로 처리. `split_holdings(holdings, slot)` 이 잔고에서 원장 수량을 차감해 (일반 보유, 단기 보유) 로 나누며, 이 값을 `check_and_sell`·`execute_initial_buy`·`execute_post_sell_buy`·매도전략 priming·대시보드 보유 테이블이 모두 사용 — 일반 매도 전략이 단기 매매 물량을 팔거나, 단기 종목이 `max_holdings` 를 잡아먹는 간섭을 차단. **원장 정합성 보정**(`_reconcile_short_term_ledger`): 잔고에 없으면 외부 청산으로 보고 원장 정리, 잔고 < 원장이면 수량 하향, 잔고 == 원장이면 증권사 평균단가를 실제 체결가로 보고 진입가 보정(시장가 주문의 주문가↔체결가 괴리 해소).
- [x] **단기 매매 파라미터 사이드바 노출** — `short_term_budget`(진입 예산 상한, 기본 300만) · `short_term_stop_loss_pct`(5%) · `short_term_peak_drop_pct`(5%) · `short_term_close_at_market_end`(당일 마감 강제청산) 을 `settings.json` 영속화 + 사이드바 위젯으로 조절. 트레이더가 매 주기 `_sync_short_term_settings()` 로 재읽기해 변경 즉시 반영(변경 시에만 로그). 매수 지연 기본값도 10분 → **0분(개장 즉시)** 으로 변경 — ETF 방향 매매는 '장 전에 정한 방향대로 개장과 함께 진입' 이 설계 전제.
- [x] **대시보드 단기 매매 섹션 개편** — 오늘의 **방향 패널**(방향·점수·매매 방침 metric + 신호별 관측값/점수/가중치 표 + 갭 신호 출처·판정 시각) → ETF 후보 테이블(우선순위·시그널점수·선정사유) → 라디오 선택 + 자동매매 토글 → **원장 기반 포지션**(진입가·보유수량·수익률 + 손절선/최고가 청산선/청산 예정 시점 caption) → 재진입 차단 안내 + 수동 해제 버튼 순으로 구성. '🔄 후보 선정' 버튼은 '🔄 방향 재판정' 으로 교체. 보유 종목 테이블에서는 단기 매매 물량이 차감되어 표시.
- [x] **단기 매매 자금을 손익 누적형 '자금 풀' 로 전환** — 기존에는 진입 예산이 `min(직전 회수액, 상한 300만, 주문가능금액)` 이라 **이익이 나면 상한에서 잘려 초과분이 일반 자금으로 새어나가고**(300만 → 330만 회수 → 다시 300만만 투입), 손실만 다음 진입에 반영되는 비대칭 구조였다. 이제 `short_term_budget`(배정액/씨드)에서 출발하는 **자금 풀**(`settings.json::short_term_pool`)이 실제 운용 자금이 되고, 청산할 때마다 `풀 += (회수액 − 투입액)` 으로 **실현손익이 그대로 누적**된다 — 벌면 다음 진입 금액이 커지고(복리), 잃으면 줄어든 금액으로 들어간다. 진입 예산은 `min(자금 풀, 주문가능금액)`. 일반 자금에서 손실을 보충하지도, 이익을 빼내지도 않는 독립 풀 성격은 그대로 유지. `trader.apply_short_term_pnl(invested, realized)` 가 청산·교체 양쪽에서 정산하며, 투입액은 `invested_amount(slot) = 진입가 × 수량`(진입가는 실제 체결 평균단가로 보정된 값)이라 시장가 주문의 주문가↔체결가 괴리가 손익에 새지 않는다. 슬롯의 `last_realized_amount` 는 풀로 대체되어 제거. 사이드바 '배정 자금' 을 바꾸면 풀도 그 금액으로 재설정(재배정)되고, 대시보드에 **자금 풀 / 배정액 / 누적 실현손익** metric + 보유 중 평가손익 기준 "청산 시 풀 예상액" + 풀 초기화 버튼을 추가. (회수액 정확도는 아래 체결 조회 항목에서 해결)
- [x] **체결 조회로 실제 정산 금액 반영 — 손익 계산에서 근사치 제거** — 그동안 매수/매도 금액을 `주문 시점 현재가 × 수량` 으로 근사했는데, 시장가 주문은 호가 스프레드만큼 체결가가 어긋난다(1,125원 ETF 2,600주면 1틱 5원 차이가 1만원 이상 — 수수료의 100배 규모 오차). `get_order_execution(주문번호, 종목코드, side)` 추가: 주문 응답의 `ODNO` 로 `inquire-daily-ccld`(주식일별주문체결조회, tr_id `TTTC8001R`/모의 `VTTC8001R`)를 오늘·해당 종목·해당 매매구분으로 좁혀 조회하고 `odno` 가 일치하는 행에서 **체결수량·체결평균가·총체결금액**을 읽는다. `trader.settle_order()` 가 이를 감싸 체결 반영 지연에 대비해 최대 3회(1초 간격) 재시도하고, 실패 시 주문 시점 값으로 fallback 하되 `exact=False` 로 로그에 명시. **제비용(수수료·세금)**: `output2.prsm_tlex_smtl` 이 **ODNO 필터를 무시하고 조회 구간 전체를 합산**하는 것을 실측 확인(60일 조회 0원 / 1일 조회 118원)했기에, 조회 결과가 우리 주문 1건뿐일 때만 귀속시킨다(`제비용신뢰`). 현금흐름은 방향에 맞게 매수 `체결금액 + 제비용`, 매도 `체결금액 − 제비용`. 원장에 `invested`(실제 지출 현금) 필드를 추가해 자금 풀 정산이 `회수액 − 투입액` 으로 정확히 맞아떨어지고, 부분 체결·외부 매도로 수량이 줄면 `set_position_qty` 가 투입액도 같은 비율로 축소한다. 거래 이력(`trade_history.json`)에도 주문가가 아닌 체결가가 기록된다. 실계좌 과거 주문 3건으로 검증: 매도 1,081,000원 → 제비용 45원 · 매도 1,743,000원 → 73원 · 매수 1,672,500원 → 70원 (약 0.0042% = 온라인 위탁수수료, ETF 매도 증권거래세 면제 확인)
- [x] **시장가 매수 거부(APBK0952) 수정 — 주문 수량을 KIS 실제 매수 여력으로 상한** — 실거래 첫날 09:15 단기 매매 진입이 `rt_cd=7 msg_cd=APBK0952 주문가능금액을 초과 했습니다` 로 거부. 원인 두 가지를 실계좌 조회로 특정: **(1) 시장가 증거금** — KIS 는 시장가 매수를 체결가 미확정으로 보아 **상한가(현재가 +30%) 기준**으로 주문금액을 검증한다(실측: TIGER 인버스 현재가 1,252원 → 계산단가 1,627원). `예산 ÷ 현재가` 수량은 주문금액이 가용 현금의 약 77% 를 넘는 순간 반드시 거부된다 — 당시 예산 300만 ÷ 1,252 = 2,396주 × 1,627 = 3,898,292원 > 주문가능 3,387,580원. **(2) 잔고 API 필드 오류** — 주문가능금액으로 쓰던 `nxdy_excc_amt`(익일정산금액)는 매수 대금이 D+2 결제라 당일 체결분이 빠지지 않아 실제 여력보다 크다(실측: 잔고 API 3,387,580원 vs 실제 주문가능현금 478,180원 — 차액이 정확히 당일 매수 체결액 2,909,400원). `get_orderable_cash()`(매수가능조회 `inquire-psbl-order`, tr_id `TTTC8908R`) 추가 — `ord_psbl_cash`(주문가능현금)·`nrcvb_buy_qty`(미수없는매수수량)·`psbl_qty_calc_unpr`(계산단가)를 읽어 두 문제를 한 번에 해소. `trader.plan_market_buy_qty()` 가 `min(예산 ÷ 현재가, KIS 최대매수수량)` 으로 수량을 정하고 조회 실패 시 상한가 기준 보수 추정으로 fallback. 매수 3경로(단기매매 진입 · 초기매수 · 매도후재매수) 전부 적용 — 초기매수는 주문마다 재조회해 앞선 주문이 소모한 현금을 반영. 대시보드 상단 metric 을 `주문가능금액` → **`주문가능현금`**(실제 값)으로 교체하고 잔고 API 값과 차이가 있으면 미결제 매수분 안내 표시
- [x] **매수를 지정가(매도호가)로 전환 — 증거금 30% 절감 + 체결가 확정** — 시장가는 KIS 가 상한가(+30%) 기준으로 증거금을 잡아 같은 현금으로 살 수 있는 수량이 30% 줄고 체결가도 예측할 수 없다. `settings.json::buy_order_type`("limit" 기본 / "market") 도입, 사이드바 **"지정가로 매수"** 토글. 단가는 **호가창의 매도호가**에서 고른다(`get_orderbook()` → `pick_limit_buy_price()`) — 주문 수량을 덮는 누적 잔량의 첫 호가를 선택하므로 즉시 전량 체결을 노리고, 거래소가 준 호가라 **호가 단위를 계산할 필요가 없다**(실측: 인버스 ETF 1원 단위, KODEX 200 5원 단위로 서로 다름 — 현재가에 임의 버퍼를 더하면 무효 단가 발생). 매수가능조회도 지정가 기준(`ORD_DVSN=00` + 주문 단가)으로 호출해 수량 상한을 산정. 미체결 잔량은 `cancel_order()`(정정취소주문 `order-rvsecncl`, tr_id `TTTC0803U`)로 즉시 취소 — 살려두면 현금이 묶이고 나중에 체결돼 원장에 없는 유령 포지션이 된다. 단기 매매·일반 매수(초기매수·매도후재매수) 모든 매수 경로에 적용. **매도(청산)는 시장가 유지** — 손절은 체결 속도가 우선이고 증거금 이슈도 없다. 실계좌 실측(TIGER 인버스, 자금 풀 300만): 지정가 367주 vs 시장가 283주로 **29.7% 더 매수**
- [x] **방향 판정 전면 재보정 — 정규화 동적화 + 전일 등락률 평균회귀 전환 + 가중치 재배분** ([core/market_direction.py](core/market_direction.py)). KODEX 200 실일봉 78영업일(2026-03~07)로 검증한 결과 세 가지 결함을 확인하고 함께 수정.
  - **정규화 기준을 절대 % → 실현변동성 배수로 전환** — 기존 `NORM_*_PCT`(1.0~3.0%)는 코스피200 일간 변동폭 ~1% 를 가정했는데 실측 일간 σ 가 **6.5%** 였다. 그 결과 이평선 신호의 **92%가 ±1.0 으로 포화**되어 점수가 신호 강도를 잃고 사실상 '부호 투표' 로 붕괴, `neutral_band` 도 무력화. `realized_vol()`(20일 표준편차, 하한 0.3%) 을 스케일로 삼는 `NORM_*_MULT` 배수 방식으로 교체 — 배수는 무차원이라 국면이 바뀌어도 포화율이 유지된다. 배수는 (신호 표준편차 ÷ 일간 vol) × 여유계수로 산정(이평선 3.5 · 전일 1.6 · 3일 2.7 · 갭 1.2). **3일/전일 배수비가 1.69 로 확률보행 스케일링 √3(≈1.73) 과 일치**해 임의 curve-fit 이 아님이 교차 확인됨. 포화율 92/67/74/64% → **15/14/13/13%**. 일봉 조회는 이미 하고 있어 **추가 API 호출 0**
  - **전일 등락률을 순방향(모멘텀) → 평균회귀(부호 반전)로 전환** — 전일 등락률과 '시가 진입 → 익일 시가 청산' 수익의 상관이 **-0.297**(약 2.6σ), 구간별 평균 수익도 전일 -10~-5% → **+2.29%** / 전일 +5~+10% → **-2.44%** 로 단조 관계. 무작위 가중치 1만 개로 **부호만** 바꿔 비교한 한계효과에서 누적손익 중앙값 **-42.0% → +43.1%**, 하위 10% 시나리오도 -93% → -19% 로 개선. 순방향으로 쓰던 이전 버전은 이 신호에서 구조적으로 손실(단독 적중률 42.3%)을 냈다. 음수 가중치 대신 **신호 자체를 평균회귀로 재정의**(`W_PREV_DAY` → `W_PREV_DAY_REVERSION`, 점수에 `-` 적용)해 분모 왜곡 없이 의도가 코드·대시보드 라벨에 드러나게 함
  - **가중치 재배분** `이평선 .35 / 전일 .25 / 3일 .20 / 갭 .20` → **`갭 .50 / 전일(평균회귀) .25 / 이평선 .15 / 3일 .10`**. 갭은 다른 셋과 상관 ≈ 0 인 **유일한 독립 신호**이고 한계효과도 뚜렷(가중치 <0.2 시 손익 중앙 -17.0% vs >0.5 시 +27.7%). 반면 이평선은 78영업일 동안 부호가 **4번만** 바뀌어(평균 지속 15.6일) 독립 관측이 5개뿐, 유효 표준오차 ±22.4%p 로 **성능 판정 자체가 불가능** — 검증되지 않은 신호에 최대 가중을 주던 배분을 축소. 3일은 가중치 부호를 어느 쪽으로 돌려도 손익 차이가 없어(+5.2% vs -4.2%) 최소화. **의도적으로 in-sample 최대값을 택하지 않았다**(과최적화 회피)
  - **`weight_total` 을 가중치 절대값 합으로 변경** — 향후 음수 가중치를 도입해도 분모가 줄어 점수가 발산하지 않도록 방어. 갭 미사용 시 재정규화 경로도 동일하게 적용
  - 대시보드 방향 패널에 정규화 기준(일간 실현변동성) caption 추가, `judge_direction()` 결과에 `vol` 필드 추가
  - **표본 외(out-of-sample) 검증 완료** ([scripts/_check_oos.py](scripts/_check_oos.py)) — 위 결론이 7월을 학습에 포함한 탓은 아닌지 확인. **3~6월(train)만으로 판정 → 7월(test)에 적용**, 그리고 ETF 대신 **실제 지수**로도 교차 확인(`inquire-daily-indexchartprice`, tr_id `FHKUP03500100`, `FID_COND_MRKT_DIV_CODE=U` — 한 번에 50행 한도라 구간 분할 조회). ① 평균회귀 상관이 **7월을 뺀 train 에서도** KODEX 200 -0.329(2.4σ) · 코스피200 지수 -0.243(2.4σ) · 코스피 지수 -0.238(2.3σ)로 재현되고, 7월 단독으로도 -0.492 / -0.414 / -0.401 로 독립 확인 — **ETF 추적오차나 특정 월의 우연이 아님**. ② train 만으로 무작위 가중치 1만 개 한계효과를 다시 계산해도 전일 반전(+19.2% vs -19.1%) · 갭 상향(+21.7% vs -12.8%) · 이평선 축소 · 3일 무영향이 **동일하게 재현** — 가중치 결정 절차가 7월 없이도 같은 답에 도달. ③ 7월 실적: 현재 가중치 66.7% / +35.1%(ETF), 61.9% / +27.7%(코스피200) vs 이전 가중치 52.4% / +1.5%, 57.1% / +12.7%. **단 7월 n=21 이라 표준오차 ±10.9%p** — 갭 단독 적중률이 train 63.2% → 7월 47.6% 로 보이나 약 1.4σ 로 유의하지 않다(관찰 대상으로만 기록). 지수 기준 상관(-0.24)이 ETF(-0.33)보다 약하므로 실제 효과 크기는 지수 쪽에 가까울 것으로 본다
  - **7월 자금 곡선 시뮬레이션** ([scripts/_simulate_july.py](scripts/_simulate_july.py)) — 적중률이 아닌 실제 자금으로 재현. 7/1 시드 300만원, 실제 매매 규칙(08:30 방향 판정 → 09:00 개장가 진입 → 4중 청산 → 손실성 청산 시 당일 재진입 차단 → 자금 풀 복리 → 수수료 0.0042% 양방향) 그대로 22거래일. 일봉만으로는 장중 고가·저가 **순서**를 알 수 없어 보수(고가→저가)·낙관(저가→고가) 두 경로를 범위로 제시. **결론: 청산선이 결과를 지배한다** — 현행 -5%/-5% 는 -22.26%~+10.48%(판정 불가), -15%/-10% 는 두 경로 모두 +47.25%(경로 독립, 실현분만 +32.70%). 경로 독립 구간에서 가중치 비교 시 **현재 +47.25% vs 이전 -2.53%** 로 방향 판정 개선 효과가 분리 확인됨. 벤치마크 KODEX 200 매수보유 -21.41% · 인버스 매수보유 +17.25%. 진입 방향은 정방향 11회·인버스 11회로 균형, 청산 21회 중 이익 14회(67%). 갭에 실제 시가를 대용한 낙관 편향은 갭 미사용 하한(+39.69%)으로 확인해 결과를 뒤집지 않음. **한계**: 22거래일 단일 표본, 7월은 코스피200 이 -21% 하락한 고변동 국면, 7/31(+20% 급등일) 미실현분이 결과의 약 14.5%p, 진입가를 시가로 가정(실제는 매도호가)
- [x] **단기 매매 청산선 기본값 5% → 10% (손절·최고가 청산 모두)** — 위 7월 시뮬레이션에서 이 설정이 방향 판정보다 실손익을 크게 좌우함이 확인되어 기본값 자체를 변경. `config.SHORT_TERM_STOP_LOSS_PCT` / `SHORT_TERM_PEAK_DROP_PCT` 상수를 신설해 단일 출처로 두고, `core/settings.py::DEFAULTS`(leaf 유지 위해 config 만 import) · `EtfDayTradeStrategy.__init__` · `trader.build_short_term_strategy` · `trader._sync_short_term_settings` · 대시보드 사이드바 시드값 5곳이 모두 이 상수를 참조하도록 배선 — 이전에는 같은 값이 5곳에 리터럴로 흩어져 있어 변경 시 누락 위험이 있었다. **두 값을 함께 올려야 하는 이유**: 최고가(peak)는 항상 매수가 이상이라 `최고가 × 0.9` 가 `매수가 × 0.9` 보다 늘 위에 있고, 따라서 **최고가 청산이 손절보다 먼저 걸린다**. 최고가 청산선을 그대로 둔 채 손절만 넓히면 손절선은 도달할 기회조차 없어 결과가 전혀 바뀌지 않는다(실측: 최고가 5% 고정 시 손절을 5→15% 로 늘려도 보수 경로 -22.26% 로 동일). 이미 `data/settings.json` 에 5.0 이 저장돼 있으면 기본값보다 우선하므로 기존 저장값도 10.0 으로 갱신(로컬 런타임 파일, git 미추적)
  - 검증: 순수 로직 25건 통과 ([scripts/_test_direction.py](scripts/_test_direction.py) — vol 하한·부호 반전·재정규화·음수 가중치 안전성·변동성 스케일링·중립 밴드·판정 불가·결과 계약). 실 KIS 호출로 갭 stale 시 재정규화 동작 확인(점수 -0.4936 = 가중합 ÷ 0.50). 검증 스크립트 3종 상주: [_check_weights.py](scripts/_check_weights.py)(신호별 적중률·상관·포화율) · [_check_reversion.py](scripts/_check_reversion.py)(평균회귀 + 무작위 1만 개 한계효과) · [_calibrate_norm.py](scripts/_calibrate_norm.py)(배수 재산정)
- [x] **개장 직후 진입 지연 실측 검증 — "10분 기다리면 이미 움직인 가격에 비싸게 산다" 는 성립하지 않음** ([scripts/_check_open_drift.py](scripts/_check_open_drift.py)). 먼저 사실 확인: **현재 대기 시간은 0분**이다(`settings.json::short_term_buy_delay_min`=0, `trader.SHORT_TERM_BUY_DELAY_MIN`=0). 10분은 개별주 단타 시절 기본값이었고 ETF 방향 매매로 바꾸며 0으로 내렸다(위 항목). 실제 진입은 `CHECK_INTERVAL`=60s 주기의 첫 폴링, 즉 **09:00~09:01** 이다. 그 위에서 "만약 기다린다면" 을 KODEX 200·KODEX 인버스 **1분봉 실측**(2026-03-10~07-31, 99영업일 / 판정 성립 79일 / 약 500회 조회, `data/.minute_bars_cache.json` 캐시)으로 정량 확인.
  - **① 지수 자체의 움직임**: 09:00 시가 대비 09:10 드리프트는 평균 **+0.00%** · 중앙 -0.01% · **평균 절대값 0.73%**(σ 0.97%). 1% 초과 24%, 2% 초과 7% 의 날. "많이 움직인다" 는 체감은 맞지만 **방향이 한쪽으로 쏠려 있지 않다**
  - **② 매매 방향 기준 진입가**(상승일=정방향 ETF·하락일=인버스 ETF, 즉 실제로 사는 종목의 가격): 09:10 진입은 09:00 대비 평균 **-0.09%**(오히려 싸다) · 중앙 -0.02% · 불리한 날 48% · **t=-0.84 로 유의하지 않음**. 불리한 날 평균 +0.59% / 유리한 날 평균 -0.73% 로 **양방향 대칭**이다. 청산가는 지연과 무관하므로 이 표가 곧 일별 손익 차이다 — 지연은 **체계적 손해가 아니라 거래당 ±0.9%p 의 잡음**을 더할 뿐
  - **③ 오히려 평균회귀**: corr(09:00→09:10 드리프트, 09:10→종가) = **-0.241**. 첫 10분 오른 날은 이후 평균 -0.41%, 내린 날은 +0.89%. 즉 개장 직후 튄 가격은 되돌리는 경향이라 '늦게 사서 고점을 떠안는' 구조가 아니다
  - **④ 자금 곡선**(시드 300만·손절 -10%·최고가 -10%): 09:00 +59.9% / 09:05 +86.7% / 09:10 +72.4% / 09:30 +62.1%. 지연을 늘려도 단조 악화가 없고, 편차는 거래당 σ 0.9%p × 77거래 규모의 잡음 범위 안이다 — **지연 유무로 우열을 가릴 근거 없음**
  - 이 스크립트는 트레이더의 1분 폴링을 그대로 재현(각 분봉 **종가**를 폴링 가격으로 사용)하므로, [_simulate_july.py](scripts/_simulate_july.py) 의 최대 한계였던 **장중 고가·저가 순서 가정(보수/낙관 경로)이 사라진다**. 다만 방향 판정은 3~7월 in-sample 이고 갭 신호에 실제 시가를 대용하므로 **절대 수익률은 낙관 편향** — 유효한 것은 지연 간 *비교*뿐이다(편향이 모든 시나리오에 동일하게 작용). 표본 79일
  - 부수 확인: 트레이더를 **08:30 장전 준비 창 이전에 켜 두는 것이 전제**다. 09:00 이후에 기동하면 `prepare_market_open()` 의 매수 후보 스캔(primary+view 전략 각각 수십~수백 회 조회)이 먼저 끝나야 단기 매매 진입 분기에 도달하므로, 이 경우엔 실제로 수 분의 지연이 생긴다
- [x] **🔴 장전 갭 신호가 0% 로 편입되던 결함 수정 — 확신도가 정확히 절반으로 희석되고 있었다** ([core/market_direction.py](core/market_direction.py)). 2026-08-03 08:25~08:28 실관측([scripts/_watch_premarket.py](scripts/_watch_premarket.py))으로 발견.
  - **증상**: 개장 35분 전인데 판정 로그의 갭 출처가 `장중 실시간 등락률` 이었다. KIS 는 개장 전에도 **오늘 날짜 일봉을 전일 종가로 채워서** 돌려주는데(실측: `stck_bsop_date`=오늘 · 종가=전일종가 108,820 · 거래량 0), `has_today_bar` 가 날짜만 보고 True 가 되어 `_gap_signal` 이 장전 예상체결가 경로 대신 실시간 등락률 경로를 탔다. 개장 전 실시간 등락률은 +0.00% 이므로 **가중치 0.50 짜리 갭이 '0' 이라는 값으로 점수에 편입**된다
  - **왜 미사용보다 나쁜가**: 갭을 못 쓰면 나머지 신호로 재정규화(분모 0.50)되어 확신도가 유지되는데, 0 으로 편입되면 분모만 1.0 으로 커져 **점수가 정확히 절반**이 된다. 실측 점수 -0.247 은 갭 제외 재정규화 시 -0.493 이었다. 방향이 팽팽한 날에는 부호가 뒤집히거나 중립 밴드에 걸릴 수 있다
  - **수정**: `_today_bar_is_live(bars, today_str, now)` 신설 — 오늘 봉을 장중 봉으로 인정하려면 **거래량 > 0** 과 **정규장 개장(09:00) 이후** 를 함께 요구한다. 거래량 조건이 장전·휴장일 placeholder 를 모두 걸러내고, 시각 조건은 거래량 필드에 직전 세션 값이 남는 경우의 보강이다. `past` 필터는 날짜 기준 그대로 두어 placeholder 가 전일 종가를 오염시키지 않는다
  - **앞선 개장 직후 재판정과 맞물린다** — 이 수정으로 장전에는 예상체결가가 형성될 때까지 갭이 '미사용'(재정규화)되고, 09:00 최종 재판정이 실측 갭을 잡는다. 두 변경이 함께 있어야 갭 신호가 온전히 살아난다
  - 검증: 회귀 8건 추가 ([scripts/_test_direction.py](scripts/_test_direction.py) — 거래량 0/장전·거래량 0/장중(휴장일)·거래량>0/장전·거래량>0/장중·오늘봉 없음의 경로 선택 5종 + **0% 편입이 점수를 정확히 2배 희석시킴을 항등식으로 확인** + gap_source None + 전일 종가 무오염). 실 KIS 호출로 확인: 같은 봉을 08:40 으로 판정하면 `False`(장전 경로), 09:18 현재(거래량 2,917,087주)는 `True`(실시간 경로) → 갭 -8.34% 로 판정 -0.710
- [x] **σ 추정치 MAD 전환 검토 — 명분은 입증됐으나 실손익은 악화, 채택 보류** ([scripts/_check_vol_estimator.py](scripts/_check_vol_estimator.py)). 표준편차가 급등락 하루에 오염되는 문제를 강건 추정치(MAD, 중앙값 절대편차 ×1.4826)로 풀 수 있는지 실측.
  - **명분은 그대로 확인됨** — 2026-07-31 의 +24.17% 하루가 표본에 편입될 때 표준편차는 5.16% → 7.50%(**+45.4%**, 트레일링 10.3% → 15.0%)로 뛰는 반면 MAD 는 6.61% → 7.02%(**+6.1%**)에 그친다. 이상치 저항성은 의도대로 작동한다
  - **그런데 손익은 오히려 나빠진다** — 30거래일: 표준편차 **+21.39%** vs MAD 배수그대로 +18.05% vs MAD 배수재보정(2.33σ/1.87σ) +20.19%. 전체 99일 train/test: 표준편차 **+54.50%**(train +18.37% / test +30.93%) vs MAD +50.92% / 재보정 +53.44%. 어느 구간에서도 MAD 가 앞서지 않았다
  - **원인은 안정성** — 인접 거래일 사이 σ 변화율 평균이 표준편차 **5.31%** vs MAD **10.15%** 로 MAD 가 두 배 출렁인다. 중앙값은 창이 굴러갈 때 계단식으로 점프하기 때문이다. 30일 구간 청산선 범위도 8.0~10.5%(표준편차) vs 5.4~13.7%(MAD)로 벌어졌고, 그 불안정이 장중 청산 1건을 더 만들어 손해로 이어졌다
  - **1.4826 상수의 함정** — 이 상수는 정규분포 전제다. 실제로 MAD/표준편차 비율이 평균 0.949 지만 범위가 **0.593~1.483** 이고, 2026-07-20~31 구간에서는 MAD 가 표준편차보다 **30~39% 크게** 나왔다(등락폭이 고르게 커서 꼬리가 얇은 구간). 회귀 테스트에 이 성질을 못박아 뒀다
  - **결론: 표준편차 유지.** 이상치 문제는 상한 클램프로 이미 충분히 막힌다 — 클램프를 5~15% → 3~30% 로 풀어도 전체 성과 차이가 +0.24%p 에 불과하고(트레일링 2.0σ 기준 **상한 발동 0일** / 하한 16일), 클램프 자체가 비용을 거의 치르지 않는 것도 함께 확인했다. `realized_vol_mad()` 는 향후 재검토용으로 [core/market_direction.py](core/market_direction.py) 에 남겨 둔다(현재 호출처 없음)
  - 검증: 회귀 7건 추가 ([scripts/_test_direction.py](scripts/_test_direction.py) — 하한·표본부족·정규분포 근사·꼬리 얇은 표본 과대추정·이상치 저항성 대조). 시뮬레이션 재사용을 위해 [_simulate_recent.py](scripts/_simulate_recent.py) 의 본체를 `run(days, vols, strategy)` 로 분리
- [x] **단기 매매 청산선을 실현변동성 배수로 전환 (권장안 적용)** — 위 검증 결과를 코드에 반영. 청산선 = **배수 × 진입 시점 일간 실현변동성 σ**, 손절 `SHORT_TERM_STOP_LOSS_MULT`=2.5σ · 트레일링 `SHORT_TERM_PEAK_DROP_MULT`=2.0σ, 결과는 `SHORT_TERM_EXIT_MIN_PCT`=5% ~ `SHORT_TERM_EXIT_MAX_PCT`=15% 로 클램프.
  - **σ 전달 경로**: `judge_direction()` 의 `vol` → `find_targets()` 후보 dict `변동성(%)` → `target_to_settings()` 가 슬롯 `vol` 로 복사 → `mark_entry` 이후에도 유지 → `should_sell` 이 참조. **진입 시점 σ 를 슬롯에 박제**하므로 보유 중에 σ 가 변해도 청산선이 흔들리지 않는다(같은 가격이 어제는 청산, 오늘은 유지가 되면 판단을 재현할 수 없다)
  - **클램프 근거**: 검증 구간 σ 가 2.83~7.35% 였고 트레일링 2.0σ 가 5.7~14.7% 였다 — **검증되지 않은 영역으로 나가지 않게** 하는 장치다. 상한이 특히 필요한데, 표준편차는 제곱 평균이라 2026-07-31 의 +24.17% 하루가 σ 를 5.16% → 7.50%(+45%)로 밀어올리고 그 효과가 20거래일간 유지된다
  - **fallback**: σ 를 못 구한 슬롯(판정 실패·구버전 데이터)은 고정 %(10/10)로 되돌아간다. 청산은 안전장치라 근거가 없다고 비워둘 수 없다
  - **사이드바에서 되돌릴 수 있다** — `settings.json::short_term_exit_mode`("vol" 기본 / "fixed") 라디오로 전환, 배수·하한·상한도 조절 가능. 고정 모드를 고르면 기존 `%` 입력이 다시 노출된다. 트레이더는 매 주기 `_sync_short_term_settings()` 로 재읽기(변경 시에만 로그)
  - **대시보드 표시**: 포지션 caption 이 `손절선 88,000원(-12.9%) · 최고가 → 청산선 …(-10.3%) · 기준 σ 5.16%` 형태로 실제 적용값과 근거를 함께 노출
  - 검증 25건 통과 ([scripts/_test_exit_thresholds.py](scripts/_test_exit_thresholds.py) — 배수 산출·클램프 상하한·fallback 4종·고정 모드·`should_sell` 경계값·σ 전달 경로·display_name)
- [x] **최근 30거래일 재시뮬레이션 (배수 청산선 적용)** — [scripts/_simulate_recent.py](scripts/_simulate_recent.py) 가 규칙을 재구현하지 않고 **구현체 `EtfDayTradeStrategy.should_sell` 을 직접 호출**하도록 바꿔 코드와 시뮬레이션의 괴리를 없앴다. 2026-06-19~07-31 · 시드 300만원 결과 **3,641,730원(+21.39%)** — 고정 10/10 의 3,560,019원(+18.67%) 대비 **+2.72%p**. 차이는 거의 전부 06-23 한 건에서 나왔다(청산선 8.0% 로 좁아져 14:16 에 -7.29% 로 청산, 고정 10% 였다면 15:09 에 -9.38%). 이 구간은 σ 가 3.99~5.26% 로 좁아 청산선이 8.0~10.5% 였고 고정 10% 와 크게 다르지 않아 개선폭도 제한적이다 — 배수 방식의 진가는 σ 가 2.8% 까지 내려갔던 3~5월 구간에서 나온다(전체 99일 기준 +81.61% vs +65.64%)
- [x] **청산 규칙 전면 비교 — 고정 % 는 국면이 바뀌면 무력해진다** ([scripts/_check_exit_rules.py](scripts/_check_exit_rules.py)). "초반에 오르다 폭락(이익 반납) / 초반에 내리다 폭등(손절 후 반등 놓침)" 두 케이스를 겨냥해 22개 규칙을 같은 분봉 데이터로 비교, **train(2026-03~05) / test(2026-06~07)** 로 나눠 집계.
  - **진단**: 장중 최고이익(MFE) 평균 +2.22% · 최대손실(MAE) 평균 -2.37% · **종가까지 반납한 이익 평균 2.05%p**(중앙 1.28%p). 장중 +3% 이상 찍은 날 19일 중 평균 2.04%p 반납. 반대로 장중 -5% 이상 밀린 날 10일 중 종가에 플러스로 끝난 날은 **2일뿐**
  - **이익 반납을 막으려는 시도는 전부 손해** — 부분익절 +5% 절반(+60.81%) · 하드익절 +5%(+50.79%) · 무장 트레일링 arm+3/trail3(+26.23%) 모두 장중 청산 없음(+71.07%)보다 나빴다. 반납은 실재하지만 그걸 자르면 더 잃는다
  - **현행 10/10 의 장중 청산은 값을 못 한다** — 99일 중 단 2회 발동했고 **둘 다 손해**였다(2026-06-23 -0.44%p · 07-29 -0.55%p, 순효과 -0.99%p). 사실상 '익일 개장 청산만' 과 같은 규칙이면서, 발동할 땐 오히려 손해를 보탠다
  - **유일하게 개선한 계열은 실현변동성 배수** — `손절 2.5σ / 트레일링 2.0σ` 가 **train +10.12% · test +64.43% · 전체 +81.61%(Sharpe 2.56, MDD -18.9%)** 로 현행 10/10(+2.25% / +61.21% / +65.64%, Sharpe 2.09)을 양 구간 모두 앞섰다. 장중 청산 5회 중 4회 이득(순효과 **+6.99%p**). **이유가 명확하다** — 저변동 국면이던 5월엔 고정 10% 가 너무 넓어 한 번도 발동하지 않았지만(train 이 '익일청산만' 과 완전히 동일), 배수 방식은 그때 σ 가 작아 자동으로 좁아져 제 역할을 했다. 방향 판정 정규화를 배수로 바꾼 것과 같은 논리
  - **손절선은 사실상 사문(死文)** — 모든 장중 청산이 트레일링(최고가 대비)에서 나왔고 하드 손절은 한 번도 발동하지 않았다. 실질 파라미터는 트레일링 폭 하나뿐
  - **한계**: 개선폭이 청산 5건에서 나온 것이라 표본이 매우 작다. 좁힐수록 whipsaw 위험이 커지는 것도 확인됐다 — 2.0σ/1.5σ 는 2026-07-14 에 -5.32% 에서 잘랐는데 익일 시가가 +6.6% 로 올라 **그 한 건에서만 -11.95%p** 를 잃었다(사용자가 말한 '초반에 내리다 폭등' 케이스). 채택 시 배수에 하한·상한 클램프 권장
- [x] **보유 방식 검증 — "오버나이트가 리스크의 70%니 매일 청산하자" 는 실측상 손해** ([scripts/_compare_hold_mode.py](scripts/_compare_hold_mode.py)). 진입→익일 시가 σ 4.69% 중 오버나이트가 σ 3.28%(70%)를 차지하고 손절 -10% 는 갭에 무력하므로(78일 중 장중 발동 2일·갭 우회 1일) `close_at_market_end` 를 켜는 게 맞아 보였으나, **수익도 같은 구간에서 나온다**. 분봉 캐시로 1분 폴링을 재현해 같은 날짜·같은 방향 판정으로 두 모드를 돌린 결과(2026-03-10~07-31, 79일):
  - **A. 1일 보유(현행)**: +59.91% · 거래당 +0.59%(σ 4.78%) · 승률 60% · **연환산 Sharpe +1.96** · MDD -24.20% · 최악 거래 -10.47%
  - **B. 당일 15:15 청산**: +18.24% · 거래당 +0.26%(σ 3.23%) · 승률 51% · **Sharpe +1.27** · MDD -19.14% · 최악 거래 -9.38%
  - **구간 분해**(청산 규칙 없이 순수 보유): 장중(09:00→15:15) 평균 +0.27%·σ 3.23%·일Sharpe +0.083 vs **오버나이트(15:15→익일 09:00) 평균 +0.43%·σ 3.29%·일Sharpe +0.130**. 오버나이트가 리스크의 70%지만 **수익의 62%** 를 만들고, 위험 대비로는 오히려 장중보다 낫다
  - **편향 주의**: 처음에 오버나이트를 '다음 날도 같은 방향이라 종목이 유지되는 날' 로 집계했더니 평균 +2.77%·승률 93% 가 나왔는데, 다음 날 방향은 갭 신호(가중치 0.50)가 **그날 시가로** 정하므로 그 조건 자체가 '익일 시가가 유리하게 움직인 날' 을 고르는 look-ahead 선택 편향이었다. 방향과 무관하게 전량 집계해 +0.43% 로 정정. 스크립트에 주석으로 박아 뒀다
  - **결론: 현행 유지(`close_at_market_end` OFF).** 오버나이트 꼬리(최악 -7.63%, 5% 분위 -4.62%)를 줄이고 싶다면 청산 시점이 아니라 **포지션 사이즈**로 조절하는 것이 정석이다 — A 를 B 와 같은 변동성(×0.676)으로 축소해도 기대수익은 +0.40% 로 B(+0.26%)의 **1.5배**다. 방향 판정의 갭=실제 시가 대용 편향은 **B 의 장중 leg 를 더 부풀리므로**(진입일 시가를 알고 방향을 정한 셈), 편향을 걷어내면 A 우위는 더 커진다. 한계: 79일 단일 고변동 국면 — 오버나이트 프리미엄은 국면 의존적일 수 있어 분기 재검증 대상
- [x] **방향 판정을 장전 매분 재판정 + 개장 직후 최종 재판정으로 전환 — 갭 신호(가중치 0.50) 유실 방지** ([core/trader.py](core/trader.py) `run()`). 기존에는 `prep_date` 가드로 **08:30 첫 사이클 1회만** 판정했다. 그 순간 예상체결가가 stale 이거나 예상거래량이 0(동시호가 미형성)이면 [_gap_signal](core/market_direction.py#L141-L158) 의 3중 관문에 걸려 **그날 하루가 통째로 갭 없이 확정**되는데, 갭을 뺀 나머지 3신호는 실측 누적손익 -2.8% 로 우위가 사실상 없다. 08:31~08:59 의 29개 사이클은 장전 분기에 들어와서 아무것도 하지 않고 지나갔다.
  - **장전 매분 재판정** — 장전 분기에 `else` 를 달아 매 사이클 `_prepare_short_term(force=True, quiet=True)` 를 돌린다. 갭이 언제 형성되는지 미리 알 수 없으므로, 매분 다시 보면 쓸 수 있게 된 시점부터 자동 반영된다. 08:30 은 동시호가가 막 열려 호가가 가장 얇은 시점이라 **개장에 가까운 판정일수록 정확**하다는 점도 같이 해결된다. 무거운 매수 후보 스캔(`scan_buy_candidates`, 전략당 수십~수백 호출)은 `prepare_market_open` 에 남겨 하루 1회만 돌게 분리했다 — 방향 판정 경로만 떼면 사이클당 약 6회(일봉 1 + 갭 1 + ETF 시세 3 + 잔고 1), 30분간 약 180회로 한도에 여유가 있다
  - **개장 직후 최종 재판정** (`open_rejudge_window`, 평일 09:00~09:05 하루 1회) — 09:00 을 넘기면 오늘 일봉이 생기면서 갭 신호가 **예상체결가(추정) → 실시간 등락률(실측)** 로 자동 전환된다. 여기서 한 번 더 판정하면 예상체결가가 끝까지 stale 이어도 갭이 살아나고, 추정 오차가 방향 판정에서 사라진다. 무엇보다 **지금까지의 검증([_simulate_july.py](scripts/_simulate_july.py)·[_check_open_drift.py](scripts/_check_open_drift.py))이 전부 '실제 시가 기준 갭' 으로 이루어졌으므로, 이 변경은 검증 가정과 코드를 일치시킨다**. 진입이 09:00:30~09:01 로 밀리는 비용은 실측 +0.03%(t=0.81, 유의하지 않음). 창을 09:05 로 좁힌 이유는 장중 재시작 시 오후에 방향이 뒤집히지 않게 하기 위함 — 이 전략은 '개장 시점의 방향' 에 하루를 건다
  - **재판정이 잦아지며 새로 필요해진 3가지 안전장치** — ① **갭 우선**(`short_term.keeps_previous_verdict`): 조회 실패·stale 로 갭이 빠진 판정이 이미 갭을 반영한 오늘 판정을 덮지 않는다(어제 갭 판정은 대상 아님). ② **사용자 선택 보존**: 미보유 슬롯을 무조건 후보 #1 로 덮으면 대시보드에서 고른 종목이 1분 만에 되돌아가므로, 고른 종목이 새 후보 목록에 남아 있으면 유지하고 방향이 뒤집혀 사라졌을 때만 #1 로 교체한다. ③ **오늘 차단 유지**: `blocked_date=None` 무조건 초기화를 `is_blocked(slot)` 검사로 바꿔, 어제 차단은 풀되 **오늘 손절로 걸린 차단은 재판정으로 풀리지 않게** 했다. 더불어 종목·선정사유가 모두 같으면 settings 쓰기와 로그를 생략해 매분 churn 을 없앴다
  - 검증 33건 통과 ([scripts/_test_rejudge.py](scripts/_test_rejudge.py)) — 갭 우선 규칙 7건 · 재판정 창 경계 7건 · 슬롯 갱신 규칙 9건 + **메인 루프 배선 9건**(가상 시계로 08:29 기동→09:02 까지 34사이클 재생: 무거운 스캔 2회만 · 장전 재판정 08:31~08:59 29회 · 개장 재판정 09:00 정확히 1회 · 재판정이 진입 판정보다 먼저 실행)
- [x] **보유 방식 재검증 (σ 배수 청산선 기준) — "매일 마감 전 청산" 은 여전히 손해, 다만 근거는 바뀌었다** ([scripts/_compare_hold_mode.py](scripts/_compare_hold_mode.py)). 이전 비교는 **고정 10/10 청산선** 시절 결과였고, 그 뒤 청산선이 실현변동성 배수(2.5σ/2.0σ)로 바뀌었다. 청산선이 실손익을 지배한다는 게 이 프로젝트의 반복 관찰이므로 현행 구현으로 다시 돌렸다. 스크립트를 규칙 재구현 방식에서 **[_simulate_recent.py](scripts/_simulate_recent.py) 의 `run()` 본체 + 전략 인스턴스만 교체**하는 방식으로 바꿔, 청산 판정을 구현체 `EtfDayTradeStrategy.should_sell` 에 그대로 위임한다. 2026-03-10~07-31 · 99영업일 · 시드 300만원.
  - **A. 1일 보유(현행)**: **+54.50%** · 거래당 +0.56%(σ 4.73%) · 승률 59%(75회) · 자산곡선 Sharpe **+1.96** · MDD -20.48% · 최악 거래 -10.47%
  - **B. 당일 15:15 청산**: **+26.08%** · 거래당 +0.34%(σ 3.15%) · 승률 51%(79회) · Sharpe **+1.56** · MDD -16.03% · 최악 거래 -8.47%
  - **표본 외**: train(03~05) A +18.37% vs B +5.32%(**+13.05%p**) · test(06~07) A +30.93% vs B +19.24%(**+11.70%p**) — 양 구간 모두 같은 방향
  - **리스크 감소는 실재한다** — MDD -20.5%→-16.0%, 최악 거래 -10.47%→-8.47%, 거래당 σ 4.73%→3.15%. 문제는 **수익이 더 많이 줄어든다**는 것이다(위험 -33%, 수익 -52%)
  - **🔴 이전 결론의 근거는 정정한다** — 예전 기록은 "오버나이트가 리스크의 70% 지만 수익의 62% 를 만들고 위험 대비로도 장중보다 낫다(오버나이트 Sharpe 0.130 > 장중 0.083)" 였다. 방향 판정 소스를 08:30 일봉 시가 갭 → **09:00 실측 갭**(현행 개장 직후 재판정 배선과 일치)으로 바꾸자 장중 +0.32%(t 0.89) · 오버나이트 +0.31%(t 0.82) 로 **거의 동률**이 되고, 짝지은 차이(장중−오버나이트)는 -0.13%p · **t -0.26 으로 유의하지 않다**. 뒤집힌 원인은 **79일 중 단 2일의 방향 차이**였다 — leg 별 우열 주장은 이 표본이 지탱하지 못한다. 반면 **A vs B 모드 비교 자체는 이와 무관하게 견고**하다(train·test 모두 A 우위)
  - **위험조정 우위는 이전보다 약하다** — 거래당 σ 를 같게 맞추면(A×0.665) 기대수익 +0.37% vs B +0.34% 로 **사실상 동률**이다(이전 기록의 1.5배 우위는 재현되지 않음). 자산곡선 Sharpe 로는 A(+1.96) > B(+1.56). 즉 **"오버나이트가 위험 대비 더 낫다" 는 주장은 세울 수 없지만, "위험을 줄이려고 마감 청산한다" 는 것도 비효율**이다 — 같은 위험으로 맞추면 기대수익이 같거나 A 가 약간 높으면서 왕복 거래(비용)는 A 가 더 적다
  - **결론: 현행 유지(`close_at_market_end` OFF).** 오버나이트 꼬리(최악 -7.63%, 5% 분위 -5.14%)를 줄이려면 청산 시점이 아니라 **포지션 사이즈**(`short_term_budget`)로 조절하는 것이 맞다
  - **부수 수정**: `_simulate_recent.run()` 이 장중 청산을 `stop_loss`/`peak_drop` 두 사유로만 받아 **`close_at_market_end` 옵션이 시뮬레이션에서 통째로 무시되던 결함**을 고쳤다(`INTRADAY_EXITS` 로 `market_end` 포함). 이 결함이 있는 채로는 B 모드가 A 와 동일한 결과를 내 비교 자체가 성립하지 않는다. 기본 전략(옵션 OFF) 결과는 무변경 — 30거래일 재현값 +21.39% 동일, 회귀 `_test_exit_thresholds`·`_test_direction` 전부 통과
  - **한계**: 99일 단일 고변동 국면(코스피200 -21% 구간 포함), 방향 판정은 in-sample, 지정가 스프레드·시장가 슬리피지 미반영. 오버나이트 프리미엄은 국면 의존적일 수 있어 분기 재검증 대상
- [x] **극단 변동 구간(2026-07-27~31) 제외 재검증 — 결론은 그 5일이 만든 게 아니었다** ([scripts/_compare_hold_mode.py](scripts/_compare_hold_mode.py) `EXCLUDE_FROM`). 위 99일 표본의 마지막 주가 유난히 격해(07-28 **-11.19%** · 07-31 **+24.17%**) 결론을 혼자 떠받치고 있는지 확인. **제외 구간 5일 σ 13.68% vs 나머지 94일 4.49% — 3.0배**로 '변동성이 심하다' 는 전제 자체가 실측으로 확인됐다. 이 5일은 표본의 **마지막 주**라 제외 = 단순 절단이고, 중간을 도려낼 때 생기는 '없던 오버나이트가 이어붙는' 왜곡이 없다(스크립트에 `assert` 로 못박음). 청산선 σ 는 직전 20일 종가로 산출되므로 뒤를 자르는 것은 남은 구간의 청산선에 영향을 주지 않는다.
  - **94일 결과**: A. 1일 보유 **+47.34%**(Sharpe **+2.16** · MDD -19.32%) vs B. 마감 청산 **+22.75%**(Sharpe **+1.63** · MDD -16.03%) — 차이 **+24.59%p**
  - **99일 대비**: 차이는 +28.42%p → +24.59%p 로 줄었지만 **위험조정 성과는 오히려 좋아졌다**(A Sharpe 1.96 → 2.16 · B 1.56 → 1.63). 즉 그 5일은 수익의 크기에는 기여했어도 **결론의 방향을 만들지는 않았다**
  - **train/test 모두 유지** — train(03~05) +13.05%p(불변, 제외 구간이 test 쪽에만 있음) · test(06~07, 43→38일) +11.70%p → **+8.35%p**. 제외 후에도 양 구간 A 우위
  - 구간 분해도 그대로 — 장중 +0.29%(t 0.89) vs 오버나이트 +0.27%(t 0.77), 짝지은 차이 t -0.10 으로 **여전히 어느 쪽도 유의하지 않다**. 동일 변동성 환산은 A×0.596 → +0.36% vs B +0.31%
  - 부수 확인: A 의 최악 거래 -10.47% 는 제외 구간 **밖**에서 나왔다(제외해도 그대로). B 는 -8.47% → -7.29% 로 개선 — 마감 청산이 줄이는 꼬리가 실제로 극단일에 몰려 있었다는 뜻이라, **그 5일을 빼면 B 의 존재 이유(꼬리 절단)가 오히려 약해진다**
- [x] **개장 후 매수 지연 재검증 (σ 배수 청산선 기준) — 5분 지연이 실제로 유리하다** ([scripts/_check_open_drift.py](scripts/_check_open_drift.py) ④). 이전 검증도 고정 10/10 청산선 + 08:30 갭 판정 시절 결과라 "지연 유무로 우열을 가릴 근거 없음" 이었는데, 현행 규칙으로 다시 돌리자 **결론이 바뀌었다**. ④ 지연별 자금 곡선을 규칙 재구현(`simulate()`, 고정 10/10 하드코딩)에서 **[_simulate_recent.py](scripts/_simulate_recent.py) `run(entry_at=…)` 위임**으로 교체 — 청산 판정이 구현체로 가고 방향 판정도 09:00 실측 갭으로 통일된다. `run()` 에 `entry_at` 인자 신설(**청산은 지연과 무관하게 09:00** — 실제 트레이더도 `short_term_buy_window_open()` 이 매수만 막고 매도는 막지 않는다).
  - **94일(극단 5일 제외) 수익률**: 09:00 +47.34%(Sharpe 2.16) · 09:03 +55.69% · **09:05 +72.29%(Sharpe 2.81)** · 09:10 +63.51% · 09:15 +66.42% · 09:30 +62.46%. 99일 표본도 같은 형태(09:00 +54.50% → 09:05 +82.24%)
  - **train·test 양쪽에서 재현** — train(03~05) 09:00 +18.37% → 09:05 +24.54% · test(06~07) +24.52% → +37.53%. 09:03~09:30 전 구간이 09:00 을 앞선다(09:01 만 예외)
  - **메커니즘은 순수 진입가** — 지연을 바꿔도 거래 수 70건·장중 청산 6건·보유만료 64건이 **모든 지연에서 동일**하다. 즉 청산 구조와의 상호작용이 아니라 5분 뒤에 더 싸게 사는 것이 전부다. 거래당 평균 +0.604% → **+0.833%**(+0.23%p) 이고 거래당 σ 는 4.58% → 4.68% 로 사실상 불변 — **위험을 더 지지 않고 얻는 개선**
  - **근거는 ③ 평균회귀** — corr(09:00→09:10 드리프트, 이후 종가) = **-0.241**, 첫 10분 오른 날 이후 평균 -0.41% / 내린 날 +0.89%. 개장 직후 튄 가격이 되돌아오므로 조금 기다리면 그 되돌림을 받는다. 진입가 실측: 09:05 진입은 09:00 대비 평균 **-0.202%**(t **-2.30**, n=74)
  - **⚠️ 과최적화 경계** — 09:05 가 정확히 최고점인 것은 6개 후보를 같은 표본에서 비교한 결과라 그대로 믿을 수 없다. Bonferroni 보정(6검정, |t|>2.64) 은 통과하지 못하고 하위구간 t 도 -1.80/-1.65 로 개별로는 유의하지 않다. **표본이 지탱하는 주장은 "3분 이상 기다리는 편이 낫다" 까지**이고, 3~30분 사이 우열은 잡음이다. 5분은 그 구간 안이면서 장 초반 유동성도 확보되는 지점
  - **코드 기본값은 0 유지** — `settings.json` 저장값이 우선하는 구조라 기본값 변경은 실효가 없고, 위 경계 때문에 in-sample 최적값을 상수로 박지 않는다(방향 판정 가중치 때와 같은 원칙). 운영값은 사이드바에서 조절
- [x] **94영업일 일자별 시뮬레이션 (현재 운영 설정 그대로)** — [_simulate_recent.py](scripts/_simulate_recent.py) 에 `--start/--end/--days/--entry` CLI 인자 + 월별 집계 + 위험지표(Sharpe·MDD·거래당 σ·최고/최악)를 추가해 임의 구간을 일자별로 재현할 수 있게 했다. 인자 없이 실행하면 기존과 동일(최근 30거래일·09:00, 재현값 +21.39% 불변). `.venv/bin/python -m scripts._simulate_recent --start 20260310 --end 20260724 --entry 0905`
  - **결과(시드 300만 · 09:05 진입 · 1일 보유 · 손절 2.5σ/트레일링 2.0σ)**: 최종 평가자산 **5,168,574원(+72.29%)** · 실현 자금 풀 4,985,240원 · 거래 70회 승률 60% · 거래당 +0.83%(σ 4.68%) · **Sharpe +2.81 · MDD -18.78%** · 청산 보유만료 64 · 손절 2 · 최고가 4
  - **월별**: 4월 +10.44% · 5월 +12.77% · 6월 +10.53% · 7월(24일까지) **+25.15%**. 벤치마크 KODEX 200 매수보유 +29.19% · 인버스 매수보유 -33.12%
  - **⚠️ 94일 중 실제 매매는 74일** — 앞 20거래일(03-10~04-06)은 방향 판정에 필요한 20일 이평선 warm-up 구간이라 전량 '판정불가'로 미진입이다. `get_daily_ohlcv` 가 100행 한도라 일봉이 2026-03-10 부터만 있어 그 앞을 못 채운다. 이 구간의 자산은 시드 그대로이고, **앞선 모든 비교(보유방식·지연)도 동일한 74일 위에서 이뤄졌다**
  - **09:00 진입 대조**: +47.34%(Sharpe 2.16 · MDD -19.32% · 거래당 +0.60%) — 같은 70거래에서 진입 시각만 5분 옮긴 차이
  - **한계**: 방향 판정 in-sample, 지정가 스프레드·시장가 슬리피지 미반영, 분봉 종가를 체결가로 가정. 마지막 날 인버스 4,594주 미청산분(평가손익)이 결과에 포함
- [x] **보유 이월 방식 비교 — "방향이 같으면 들고 간다" 는 현행보다 낫지 않다** ([scripts/_compare_carry_mode.py](scripts/_compare_carry_mode.py)). 현행은 보유기간 만료(1일)에 **방향과 무관하게** 전량 청산 후 그날 방향으로 재진입한다([core/trader.py](core/trader.py) `_short_term_exit` — "같은 종목이어도 무방"). 실측상 보유만료 청산 63건 중 **33건이 같은 종목 재매수**였다. 이월이 단순 거래비용 절감이 아니라 **전략 변경**인 점이 핵심 — ① 트레일링 최고가가 며칠에 걸쳐 누적(현행은 매 진입마다 매수가로 리셋) ② 손절선이 최초 진입가 기준 ③ 청산선 σ 가 최초 진입일 값으로 고정 ④ 09:00 청산 → 09:05 재매수 사이 5분 공백과 그 구간 평균회귀 이득 소멸.
  - **두 모드를 같은 루프(`simulate(carry=…)`)로 돌리고, `carry=False` 가 [_simulate_recent.py](scripts/_simulate_recent.py) `run()` 과 동일한 결과를 내는지 assert 로 검증**했다 — 서로 다른 코드 경로로 비교하면 차이가 모드 때문인지 구현 차이 때문인지 알 수 없다. 청산 판정은 두 모드 모두 구현체 `should_sell` 위임
  - **결과 (93영업일 · 09:05 진입)**: A. 현행 **+60.83%**(Sharpe +2.55 · MDD -19.07% · 69거래 · 승률 59% · 거래당 +0.75%/σ 4.67%) vs B. 이월 **+51.31%**(Sharpe +2.29 · MDD -17.92% · 35거래 · 승률 54% · 거래당 +1.29%/σ 6.52%)
  - **train·test 모두 A 우위** — train(03~05) +17.25% vs +16.07%(-1.18%p) · test(06~07) +37.53% vs +30.78%(-6.76%p). 다만 **일별 수익률 짝지은 차이 t +1.27 로 유의하지 않다**
  - **A 우위의 대부분은 5분 왕복 드리프트다** — 09:00 진입(지연 0)으로 바꾸면 격차가 상대 +6.29% → **+1.59%**(+38.82% vs +36.65%, t +0.69)로 줄어든다. 이월 33일의 09:00→09:05 드리프트 평균 -0.161%(누적 약 +5.32%p)가 09:05 격차와 거의 일치한다. **즉 현행이 이기는 이유는 '매일 리셋' 자체가 아니라 '개장 직후 되돌림을 매일 한 번 더 먹는 것'** 이다
  - **이월의 실제 장점도 있다** — 왕복 34회 감소(시뮬레이션 미반영 스프레드 약 1.7%p 절감분), 최악 거래 -11.47% → **-7.79%**, 09:05 기준 MDD -19.07% → -17.92%. 그래도 9.5%p 격차를 뒤집지 못한다
  - **⚠️ 성격이 바뀐다** — 이월 시 최장 **16일** 연속 보유가 나왔고 거래당 σ 가 4.67% → 6.52% 로 커졌다. '일 단위 매매' 가 사실상 스윙 매매가 된다. 채택하려면 청산선(σ 배수)도 그 보유기간에 맞게 재보정해야 한다
  - **결론: 현행 유지.** B 가 어느 구간에서도 앞서지 못했고, 이론적 이점(스프레드 절감·꼬리 축소)이 격차를 메우지 못한다. 다만 차이가 통계적으로 확립된 것도 아니라 **"바꿀 이유가 없다"** 가 정확한 표현이다
  - **부수 수정**: [_test_rejudge.py](scripts/_test_rejudge.py) 가 날짜에 따라 깨지던 문제(2026-08-04 실측 2건 실패). 실제 `datetime.now()` 를 타는 `_short_term_refresh_candidates` 검증이 저장된 판정의 `selected_at` 을 **하드코딩된 2026-08-03** 으로 두어, 그 날짜가 지나자 '어제 판정' 이 되며 갭 우선 규칙이 정상적으로 덮어쓴 것을 실패로 집계했다. `REAL_TODAY` 를 도입해 이 경로만 실행 시점 기준으로 바꿨다 — 창 경계·요일 검증은 실행 요일에 영향받지 않도록 고정 평일(08-03 월요일) 유지. **코드 결함이 아니라 테스트의 달력 의존성**
  - **📌 표본 주의 — 일봉 API 100행 한도로 표본이 매일 밀린다.** 같은 09:05 설정이 전날 실행에서는 94일 +72.29%, 이번 실행에서는 93일 +60.83% 로 나온다. `get_daily_ohlcv` 가 최근 약 100행만 반환해 시작일이 03-10 → 03-11 로 하루 밀렸고, 20일 이평선 warm-up 도 함께 밀려 **첫 거래일이 04-07 → 04-08 로 이동하면서 +6.22% 거래 1건이 표본에서 빠진 것**이 전부다(1.7229 ÷ 1.0622 ≒ 1.62). **A·B 는 같은 93일 위에서 비교했으므로 이 비교 자체는 영향받지 않는다**
- [x] 검증 — 순수 로직 38건(대체 ETF 회피 · 4중 청산 경계값 · 재진입 차단 · 원장 분리 · 일단위 갱신) + 모의 API 트레이더 사이클 40건(개장 진입 → 최고가 추적 → 최고가 청산 → 당일 차단 → 익일 보유기간 청산 → 방향 전환 재진입 · 겹침 시 대체 ETF · 외부 청산 감지 · 체결가 보정 · **자금 풀 손익 누적**: 손실 -36,000원 → 풀 2,964,000원 / 이익 +15,000원 → 풀 3,015,000원 → 다음 진입 603주(캡 방식이었다면 600주) · **체결 정산**: 주문가 10,000원 → 실제 체결 10,020원·제비용 450원이 원장·풀에 정확히 반영 · **시장가 증거금**: 주문가능 3,387,580원에서 2,396주 요청은 거부되고 2,080주로 하향돼 통과, 여력 충분 시엔 예산 수량 유지 · **지정가**: 매도1호가 주문·시장가 대비 +314주·부분 체결 시 체결분만 원장 기록 후 잔량 취소) 전부 통과. 실 KIS 조회로 방향 판정 동작 확인(📉 하락 -0.887 → 인버스 후보 3종), 예상체결가 stale 판정이 정상 작동함을 실측 확인

- [x] **🔴 8월 표본 외 실측 — 실손실 -6.79%. 원인은 '저변동' 이 아니라 '청산선이 고변동 기준으로 굳어 있었던 것'** (2026-09-01 확인). 시드 300만원으로 2026-08-03~08-31 매매 후 09-01 개장 청산 기준 **2,796,240원(-6.79%)**. 같은 기간 KODEX 200 매수보유 +5.79% · 인버스 매수보유 -6.76%. 3~7월 검증 구간(+60~72%)과 정반대 결과가 처음으로 나온 표본 외 구간이다.
  - **재현**: `.venv/bin/python -m scripts._simulate_recent --start 20260803 --end 20260901 --entry 0905`. 09:00 진입이면 -5.33%(2,839,975원) — 5분 지연 우위도 이 구간에서는 재현되지 않았다(반대 방향 -1.46%p)
  - **원인 ① 방향 판정 붕괴 — 적중 9/20 = 45%** (동전던지기 이하, 3~7월은 60%). 손익의 주된 원인은 청산이 아니라 방향이다
  - **🔴 원인 ② 청산선이 통째로 잠들어 있었다 — 20건 전부 `보유만료`, 손절·트레일링 발동 0회.** 8월 실제 일간 등락은 평균 2.81%(σ 3.75%)로 조용했는데, 청산선 산출에 쓰는 **20일 realized_vol 은 7.50%** 로 최대치였다. 07-28(-11.19%)·07-31(+24.17%) 두 극단일이 20거래일 창에 남아 σ 를 밀어올렸고, 그 결과 손절 **15%(상한 클램프)** · 트레일링 12.8~14.3% — 평균 2.8% 움직이는 시장에서 **도달 자체가 불가능한 선**이 됐다. σ 배수 방식은 국면 적응을 목표로 도입했는데 **정확히 그 목적에서 실패**했다(σ 가 20일 지연 + 이상치 오염으로 국면과 역행)
  - **반사실 — 청산선만 8월 실제 변동성(σ 3.75%)에 맞췄다면**: 손절 9.4%/트레일 7.5% → **-3.70%**(손실 약 45% 축소) · 더 좁은 6%/5% → **-1.50%** · 최악 거래 -9.47% → -4.18%. 방향이 45% 인 이상 흑자 전환은 못 하지만 **손실 폭은 청산선이 좌우**한다는 기존 관찰이 다시 확인됐다
  - **MAD 전환으로는 못 고친다** — 이전 검토([_check_vol_estimator.py](scripts/_check_vol_estimator.py))에서 MAD 는 07-31 편입 시 6.61% → 7.02% 로만 올랐지만, 그래도 트레일링 14.0% 라 8월에는 여전히 상한 근처다. **이상치 저항성만으로는 부족하고 창 길이·클램프 상한이 함께 문제**다

- [x] **🔴 σ 오염·지연 수정 — 청산선 전용 σ 를 `min(20일, 5일)` 로 분리** ([core/market_direction.py](core/market_direction.py) `realized_vol_adaptive`). 위 8월 실측에서 드러난 결함(20일 σ 가 극단 하루에 오염되고 그 효과가 20거래일 유지되어, 조용한 8월 내내 청산선이 상한에 붙박여 장중 청산 0건)을 고쳤다.
  - **핵심은 σ 를 둘로 나눈 것** — `vol`(신호 정규화, 20일 σ **그대로**)과 `exit_vol`(청산선, `min(20일, 5일)`)을 `judge_direction` 이 각각 실어 보낸다. 정규화 배수(`NORM_*_MULT`)는 20일 σ 를 전제로 보정된 값이라 **스케일을 바꾸면 방향 판정 자체가 달라진다** — 청산선만 고치려면 분리가 필수였다. `find_targets` 가 후보 dict `변동성(%)` 에 `exit_vol` 을 싣고(구버전 판정 결과는 `vol` 로 fallback), 이후 슬롯 → `exit_thresholds` 경로는 무변경
  - **`min` 의 비대칭이 의도된 설계** — 최근 5일이 조용하면 즉시 좁혀 보호장치를 되살리고, 최근 5일이 격하면 **넓히지 않는다**(표본 5개짜리 추정치로 안전장치를 푸는 것은 근거가 약하다). 단순히 창을 10일로 줄이면 급등 직후 σ 가 오히려 9.5% 까지 뛰는 것을 실측으로 확인했다
  - **두 국면 모두 개선** ([scripts/_check_vol_lag.py](scripts/_check_vol_lag.py), 2026-05-07~09-01 · 80일 · 09:05 진입): 고변동(5~7월) +29.49% → **+31.35%** · 저변동(8월) -6.79% → **-1.01%** · 전체 +22.33% → **+31.92%**(Sharpe +1.10 → **+1.42**). 장중 청산 7 → 10건. **8월만 고치고 기존 구간을 망가뜨리지 않는 것**이 채택 기준이었다
  - **8월 재실행**: 2,796,240원(-6.79%) → **2,969,693원(-1.01%)**. 청산 사유가 `보유만료 20 / 장중 0` → `보유만료 19 / 최고가 1` 로 바뀌며 보호장치가 되살아났고, 최악 거래는 **-9.47% → -3.77%**
  - **단기 창 5일은 plateau 중앙** — N=3 은 고변동을 망치고(+23.30%) N≥12 는 8월 개선이 사라진다(-6.79%). **N=4~10 이 모두 개선**되는 넓은 plateau 라 knife-edge 가 아니다. in-sample 최대값(N=7~8, 전체 +33.47%)을 의도적으로 피해 1거래주에 해당하는 5일을 택했다(방향 판정 가중치 때와 같은 원칙)
  - **클램프는 건드리지 않았다** — 상한 12% 는 현행과 결과가 **완전히 동일**했고(σ 가 이미 상한 위라 무의미), 상한 10% 는 8월을 -3.70% 로만 개선했다. σ 가 제대로 적응하면 클램프가 애초에 걸리지 않으므로(`min(20,5)` + 상한 12% = `min(20,5)` 단독과 동일 결과) 검증된 5~15% 를 유지
  - **MAD 는 여전히 해법이 아니다** — 오염 저항성은 있으나(7.02%) 8월 트레일링이 14.0% 로 상한 근처라 -3.70% 에 그쳤고, MDD 는 -22.71% 로 후보 중 최악이었다. **창 길이가 문제의 본질**임이 확인됐다
  - **대시보드**: 정규화 σ 와 청산선 σ 가 갈릴 때 방향 패널 caption 에 두 값을 함께 표시(같으면 생략)
  - 검증: 회귀 10건 추가 ([scripts/_test_direction.py](scripts/_test_direction.py) 9절 — 오염 구간 단기<장기 · min 선택 · 비대칭(최근이 격해도 안 넓힘) · 평온 구간 · 하한 · 표본 부족 · `exit_vol` 필드 계약). 기존 회귀 3종 전부 통과

- [x] **청산선 배수(2.5σ/2.0σ) 적정성 검토 — 트레일링 2.0 은 유지, 손절 2.5 는 성능 파라미터가 아니라 fallback 이었다** ([scripts/_check_exit_mult.py](scripts/_check_exit_mult.py)). σ 추정을 `min(20일,5일)` 로 바꾸면서 **같은 배수라도 청산선이 평균 20.6% 좁아졌으므로**(20일 σ 평균 4.72% → adaptive 3.62%) 배수를 다시 봤다. 2026-05-07~09-11 · 88일 · 09:05 진입 · σ 와 클램프(5~15%)는 고정하고 배수만 비교.
  - **트레일링 배수**: 1.5 +51.85% · 1.75 +47.45% · **2.0 +59.70%(Sharpe +2.22 · MDD -19.98%)** · 2.25 +59.14% · 2.5 +58.26% · 3.0 +56.26%. 현행 2.0 이 최고이고 2.0~2.5 가 평평하다. 좁힐수록 whipsaw 로 나빠지는 것도 확인(1.75 가 최악)
  - **🔴 손절 배수는 정상 경로에서 발동 자체가 불가능하다 — 수학적으로 그렇다.** `peak` 은 진입가로 초기화돼 위로만 갱신되므로 `peak ≥ entry` 이고, 트레일링%(p) ≤ 손절%(s) 인 한 `트레일링 발동가 = peak×(1-p) ≥ entry×(1-p) ≥ entry×(1-s) = 손절 발동가` 이므로 **항상 트레일링이 먼저 걸린다**. 실측으로도 손절 배수를 2.5 → 3.0 → 3.5 → **10.0(사실상 비활성)** 으로 바꿔도 수익률이 한 푼도 달라지지 않았고, 청산 사유 **라벨만** '손절' → '최고가' 로 바뀌었다(갭으로 두 선을 한 번에 통과한 경우 `should_sell` 이 손절을 먼저 검사하기 때문)
  - **그래도 지운다면 안 된다** — 트레일링 분기는 `peak > 0` 을 요구하므로, 외부 체결·파일 손상으로 **원장 `peak` 이 유실되면 손절이 유일한 안전장치**로 남는다. 즉 손절 배수는 성능 파라미터가 아니라 **fallback** 이다. 이 성질을 모르면 죽은 손잡이를 튜닝하게 되므로 [core/short_term.py](core/short_term.py) `should_sell` 주석과 회귀 테스트에 못박았다
  - **⚠️ 근거는 매우 얇다** — 88일 전체에서 장중 청산이 **3건**(손절 1 · 트레일링 2)뿐이다. 배수 간 수익률 차이는 사실상 2~3건의 거래에서 나온 것이라, "2.0 이 최적" 은 이 표본의 관찰일 뿐 통계적 근거가 아니다. **바꿀 근거가 없어 유지**하는 것이지 최적이 입증된 것이 아니다
  - **클램프 하한이 28% 구간에서 배수를 무력화한다** — 2.0σ 기준 88일 중 **25일이 하한 5% 에 눌린다**(σ < 2.5% 인 날). 상한 15% 는 5일. 배수를 2.0 → 2.5 로 바꿔도 실제 청산선이 달라지는 날은 67/88일(76%)뿐이다. σ 가 더 작아지는 국면이 오면 **하한이 실질 파라미터가 될 수 있으므로** 관찰 대상
  - **9월 — σ 수정 이후 첫 표본 외 구간**: 09-01~09-11 9거래일 **+11.32%**(실현 풀 3,386,505원) · 8거래 승률 **88%** · 거래당 +1.56% · MDD -2.41% · 장중 청산 0건. 방향 판정이 8월(45%)에서 회복된 모습이나 **9일 표본이라 판단 근거는 못 된다**. 10월 이후 `scripts/_check_oos.py` 로 재검증 필요
  - 검증: 회귀 3건 추가 ([scripts/_test_exit_thresholds.py](scripts/_test_exit_thresholds.py) 7절 — 배수 관계 불변식 27조합 · peak 유실 시 손절 fallback · 트레일링>손절 로 뒤집으면 손절이 먼저 걸림). 기존 회귀 3종 전부 통과

- [x] **매매 빈도 대안 검토 (주단위 보유 등) — 빈도는 답이 아니다. 방향 신호가 구조적으로 1일짜리다** ([scripts/_check_trade_frequency.py](scripts/_check_trade_frequency.py)). "8~9월처럼 조용한 구간에서는 매일 회전이 수수료만 먹는 것 아닌가, 주단위로 바꾸면 어떤가" 라는 문제 제기를 정량 검증했다. 2026-05-18~09-11 · 76일 · 09:05 진입.
  - **🔴 먼저 그동안 빠져 있던 비용을 채웠다** — 기존 시뮬레이션은 분봉 종가를 매수·매도 양쪽 체결가로 써서 **호가 스프레드를 전혀 반영하지 않았다**. 실제로는 매수가 지정가(매도호가)·매도가 시장가(매수호가)라 왕복마다 1틱을 온전히 부담한다(실측 틱: KODEX 200 5원 ≈ 0.005% · 인버스 1원 ≈ 0.098% — **인버스가 20배 비싸다**). `_compare_carry_mode.simulate()` 에 `spread=True` 모델을 추가(매수 +틱/2 · 매도 -틱/2)
  - **스프레드 실측 비용: 76거래에 5.66%p (거래당 0.074%p)** — 현행 +59.70% → **+54.04%**. 실재하는 비용이지만 **후보 간 순위를 바꾸지는 않았다**
  - **⚠️ 전제는 절반만 맞다** — 현행 월별(스프레드 반영): 5~7월 +37.67%(47거래) · **8월 +1.18%(19거래 · Sharpe -1.31)** · 9월 **+12.43%**(8거래). **8월은 지적이 정확하다**(한 달 19왕복으로 +1.18%, 스프레드 비용 ≈1.4%p 가 월 수익보다 크다). 다만 9월은 같은 저변동인데도 +12.43% 라, '저변동 = 무의미' 가 아니라 특정 국면의 문제다
  - **🔴 주단위(보유기간 확대)는 모든 구간에서 대참패**: hold_days 2일 **-7.09%** · 3일 -15.42% · 5일 **-47.51%** · 7일 -40.45% · 10일 -34.11% (현행 +54.04%). 저변동 구간에서도 -8.72%~-14.51% 로 현행(+10.25%)보다 한참 나쁘다
  - **원인이 명확하다 — 방향 신호의 유효 horizon 이 정확히 1일이다.** 진입 후 적중률: **1거래일 58% → 2거래일 50% → 3거래일 42% → 5거래일 45%**. 이틀만 지나도 동전던지기이고 사흘이면 그 이하다. 당연한 결과인데, 방향 판정은 **갭 가중치 0.50**(= 그날 시가 갭)이 지배하는 **당일 신호**이기 때문이다. 청산 구성도 이를 뒷받침한다 — hold_days=5 면 청산 26건 중 **21건이 트레일링**(현행은 76건 중 6건)이고 승률 57% → **31%**, 거래당 +0.68% → **-2.34%**. 며칠에 걸친 하락을 뒤집어쓰고 잘리는 구조
  - **유일하게 유망한 후보는 중립 밴드**(확신 낮은 날 진입 보류) — 0.20 이면 거래 76 → 38회로 **절반**인데 전체 **+90.72%**(Sharpe **+4.44** · MDD **-8.65%**, 현행 +54.04% / +2.12 / -20.39%). 0.18~0.25 가 모두 +73~90% 로 ridge 를 이룬다
  - **다만 중립 밴드는 저변동에 듣지 않는다** — 고변동 +37.67% → **+84.48%** 로 극적이지만 저변동은 +10.25% → **+1.87%** 로 **오히려 나빠진다**. 질문하신 8월 문제의 답이 아니다. 게다가 0.15(+53.50%)·0.30(+50.78%)에서 급락해 ridge 가 좁고, 필터 후 표본이 30여 거래라 과최적화 위험이 크다 — **표본 외 검증 전에는 채택 불가**
  - **결론: 8월 문제는 매매 빈도로 못 고친다.** 8월의 진짜 원인은 방향 판정 적중률 **45%**(동전던지기 이하)였고, 신호가 틀린 날을 덜 자주 매매해도 기대값은 여전히 음수다. 빈도 조절은 비용(거래당 0.074%p)만 아끼고 신호 품질은 손대지 못한다

- [x] **'확신 없는 날은 쉬기' 원리 검증 — 관계는 실재하나 저변동 국면에서 사라진다** ([scripts/_check_conviction.py](scripts/_check_conviction.py)). 앞선 중립 밴드 검토는 **수익률 sweep 만** 보고 "ridge 가 좁아 과최적화 위험" 이라고 판단했는데, 정작 **원리 자체**(|방향점수| 가 적중률을 예측하는가)를 재지 않았다. 임계값의 수익률이 아니라 신호와 결과의 관계를 직접 측정했다. 표본 79거래일(2026-05-19~09-11).
  - **원리는 성립한다** — |점수| 5분위별 적중률 **53% / 50% / 44% / 69% / 75%**, 평균수익 -0.35% / +0.72% / -0.94% / +1.44% / +2.50%. 하위 3분위는 전부 동전던지기인데 상위 2분위만 뚜렷이 높다. corr(|점수|, 수익률) = **+0.222**(t +2.00). 밴드 0.20 분할 시 건너뛸 날 적중 49%·평균 -0.41% vs 진입할 날 적중 68%·평균 +1.87%, **차이 +2.27%p (t +2.18, 유의)**
  - **🔴 그런데 국면에 따라 갈린다** — 고변동 5~7월은 39% vs 75%(**차이 +3.35%p**)로 극명하지만, 저변동 8~9월은 61% vs 50%(**차이 +0.04%p**)로 **효과가 사라진다**. 조용한 장에서는 |점수| 자체가 작아진다(평균 0.258 → 0.176, >0.20 인 날 55% → 36%) — 신호들이 서로 엇갈려 가중합이 0 근처로 몰리기 때문이다. 즉 **|점수| 는 확신 지표이면서 동시에 국면 지표**다
  - **임계값 on/off 대신 확신 비례 사이징을 시험했다** — 넘으면 전액/못 넘으면 0 이 아니라 확신이 낮으면 금액을 줄이는 방식. 튜닝할 임계값이 없어 과최적화 위험이 낮다. `_compare_carry_mode.simulate()` 에 `size_fn(score) -> 0~1` 인자를 추가(미투입분은 현금 보유)
  - **🔴 결정적 대조군 — 고정 비율 축소는 Sharpe 를 바꾸지 못한다**(스케일 불변): 고정 100/75/50/30% 모두 Sharpe **+2.11~+2.16** 로 동일하고 MDD 만 비례 축소된다. 따라서 확신 사이징이 같은 평균 투입비율의 고정 규칙보다 Sharpe 가 높아야 **정보를 실제로 쓴 것**이다. 2단계 규칙(|점수|≤0.20 이면 절반)의 평균 투입비율은 74% 이므로 고정 75% 가 공정한 대조군이다
  - **train 에서는 압도적, test 에서는 진다**:
    - train(5~7월): 확신 2단계 **+57.11% · Sharpe +4.43 · MDD -10.66%** vs 고정 75% +28.39% / +2.73 / -15.40% — **세 지표 모두 우위**
    - test(8~9월): 확신 2단계 +6.28% · Sharpe **+1.25** · MDD -6.32% vs 고정 75% +7.96% / **+1.93** / -7.35% — **수익·Sharpe 모두 대조군에 진다**
  - **결론: 원리는 타당하지만 지금 채택할 수 없다.** 기각도 아니다 — test 가 28거래일뿐이고, 저변동 한 국면에서만 무너진 것이다. 앞선 '좁은 ridge' 지적은 방향은 맞았으나 이유가 얕았다. **진짜 이유는 과최적화가 아니라 국면 의존성**이고, 그것을 train/test 대조군으로 분리해 확인했다. `neutral_band` 기본값 0(항상 진입) 유지
  - 부수: `simulate()` 가 `neutral_band` 를 무시하던 것도 수정(실제 전략은 `find_targets` 에서 같은 판정을 하므로 반영해야 등가)

- [x] **현행 알고리즘 시뮬레이션 vs 실계좌 실측 대조 (2026-08-03 ~ 09-18, 34거래일)** — "알고리즘대로 굴렸다면 얼마였나" 와 "실제로 얼마였나" 를 같은 구간에서 처음으로 맞대 봤다. 실측은 KIS `inquire-daily-ccld`(일별주문체결조회)로 체결 67건을 그대로 받아 매수→매도 33쌍으로 페어링한 것이다 — 로컬 `logs/`·`data/trade_history.json` 에는 이 구간 기록이 **하나도 없다**(운영은 AWS, 로컬 `settings.json` 은 07-27 에서 멈춰 있음)
  - **① 현행 알고리즘 · 원금 300만 · 09:00 진입 → 3,654,459원 (+21.82%)** — 거래 33회 · 승률 61% · 거래당 +0.64% · Sharpe +3.79 · MDD -7.97%. 같은 기간 벤치마크는 KODEX 200 매수보유 +7.16% / 인버스 매수보유 -8.68%
  - **② 실계좌 실측 → 3,156,223원에서 3,271,076원 (+3.64%)** (09-18 미청산 TIGER 200 29주를 종가 109,560원으로 평가 포함). 원금 300만 환산 시 **3,109,168원**. 승률은 20/33(61%)로 시뮬과 같은데 **거래당 평균이 +0.64% → +0.26% 로 반토막**이다 — 이긴 횟수가 아니라 이긴 날의 크기에서 갈렸다
  - **격차 +16.42%p 의 요인 분해** (포지션 수익률이 아니라 **자금 풀 대비 실효 증가율**의 복리 곱으로 분해 — 8/26 처럼 자금 일부만 투입된 날을 바르게 반영하기 위함. 곱 1.1642 = 시뮬/실측 1.1642 로 검산 일치):

    | 요인 | 기여 | 내용 |
    | ---- | ---- | ---- |
    | **방향 불일치 5일** | **+16.82%p** | 08-10 · 08-12 · 08-26 · 08-31 · 09-16 의 진입 방향이 갈렸다. 특히 08-12 한 날이 +13.56%p (시뮬 +6.5% vs 실측 -6.2%) |
    | 청산 규칙 차이 | +3.29%p | 08-18 을 시뮬은 12:22 최고가 청산으로 -3.7% 에 끊었고, 실제는 익일까지 들고 가 **-9.5%** |
    | 자금 미투입 (08-26) | -3.81%p | 실제가 **1주(10.7만원)만** 매수 — 자금 97% 가 하루 유휴. 그날 시뮬이 -3.7% 였어서 결과적으로는 실측에 유리하게 작용 |
    | 기타 (체결가·종목) | +0.30%p | 실제는 정방향에 **TIGER 200**(일반 슬롯 겹침 회피), 시뮬은 KODEX 200. 34일 누적 영향이 0.3%p 로 무시 가능 |

  - **판정식 자체는 어긋나지 않았다** — 실제 진입 방향을 현행 판정식(09:00 실측 갭)이 **28/33(85%)** 재현한다. 대조군으로 세운 구버전 둘은 모두 기각: 갭이 0% 로 편입되던 결함 버전(`723fe55` 이전) **17/33(52%)**, 가중치 재배분 이전(ma .35 / 전일 .25 순방향 / 3일 .20 / 갭 .20, 고정 정규화) **17/33(52%)** — 둘 다 동전던지기다. 즉 운영도 현행과 같은 판정식으로 돌고 있었다
  - **불일치 5일은 원인이 둘로 갈린다** (09:00 봉 OHLC + 방향 전환선 역산으로 분리). 각 날짜마다 **점수 부호가 0 이 되는 갭 가격**(전환선)을 이분법으로 구해, 09:00 봉의 고가~저가가 그 선의 어느 쪽에 있는지 봤다:

    | 날짜 | 전일종가 | 09:00 시가 | 09:00 종가 | 전환선 | 실제 | 판정 |
    | ---- | -------- | ---------- | ---------- | ------ | ---- | ---- |
    | 08-10 | 98,090 | 98,835 | 98,275 | **98,415** | up | 시가면 up ○ / 종가면 dn ✗ |
    | 09-16 | 104,275 | 104,345 | 104,410 | **104,367** | down | 시가면 dn ○ / 종가면 up ✗ |
    | 08-12 | 99,265 | 100,550 | 100,420 | 99,937 | **down** | 봉 전체(저가 100,320)가 선 **위** — 어느 시점도 up ✗ |
    | 08-26 | 106,795 | 106,350 | 106,315 | 106,739 | **up** | 봉 전체(고가 106,435)가 선 **아래** — 어느 시점도 dn ✗ |
    | 08-31 | 107,180 | 104,455 | 104,145 | 106,140 | **up** | 고가 104,520 ≪ 106,140 — 명백히 dn ✗ |

    - **08-10 · 09-16 은 시뮬레이터 쪽 근사 오차다.** 시뮬은 갭을 `09:00 분봉 종가`(≈09:00:59)로 넣는데 운영은 개장 직후(09-18 실측 09:00:13) 스냅샷을 본다. 두 날 모두 **전환선이 시가와 종가 사이**를 지나 부호가 갈렸다. 갭 입력을 **09:00 시가**로 바꾸면 운영 재현율이 28/33(85%) → **29/33(88%)** 로 오른다(대신 09-17 이 새로 어긋나 완전한 답은 아니다 — 운영이 보는 건 시가도 종가도 아닌 그 사이의 한 틱이다)
    - **🔴 08-12 · 08-26 · 08-31 은 시뮬이 틀린 게 아니다.** 09:00 봉의 **고가~저가 전 범위**가 전환선 한쪽에 있어 개장 후 어느 시점을 봐도 시뮬 방향이 나온다. 그런데도 운영은 반대로 진입했다 — **개장 갭이 판정에 반영되지 않았다**는 뜻이다. 실제로 이 3일은 **갭을 아예 뺀 판정**(장전 판정 유지 시의 부호)과 3/3 일치한다(08-12 -0.039 dn · 08-26 +0.003 up · 08-31 +0.063 up). 반면 갭 미사용을 전 구간에 적용하면 17/33(52%) 로 무너지므로, **평소엔 갭을 쓰고 이 3일만 못 썼다**는 해석이 가장 설명력이 높다
    - **의심 경로** — `trader.run()` 의 개장 직후 재판정은 `open_judge_date = now.date()` 를 **갭을 실제로 썼는지와 무관하게** 마킹한다. 개장 직후 몇 초는 KIS 일봉에 오늘 봉이 아직 없어 `_today_bar_is_live()` 가 False → 예상체결가 경로 → 09:00 이후라 동시호가가 끝나 갭 미사용 → `keeps_previous_verdict` 가 장전 판정을 유지하는데, 마킹은 이미 끝나 **그날 다시 시도하지 않는다**. 방증: 그 3일의 전날 포지션 청산(재판정 직후)이 **09:00:07 · 09:00:11 · 09:00:04** 로 유난히 이르고, 갭이 정상 반영된 09-18 은 09:00:13 이었다(대시보드 실측: "갭 신호 출처: **장중 실시간 등락률** KODEX 200 +2.67%")
    - **08-12 한 날의 값**: 갭 +1.29%(99,265 → 100,550)가 방향을 맞게 가리켰고 그날 지수는 다음 날 개장까지 +6.5% 올랐다. 운영은 인버스로 -6.1% 를 맞았다 — 격차 기여 **+13.56%p** 로 34일 중 단일 최대 요인이며, **경계선 운이 아니라 놓친 신호**다
  - **장중 청산 0회의 정체 — 운영 설정이 아니라 σ 산출 방식의 '시점' 차이였다** (2026-09-20 운영 대시보드 직접 확인으로 **정정**). 실측 34거래일 장중 청산이 **0회**라 처음엔 운영이 고정 10% 로 돌고 있다고 추정했으나(같은 구간 청산선만 바꾸면 σ 배수 1회 · 고정 5% 2회 · 고정 10% 0회), 확인해 보니 **AWS 는 σ 배수(손절 2.5σ · 트레일링 2.0σ · 5~15%)로 정상 운영 중**이었다. 진짜 원인은 `realized_vol_adaptive`(min(20일, 5일)) 를 도입한 커밋 `96020eb` 가 **09-01** 이라는 것이다 — 08-18 당시 운영 σ 는 20일 단일 창이라 07-28·07-31 극단값에 오염돼 7.5% 였고 청산선이 상한 15% 에 붙어 있었다(위 'σ 오염·지연' 항목이 서술한 바로 그 상태). 반면 시뮬레이터는 **수정 후 코드를 8월에 소급 적용**해 그날 청산선을 5.0% 로 계산했고 그래서 12:22 에 끊었다. 즉 이 +3.29%p 는 운영 설정 오류가 아니라 **백테스트의 look-ahead** 이며, 08-18 의 -9.5% 는 σ 오염 문제가 실제로 지불한 청구서다
  - **부수 확인** — 실제 진입은 매일 **09:05**(매도는 09:00~09:01)라 운영의 `short_term_buy_delay_min` 은 **5**(로컬은 0)다. 다만 09:05 진입으로 시뮬을 다시 돌려도 +20.65% 라, 지연 자체는 격차의 원인이 아니다(-1.2%p). 그리고 **08-03 만 15:15 마감청산**이 있고 08-04 부터 없다 — 그날 AWS 의 `short_term_close_at_market_end` 가 ON 이었다는 기존 관측과 일치하며, 이후 OFF 로 바뀐 것으로 보인다
  - 재현: `python -m scripts._simulate_recent --start 20260803 --end 20260918 --seed 3000000` (실측 대조는 `inquire-daily-ccld` 조회가 필요 — 조회 전용)

- [x] **개장 직후 재판정을 '실측 갭 반영' 까지 재시도하도록 수정** (위 대조에서 드러난 결함). `trader.run()` 이 `_prepare_short_term(force=True)` 호출 뒤 **성공 여부와 무관하게** `open_judge_date` 를 찍어, 갭 없이 끝난 날은 장전 판정이 그대로 굳었다. 개장 직후 몇 초는 KIS 일봉에 오늘 봉이 없어 `_today_bar_is_live()` 가 False → 갭 경로가 예상체결가로 빠지는데, 그 시각엔 동시호가도 끝나 갭이 '미사용' 으로 떨어진다. 갭은 가중치 0.50 이라 방향이 통째로 뒤집힌다.
  - **`market_direction.GAP_SOURCE_LIVE` / `GAP_SOURCE_EXPECTED` 상수 신설** — 갭 출처 라벨이 표시용 문자열에서 **판정 상태를 읽는 계약**으로 승격됐다. 문자열을 바꾸면 판별이 조용히 깨지므로 상수로 고정하고 주석에 못박았다
  - **`short_term.today_gap_source(container, now)` 신설** — 저장된 **오늘자** 판정이 실제로 쓴 갭 출처 라벨(없거나 어제 판정이면 `""`). `keeps_previous_verdict` 를 이 함수 위에 다시 써서 같은 질문("오늘 갭이 반영됐는가")의 답이 한 곳에서 나오게 했다
  - **루프는 `GAP_SOURCE_LIVE` 일 때만 마킹**한다 — 장전 예상체결가는 추정이라 불충분하므로 라벨이 비어 있지 않은 것만으로는 부족하고 **실측 갭인지**까지 따진다. 실패하면 마킹하지 않고 다음 주기에 재시도하며, 창은 `OPEN_REJUDGE_UNTIL`(09:05)이 그대로 닫으므로 오후에 방향이 뒤집힐 위험은 없다
  - **로그에 갭 출처를 남긴다** — `[개장판정] 실측 갭 반영 완료 — 출처 '장중 실시간 등락률'` / `[개장판정] 실측 갭 미반영 (현재 출처: '장전 예상체결가') — 09:05 까지 다음 주기에 재시도`. 8월 로그가 이미 지워져(보관 5일) 이번 진단이 정황 증거에 머물렀는데, 앞으로는 이 한 줄로 확정된다
  - 회귀 **9건 추가** ([scripts/_test_rejudge.py](scripts/_test_rejudge.py) — 3.5절 `today_gap_source` 6종, 4절 재시도 3종: 갭 미반영 시 09:00~09:04 **매 주기 재시도** · 첫 시도에 반영되면 **1회로 끝** · 3번째 주기에 반영되면 거기까지). 기존 회귀 전부 통과(`_test_rejudge` · `_test_direction` · `_test_exit_thresholds`)
  - **한계 — 매수 지연 0분이면 재시도 기회가 없다.** 운영은 지연 5분이라 09:00~09:04 에 최대 5번 시도하지만, 지연 0 이면 첫 사이클에서 곧바로 진입하므로 그 사이클의 판정이 최종이다. 지연을 0 으로 되돌릴 때 함께 고려해야 한다

- [x] **개장 직후 갭이 `+0.00%` 로 편입되던 결함 수정 — 전날 수정이 놓친 진짜 경로** (2026-09-21 운영 실측으로 현장 확인). 전날 대조에서 08-12·08-26·08-31 의 방향 불일치를 '갭 **미사용**' 으로 추정해 재판정 재시도를 넣었는데, 실제 메커니즘은 **갭이 0 이라는 값으로 들어가는 것**이었다. 그래서 그 수정은 이 경우를 잡지 못했다(출처가 `장중 실시간 등락률` 이라 '반영 완료' 로 마킹됨).
  - **현장 기록** — 운영 대시보드에 그대로 남아 있었다: `갭 신호 출처: 장중 실시간 등락률 KODEX 200 **+0.00%**` · `판정 시각 2026-09-21 09:00:03` · `방향 점수 **-0.142**` → 하락 → 인버스 진입. 그런데 실제 개장 갭은 **+0.79%**(전일 109,285 → 개장 110,185)였다. 09:00:03 시점 `inquire-price` 의 현재가가 아직 전일 종가였던 것
  - **완전 재현** — 갭 가격을 전일 종가로(= 갭 0.00%) 놓고 계산하면 **-0.142**, 운영 실측치와 소수점까지 일치한다. 실측 갭을 넣으면 **+0.007(상승)**. 정규화 σ 도 2.21% 로 대시보드 표기와 같다. **판정식은 정상이고 입력 하나가 0 이었다**
  - **왜 치명적인가** — 갭은 가중치 **0.50**이다. 0 이 들어가면 분모만 1.0 으로 커져 나머지 세 신호가 정확히 절반으로 희석되고, 부호는 나머지 셋이 결정한다. 그날 지수는 **+2.21%** 올랐고 인버스 포지션은 종가 기준 **-0.71%** 였다
  - **`723fe55` 가 고친 결함의 다른 경로다** — 그 커밋은 *장전* 에 일봉이 오늘 날짜로 채워져 실시간 경로를 타는 문제를 `_today_bar_is_live()`(일봉 거래량 + 시각)로 막았다. 이번은 **일봉은 진짜 live 인데 현재가 스냅샷이 stale** 한 경우라 그 검사를 통과해 버린다
  - **수정** — `_gap_signal` 의 장중 경로에 stale 검사를 추가했다: **등락률이 정확히 0.00% 이거나 시가(`stck_oprc`)가 0 이면 갭 미사용**(`장중 스냅샷 미갱신`). 갭이 진짜로 0.00% 인 날도 함께 걸리지만 손해가 아니다 — 갭 0 은 방향 정보가 없다는 뜻이고, 미사용으로 떨어뜨려 나머지 가중치로 재정규화하는 편이 **더 정확**하다(`723fe55` 의 논리 그대로)
  - **전날 수정과 맞물린다** — 갭이 미사용이 되면 `today_gap_source()` 가 `GAP_SOURCE_LIVE` 를 돌려주지 않으므로 `open_judge_date` 마킹이 미뤄지고, `OPEN_REJUDGE_UNTIL`(09:05) 까지 매 주기 재시도한다. 두 수정이 함께 있어야 동작한다
  - 회귀 **6건 추가** ([scripts/_test_direction.py](scripts/_test_direction.py) 5-d 절 — 장중 경로 진입 확인 · 0.00% 는 갭 미사용 · 희석 소멸(갭 미사용과 동일 점수) · 정상 등락률이면 갭 사용 · 시가 0 이면 미갱신 · 회피한 손해 크기 항등식). 기존 5-c 의 '0% 편입 희석' 테스트는 그 결함이 제거됐으므로 새 계약으로 교체

- [x] **판정 시각을 09:01 로 늦추는 안 검토 — 채택 보류** (사용자 제안, 2026-03-02~09-21 · 100거래일). "09:00 정각은 요동쳐서 판정이 뒤집히니 09:01 분봉을 쓰면 어떤가". **관찰은 맞지만 개선이 잡음 수준**이라 바꿀 근거가 못 된다.
  - **안정성** — 각 날짜의 방향 전환선(점수 부호가 0 이 되는 갭 가격)을 역산해, 판정 시각 분봉의 저가~고가가 그 선을 걸치는 날을 셌다(걸치면 그날 판정은 초 단위 타이밍의 함수 = 재현 불가). 09:00 **8.2%** · 09:01 5.1% · 09:02 7.0% · 09:03 7.0% · 09:05 3.0%. 09:00 이 가장 불안정한 건 사실이나 8일 vs 5일은 √8≈2.8 이라 구분되지 않고, 09:02·09:03 이 다시 오르므로 **단조성도 없다**
  - **🔴 손익으로 고르면 과최적화** — 09:00 +60.21% / 09:01 +12.90% / 09:02 +48.03% / 09:03 +9.95% / 09:05 +14.81% 로 인접 값이 요동치는 knife-edge 다. 실제로 **100일 중 방향이 갈린 날은 4일**(06-22 · 07-30 · 09-10 · 09-16)이고 **07-30 하루가 +22.19%p** 를 만들었다. 갈린 날의 |점수| 중앙값은 **0.015**
  - **진짜 문제는 시각이 아니라 경계선 날** — 전환선까지의 여유(분봉 변동폭 대비) 중앙값이 측정 상한에 붙는다. 90% 이상의 날은 어느 시각에 봐도 같은 방향이고, 문제는 |점수| ≈ 0 인 소수의 날이다. 시각을 바꿔도 그 날들은 여전히 뒤집힌다
  - **'그 날을 쉬면?' 도 아니다** — 좁은 중립 밴드 sweep: 0.00 +44.29% / 0.01 +41.29% / 0.02 +30.64% / 0.03 +27.74% / 0.05 +39.15% / 0.10 +36.82%. 전부 현행과 같거나 나쁘고 승률도 59% → 57~58% 로 내린다. **경계선 날은 손해를 끼치는 게 아니라 기댓값 0 의 무작위**라, 제거해도 얻을 게 없다
  - 부수 기록: 09:05 가 3.0% 로 가장 안정적인 건 그것이 **진입 시각과 같아** 판정·진입 사이에 가격이 움직일 틈이 없기 때문이다. 매수 지연 5분을 유지한다면 '판정도 09:05' 는 구조적으로 성립하지만, 지연을 0 으로 되돌리면 이점이 사라지므로 **지연 설정과 묶인 결정**이다

- [x] **초당 한도 초과(EGW00215) 완화 — 원장 전용 throttle + 매수 OFF 시 후보 스캔 생략** (운영 로그 `[API] 초당 한도 초과 (TTTC8434R/EGW00215)` 에서 출발).
  - **원인** — `_throttle` 이 모든 호출에 **같은 간격**(게이트웨이 10/s = 0.1초)을 적용했다. 원장(브로커리지 백엔드) 계열은 그보다 훨씬 빡빡한 별도 한도가 걸리는데, 한 사이클에서 잔고 → 매수가능 → 체결조회가 0.1초 간격으로 연달아 나가며 한도를 넘었다
  - **슬롯을 둘로 분리** — lock 파일에 `게이트웨이 / 원장` 두 개의 '다음 허용 시각' 을 두고, 원장 TR(`TTTC`/`VTTC` 접두)은 **양쪽 max** 를 취하고 둘 다 전진시킨다(원장 2/s = 0.5초). 시세 조회는 게이트웨이 슬롯만 쓰므로 **원장 호출 때문에 시세가 밀리지 않는다**. 레거시 단일 값 파일도 그대로 읽힌다. 사이클이 60초이고 원장 호출은 사이클당 몇 건뿐이라 의사결정 지연은 없다
  - **매수 OFF 면 후보 스캔 자체를 건너뛴다** — `execute_initial_buy` 는 이미 `buy_enabled` 에서 막고 있었는데, `prepare_market_open` 은 그와 무관하게 primary + view 전략을 **매번 스캔**해 수십~수백 회 시세 API 를 때리고 그 결과를 버렸다. 이제 꺼져 있으면 스캔을 생략하고 후보 파일에 `status: disabled` 마커를 쓴다(대시보드는 안내 문구 표시, 수동 새로고침은 그대로 동작). **부수 효과로 09:00 이후 기동 시 스캔이 끝나기를 기다리느라 단기 매매 진입이 수 분 밀리던 문제도 사라진다**
  - 회귀 **10건 추가** ([scripts/_test_throttle.py](scripts/_test_throttle.py) — 게이트웨이/원장 간격 · 모의 VTTC 인식 · 원장이 시세를 밀지 않는 비대칭 · 레거시 파일 호환 · 깨진 파일 시 가용성 우선)

- [x] **장 운영 시간 외 '대기 중' 로그 정리** — `while` 루프가 매 사이클(60초) 한 줄씩 찍어 **평일 1,020줄 · 주말 1,440줄**이 쌓였고, 보관 5일 기준 약 **5,940줄**이 정작 봐야 할 매매·판정 기록을 덮었다(사후 추적이 로그 5일치뿐이라 그만큼 손해). 대기 구간 **진입 시 1회 + `IDLE_LOG_INTERVAL`(60분) 마다 한 줄**로 줄였다 — 같은 기준 약 **104줄**.
  - 프로세스 생존 신호는 유지한다(완전 제거가 아니라 heartbeat 화). 줄에 **다음 장전 준비 시각**(`pre_market_open_time()`)을 붙여 대기 상태에서도 정보를 준다
  - 장 시간·장전 분기로 넘어가면 타이머를 `None` 으로 리셋해, 다음 대기 구간(장 마감 후)에 들어갈 때 다시 한 줄이 남는다
  - 회귀 3건 추가 ([scripts/_test_rejudge.py](scripts/_test_rejudge.py) 5절 — 149분 대기에 정확히 3줄 · 장전 준비 시각 표기 · 장 마감 후 재진입 시 재기록). `run_loop` 에 기동 시각(`start`)·로그 수집(`log_sink`) 인자를 추가해 검증 가능하게 했다

- [x] **확신 비례 사이징 재검증 (표본 +8거래일) — 결론이 오히려 선명해졌다, 채택 근거 없음** (2026-09-24, 사용자 제안으로 재실행. `_check_trade_frequency.END` 를 09-11 → 09-23 으로 확장, 표본 79거래일).
  - **동기와 사실 확인** — "판정이 애매한 날은 배정액의 50%만 사면 어떤가". 계기가 된 09-23 은 확인해 보니 **확신 상위 7위 / 80거래일**(백분위 91% · 점수 **+0.488** · 갭 +1.95%, |점수| 중앙값은 0.169)이었다. **확신이 가장 높은 축의 날이라 이 방식으로는 막히지 않는 손실**이다 — 그날은 시가 114,290 이 곧 그날 고점(고가 114,305)이고 저가 111,945 까지 밀린 **갭 되돌림** 이었다(확신도가 아니라 진입 타이밍 문제, 아래 '개장 직후 평균회귀' 후보와 같은 계열)
  - **원리가 약해졌다** — |점수| 5분위 적중률 **67% / 44% / 44% / 69% / 75%** 로 **단조성이 사라졌다**(Q1 이 오히려 높다). corr(|점수|, 수익률) **+0.181 · t = +1.61 로 유의하지 않다**(직전 +0.222 · t +2.00). Q1 이 튀는 것은 앞선 '경계선 날은 기댓값 0 의 무작위' 관찰과 일관된다 — 무작위라 표본에 따라 위아래로 흔들린다
  - **국면 의존은 그대로** — 고변동 5~7월 **+3.23%p** vs 저변동 8~9월 **-0.06%p**(직전 +0.04%p). 지금 국면에서 효과는 0 이거나 음수다
  - **🔴 대조군에 더 크게 진다** (test 36거래일, 직전 28일):

    | test(8~9월) 규칙 | 수익률 | Sharpe | MDD |
    | ---------------- | ------ | ------ | --- |
    | 고정 100% (현행) | +21.93% | +3.73 | -9.79% |
    | 고정 75% (대조군) | +16.41% | **+3.79** | -7.35% |
    | 확신 2단계 사이징 | +13.60% | **+2.99** | -6.32% |

  - **해석** — 고정 비율 축소는 Sharpe 를 바꾸지 못하므로(스케일 불변), 확신 사이징이 **같은 평균 투입비율(73%)의 고정 규칙보다 Sharpe 가 높아야** 정보를 실제로 쓴 것이다. 수익·Sharpe 모두 지므로 **'확신 낮은 날 절반' 은 결국 돈을 덜 넣은 것일 뿐**이다. train(5~7월)에서는 여전히 압도적이지만(+46.94% · Sharpe +4.36 vs 대조군 +25.41% · +2.71), 그 우위가 표본 외에서 재현되지 않는다
  - **손실 폭을 줄이고 싶다면 수단은 따로 있다** — 배정 자금 하향(아래 '🎯 리스크 줄이기' 항목). 고정 비율 축소는 Sharpe 가 그대로라 **효율 손해 없이 MDD 만 비례 축소**된다. 이건 전략 변경이 아니라 리스크 선호 설정이라 표본 외 검증도 필요 없다

- [x] **로그 보존을 달력 5일 → 운영일(평일) 14일로 변경** — 5일은 실제로 써 보니 너무 짧았다. 금요일에 남는 건 화~금 **4거래일**뿐이고 연휴가 끼면 2~3일로 줄어, 08-12·08-26 원인 규명 때 해당 일자 로그가 이미 지워져 **정황 증거에 머문 전례**가 있었다.
  - **달력이 아니라 평일로 센다** — `RETENTION_DAYS=5`(달력) → `RETENTION_TRADING_DAYS=14`(운영일). 존재하는 로그의 파일명 날짜 중 **평일만 최신순으로 세어 14번째 평일을 컷오프**로 잡고 그 이전 파일을 지운다. 달력으로는 약 3주치가 남는다(테스트 실측: 평일 14개 → 09-08~09-25 **18일치**)
  - **컷오프 구간의 주말 파일도 함께 남긴다** — 주말만 구멍 난 로그는 시계열로 읽을 수 없어 사후 추적에 못 쓴다. 남는 구간이 **연속**임을 회귀로 고정했다
  - **한계** — 공휴일 휴장일에도 프로세스가 켜져 있으면 그날 파일이 생기고 평일이라 운영일로 세어진다. 연휴가 긴 달에는 실제 거래일이 그만큼 줄어든다. 파일 내용을 읽어 거래 유무를 판별하는 대신 **비용 0 의 근사**를 택했다
  - 앞선 '대기 중' 로그 heartbeat 화(약 5,940줄 → 104줄)와 맞물린다 — 보관 기간을 3배 가까이 늘리면서도 파일 부피는 오히려 줄었다
  - 회귀 **11건 추가** ([scripts/_test_log_retention.py](scripts/_test_log_retention.py) — 평일 14개 정확히 보존 · 구간 연속성 · 주말 보존 · 달력으로는 14일 초과 · 한도 미달 시 무삭제 · 레거시 `trader.log`·비패턴 파일 보존)

- [x] **대시보드 섹션 순서 재배치 — 계좌 금액 바로 아래에 단기 매매** — 매일 실제로 보는 것은 '지금 얼마가 있고, 단기 매매가 무엇을 들고 있는가' 인데 그 사이를 장 상태 metric 5개와 보유 종목 테이블이 가로막고 있었다(둘 다 참고용으로만 본다).
  - `render_header` 를 **`render_cash_summary`**(타이틀 + 장 시간 외 안내 한 줄 + 계좌 금액 4종)와 **`render_status_panel`**(장 상태 · 활성 전략 · 확인 주기 · 마지막 갱신)로 분리하고, 순서를 **금액 → 🎯 단기 매매 → 참고 정보(장 상태 · 보유 종목) → 매수 후보 → 매수 예정 → 거래 이력 → 로그** 로 바꿨다
  - **의존성 확인** — 단기 매매 섹션은 가격·보유를 자체 조회하므로(`fetch_price` · `_general_holding_codes` → `get_holdings`) 보유 종목 렌더보다 먼저 와도 문제가 없다. `render_buy_plan_preview` 가 읽는 `last_cash_balance`·`orderable_cash` 는 여전히 최상단 `render_cash_balance` 에서 채워지므로 순서가 유지된다
  - **검증 방법** — 로컬(포트 8502)에 headless 로 띄워 **Streamlit 렌더 트리를 직접 받아 순서를 확인**했다(조회 전용, 위젯 조작 없음). 실측 순서: 타이틀 → 안내 → 예수금·주문가능현금·총평가금액·순자산 → **🎯 단기 매매**(방향·점수·방침·종목 → 현재가·진입가·보유수량·수익률 → 자금 풀) → 장 상태·매수전략·매도전략·확인주기·갱신 → 보유 종목 → 매수 후보 …
  - 부수 확인: 같은 렌더 트리에서 직전 작업의 `status: disabled` 안내("매수 활성화가 꺼져 있어 후보를 탐색하지 않습니다")가 실제로 표시되는 것도 확인했다

- [x] **"박스권이라 단기 매매가 의미 없는가" 검증 — 직관과 반대다, 다만 기대값 자체가 미판정** (2026-09-27, 사용자 질문으로 조사).
  - **손익이 작아진 것은 전략이 아니라 시장 때문이다** — KODEX 200 20일 σ 가 07-31 **7.50%** → 09-11 2.84% → 09-23 **2.10%** 로 **3.6배 축소**됐다. 같은 전략이면 손익 폭도 그만큼 줄어드는 게 정상이고, 실제로 거래당 σ 도 3.25% → 최근 10거래 2.19% 로 따라 내려왔다
  - **🔴 실측 기대값은 0 과 구분되지 않는다** (08-03~09-23 단기 매매 36거래, KIS 체결 내역):

    | 항목 | 값 |
    | ---- | --- |
    | 실현 | 3,156,223 → 3,191,609원 (**+1.12%**) |
    | 승률 / 거래당 평균 | 21/36 (58%) / **+0.189%** · σ 3.25% |
    | 표준오차 SE = σ/√n | **±0.542%p** → **t = +0.35** |
    | 95% 신뢰구간 | **[-0.87%, +1.25%]** — 0 을 포함 |
    | 누적 거래비용 | 8,861원 (시드의 **0.281%**) |

    승률로 봐도 같다 — 공정한 동전도 36번 중 21번 이상 앞면일 확률이 **20.3%**(z=+1.00)다.
    **"돈을 번다" 고 말할 근거가 없고, "잃는다" 는 근거도 없다.** 비용은 거래당 변동(3.25%) 대비 무의미해 수수료가 손익을 갉아먹는 구조가 아니다
  - **🔴 작은 우위는 사실상 검증 불가능하다** (SE ∝ 1/√n 이라 필요 표본이 우위의 제곱에 반비례):

    | 진짜 기대값이 이 값이라면 | 필요 거래수 | 하루 1거래 기준 |
    | ------------------------- | ----------- | --------------- |
    | **+0.189%**(관측값) | **1,136** | **약 4.5년** |
    | +0.5% | 162 | 0.6년 |
    | +1.0% | 41 | 0.2년 |

    이것이 이 프로젝트의 여러 검증이 '판정 보류' 에 머무는 구조적 이유다 — 표본이 게을러서가 아니라 **이 크기의 우위를 이 변동성으로 증명하려면 수년이 걸린다**. 반대로 우위가 크면 금방 드러난다
  - **🔴 '조용한 날은 쉬기' 는 역효과** — 진입 시점 σ 가 임계값 미만이면 건너뛰는 규칙(100거래일, |점수| 중립 밴드와는 다른 축):

    | σ 하한 | 거래 | 수익률 | Sharpe |
    | ------ | ---- | ------ | ------ |
    | 없음 | 76 | +21.09% | +1.12 |
    | 2.0% | 55 | +20.23% | +1.12 |
    | 3.0% | 44 | **-3.26%** | +0.09 |
    | 4.0% | 35 | **-21.07%** | -1.08 |

    σ 구간별로 쪼개면 이유가 보인다 — **σ 2~3% 구간이 평균 +2.107% · 승률 82% 로 가장 좋고**, σ ≥ 5% 고변동 구간이 +0.374% 로 가장 나쁘다(σ<2% +0.534%/57% · 3~5% +0.667%/53%). 변동성이 크면 손익 폭은 커지지만 방향을 맞히기 어렵다. 단 2~3% 구간은 11거래뿐이라 82% 를 그대로 믿을 수는 없다
  - **결론** — "박스권이라 불리하다" 는 데이터가 지지하지 않는다(오히려 저변동이 유리한 쪽). 판단 기준은 '지금 박스권인가' 가 아니라 **'기대값이 양수라고 믿을 근거가 있나'** 이고, 현재 답은 **"36거래로는 모른다"** 다. 참고로 같은 기간 KODEX 200 단순 보유는 **+10.95%** 였다(상승장이었던 결과론 — 이 전략은 하락장에서도 벌려고 방향을 예측하는 구조다)
  - **권고 — 배정액을 낮춰 계속 돌린다**: ① 기대값이 음수라는 근거가 없고 ② **표본을 쌓아야 판정이 가능하며**(끄면 영원히 모른다) ③ 비용이 무의미하게 작고 ④ 고정 비율 축소는 Sharpe 를 해치지 않는다(아래 '🎯 리스크 줄이기' 항목). 변동성은 예고 없이 돌아온다(07월 말이 그랬다)

- [x] **🔴 진입 체결분이 원장 밖으로 빠지던 결함 수정 — 진입 의도 write-ahead + 설정 저장 원자화** (2026-10-09, 운영 중 발견).
  - **현장** — 09-30 09:05:46 TIGER 200 **28주 전량 체결**이 원장에 기록되지 않았다. 다음 주기(09:06:50)가 '미보유' 로 보고 남은 현금으로 **2주**를 다시 샀고 원장은 2주로 기록됐다. 10-01 청산은 2주만 팔았고 28주(약 311만)는 '일반 보유' 로 분류됐다. 그 뒤로는 대체 ETF 회피가 TIGER 를 빼고 RISE 200 을 고르고, 현금이 28주에 묶여 **30만원 안팎으로만 매매**가 돌았다(10-01 인버스 279주 · 10-06 RISE 2주 등)
  - **빈틈 두 개** — ① `_short_term_enter` 가 주문을 **낸 뒤에** 원장을 썼다. 주문 응답 예외·`log_trade` 예외 등 그 사이에서 끊기면 체결분이 원장에 남지 않는다. ② `_reconcile_short_term_ledger` 는 잔고가 원장보다 **적을 때만** 맞추고 많을 때는 아무것도 하지 않아, 빠진 물량을 회수할 길이 없었다. (→ 09-30 로그로 원인을 확정한 결과 **둘 다 아니었다** — 바로 아래 항목 참조)
  - **진입 의도 write-ahead** — 주문 직전에 `entry_intent`(종목 · 주문 전 잔고 수량 · 계획 수량 · 단가 · 시각)를 원장에 먼저 쓰고, 체결 확정(`mark_entry`)과 **같은 쓰기**에서 지운다. 의도가 남아 있으면 다음 주기의 원장 대조가 **새 주문보다 먼저** 잔고 증가분(지금 잔고 − 주문 전 잔고)을 편입하고(`resolve_entry_intent`), 그 사이 진입 분기는 추가 주문을 막는다. 잔고가 `ENTRY_INTENT_TTL_SEC`(180초) 동안 늘지 않으면 미체결로 보고 정리한다. 주문 전 잔고를 못 구하면 주문하지 않는다
  - **원장 확정을 이력 저장보다 먼저** — `log_trade` 가 예외를 내도 포지션을 잃지 않는다
  - **`settings.json` 저장 원자화 + 잠금** — 트레이더·대시보드가 같은 파일을 잠금 없이 `open("w")` 로 덮어쓰고 있었다. 반쯤 쓰인 파일을 읽으면 JSON 파싱 실패 → **기본값(빈 원장)** 이 반환되고, 그 상태로 저장하면 원장이 지워진다. 임시 파일 + `os.replace` 로 원자적으로 교체하고, `set_value` 의 읽기-수정-쓰기를 `fcntl` 파일 잠금으로 직렬화했다(두 프로세스 동시 쓰기 300건 유실 0 — 회귀로 확인)
  - **이미 빠진 28주 회수** — [scripts/adopt_short_term_position.py](scripts/adopt_short_term_position.py) 를 운영 호스트에서 1회 실행한다. 잔고의 해당 종목 전량을 원장에 기록(진입가 = 증권사 평단)하며, 기본은 미리보기이고 `--apply` 로만 쓴다. 트레이더가 실행 중이면 거부하고, 슬롯이 다른 종목을 들고 있으면 `--drop-current` 없이는 거부한다(그 물량은 일반 보유로 나간다). 진입 시각을 09-30 으로 두면 다음 개장 첫 주기에 보유기간 만료로 정상 청산된다
  - 회귀 **17건 추가** ([scripts/_test_entry_intent.py](scripts/_test_entry_intent.py) — 편입·대기·만료·혼합 보유 단가 · **09-30 재현**(체결 후 응답 실패 → 의도 유지 → 다음 주기 28주 편입 → 대기 중 추가 주문 차단) · log_trade 예외에도 원장 유지 · 두 프로세스 동시 쓰기 유실 0)

- [x] **🔴 09-30 원인 확정 — 걸려 있던 지정가를 '전량 체결' 로 가정한 것** (운영 로그로 확정, 직전 수정이 이 경로를 막지 못해 추가 수정).
  - **로그** — `09:05:45 지정가 28주 × 111,065원` → `09:05:48 [체결조회] 체결 확인 실패 — 주문 시점 값으로 근사: 28주` → `09:06:49 잔고에 없음 — 외부 청산으로 보고 원장 정리` → `09:06:49 2주 진입`. 주문 직후 가격이 111,315원까지 올라 **지정가가 체결되지 않고 걸려 있었는데**, 체결 조회가 '체결된 건만'(`CCLD_DVSN=01`)을 보니 아무것도 없었고, `settle_order` 는 그걸 **28주 전량 체결로 가정**해 미체결 잔량 0 → **취소를 건너뛰었다**. 1분 뒤 잔고에 없으니 원장을 지웠고 2주를 다시 샀다. 이후 가격이 111,065원으로 내려와 걸려 있던 28주가 체결되며 원장 밖 물량이 됐다
  - **직전 수정(write-ahead)으로는 못 막는 경로였다** — 근사치를 체결로 믿고 `mark_entry` 하므로 의도가 바로 지워지고, 다음 주기에 원장이 비워진 뒤 똑같이 재진입한다
  - **수정 ①** `get_order_execution` 을 전체 조회(`CCLD_DVSN=00`)로 바꿔 **걸려 있는 주문(체결 0 · 잔량 N)과 없는 주문을 구분**한다. 실 API 확인: 09-30 주문 0004072600 → 체결 28 · 잔량 0, 없는 주문번호 → None
  - **수정 ②** 매수는 체결이 확인되지 않으면 **가정하지 않는다** — 0주 · 잔량 전부로 보고 **잔량을 취소**한 뒤 진입 의도를 남겨, 다음 주기에 잔고로 정산한다. 취소 직전에 체결돼 버렸다면 취소는 실패하고 늘어난 잔고가 원장에 편입된다. 매도는 시장가라 기존(근사) 동작을 유지한다
  - **수정 ③** 진입 후 `LEDGER_CLEAR_GRACE_SEC`(300초) 안에는 '잔고 < 원장' 하향 보정(외부 청산 판정 포함)을 유예한다 — 잔고 반영이 늦을 때 원장을 지워 같은 물량을 두 번 사는 것을 막는 이중 안전장치
  - 회귀 **9건 추가**(`_test_entry_intent` 3-b · 3-c — 실제 09-30 경로 재현: 확인 실패 시 0주 처리 · 걸려 있는 잔량 취소 · 1분 뒤 '외부 청산' 대신 정산 대기 · 취소 직전 체결 시 28주 편입 · 진입 직후 유예). 전체 회귀 통과

- [x] **관찰 항목 1차 점검 (2026-10-09, 운영 로그 · KIS 체결 내역)** — 09-27 에 '지켜보자' 로 남긴 세 항목을 확인했다.
  - **기대값** — 청산 완료 단기 매매 **44거래**(~10-08): 평균 **+0.062%** · σ 3.05% · SE ±0.460 · **t = +0.13** · 95% CI **[-0.84%, +0.96%]** · 승률 55%. 09-27(36거래, t +0.35) 보다 평균이 0 에 더 가까워졌다. 지금 평균이 진짜 값이면 판정에 약 **9,400거래**가 필요하다 — '우위가 거의 없다' 쪽으로 기울고 있으나 규칙대로 분기 단위 · |t| ≥ 2 에서만 판정한다. 추가 8건 중 10-01~10-08 의 4건은 고아 28주 탓에 30만원 안팎으로 돈 기간이지만 수익률(%)은 금액과 무관해 표본으로 유효하다
  - **🔴 갭 stale 판별 — 실재하고 자주 필요하다** — 정상 거래일 **11일 중 3일**(09-28 · 10-01 · 10-07)에 09:00 첫 시도에서 `KODEX 200 등락률 +0.00% · 시가 0` 을 걸러냈고, 세 번 모두 09:01 에 실측 갭으로 재판정됐다. 9/21 의 현상은 일회성이 아니라 **거래일 4일 중 1일꼴**이다. **세 번 모두 방향이 바뀌었다** — 갭 없는 판정은 상승(+0.035 · +0.029 · +0.268)이었으나 실측 갭 반영 후 **KODEX 인버스**로 진입했고 결과는 +2.76% · -2.48% · +1.40% 였다. 수정 전 코드였다면 세 날 모두 상승 쪽에 들어갔을 것이고, 부호를 뒤집어 근사하면 약 **+3.4%p** 차이다(3일 표본 — 우연 가능). 08-12 · 08-26 · 08-31 의 원인 추정('갭 0% 편입')도 이것으로 사실상 확정이다
  - **EGW00215 — 원장 throttle(0.5초) 효과 없음, 기능 피해도 없음** — 배포 후에도 정상 거래일마다 33~62줄(배포 전 41~53줄). 10-06~08 3일간 129줄 = 약 64건이며 **건마다 정확히 2줄**(재시도 1/2 · 2/2) 이고 **세 번째 시도에서 전부 성공**했다 — 잔고를 못 읽어 판정을 건너뛴 주기는 없다. 전부 `TTTC8434R`(잔고 조회), 장중 고르게 분산(개장 직후 집중 아님). 프로세스는 트레이더 1 + 대시보드 1 로 정상. 가장 맞는 설명은 **KIS 원장 한도가 초당 1건 수준**이라 트레이더(60초)와 대시보드(120초)의 잔고 조회가 겹칠 때 0.5초 간격으로는 막힌다는 것이다(아래 후보)
  - **신규 발견 — 휴장일에도 매매 로직이 돈다** — 10-05(개천절 대체공휴일) · 10-09(한글날)에 `실측 갭 미반영 (현재 출처: '없음')` 으로 09:00~09:04 재판정을 5번씩 시도했고, 10-05 에는 잔고 조회(EGW00215 5줄)까지 했다. 트레이더가 평일이면 장이 열린 것으로 보기 때문이다. 이번엔 주문·체결이 없었지만 보유 중인 날이면 거부될 주문을 시도할 수 있다(아래 후보)

- [x] **EGW00215 대응 2차 — 원장 간격 0.5초 → 1초** (10-09 관찰에서 도출). 0.5초 간격 도입 후에도 정상 거래일마다 33~62줄(약 20건)이 그대로였다 — 전부 잔고 조회(`TTTC8434R`), 장중 고르게 분산, 모두 3번째 시도에서 성공. KIS 원장 한도가 초당 1건 수준이라 트레이더(60초)·대시보드(120초)의 조회가 겹칠 때 막힌다고 보고 `_MAX_LEDGER_CALLS_PER_SEC` 를 2 → **1** 로 낮췄다. 사이클당 원장 호출이 몇 건뿐이라 지연은 몇 초 수준이다. **일주일 뒤 `grep -c EGW00215 logs/trader-*.log` 로 효과 확인** — 줄지 않으면 다음은 두 프로세스의 잔고 조회 결과를 파일로 공유하는 것이다(지금은 잔고 캐시가 프로세스별)
- [x] **휴장일 판별 — KIS 국내휴장일조회로 장 시간 판정** (10-09 관찰에서 도출). 트레이더가 평일이면 장이 열린 것으로 봐, 10-05(개천절 대체공휴일) · 10-09(한글날)에 개장 재판정을 5번씩 시도하고 잔고를 조회했다. 보유 중인 날이면 거부될 청산 주문까지 시도할 수 있었다.
  - **`core/market_calendar.py` 신설** — `chk-holiday`(CTCA0903R)가 기준일부터 약 24일치 `opnd_yn`(개장일 여부)을 준다(실측: 10-09 · 10-10 · 10-11 N, 10-12 Y). KIS 가 **1일 1회 호출**을 권장하므로 결과를 `data/market_calendar.json` 에 누적하고 오늘 이미 받았으면 다시 부르지 않는다. 트레이더·대시보드가 이 파일을 공유해 하루 조회는 최대 2회다
  - **모르면 평일 = 개장 (가용성 우선)** — 조회 실패 · 달력 범위 밖 · 모의투자(API 미지원)는 기존 동작 그대로다. 휴장일 판별 때문에 거래일을 놓치는 일은 없어야 한다. 조회 실패 시 30분간 재시도하지 않는다(매 주기 두드리지 않게)
  - **적용 지점** — 요일만 보던 세 곳(`is_market_open` · `is_pre_market` · `open_rejudge_window`)을 `is_open_day` 로 교체. 휴장일엔 장전 준비 · 개장 재판정 · 매매가 모두 열리지 않고 '대기 중' heartbeat 만 남는다
  - **로그 보존도 같은 달력을 쓴다** — 운영일 14일 계산에서 휴장일을 빼고 센다(API 는 부르지 않고 저장분만 읽는다). 이로써 '휴장일도 운영일로 센다' 는 기존 한계가 풀린다. 단 API 가 앞날만 주므로 과거 달력은 **매일 쌓이며 채워진다** — 도입 전 날짜는 평일로 근사한다
  - 회귀 **17건 추가** ([scripts/_test_market_calendar.py](scripts/_test_market_calendar.py) — 주말·휴장일·미등재 평일 · 하루 1회 · 프로세스 간 파일 공유 · 조회 실패 시 개장 간주 + 30분 재시도 억제 · 모의 미호출 · 휴장일 재판정/장전/장중 닫힘 · 로그 보존 휴장일 미산입). `_test_rejudge` · `_test_log_retention` 은 달력을 고정해 실제 파일·API 에 의존하지 않게 했다

- [x] **지정가 부분 체결 시 즉시 재주문 + 진입 마감 시각(09:30)** (08-26 · 09-30 규명에서 도출). `_short_term_enter` 는 부분 체결을 그 수량 그대로 확정했고(08-26: 25주 중 1주, 자금 97% 유휴 · 기여 -3.81%p), 전량 미체결이면 180초 뒤에야 다시 시도했다(09-30).
  - **같은 주기 안에서 다시 주문한다** — 주문 → 체결 조회 → 잔량 취소 → **취소 반영 확인** → 남은 예산으로 재주문, 최대 `ENTRY_MAX_ROUNDS`(3)회. 다음 주기(60초 뒤)에 채우는 안은 버렸다: 가격이 그만큼 더 달아나고, 포지션이 있는 상태의 추가 매수는 진입 의도·`mark_entry`·하향 보정 유예를 전부 다시 설계해야 해 최근 두 번 고친 원장 경로를 또 건드린다. 원장은 지금처럼 **진입 1회 = 의도 1개 = 기록 1회**(수량 합계 · 가중 평균 체결가 · 투입액 합계)
  - **재주문 조건은 '그 주문이 닫혔다' 는 확인** — `미체결 0 ∧ 체결 + 취소 == 주문` 일 때만 닫힘으로 본다(`_fill_from_execution`). KIS 는 잔량을 취소하면 원주문 `rmn_qty` 를 0 으로 만들고 `orgn_odno` 가 원주문을 가리키는 취소 행을 따로 남긴다 — **실제 주문으로 확인**: 08-26 `주문 25 · 체결 1 · 취소 24 · 미체결 0`, 09-30 `28/28/0/0`. `get_order_execution` 이 `주문수량`·`취소수량` 을 함께 돌려준다. 취소 후 재조회 값이 최종이므로 **조회와 취소 사이에 체결된 물량도 원장에 들어간다**(이전에는 원장 밖으로 빠졌다)
  - **확정되지 않으면 재주문하지 않는다** — 체결 조회 실패 · 취소 거부(주문이 살아 있음) · 주문 응답 실패는 전부 멈추고 진입 의도만 남겨 다음 주기 잔고 정산에 맡긴다(기존 경로). 이미 확정된 체결분이 있어도 원장에 직접 쓰지 않는다 — 살아 있을지 모르는 주문의 체결분이 원장 밖으로 빠지는 09-30 유형을 다시 만들지 않기 위해서다
  - **재주문 단가는 호가창 끝(5호가)을 상한으로** (`pick_reorder_price`) — 첫 주문('수량을 덮는 호가')이 안 닿았다는 건 호가가 걷히는 중이라는 뜻이라 같은 방식으로는 또 놓친다. 지정가 매수는 상한이 아니라 걸려 있는 낮은 호가부터 체결되므로 물량이 있으면 추가 비용이 없고, 최악의 경우에도 1호가 대비 4틱이다(5원 단위 11만원대 약 0.02% · 1원 단위 1,100원대 약 0.36%). 호가를 못 구하면 낡은 가격으로 주문하지 않고 멈춘다. **첫 주문은 그대로**라 전량 체결되는 평소 날의 동작은 바뀌지 않는다
  - **전부 무체결로 닫히면 의도를 바로 지운다** — 걸려 있는 주문도 체결분도 없음이 확인됐으므로 180초를 기다리지 않고 다음 주기에 재시도한다. 3회 후에도 목표에 못 미치면 체결분만 확정하고 `⚠️ 목표 N주 중 M주만 체결 — 자금풀 X원 유휴` 를 남긴다. **이 로그가 반복되면** 그때 다음 주기 추가 매수를 검토한다
  - **부수 수정** — 주문 전 잔고(의도의 기준선) 조회를 호가 조회 **앞으로** 옮겼다. 원장 호출 간격이 1초라 호가 조회와 주문 사이에 조회가 끼면 그만큼 호가가 낡는다
  - **진입 마감 `SHORT_TERM_ENTRY_UNTIL` = 09:30** — `short_term_buy_window_open` 이 하한(개장 + 지연)만 봐서, 자동매매를 오후에 켜면 장 전 판정 그대로 14시에도 진입했다. 09:30 인 이유는 진입 시각 검증([_check_open_drift.py](scripts/_check_open_drift.py) ④)이 09:00~09:30 까지만 다뤘기 때문이다. 마감은 `max(09:30, 매수 시작 + 10분)` 이라 지연을 길게 잡아도 창이 통째로 닫히지 않는다. 마감 후에는 시세도 조회하지 않고 하루 1줄만 남긴다. **청산 판정은 마감과 무관하게 종일 돈다**
  - **예외는 사용자 '교체' 하나** — 대시보드에서 직접 고른 종목은 그날에 한해 마감 후에도 진입한다(`late_entry_date`, 날짜가 바뀌면 저절로 풀림). 그 밖에 마감 후 수동으로 진입시키는 방법은 없다
  - **한계** — ① 실주문 경로는 장중에만 확인된다. 배포 후 첫 거래일에 `★ 진입` · `↻ 재주문` · `체결 미확정` 로그를 본다 ② 재주문까지 가면 같은 종목 주문이 여러 건이라 KIS 가 제비용을 주문별로 귀속해 주지 않는다 — 투입액에서 수수료(수백 원)가 빠질 수 있다 ③ 취소 행 구조는 08-26 한 건으로 확인한 것이다. 다르게 오면 등식이 안 맞아 '미확정' 으로 빠지므로 재주문만 안 될 뿐 원장은 안전하다
  - 회귀 **58건 추가** ([scripts/_test_entry_reorder.py](scripts/_test_entry_reorder.py) — 닫힘 판정 · **08-26 재현**(25주 중 1주 → 취소 → 24주 재주문, 투입 98.1%) · **09-30 재현**(0주 → 취소 → 28주) · 조회~취소 사이 체결 · 취소 거부/조회 실패/응답 실패 시 재주문 없음과 다음 주기 편입 · 횟수 상한 · 시장가 1회 · 마감 경계값 · 마감 후 청산 지속 · 교체 예외). 재주문을 1회로 묶거나 닫힘 판정을 '미체결 0' 만으로 느슨하게 하면 실패하는 것까지 확인. 전체 회귀 8종 통과

- [x] **시뮬레이션 표본 고정 — 일봉을 날짜 범위로 이어 받기 + 분봉 캐시 수정주가 점검** ('일봉 캐시 도입' 후보에서 출발, **캐시는 만들지 않았다**). `get_daily_ohlcv` 가 최근 100행만 줘서 표본 시작일이 매일 밀리던 문제. 손대기 전 상태는 후보에 적힌 것보다 나빴다 — 10-10 기준 일봉이 **05-13 부터**만 와서, README 의 재현 명령 `--start 20260310 --end 20260724` 가 오류 없이 **50거래일(+35.51%)** 로 잘려 돌았고 `_check_oos` 의 ETF train 은 **12일**까지 줄어 있었다
  - **AWS 에서 가져올 필요가 없다** — KIS 는 과거 구간을 날짜 범위로 그대로 내준다(실측: 2024-01 까지, 2025년 전체 242행). 한 번에 최근 100행만 오므로 `get_daily_ohlcv_range(code, start, end)` 가 끝에서부터 거슬러 이어 받는다. 03-10 이후 전부가 종목당 2회 조회다. 일봉은 공개 시세라 어느 호스트에서 받아도 같다
  - **캐시하지 않은 이유 — 시세가 수정주가다.** 분배락이 생기면 그 이전 **모든** 날짜의 값이 다시 계산된다(실측 KODEX 200: 04-29 · 07-30 두 번, 03-10 종가 원주가 82,900 → 수정 82,367). 받아 둔 일봉을 묵히면 새로 받은 값과 기준이 어긋난 채 섞이고, 매번 새로 받는 비용은 조회 2회뿐이다. 캐시는 이득 없이 위험만 더한다
  - **표본 시작일은 `DAILY_START` = 2026-03-10 고정** ([scripts/_bar_cache.py](scripts/_bar_cache.py)) — 지금까지의 검증이 전부 이 날부터의 일봉 위에서 이뤄졌다(이평선 warm-up 으로 실제 매매는 04-07 부터). 검증 스크립트 15종이 같은 로더를 쓴다(`_check_open_drift` 를 거치는 10종 + `_check_weights` · `_check_oos` · `_simulate_july` · `_check_reversion` · `_calibrate_norm`). 운영 경로(`get_daily_ohlcv`)는 그대로다
  - **🔴 부수 발견 — 분봉 캐시도 수정주가이고, 다음 분배락에서 조용히 틀어진다.** 분봉 마감가를 일봉과 대조하니 **수정주가와 216/216일 일치**, 원주가와는 069500 39/136일만 일치했다. 즉 분봉 캐시는 '받은 시점의 기준' 으로 굳어 있다. 다음 분배락(지난 두 번이 4월·7월 말) 뒤에는 캐시된 분봉(옛 기준)과 새로 받은 일봉(새 기준)이 어긋나, 시뮬레이터의 갭 신호(`09:00 분봉 ÷ 전일 일봉 종가`, 가중치 0.50)가 **락일 이전 모든 날에서 분배율(0.2~0.4%)만큼 한쪽으로 쏠린다.** 지금은 어긋난 항목이 없다
  - **대응 — 분봉 마감가 == 일봉 종가 등식으로 낡은 항목을 버린다** (`stale_minute_keys`, `_load_cache` 에서 실행). 어긋난 날이 하나라도 있으면 그 종목의 그날 이전 항목을 전부 버리고 다시 받는다(마감 봉이 없어 직접 대조 못 하는 항목 포함). 허용 오차는 max(0.1%, 1.5원) — 수정주가 반올림(1원)은 넘기고 가장 작았던 분배락(0.2%)은 잡는다. 새로 받는 항목에는 받은 날짜를 남겨, 방금 받은 것이 어긋나도 매 실행마다 다시 받지 않게 했다. 실제 캐시에 분배락을 가정해 넣으면 09-01 이전 069500 119건이 정확히 잡히고 인버스는 0건이다
  - **검증 — README 수치가 원 단위까지 재현된다.** `--start 20260310 --end 20260724 --entry 0905` 가 다시 **94거래일** · 첫 거래 04-07 +6.22% · 벤치마크 +29.19% / -33.12% 로 돈다. 현행 코드로는 **+74.22%**(5,226,681원 · 69거래 · Sharpe +2.87 · MDD -16.68%)이고, 08-03 당시의 청산선 σ(20일 단일 창)로 돌리면 **5,168,574원(+72.29%) · 70거래 · 보유만료 64 / 손절 2 / 최고가 4 · Sharpe +2.81 · MDD -18.78%** 로 당시 기록과 전부 일치한다. 즉 +72.29 → +74.22 의 차이는 데이터가 아니라 09-01 의 σ 변경(`96020eb`)이다. 이미 표본 안에 있던 구간(`--start 20260803 --end 20260918`, `_simulate_july`)은 변경 전후 출력이 한 글자도 다르지 않다
  - **한계** — ① 분배락을 건너면 수정주가가 원 단위로 다시 반올림돼 수치가 소수점 아래에서 달라질 수 있다(비율은 같다). 락 사이에서는 완전히 같다 ② 분봉 점검은 **다음 분배락 때 처음 실전에서 돈다** — 그때 `[분봉 캐시] … 버리고 다시 받습니다` 가 한 번 찍히고 다음 실행부터 조용해야 정상이다 ③ `DAILY_START` 를 앞당기면 03-10~04-06 도 매매 구간이 되어 표본이 약 19일 늘지만, 과거 수치와 직접 비교할 수 없게 되고 인버스 3월 분봉을 새로 받아야 한다 — 별도 결정 ④ `_check_oos` 의 ETF 표는 train 12일 → **56일**로 돌아왔는데, test 가 `06-30 이후 전부` 라 지금은 7~10월 66일을 '7월' 이라는 이름으로 찍는다(라벨만 낡음)
  - 회귀 **25건 추가** ([scripts/_test_bar_cache.py](scripts/_test_bar_cache.py) — 250거래일 이어 받기 · 시작일 고정 · 실행일이 지나도 불변 · 100의 배수 · 고장 난 응답에 무한 반복 없음 · 기존 함수 불변 / 분배락 이전만 폐기 · 인버스 불변 · 1원 반올림 허용 · 마감 봉 없는 항목 · 오늘 받은 항목 보존). 이어 받기를 끄거나 허용 오차를 1% 로 늘리면 실패하는 것까지 확인. 전체 회귀 9종 통과

- [x] **운영 로그 점검 스크립트** ([scripts/check_logs.py](scripts/check_logs.py)) — 하루치 단기 매매가 정상으로 돌았는지 한 화면에 요약한다. 로그 · git · 프로세스 정보만 읽고 KIS API 는 부르지 않으므로 트레이더가 떠 있는 AWS 에서 그대로 돌린다. 점검: ① **실행 버전** — 트레이더 프로세스가 디스크의 최신 코드(`core/` · `main.py` · `config.py`)보다 나중에 떴는가(pull 후 재시작 누락 탐지) ② **개장 판정** — 실측 갭이 몇 번째 시도에 반영됐는가, 09:05 까지 실패했는가 ③ **진입** — 09:30 마감 전인가, 목표 수량 = 체결 합계인가, 재주문 · 체결 미확정(다음 주기 잔고 정산으로 편입됐으면 정상) · 목표 미달 ④ **원장** — 원장 밖 편입 · 외부 청산 · 수량 보정 · 취소 실패 ⑤ 청산 사유·수익률 · EGW00215 건수 · 오류. `--days N` 은 최근 개장일 N일을 한 줄씩 요약한다(관찰 항목의 2주 점검용)

- [x] **EGW00215 대응 3차 — 잔고 조회끼리 2초 간격 + 막힐 때 진단 로그** (2차의 '일주일 뒤 확인' 결과에서 도출). 원장 간격 1초는 **효과가 없었다** — 10-12~16 하루 22~41건(1초 도입 전 약 20건), 오류 0(전부 재시도 성공, 2차 재시도 16건).
  - **원인 좁히기 (10-12~16 운영 로그)** — ① 175줄 **전부 `TTTC8434R`(잔고 조회)** 다. 진입 때 주문가능조회 → 주문 → 체결조회 → 취소가 같은 1초 간격으로 연달아 나가도 한 번도 안 막혔으므로 원장 호출 전체의 초당 건수 문제가 아니다 ② 시간대가 **장중에만 고르게**(시간당 20~30건) 퍼져 있고 장전(08시)은 5일간 1건 — 장전엔 대시보드만 2분마다 잔고를 보고, 장중엔 트레이더도 매 주기 본다 ③ 프로세스마다 잔고를 3초 캐시하므로 한 프로세스 안에서는 잔고 조회가 맞붙지 않는다. 남는 설명은 **트레이더와 대시보드의 잔고 조회가 1초 남짓 간격으로 맞물리는 경우**다 — KIS 가 같은 잔고 조회가 연달아 오면 1초보다 넓은 간격을 요구하는 것으로 본다(추정)
  - **수정** — throttle 파일에 잔고 슬롯을 추가해 두 프로세스를 합쳐 **잔고 조회끼리 최소 2초**(`_MIN_BALANCE_INTERVAL`). 다른 원장 TR 은 원장 간격(1초) 그대로라 진입 경로는 느려지지 않는다. 대가는 대시보드가 막 잔고를 본 직후 트레이더의 잔고 조회가 최대 2초 기다리는 것뿐이다. 실 API 로 연속 2회 호출해 두 번째가 2.01초 뒤에 나가는 것을 확인
  - **진단** — 막힐 때마다 로그에 `· 이 호출 트레이더 · 직전 잔고 조회 2.01초 전 (대시보드)` 처럼 **직전 잔고 조회와의 간격·주체**를 덧붙인다(throttle 파일이 마지막 잔고 조회 시각과 `역할:pid` 를 공유). `check_logs` 가 간격 중앙값 · 최소 · 다른 프로세스와 맞물린 비율 · **2초 이상인데도 막힌 건수**를 집계한다
  - **다음 판단 기준 (배포 일주일 뒤)** — 건수가 0 에 가까우면 끝. 남아 있는데 간격이 대부분 2초 근처면 간격을 늘린다. 간격이 넓은데도(예: 5초 이상) 막히거나 같은 프로세스끼리 막히면 '맞물림' 가설이 틀린 것이다 — 그때는 대시보드가 트레이더의 잔고 결과를 파일로 받아 쓰게 해 잔고 호출 자체를 줄인다
  - 회귀 **16건 추가** ([scripts/_test_throttle.py](scripts/_test_throttle.py) 5 · 6 — 잔고끼리 2초 · 잔고 뒤 다른 원장 TR 은 1초 · 사이에 다른 호출이 끼어도 잔고끼리 2초 · 이전 2칸 형식 파일 호환 · 진단 간격·주체 · 같은 프로세스 표시 · 한도 초과 로그에 진단이 붙고 `재시도 1/` 집계는 그대로)

- [x] **운영 서버 평일 장중 가동 + 부팅 알림** ([deploy/README.md](deploy/README.md)) — AWS 무료 플랜 종료 대응. 상시 가동(t3.micro + Elastic IP, 월 약 $14) 대신 **평일 08:20 ~ 15:40 KST 만 켠다**(EventBridge Scheduler, 월 약 $3.5). 2024-02 부터 public IPv4 는 시간당 과금이고 **Elastic IP 는 꺼져 있어도 과금**되므로 고정 IP 를 두지 않는다. 대신 부팅마다 바뀌는 주소를 텔레그램으로 받는다
  - **자동 기동** — [deploy/stock-trade.service](deploy/stock-trade.service)(systemd). `start.sh` 가 nohup 으로 띄우고 끝나는 구조라 `oneshot` + `RemainAfterExit` 로 감쌌다. EC2 Stop 은 OS 정상 종료라 `ExecStop` 의 `stop.sh` 가 돈다. `TZ=Asia/Seoul` 을 유닛에도 고정(코드 전체가 `datetime.now()` = KST 가정, EC2 기본은 UTC). 08:20 기동이면 장전 준비 시각(08:30) 전이라 트레이더는 기존 `prep_date` 로직대로 08:30 에 새 데이터로 준비한다 — 상시 가동과 동작이 같다
  - **부팅 알림** ([scripts/boot_notify.py](scripts/boot_notify.py), `ExecStartPost`) — 대시보드 `/_stcore/health` 가 `ok` 를 줄 때까지(최대 120초) 기다린 뒤 IMDSv2 로 공인 IP 를 읽어 `🟢 트레이더 기동 · http://<IP>:8501` 을 보낸다. 응답이 없으면 `🔴 기동 실패`. 08:25 까지 알림이 없으면 기동 실패라는 heartbeat 를 겸한다. 어떤 실패에도 0 으로 끝나 알림 문제가 트레이더를 내리지 않는다(유닛도 `-` 접두)
  - **휴장일 자동 종료** — 스케줄러는 평일 cron 뿐이라 공휴일을 모른다. `market_calendar.is_open_day` 로 판별해 휴장일이면 알림에 예고를 붙이고 **5분 뒤** `shutdown -h`(EC2 기본 설정에서 Stop). 조회 실패 시 개장일로 간주하므로 거래일을 놓치지 않는다. **끄지 않는 경우**: 가동 10분 초과(수동 `systemctl restart`) · 저장소 루트 `.stay_up` 존재(휴일 점검용) · 가동 시간 미상 — 모르면 끄지 않는다. 5분 안에 `sudo shutdown -c` 로 취소 가능
  - **검증** — 회귀 **26건** ([scripts/_test_boot_notify.py](scripts/_test_boot_notify.py) — 종료 차단 사유 4종 · 경계값 · 개장일/휴장일 메시지 · 기동 실패 · main 배선(휴장일+부팅 직후에만 종료, dry-run 무전송·무종료, 예약 실패 시 경고 알림) · 텔레그램 토큰 누락 · 네트워크 오류 · 401 재시도 후 0 종료 · IMDS 미응답). 가동 시간 경계(`>` → `>=`) · `.stay_up` 무시 · 개장일 무시로 바꾸면 각각 실패하는 것까지 확인. 로컬 dry-run 실측: EC2 밖(일요일) → `IP 조회 실패 · 휴장일 — 자동 종료 안 함 (가동 시간 확인 불가)` · exit 0. 전체 회귀 10종 통과
  - **한계** — ① 서버 설정은 같은 날 적용·실검증했다(아래 '다음 작업 후보' 의 운영 서버 1회 설정). 텔레그램 토큰만 남았다 ② 대시보드는 인증이 없다 — Security Group 의 8501 을 내 IP 로 제한하거나 Tailscale 로 포트를 닫는 것을 권장(deploy/README.md §4) ③ 배포는 이제 `git pull && sudo systemctl restart stock-trade` 다. `./stop.sh && ./start.sh` 를 섞으면 systemd 밖 프로세스가 생긴다

- [x] **🔴 개장 갭 청산이 그날 진입을 막던 결함 수정 — 재진입 차단은 '그날 산 포지션' 만** (2026-10-19, 운영 중 발견).
  - **현장** — 10-16 상승 판정으로 산 TIGER 200 35주가 10-19 개장 갭(-3.14%)으로 09:00:18 첫 주기에 `최고가 91,375원 대비 -5.55% (기준 -5.41% · σ 2.71%)` 로 청산됐다(-90,557원). 그날 판정은 📉 하락(-0.816)이었는데 `손실성 청산 — 오늘은 재진입하지 않음` 이 찍히고 09:30 진입 마감까지 `[TIGER 200(102110)] 재진입 차단` 만 반복됐다. TIGER 200 을 다시 사려던 게 아니라, 차단 경로는 슬롯을 오늘 후보로 바꾸지 않아 옛 종목명이 남은 것이다
  - **원인** — `should_sell` 은 손절 > 최고가 > 마감 > 보유기간 순으로 판정한다. 1일 보유라 전일 포지션은 개장 첫 주기에 **보유기간 만료가 항상 참**인데, 갭이 청산선을 넘으면 최고가가 먼저 잡혀 '손실성' 으로 분류되고 `REENTRY_ALLOWED_KINDS` 가 사유만 보고 차단했다. 매도 가격은 어느 사유든 같은 시장가라 손익은 같고 **그날 진입만 사라진다**. 10-19 는 청산선 0.14%p 차이가 진입 여부를 갈랐다
  - **수정** — `short_term.blocks_reentry(decision, slot, now)`: 손실성 사유이면서 **진입일이 오늘**일 때만 차단한다. 차단 근거가 '오늘 판단이 틀렸다' 인데 전일 포지션은 어제 판단의 결과이고 오늘 방향은 아직 시험받지 않았기 때문이다. 진입일 미상(구버전·외부 편입 슬롯)이면 예전처럼 차단한다. `_short_term_exit` 는 차단하지 않으면 보유기간 만료와 같은 경로로 오늘 후보로 갈아타 재진입한다. 대시보드 안내 문구·`settings` 주석도 맞췄다
  - **검증** ([scripts/_compare_reentry_block.py](scripts/_compare_reentry_block.py) — 두 규칙을 같은 `_simulate_recent.run` 루프에 넣고 차단 판정 함수만 바꾼다. 04-07~10-19 130거래일, 시드 300만)
    - 자금 곡선: 09:05 진입 **+85.62% → +103.12%**(Sharpe 2.20 → 2.46, MDD -20.10% → -20.09%) · 09:00 진입 +60.62% → +75.60%. 앞/뒤 절반 모두 B 가 우위(+12.47%p · +1.56%p)
    - 규칙이 갈린 날은 **5일**(05-11 · 05-29 · 06-12 · 07-02 · 10-15)뿐이고 재진입 5건 **전승**(평균 +1.85%, 표준오차 0.44%p). 위 수익률 격차의 대부분이 이 5건의 복리라 **과대평가로 본다**
    - **더 정직한 근거는 청산선 여유별 비교**다. 시뮬레이션의 최고가는 1분봉 종가라 실제 체결 고가보다 낮아 이런 날을 과소 계상한다(10-19 시뮬 KODEX 200 은 -5.32% · 일봉 고가로도 -5.39% 로 청산선 미달 → 보유만료 처리). 그래서 전일 포지션의 개장 청산을 청산선까지의 거리로 묶어 그날 새 포지션 손익을 봤다: 차단권(≥0) 5건 +1.85% · **경계(-1~0%p) 5건 -0.70%**(10-19 가 -3.22% 로 포함, 종가 평가) · 나머지 113건 +0.51%. 갭이 어제 포지션을 친 날(차단권+경계 10건)의 평균 **+0.58% 는 평범한 날(+0.51%)과 다르지 않다** — 옛 규칙의 전제('그런 날은 오늘 판단도 틀린다')를 지지하는 근거가 없다. 기대 개선은 '평균적인 거래일 하나를 버리지 않는 것' 정도이고, 표본 10건이라 통계적으로 유의하지 않다
    - **10-19 자체는 수정했어도 손실이었다** — 09:05 KODEX 인버스 1,241원 → 종가 1,201원(-3.2%, 지수 장중 +4.4% 반등). 차단이 이날은 우연히 손실을 피했다. 수정의 근거는 그날 결과가 아니라 청산선에 몇 틱 걸치느냐로 진입이 갈리는 비결정성을 없애는 것이다
    - 회귀 **20건** ([scripts/_test_reentry_block.py](scripts/_test_reentry_block.py) — 사유 × 진입일 · 진입일 미상 fallback · 10-19 재현(최고가가 보유만료보다 먼저 잡혀도 미차단) · 트레이더 사이클(전일분 청산 → 인버스로 갈아타기 → 다음 주기 진입 / 오늘분 청산 → 차단 유지)). trader 를 옛 조건으로 되돌리면 3건 실패하는 것 확인. `_compare_carry_mode` 의 `run()` 동치 검증 일치 · 게이트 `run_tests` 12종 통과

- [x] **단기 매매 재평가 (2026-11-22, 사용자 문제 제기) → 변동성 타깃 사이징 도입** — "시장이 불안정해 아침 방향 판정이 틀리면 손해가 크다" · "방향이 맞아도 이미 오르거나 내린 뒤라 수익이 작다" 두 관찰을 KIS 실체결(08-03~11-20 · 148건 → 65거래)과 분봉(04-07~11-19 · 153거래일)으로 검증했다.
  - **실계좌** — 65거래 · 승률 51% · 평균 이익 +2.95% / 평균 손실 -2.97% · 거래당 평균 +0.036%(t=+0.08). **손실이 이익보다 큰 비대칭 구조가 아니다** — 같은 크기로 이기고 진다. 10~11월은 거래당 σ 가 3.24% → **4.57%** 로 커지고 승률이 42% 로 떨어졌다. 같은 기간 KODEX 200 은 -25%(111,000 → 78,600, 11-09 저점)
  - **🔴 10~11월에 방향 신호가 예측력을 잃었다** — 판정 방향 적중(09:05 → 익일 09:00 지수 방향) 04~07 62% · 08~09 62% · **10~11 38%**(13/34, 95% CI 24~55%). 네 신호 모두 상관이 음수로 돌았다(갭 -0.03 · 전일역행 -0.11 · 이평 -0.22 · 3일 -0.05). 다만 n=34 라 '반대로 작동한다' 고까지는 말할 수 없다(상관 SE ±0.17)
  - **"이미 움직인 뒤" 는 사실이지만, 그날을 피하면 손해다** — 진입 전(전일 종가 → 09:05) 판정 방향으로 평균 **+2.08%** 가 이미 지나가고, 맞은 날 총 이동의 **37%** 를 놓친다. 그런데 갭 크기별 후속 수익은 **|갭| ≥ 1σ 가 +1.56% · 적중 75%(28일)로 가장 좋고**, 0.25~0.5σ 가 -0.91% · 42%(33일)로 가장 나쁘다. 큰 갭 날을 쉬는 규칙(0.5σ · 1σ)은 **세 구간 모두 현행보다 나빴다**. 갭을 전날 미리 알 방법도 없다(갭 제외 3신호와 갭의 상관 -0.11)
  - **기각한 대안** (세 구간 모두에서 일관돼야 채택): 큰 갭 날 쉬기 ❌ · 갭 신호 제외 ❌(08~11월 -29% · -25%) · 중립 밴드 ❌(0.10 · 0.15 는 악화, 0.20 만 개선 — 비단조, 노이즈) · 최근 N일 적중률 낮으면 일시정지 ❌(N=10/15/20 · 40/50% 전부 개선 없음 — 국면 전환을 늦게 감지) · 갭 역행 매매(10~11월만 +20%, 04~07 -57% — 국면에 따라 뒤집힘)
  - **채택 — 변동성 타깃 사이징** (`config.SHORT_TERM_VOL_TARGET_PCT`=**3.0%**). 진입 예산 = 자금 풀 × **min(1, 타깃 ÷ max(20일 σ, 5일 σ))**. 거칠수록 덜 사서 틀린 날의 손실 크기를 맞춘다. σ 를 **max** 로 잡는 건 20일 σ 가 늦게 따라와서다(10월 초 20일 σ 2.0% · 실제 갭 -5.8% · -9.1%) — 청산선용 `realized_vol_adaptive`(min)와 방향이 반대인데 둘 다 '안전한 쪽' 이다. `_simulate_recent`(구현체 청산 · 09:05 진입 · 04-07~11-20):

    | 사이징 | 04~07 | 08~09 | 10~11 | 전체 수익 · MDD · Sharpe | 평균 투입 |
    | ------ | ----- | ----- | ----- | ------------------------ | --------- |
    | 현행 100% | +98.6% | +26.0% | -5.9% | +116.7% · -20.1% · 2.29 | 100% |
    | **σ 타깃 3.0%** | +69.6% | +26.3% | -5.0% | **+92.3% · -14.5% · 2.54** | 75% |
    | σ 타깃 2.5% | +59.6% | +23.1% | -5.3% | +77.4% · -13.7% · 2.55 | 65% |
    | 고정 75% (대조군) | +72.2% | +17.8% | -5.3% | +85.9% · -17.2% · 2.17 | 75% |

    - Sharpe 는 세 구간 모두 현행 이상(3.59/3.30 · 6.47/4.34 · -0.07/-0.08). **같은 평균 투입의 고정 비율보다 전체 수익 · MDD · Sharpe 가 모두 낫다** — 차이는 '얼마나' 가 아니라 '언제 줄이느냐' 에서 나온다. 타깃 2.0 ~ 4.0 전 구간에서 같은 방향이라 특정 값에만 맞춘 결과가 아니다
    - **한계** — ① 이 규칙을 고른 데이터와 같은 데이터로 검증했으므로 엄밀한 표본 외 검증이 아니다 ② **10~11월만 보면 고정 87% 와 거의 같다**(-5.0% vs -5.3%). 그 국면에서 손실이 줄어든 건 대부분 '덜 사서' 이고, **신호 예측력 소실은 사이징으로 풀리지 않는다** — 기대값은 여전히 '판정 보류'(아래 표본 축적 항목) ③ 수익 상단도 함께 깎인다(+116.7% → +92.3%)
    - **수치 정정 기록** — 분석 단계 스크립트는 5일 σ 를 평균을 빼지 않은 RMS 로 계산해 Sharpe 2.90 · MDD -13.2% 로 과대 추정했다. 운영 함수(`realized_vol` = pstdev)로 다시 돌린 위 표가 정답이고, 결론(세 구간 일관 · 동일 투입 대조군 우위)은 유지됐다
  - **구현** — `market_direction.realized_vol_upper`(max(20일, 5일)) → `judge_direction` 결과 `size_vol` → 후보 `사이징변동성(%)` → 슬롯 `size_vol`(`target_to_settings`) → `short_term.entry_size_ratio(slot, 타깃)` → `trader._short_term_enter` 가 `예산 = 풀 × 비율`. **부분 체결 재주문도 이 예산 안에서만** 다시 산다(사이징으로 남긴 몫을 끌어다 쓰지 않음). 남긴 몫은 풀에 그대로 있고 정산은 투입액 기준이라 손익에 섞이지 않는다. **σ 를 모르면 전액**(이전 동작) — 배포 직전 저장 슬롯·구버전 판정 대비. `settings.json::short_term_vol_target_pct`(0 = 끔) + 사이드바 '변동성 타깃 (%)', 대시보드 '다음 진입 예산' caption 에 비율 표시, 진입 로그에 `예산 = 자금풀 × 투입 N% (타깃 ÷ σ)`
  - **시뮬레이터** — `_simulate_recent` CLI 기본값이 운영값(3.0)을 따르고 `--vol-target 0` 이면 이전 결과를 그대로 재현한다(08-03~11-20 +17.47% 일치 확인). `run()` 함수 기본값은 **0(끔)** 으로 두었다 — 청산선·보유 방식·재진입 비교 스크립트들이 전액 진입 전제로 README 에 수치를 남겼고 `_compare_carry_mode` 가 자기 루프와 `run()` 의 동치를 검산하기 때문이다
  - 회귀 **41건** ([scripts/_test_vol_sizing.py](scripts/_test_vol_sizing.py) — σ max/min 방향 · 판정 결과 · 후보→슬롯 전달 · 비율 경계(상한 1 · 끔 · σ 없음/음수/문자열) · 설정 파싱(0 허용) · 진입 주문 15주/30주 · 부분 체결 재주문이 남은 예산만 사용 · 풀 미변경). 비율 미적용 · 재주문 풀 전액 · max→min · 판정 키 누락 · 슬롯 전달 누락 · 1 상한 제거 · σ 없음 시 0, **7종 변이를 넣으면 전부 실패**(바이트코드 캐시를 끄고 확인 — 크기가 같은 변이는 `.pyc` 가 재사용돼 거짓 결과가 나온다). 게이트 더미 자격 증명으로 회귀 13종 전부 통과 · Python 3.11 compile 통과 · 대시보드 AppTest 렌더 · 사이드바 입력 저장 확인
  - 재현: `python -m scripts._simulate_recent --start 20260407 --end 20261120 --entry 0905 [--vol-target 0]`
- [x] **🔴 단기 매매 장기 검증 → 운영 종료 (2026-11-22, 사용자 요청 '알고리즘 전체 재검토')** — 위 재평가가 2026 데이터 안에서 사이징을 고친 것이라면, 이번에는 **"매일 방향을 맞혀 복리로 불린다" 는 전제 자체**를 18년 일봉으로 검증했다. 결론: **우위가 없고 비용이 확실한 손실을 만든다.** 운영 서버를 종료했다.
  - **데이터** — `get_daily_ohlcv_range` 는 **2008-01-02 까지** 일봉을 준다(KODEX 200 4,657일 · 인버스 2009-09~ · 대형주 33종 · 대안 자산 ETF). 지금까지 모든 검증은 2026-03 이후 한 국면(일간 σ 4%)이었고 가중치·정규화 배수도 그 표본으로 정했으므로, **2026 이전은 깨끗한 표본 외**다
  - **방향 매매 18년** ([_check_direction_long.py](scripts/_check_direction_long.py) — 운영 판정식을 일봉으로 재현, 시가 진입 → 익일 시가, 수수료 0.03% + 1호가): 2008-02~2025 **4,418거래 · 거래당 -0.062% · t=-3.14 · 적중 46% · 연 -16.1%**. 비용 전에도 +0.015%(t=+0.76)로 0과 구별되지 않는다. 2009~2025 만 보면 4,192거래 · -0.055% · t=-3.09. 연도별로 2009~2025 17개 연도 중 **13개 연도 손실**, 2026 만 +139.5%. 재현이 전략에 불리하게 치우치지 않았다 — 2026-04-07~07-24 일봉 재현 +66.8% 로 분봉 시뮬(+47.34%)보다 낙관적이다
  - **"시가에 이미 움직임이 끝나 있다" 는 구조적 사실** — KODEX 200 2009~2025 누적 **오버나이트(종가→시가) +1160% · 장중(시가→종가) -56%**. 하루 분산의 35~47% 가 개장 갭이고, corr(갭, 시가 이후 수익) ≈ 0(-0.08~+0.05). 오버나이트만 보유는 비용 0 이면 t=+4.22 지만 왕복 0.03% 만 넣어도 Sharpe 0.50 으로 매수보유와 같다
  - **비용** — ETF 거래당 0.077%(인버스는 1,300원대라 1호가가 0.08%) → 매일 회전 시 복리로 연 **-17.4%**. 이것이 우위(+0.015%)의 약 5배다
  - **개별 종목** ([_check_stocks_long.py](scripts/_check_stocks_long.py)) — 같은 판정을 대형주 33종에 롱 온리: 비용 전 +0.031% → **비용 후 -0.332%**(거래세 0.20% 포함 왕복 약 0.36%). 비용 후 양수 종목 **0/33**. 2009~2017 상위 5종의 2018~2026 표본 외도 -0.251%(t=-6.81). 33종 중 26종이 지수와 같이 장중 누적 음수 · 오버나이트 양수. 현재 대형주 목록이라 생존 편향(낙관 쪽)이 있다
  - **실계좌** ([_check_live_pnl.py](scripts/_check_live_pnl.py), 08-03~11-19, 09:00~09:31 진입분만 FIFO 페어링) — 72거래 · 실현 **-103,477원** · 거래당 -0.092%(σ 3.66%, t=-0.21) · MDD -22.0%. 기하평균 -0.158% 가 `μ − σ²/2` 근사(-0.159%)와 일치한다 — 우위가 0 근처면 남는 건 변동성 손실과 비용뿐이다. (위 재평가의 65거래 +0.036% 와는 페어링 기준 차이, 둘 다 t≈0)
  - **복리 대안** ([_check_alloc_long.py](scripts/_check_alloc_long.py), 2012-03~2026-11, 월 리밸런싱, 회전율×0.1%, 세금 미반영):

    | 전략 | CAGR | Sharpe | MDD | 2012-18 / 2019-26 |
    | ---- | ---- | ------ | --- | ----------------- |
    | 역변동성 4자산 + 200일선 | +6.5% | **1.33** | **-9.1%** | +4.7% / +8.2% |
    | 정적 4자산 (K200 30 · 나스닥100 30 · 금 20 · 국채10년 20) | +10.3% | 0.91 | -25.9% | +4.7% / +15.4% |
    | 듀얼 모멘텀 (K200 · 나스닥 → 국채, 126~252일) | +16~20% | 0.76~0.91 | -42~-49% | +8~11% / +24~28% |
    | 코스피200 매수보유 | +9.4% | 0.50 | -48.5% | +1.3% / +17.0% |
    | 코스피200 + 60·120·200일선 필터 | +5~8% | 0.39~0.54 | -41~-49% | 개선 없음 |

    나스닥·금이 이 구간의 결과적 승자라 자산 선정에 사후 편향이 있다(한 자산에 몰아주는 듀얼 모멘텀이 가장 취약 — 비권장). 코스피 단독 추세 필터는 효과가 없다
  - **운영 종료** — EventBridge 스케줄 `stock-trade-start`/`stop` 삭제 · EC2 `i-07063559d4c6bb3b2` **terminate**(EBS 함께 삭제, 스냅샷·Elastic IP 없음). 서버의 `.env` · 운영 `settings.json` · 로그는 사라졌고 체결 내역은 KIS 에서 계속 조회된다. 11-20 진입한 KODEX 인버스 2,010주는 사용자가 증권 앱으로 직접 정리. SNS topic · IAM 역할 · 보안 그룹은 비용이 없어 남겨 두었다. 위 변동성 타깃 사이징(`4cb06af`)은 코드에 남아 있으나 운영되지 않는다
  - 일봉은 `data/.long_history/` 에 캐시한다(수정주가라 받은 날 기준 한 벌로만 쓴다, `--refresh` 로 재수집). 위 수치는 끝 날짜 2026-11-20 기준
  - 재현: `python -m scripts._check_direction_long` · `_check_stocks_long` · `_check_alloc_long` · `_check_live_pnl [시작] [끝]`
- [x] **월 리밸런싱 모듈 v1 구현 — 설계 §12 의 1~3단계 (2026-11-22)** — [docs/rebalance-design.md](docs/rebalance-design.md) 대로 `core/rebalance/`(universe · strategy · planner · ledger · executor) + CLI [scripts/rebalance.py](scripts/rebalance.py)(`init` · `status` · `plan` · `execute`). 로컬 Mac 에서 월 1회 수동 실행하며 상시 서버는 없다
  - **결정 (D1~D4, 전부 권장안)** — 기본 전략 **A 역변동성 + 200일선**(`config.REBALANCE_STRATEGY`, B 정적 30/30/20/20 도 같은 인터페이스) · 자금 **300만** · **일반 위탁 계좌**(현 `ACCOUNT_NO`) · 실행 **첫 거래일 장중**(설계 D4 — 늦어져도 그 달 안이면 된다는 지연 민감도 근거는 `0f84d9c`). 주문 창 09:05~15:10 밖은 거부하고, 첫 거래일이 아니거나 09:30~10:30 밖이면 안내만 한다
  - **V1 실호출 확인** (`search-stock-info` CTPF1002R) — 5종 모두 상장 중 · 거래정지 아님. **148070 은 KOSEF → `KIWOOM 국고채10년`** 으로 브랜드가 바뀌었다. 신호 · 주문 종목은 `signal_code` / `trade_code` 로 분리했지만 v1 은 같다(V4 저가 대체 ETF 검증 전)
  - **백테스트와 같은 코드** — `_check_alloc_long` 이 `core/rebalance/strategy.py` 를 import 하도록 리팩터링. 출력 전체가 리팩터링 전과 `diff` 없이 같고, 월말 비중 167회가 원문 식과 **`==` 로 일치**한다. 백테스트 warm-up(200일선 판정 전)은 백테스트 쪽에서만 처리하고, 실거래는 종가 201개 미만이면 `InsufficientData` 로 **실행을 거부**한다(현금 전량으로 바꾸지 않음). 장중 봉(종가 = 현재가)은 버리고 다섯 자산 공통 거래일만 쓴다
  - **주문 계획** (순수 함수) — 매수1호가 평가 · 매도1호가 floor · 탐욕 보정(부족분이 양수인 종목만) · 수수료 여유 0.05% · 최소 주문액 5만 생략 · 매도 먼저. 설계 §6.3 표(300만 · 전략 B)를 **12/6/30/5주 · 잔여 12,310원 · 오차 3.9%p** 로 재현. 오차는 잔여 현금을 목표 0 의 자리로 센 Σ\|실제 − 목표\| 다(§6.3 표의 'floor 만 8.1%p' 는 잔여 현금을 빼고 센 값이라 같은 정의로는 16.2%p). 호가 없음 · 역전 · 직전 종가 ±5% 이탈 종목은 수량 고정 + 경고, 그 몫은 다른 종목으로 몰지 않고 현금으로 남긴다
  - **실행 안전장치** — 지정가(매도는 매수호가, 매수는 매도호가, 누적 잔량이 수량을 덮는 호가) · `kis_api.sell_limit_order` 추가 · 주문마다 **체결 + 취소 == 주문 ∧ 미체결 0** 일 때만 확정, 아니면 잔량 취소 → 취소 반영 확인 → 새 호가로 재주문(최대 3회) · **확인 못 한 체결은 가정하지 않고 intent(주문번호 포함)를 남긴 채 멈춤**(09-30 재현) · 주문 직전 intent write-ahead, 체결 반영과 같은 쓰기에서 해제 · `KisApiError` 시 intent 유지 · 원장 원자적 저장 · `fcntl` 잠금 · 매도 체결 후 **실제 매도 대금으로 매수 재계산**(매도 금지) · 주문 직전 가격 ±5% · 주문가능현금 · 최대매수수량 재확인 · 실행 전후 계좌 대조(불일치 시 중단 · 자동 보정 없음) · 같은 달 완료 후 재실행 거부(미완료는 허용) · init 시 계좌에 유니버스 종목이 있으면 거부
  - **실계좌 dry-run (주문 없음, 임시 원장)** — `init` 이 **계좌 주문가능현금 1,054,492원 < 300만** 으로 거부됐다(KODEX 인버스 정리 전). 계획 검토용 임시 원장으로 `plan` 을 돌리면 11-20 종가 기준 **K · N · G 모두 200일선 아래**(KODEX 200 76,210 / 101,594 · 나스닥100 155,220 / 177,785 · 금 19,815 / 25,123) → **국채10년 58.1% + 단기채권 41.9%** = 16주 + 11주, 잔여 2,030원, 오차 0.7%p. 실시간 조회 경로와 장기 캐시 일봉이 같은 종가 · 같은 비중(소수 6자리)을 낸다
  - 회귀 **101건** ([scripts/_test_rebalance.py](scripts/_test_rebalance.py) — strategy · 백테스트 동일성 · planner(무작위 1,000건 현금 초과 없음 포함) · ledger · executor 가짜 브로커(전량 · 부분 체결 재주문 · 3회 포기 · 미확인 체결 · 취소 행 미반영 · 늦은 체결 주문번호 정산 · 살아 있는 이전 주문 거부 · 매도 대금 재계산 · 주문가능금액 축소 · `KisApiError` · 실행 후 대조) · 가드). **변이 22종을 넣으면 전부 실패**(바이트코드 캐시 끔). 처음 돌렸을 때 4종이 살아남아(넓은 스프레드 floor · 취소 행 등식 · 주문 직전 ±5% · 주문가능금액) 그 경로를 직접 겨냥하는 테스트를 추가했다. 기존 게이트 회귀 14종 통과 · Python 3.11 compile 통과
  - 재현: `python -m scripts.rebalance [--ledger PATH] status|plan` · `PYTHONDONTWRITEBYTECODE=1 python -m scripts._test_rebalance`
- [x] **리밸런싱 슬리브 입금(`deposit`) · 시간가중 수익률 (2026-11-22, 사용자 요청)** — 여유 자금을 다음 리밸런싱에 더해 넣기 위한 기능. 계좌에 돈을 넣는 것만으로는 슬리브가 쓰지 않는다(`execute` 는 `min(슬리브 현금, 주문가능현금)` 까지만 산다) — 원장에 기록해야 한다
  - **근거** — 같은 총액을 12개월에 나눠 넣는 적립식은 A 전략에서 이득이 없었다(2012~2026 시작 월 164개: 일시 투자 승률 80% · 평균 +2.1%p, 적립식 최선 +3.4%p, 일시 투자 최저 평가 -6.5%). 200일선 필터와 낮은 σ(연 약 5%)가 이미 폭락을 막고, 대기 자금은 단기채(연 2.05%)만 번다. 대신 **생기는 돈을 생기는 대로 넣는 것**은 이점이 있다 — 목표 금액이 `(평가액 + 입금) × 비중` 으로 커져 과대 자산을 덜 판다(일반 계좌 매매차익 15.4% 과세 이연 · 회전 비용 절감). 예: 정적 전략에서 나스닥 +15% · 코스피 -5% 후 입금 없이는 나스닥 1주 매도, 50만 입금 시 매도 0건. 크게 쏠리면 입금으로 못 덮는 만큼은 여전히 판다
  - **`deposit --amount`** — 슬리브 현금 증가 + `deposits` 이력(날짜 · 금액 · **입금 직전 평가액**). 주문은 내지 않는다(투자는 다음 `execute`). 거부: 계좌 · 원장 불일치 · 미정산 intent · 보유 종목 평가 단가 없음 · **입금 후 슬리브 현금 > 계좌 주문가능현금** · 0 이하. `execute` 와 같은 잠금. 같은 달 실행이 이미 완료됐으면 기록은 하고 '다음 달 투자' 로 안내한다
  - **성과 표시** — `status` 가 총 투입(시작 + Σ입금) · 평가손익(원) · **시간가중 수익률**을 보인다. 입금이 섞이면 '평가액 ÷ 시작 자금' 은 입금액을 수익으로 센다. 입금 직전 평가액으로 구간을 나눠 곱한다(300만 → +10% → 50만 입금 → +10% 이면 TWR 21% · 단순 19.4%). 평가 단가는 `planner.mark_price`(매수1호가 → 직전 종가)로 계획의 평가액 E 와 같다. 구버전 원장(`deposits` 키 없음)도 그대로 읽는다
  - 회귀 **+24건 → 125건** · 변이 **+7종 → 29종 전부 검출**(입금 현금 미반영 · TWR 구간 기준 · 평가 단가 매도호가 · 거부 조건 4종 각각 제거) · 게이트 14종 · Python 3.11 compile 통과. 실데이터 임시 원장에서 주문가능현금 초과 입금 거부 · 정상 입금 기록 · `status` 표시 확인
  - 사용: 월초에 `deposit --amount 500000` → `plan` → `execute`. 출금(감액)은 아직 없다
- [x] **리밸런싱 ETF 분배금 재투자 기록(`dividend`) (2026-11-22, 사용자 요청 — 선택지 ③ '다음 월 리밸런싱 때 함께 재투자')** — 분배금은 계좌 현금으로 들어오고 슬리브 원장은 몰라서, 기록하지 않으면 재투자되지 않고 오류도 나지 않는다(조용한 복리 누수)
  - **근거 (원주가 vs 수정주가, 2023-11-20~2026-11-20)** — 분배금 효과 연 국고채10년 **3.36%**(원주가 -1.2% · 수정주가 +9.1%) · KODEX 200 1.80% · 단기채권 1.14% · 나스닥100 0.60% · 금 0.17%. 지금 비중(국채 58 · 단기채 42)이면 연 약 2.4%(세후 약 2.1%)가 분배금이다. 백테스트는 수정주가라 세전 즉시 재투자를 가정한다. 재투자를 한 달 미루는 비용은 실행일 지연 민감도(`0f84d9c`)상 무시할 수준이고, 혼자서는 1주도 못 사는 몇만 원을 리밸런싱 현금과 합쳐 넣는다. 즉시 재투자(②)는 수고 대비 과하고, TR ETF 교체(④)는 추적 검증 · 최근 세제 변경 확인 전이라 보류
  - **`dividend --amount <세후 실수령액> [--code]`** — 슬리브 현금 증가 + `dividends` 이력. `deposit` 과 달리 **총 투입액에 넣지 않아** 평가손익 · 시간가중 수익률에 수익으로 잡힌다(구간을 나누지 않음 — 분배락으로 깎인 평가액을 되돌리는 것). 거부: 0 이하 · 유니버스 밖 종목 · 기록 후 슬리브 현금 > 계좌 주문가능현금 · **같은 종목 · 같은 금액이 60일 안에 이미 기록됨**(중복 입력 의심, `--allow-duplicate` 로 통과 — 다음 분기 같은 금액은 61일 이상이라 막히지 않는다). 계좌 대조 · 평가 단가는 보지 않는다(평가액을 경계로 쓰지 않으므로)
  - **누락 안내** — `plan` · `execute`(확인 프롬프트 전)가 '지난 실행일(없으면 원장 생성일) 이후 기록된 분배금 N건' 과 확인 · 기록 방법을 띄운다. `status` 는 평가손익에 포함된 분배금 누적액과 최근 3건을 보인다
  - 회귀 **+22건 → 147건** · 변이 **+6종 → 35종 전부 검출**(현금 미반영 · 총 투입 포함 · 중복 검사/기간 · 주문가능현금 검사 · 안내 기준일). 기존 입금 변이 2종은 같은 줄이 분배금 쪽에도 생겨 패턴을 고유하게 고친 뒤 재확인. 게이트 14종 · Python 3.11 compile 통과. 실데이터 임시 원장에서 기록 · 중복 거부 · 범위 밖 종목 거부 · status 수익 반영(800,000 → 841,000, TWR +5.13%) · plan 안내 확인
  - 월간 절차: 증권 앱 거래내역에서 지난 실행 후 분배금 입금 확인 → `dividend` 기록 → (입금 있으면 `deposit`) → `plan` → `execute`
- [x] **리밸런싱 실행 시점 안내 변경 — '매달 한 번, 간격 한 달 안팎' (2026-11-23, 사용자 결정: 매달 마지막 거래일 09시대 실행)** — 막는 규칙은 그대로(같은 달 완료 후 재실행 · 09:05~15:10 밖 · 휴장일)이고 **안내 문구만** 바꿨다
  - **근거** — 그달 안 실행일은 잡음 수준이다: 마지막 거래일 실행(전날 종가로 결정) A CAGR +6.34% · Sharpe 1.23 · MDD -12.0%, 마지막 전날 +6.38% · 1.23 · -11.9%, 다음 달 첫 거래일(백테스트 기준) +6.55% · 1.33 · -9.1% — 지연 민감도(`0f84d9c`)의 Sharpe 1.19~1.33 범위 안이고 B 는 차이 없음(+10.37% · 0.91). 반면 **주기는 중요하다**: A 는 주간 Sharpe 1.23(회전율 2배) · 월 1.33 · 2개월 1.17(MDD -13.0%) · 분기 1.13(-13.6%) · 반기 0.94. 200일선 필터가 리밸런싱 때만 확인되기 때문이다. B 는 주기를 거의 타지 않는다(0.86~0.92)
  - **변경** — ① 지난 실행 후 **20일 미만**('간격이 짧다') · **45일 초과**('한 달 이상 건너뛴 셈') 안내(`config.REBALANCE_INTERVAL_DAYS`, 같은 달 미완료 재실행은 제외) — 스크립트는 달만 보고 막아서 11-30 → 12-01(1일)이나 12-01 → 1-29(59일)를 허용하기 때문 ② '첫 거래일이 아니다' → **첫 거래일도 마지막 거래일도 아닐 때만** '매달 같은 시점으로 고정 권장'(`executor.month_position`, 휴장일 달력 반영) ③ 권장 시각 09:30~10:30 안내와 `REBALANCE_RECOMMENDED_WINDOW` 삭제(D4 갱신과 맞춤)
  - **연말 확인** — KIS 휴장일 조회(조회 전용)로 **12-31 휴장 · 12-30 이 12월 마지막 거래일**, 1-01~03 휴장 · 1-04 첫 거래일 확인. 달력은 조회일부터 약 24일치라 11-23 현재는 12-31 을 모르지만, 12-30 실행 때 그날 기준으로 다시 받아 정확히 판정한다
  - 회귀 **+18건 → 164건** · 변이 **+6종 → 41종 전부 검출**(경계 `<=`/`>=` · 같은 달 제외 · 휴장일 무시 · 안내 제거 · 예전 '첫 거래일만' 규칙). 게이트 14종 · Python 3.11 compile 통과. 실데이터 `plan`(11-23)에서 시점 고정 안내만 뜨고 시각 안내가 사라진 것 확인
- [x] **🔀 연금저축 전용 · 수동 주문으로 전환 → 별도 프로젝트 `~/Code/pension_rebalance` 로 분리 (2026-11-23, 사용자 결정)** — 이 저장소의 KIS 일반 계좌 리밸런싱(`core/rebalance/` · `scripts/rebalance.py`)은 **운용하지 않는다**(코드는 검증된 상태로 보존)
  - **이유** — 알고리즘이 연금저축에 맞는다: 리밸런싱 매도 차익 · 분배금 과세가 인출 때까지 이연된다(일반 계좌는 해외지수 · 금 · 채권 ETF 15.4%). 사용자의 연금저축은 **미래에셋증권**에 있는데, 미래에셋은 개인 고객용 공개 API 가 없다(2026-10-28 이투데이 '출시 준비 중'). KIS 연금저축(22)도 일반 주문 API 로 주문이 되는지 검증된 자료가 없다(모의투자 미지원). 그래서 **주문은 미래에셋 앱에서 사람이**, 계획은 KIS 시세로 계산하는 수동 방식으로 결정했다. 수동이면 이 저장소의 자동 주문 · 체결 확인 · 단기 매매 코드 대부분이 필요 없어 별도 프로젝트로 뺐다
  - **연금저축 적합성** — 레버리지 · 인버스만 제외라 유니버스 5종 모두 가능. **KODEX 골드선물(H)는 퇴직연금(IRP · DC)에서는 불가**(파생형 위험평가액 40% 이상) — 연금저축 전용으로 쓴다
  - **새 프로젝트** — 전략 · 플래너 · 유니버스 · 백테스트를 그대로 옮기고(백테스트 출력 동일), KIS 는 **읽기 전용 클라이언트**(시세 경로 GET 만 · POST 는 토큰 발급뿐 · `.env` 에 계좌번호 없음)로 새로 썼다. 수동 원장(`fill` · `unfill` · `done` · `adjust` · 입금 · 분배금 · TWR) · 미래에셋 앱 주문표. 회귀 84건 · 변이 37종 전부 검출 · 실데이터 조회 확인. 이후 진행은 그 저장소 README 에서 이어간다
- [x] **❄️ 겨울 보유 · 변동성 비례 — KODEX 200 주간 계획 도구 (조회 전용, 2026-12-06, 사용자 결정: 목표 σ 20% · 주문은 사람이 · 400만원 · KIS 일반 계좌)** — 단기 방향 매매를 대신해 여유 자금을 11~4월에만 지수에 두고, 두는 동안은 변동성에 반비례해 넣는다. 도구는 **주문을 내지 않는다**(쓰는 API 는 일봉 · 잔고 · 매수가능 · 일별주문체결 · 휴장일 조회뿐)
  - **배경** — 사용자 지적(갭으로 장 시작부터 손실 · 오후 반전 · 이익은 작고 손실은 큼 · 2026 양방향 사이드카)을 18년 데이터로 확인: 방향 신호 표본 외 t=-3.14, KODEX 200 2009~2025 오버나이트 누적 +1,160% vs 장중 -56%. 사용자 근거 '11~4월 슈퍼사이클' 은 2008~2025 에서 11~4월 평균 +12.4% · 13/18 상승 vs 5~10월 +0.7% · 7/19 — 다만 두 시즌 차이는 **t=1.33 으로 유의하지 않다**. 그래서 기대 수익이 아니라 **위험(MDD)을 줄이는 장치**로 쓴다. 근거 정리 페이지(아티팩트 '겨울 보유 전략 검토')
  - **규칙** (`core/winter.py`) — 주문일이 11~4월이면 목표 비율 = min(1, 20% ÷ σ), σ = max(20일, 5일) 일간 수익률 모표준편차 × √250. 5~10월은 0. |목표 − 지금| ≤ 10%p 면 매매 없음(시즌 진입 · 청산은 밴드 무시). **주 1회**: 주말에 `plan` → 그 주 첫 거래일 장 시작 전에 지정가(전일 종가 매수 +3% · 매도 −5% 한도)로 직접 주문 → 장전 동시호가 단일가라 **시가에 체결**. 경계(11월 · 5월 첫 거래일)가 있는 주는 그날 한 번만
  - **검증** (`scripts/_check_seasonal_long.py` — 도구 함수를 그대로 돌림: 주 첫 거래일 시가 · 지정가 한도 · 정수 주 · 400만원 · 비용 거래대금×0.1% · 세금 제외, 2008-02 ~ 2026-11-20): 매수보유 CAGR +8.8% · Sharpe 0.47 · MDD -49.2% / 11~4월 100% +11.3% · 0.76 · -33.7% / **11~4월 + σ20% +10.0% · 0.87 · -28.8%**(평균 비율 44% · 매매 연 6.3회 · 미체결 2회) / (대조) 5~10월 -0.4%. 구간별 σ20%: 2008~16 +9.8% · MDD -10.9%, 2017~ +10.1% · -28.8%. σ 15% +8.5% · -22.6%, 25% +10.4% · -33.7%. **MDD 는 2020-01-22 → 03-19 코로나** — 주간 점검이라 급락 초입을 못 피하고 바닥 근처에서 줄여 그 겨울은 100% 보유보다 나빴다(-9.4% vs -4.8%). 2025/26 겨울은 100% +70.1% vs σ20% +39.1%(변동성이 커서 평균 57%만 보유) — 상승장에서는 덜 번다
  - **실행 방식 비교** — 종가 체결(페이지 가정) CAGR +9.85% vs 다음 날 시가 체결 +10.13%(scratchpad, 같은 데이터) — 출근 전 장전 주문으로 바꿔도 손해가 없다. 매수 한도 +3% vs +5%: +10.0% vs +9.9%, 한도 없이 늘 체결시키면 +9.6%(미체결 2회에서 나온 차이라 강한 근거는 아님)(증권사가 지정가 × 수량으로 돈을 묶어 목표 100% 여도 +3% 면 ~97%, +5% 면 ~95% 만 산다). 시장가 매수는 상한가(+30%) 증거금 때문에 쓰지 않는다. 개장 갭 +3% 초과: 2008~2025 12일 · 2026 28일 — 미체결이면 다음 plan 이 다시 계산한다
  - **슬리브 원장** (`data/winter.json`) — 계좌에 다른 보유(삼성전자)와 예수금이 섞여 있어 원금 · 시작일 · 체결 · 조정으로 몫을 나눈다. **체결은 사람이 입력하지 않는다** — `plan` · `status` 가 KIS 일별주문체결(시작일 이후 · 069500 · 체결분, 최근 85일 구간)을 모아 원장에 병합한다. 조회에서 기존 체결이 사라지거나 줄면 원장을 바꾸지 않고 멈춘다. **계좌 069500 수량 ≠ 원장 수량이면 계획을 내지 않는다**(원장 밖 매매). 현금 = 원금 + 조정 − 매수 × 1.0005 + 매도 × 0.9995(체결 조회가 ETF 제비용을 0 으로 줘 추정, 2026-12-06 실측). 분배금 · 파킹 이자는 `adjust --kind dividend`(수익으로 집계), 입출금은 `deposit`
  - **CLI** (`scripts/winter.py`) — `init` · `plan`(신호 · 주문 한 건 · 예약주문/장전 동시호가 시간 · 계좌 최대 매수 수량 대조 · 지난 계획 체결 결과 · 다음 일정) · `status` · `adjust`. 주문일 전 거래일 종가가 아니면 경고. 예약주문 15:40 ~ 다음 영업일 07:30(23:40~00:10 불가, 08:20 에 본주문 전환 — KIS 공식 예제 · 업무시간 안내) · 정규장 호가 접수 08:20 · 동시호가 08:30~09:00. 12-06(일) 사용자 앱에서 예약주문이 접수되지 않았다 — 주말 접수 여부는 공식 자료에 없다
  - `core/kis_api.get_daily_fills` 추가(구간 · 종목 체결 목록, GET). 100행(한 쪽)을 넘으면 잘린 결과를 쓰지 않고 예외
  - 회귀 **80건**(`_test_winter`, API 불필요) · 변이 **25종 전부 검출**(σ 큰 쪽 · min(1) · 모/표본 표준편차 · 내림 · 지정가 기준 매수 한도 · 진입/청산 강제 · 밴드 · 호가 올림/내림 · 장중 봉 · 장전 시각 · 체결 병합 거부 · 시작일 필터 · 수수료 부호 · 분배금 투입 제외 · 일부 체결 · 경계 주 · 계좌 대조 · --no-save · 백테스트 주문일 · 체결 파싱 · 한 쪽 초과 · 체결분 조회). σ 는 18년 4,637일 전부 페이지 백테스트 식과 부동소수점까지 같다. **주문 함수를 부르면 실패하는 가짜 브로커**로 모든 명령을 돌리고, 소스에 주문 API 이름이 없음을 확인. 게이트 15종 통과 · Python 3.11 문법 확인. 실데이터(12-06 조회 전용, 임시 원장): 12-04 종가 82,330 · σ20 61.0% · σ5 60.7% → 목표 32.8% → **12-07(월) 장전 매수 15주 · 지정가 84,795원**(묶이는 돈 1,272,561원 · 계좌 최대 57주)
  - 이번 시즌 현황(11-20 까지): 100% 보유 -14.0% vs σ20% -4.4% — 변동성이 18년 중 상위 3% 라 비율이 낮게 유지됐다
  - **첫 주 운용 (12-07 ~ 12-13)** — 사용자가 12-07 에 15주 직접 주문 → 평균 83,945원 체결(시가 84,000). 12-13 `plan` 이 체결을 자동 수집해 계좌 15주 = 원장 확인. 12-11 종가 78,885 · σ20 62.3% · σ5 44.6% → 목표 32.1% vs 지금 30.2%, 밴드 안이라 **12-14 매매 없음**. 평가 3,923,470원(-1.9%, 같은 기간 매수가 대비 지수 -6.0%)

## 다음 작업 후보

> **2026-11-22 단기 매매 운영 종료** — 아래 단기 매매 · 운영 서버 관련 미완 항목은 모두 중단됐다(근거는 진행 상태 마지막 항목). 남은 방향은 **저회전 자산배분**이다.
>
> **2026-11-23 리밸런싱도 이관** — 연금저축(미래에셋) 수동 운용으로 바꾸고 `~/Code/pension_rebalance` 로 분리했다. 아래 '월 리밸런싱 모듈 — 남은 단계' 는 이 저장소에서는 진행하지 않는다(KIS 일반 계좌 운용 안 함). 저가 대체 ETF · 분배금 자동 감지 · 매수만 리밸런싱 후보는 새 저장소의 다음 작업 후보로 옮겼다.
>
> **2026-12-06 겨울 보유 도구 운용 시작** — KIS 일반 계좌 400만원 · 조회 전용 · 주문은 사람이(진행 상태 마지막 항목).

- [ ] **겨울 보유 첫 시즌 점검 (2027-05 시즌 끝 뒤)** — `status` 의 실제 체결가 · 평가액을 같은 기간 `_check_seasonal_long --extend` 시뮬레이션과 비교한다(시가 체결 가정 · 미체결 횟수 · 비율 추적 오차). 차이가 크면 원인(예약주문 누락 · 갭 미체결 · 수수료)을 기록
- [ ] **파킹 수익 자동 집계 검토** — 지금은 5~10월(과 겨울 대기 현금)을 단기채권 ETF · CMA 에 둘지 사람이 정하고, 이자는 `adjust --kind dividend` 로 넣는다. 같은 계좌의 153130 체결도 수집해 슬리브에 넣을지는 첫 여름(2027-05) 전에 결정 — 넣으면 11월 진입 하루 전 매도 안내까지 필요하다
- [ ] **분배금 자동 감지 (겨울 보유)** — KODEX 200 분배금(1 · 4 · 7 · 10월 말 기준)을 지금은 수동 기록한다. 보유 수량 × 주당 분배금으로 '들어왔을 분배금' 을 계산해 `plan` 에서 기록을 제안하는 방안

- [ ] ~~**월 리밸런싱 모듈 — 남은 단계**~~ (2026-11-23 중단 — 연금 전용 `pension_rebalance` 로 이관) (1~3단계 완료, 위 진행 상태 참조). 설계: [docs/rebalance-design.md](docs/rebalance-design.md)
  - [ ] **4. 모의투자 왕복** — `config.IS_MOCK=True` · 평일 정규장에 `--ledger` 임시 원장으로 `init` → `execute` 전체 왕복. V2(`sell_limit_order` 주문 · 취소 · 체결 조회 1주 왕복)와 **매도 대금이 당일 `주문가능현금` 에 바로 잡히는지**를 함께 확인한다
  - [ ] **5. 실계좌 첫 실행** — 계좌 주문가능현금을 300만 이상으로 만든 뒤(KODEX 인버스 정리) 사용자가 직접 `init --capital 3000000` → 12-01(첫 거래일) 장중 `execute`. 체결 결과와 원장을 함께 검증하고 여기에 기록
  - [ ] **V4 저가 대체 ETF** — N(주당 15만원대)이 정수 주 오차의 최대 원인이다. 같은 나스닥100 추종 저가 ETF 의 추적 지수 · 일봉 상관 ≥ 0.99 확인 후 `trade_code` 만 바꾼다(신호는 133690 유지)
  - [ ] (v2 후보) 허용 오차 밴드 백테스트 · 대시보드 표시 · 실행 알림 · 월초 리마인더 · 세후 비교(일반 계좌 15.4% vs ISA/연금)
  - [ ] **분배금 자동 감지** — 지금은 수동 기록(`dividend`). KIS 예탁원 배당 · 권리 일정 조회 API 가 있는지 확인하고, 있으면 보유 수량 × 주당 분배금으로 '들어왔을 분배금' 을 계산해 `plan` 에서 기록을 제안한다. 계좌 현금 변화로 추정하는 방식은 다른 돈과 섞여 쓰지 않는다
  - [ ] (v2 후보) **입금 시 매수만으로 비중 맞추기**(매도 최소화 — 세금 이연) — 현재는 입금 후에도 전량 리밸런싱이라 크게 쏠린 자산은 판다. 백테스트(매월 전량)와 달라지므로 `_check_alloc_long` 에 같은 규칙을 넣어 수익 · MDD · 회전율을 비교한 뒤 결정. 출금(감액) 명령도 필요해지면 함께

- [x] ~~**🔴 운영(AWS) 배포 버전·설정 확인**~~ (2026-09-20 완료 — 위 진행 상태 참조). 운영 대시보드(`http://3.37.17.19:8501`)의 Streamlit 렌더 트리를 **조회 전용**으로 받아(WebSocket `/_stcore/stream` → `ForwardMsg` 파싱, 위젯 조작 없음) 적용값을 직접 읽었다.
  - **런타임 동작은 현재 HEAD 와 같다** — "청산선 기준 σ 는 1.93%(min(20일, 5일))" caption 이 살아 있어 `96020eb`(09-01) 배포가 확인되고, 그 이후 `core/`·`ui/` 변경은 `6438be8` 의 **주석 추가뿐**이라 동작 차이가 없다. 판정 시각도 `2026-09-18 09:00:13` 로 찍혀 개장 직후 재판정(`660cae9`)까지 살아 있다
  - **확인된 운영값**: 청산선 **변동성 배수(σ)** · 손절 **2.5** · 트레일링 **2.0** · 하한 **5%** / 상한 **15%** · 배정 자금 **300만** · 당일 마감 강제청산 **OFF** · 지정가 매수 **ON** · 단기 매매 자동매매 **ON** · 일반 매수 **OFF** · 활성 매수/매도 전략 기술 모멘텀 / 트레일링 스탑(-10%)
  - **로컬과 갈린 항목**: 개장 후 매수 지연 **5분**(로컬 0) · 최대 보유 종목 **3**(로컬 4) · 보조 매수 전략 **없음**(로컬 2종) · 새로고침 **120초**(로컬 60). 청산선 계열은 전부 일치한다
  - **부수로 얻은 것** — 대시보드 렌더 트리 조회는 SSH 없이 운영 설정을 읽는 실용적인 경로다. '호스트 간 설정 불일치' 항목의 해결안 ①(설정 요약 패널)은 이 방식으로 대체 가능하지만, **과거 시점의 설정·로그는 여전히 못 본다** — ②(기동 시 설정 덤프 로그)는 그대로 유효하다
- [x] ~~**08-26 단기 매매가 1주만 매수한 원인 규명**~~ (2026-09-20 완료). 당초 `주문가능금액` 미반영으로 수량이 깎였다고 의심했으나, KIS 주문 내역(`CCLD_DVSN=00` 으로 **미체결·취소 포함** 조회)에 전 과정이 남아 있었다:

  | 시각 | 내용 |
  | ---- | ---- |
  | 09:05:14 | TIGER 200 **25주** 지정가 107,170원 매수 → **1주만 체결** |
  | 09:05:16 | 미체결 **24주 취소** (`_cancel_remainder`, 설계된 동작) |

  - **수량 산출은 정상이었다** — 자금 풀 273만원으로 25주는 맞는 계산이다. 문제는 `pick_limit_buy_price` 가 고른 매도호가 107,170원이 **주문이 도달했을 땐 이미 1주밖에 남아 있지 않았다**는 것이다. 08-26 은 장 초반 지수가 오르던 날이라(09:00 106,315 → 09:05 106,695) 호가 조회와 주문 사이에 매도 물량이 걷혔다
  - **미체결 취소 자체는 의도된 설계다** — 잔량을 살려두면 현금이 묶이고 나중에 체결되면 원장 밖 유령 포지션이 된다. `pick_limit_buy_price` 주석도 "나머지는 미체결 후 취소된다" 고 명시한다
  - **🔴 진짜 빈틈은 취소 후 재주문이 없다는 것** — `_short_term_enter` 는 `fill["qty"] <= 0`(전량 미체결)일 때만 "다음 주기 재시도" 로 빠지고, **부분 체결이면 그 수량 그대로 원장에 기록하고 끝낸다**. 다음 주기에는 이미 포지션이 있어 추가 진입도 안 한다. 그 결과 그날 자금의 **97% 가 유휴**였다. 실측 기여 -3.81%p — 이번엔 시뮬이 -3.68% 였던 날이라 우연히 손실을 피했지만, 방향이 맞은 날이었다면 그대로 기회 손실이다
- [ ] **10~11월 방향 신호 예측력 소실 관찰** (2026-11-22 개시). 적중 38%(13/34) · 네 신호 상관 모두 음수. n=34 라 판정 불가 — 12월 이후 데이터가 쌓이면 신호별 상관·적중을 구간별로 다시 잰다(`scratchpad` 분석을 스크립트로 옮기는 것부터). 국면이 다시 바뀌면 회복되는지, 구조적으로 사라졌는지가 관건이다. 갭 0.25~0.5σ 구간이 세 구간 모두 음수(-0.85 · -0.67 · -1.41%, 합산 t≈-1.5)였던 것도 함께 본다 — 비단조 구간이라 규칙화는 표본 외 재현 전까지 보류
- [x] ~~**기대값 판정용 표본 축적 관찰**~~ (2026-11-22 종결 — 18년 일봉 표본 외 4,418거래 · t=-3.14 로 판정, 운영 종료. 위 진행 상태 참조) (2026-09-27 개시). 현재 36거래 · t=+0.35 · 95% CI [-0.87%, +1.25%] 로 기대값이 미판정이다. 거래당 평균이 관측값(+0.189%) 수준이면 판정에 1,136거래(약 4.5년)가 필요하므로, **개별 거래를 보고 판단하지 않는다** — 손익이 ±1% 라고 전략이 죽은 것도, +3% 하루가 났다고 산 것도 아니다. **1차 점검(10-09): 44거래 · 평균 +0.062% · t=+0.13 · CI [-0.84%, +0.96%] — 판정 불가 유지.** 분기 단위로 (n, 평균, SE, t, 신뢰구간)을 이 항목에 갱신하고, |t| ≥ 2 가 되는 시점에만 채택/기각을 판정한다. 갱신은 `inquire-daily-ccld` 체결 내역으로 계산한다(로컬 로그는 운영일 14일치뿐)
- [ ] **개장판정 로그 관찰 (수정 효과 확인)** — 갭 stale 판별 + 재판정 재시도가 실제로 듣는지는 며칠치 `[개장판정]` 로그로만 확정된다. 확인할 것: ① `실측 갭 미반영 (현재 출처: ...)` 이 09:00 첫 시도에서 찍히는가 ② 몇 번째 주기에 `실측 갭 반영 완료` 로 넘어가는가 ③ 09:05 까지 끝내 실패하는 날이 있는가 ④ `[방향판정] 갭 신호 미사용 — 장중 스냅샷 미갱신` 의 빈도. ③ 이 잦으면 `OPEN_REJUDGE_UNTIL` 연장 또는 일봉 대신 스냅샷 자체로 장중 여부를 판정하는 쪽을 검토한다. 09-21 은 수정 배포 **전날** 이라 `실측 갭 반영 완료` 가 1회로 끝났지만 실제로는 갭이 0.00% 였다 — 수정 후에는 같은 상황이 '미반영 → 재시도' 로 찍혀야 한다. 로그 보관은 **운영일 14일**(`logger.RETENTION_TRADING_DAYS`, 달력 약 3주)이라 2주에 한 번 들여다봐도 놓치지 않는다
- [ ] **시뮬레이터 갭 입력을 09:00 시가로 교체 검토** — 현행은 `09:00 분봉 종가`(≈09:00:59)라 운영이 보는 개장 직후 스냅샷과 최대 1분 어긋난다. 시가로 바꾸면 운영 재현율 85% → 88%. 다만 09-17 이 새로 어긋나 완전한 해결은 아니고(운영이 보는 값은 시가와 종가 사이의 한 틱), **전환선이 그 구간을 지나는 날은 애초에 재현 불가**라는 점을 한계로 명시하는 편이 정직하다
- [x] ~~**🔴 지정가 부분 체결 시 재주문 경로 추가**~~ (2026-10-10 완료 — 위 진행 상태 참조. ①안을 같은 주기 재주문으로 구현, ③의 호가 상향은 재주문에만 적용) (위 08-26 규명에서 도출). `_short_term_enter` 가 부분 체결을 그대로 확정해 자금이 통째로 놀 수 있다. 검토안: ① 체결 수량이 목표의 일정 비율 미만이면 취소 직후 **남은 자금으로 재주문**(다음 호가 또는 시장가) ② 매 주기 원장 수량 < 목표 수량이면 **추가 매수로 채우기**(진입 시각 상한과 함께 설계해야 오후 진입을 막을 수 있다) ③ 애초에 매도호가를 1~2단계 위로 잡아 체결 확실성을 사는 방식(스프레드 비용 대비 유휴 손실 비교 필요). 08-26 은 34일 중 1일이지만 손실 기여가 -3.81%p 로 단일 요인 3위였다
- [ ] **확신 기반 사이징 재검증 (10월 이후)** — 2026-09-24 재검증(test 36거래일)에서 **결론이 더 선명해졌다**: 5분위 단조성 소멸(67/44/44/69/75%) · corr +0.181(t +1.61, 유의하지 않음) · 저변동 국면 효과 **-0.06%p** · test 에서 고정 75% 대조군에 수익·Sharpe 모두 패배(+13.60%/+2.99 vs +16.41%/+3.79). 그래도 기각이 아니라 **판정 보류**인 이유는 train(고변동)에서의 우위가 뚜렷하고(+46.94% · Sharpe +4.36) test 가 아직 36거래일뿐이기 때문이다 — 다음 고변동 국면이 와야 원리가 국면 의존인지 소멸인지 갈린다. 10월 이후 데이터가 쌓이면 `scripts/_check_conviction.py` 재실행 — 저변동 국면에서도 상위 분위가 이기면 채택, 아니면 '고변동 전용' 으로 조건부 적용 검토. 채택 시 on/off 밴드보다 **2단계 사이징**(|점수|≤0.20 절반)이 임계값 민감도가 낮아 우선
- [ ] ~~**중립 밴드(`neutral_band`) 표본 외 검증**~~ (위 항목으로 대체) — 0.18~0.25 에서 거래를 절반으로 줄이며 전체 +90.72%(Sharpe +4.44 · MDD -8.65%)를 냈으나, ridge 가 좁고(0.15·0.30 에서 급락) 필터 후 표본이 30여 거래뿐이다. 고변동에서만 듣고 저변동에서는 오히려 나빠지는 점도 확인 필요. 10월 이후 데이터로 train/test 분할 재검증 후 채택 여부 결정. 현재 기본값 0(항상 진입) 유지
- [ ] 청산선 **하한 클램프(5%)** 재검토 — 현재 88일 중 25일(28%)이 하한에 눌려 트레일링 배수가 무력화된다. σ 가 더 낮은 국면에서는 하한이 실질 파라미터가 되므로, 하한을 낮출지(예: 3%) 또는 σ 연동으로 바꿀지 검토. 단 장중 청산 표본이 3건뿐이라 지금은 판단 근거가 부족 — 표본이 쌓인 뒤 착수
- [x] ~~**σ 오염·지연으로 청산선이 국면과 역행하는 문제**~~ (완료 — 위 진행 상태 참조) (2026-08 실측 — 위 진행 상태 참조). 20일 realized_vol 이 극단 2일에 오염되면 그 효과가 **20거래일 유지**되어, 시장이 진정된 뒤에도 청산선이 상한(15%)에 붙어 보호장치가 꺼진다. 검토안: ① **창 단축**(20일 → 10일 등)으로 국면 전환 반응 속도 확보 ② **상한 클램프 하향**(15% → 10~12%) — 3~7월 검증에서 상한 발동은 0일이었으므로 낮춰도 그 구간 성과는 불변이고 8월 같은 구간만 개선된다 ③ 단기·장기 σ 중 **작은 쪽 채택**(min(20일, 5일))으로 진정 국면에 빠르게 좁히기. ②가 가장 비용이 낮고 즉시 효과가 있다
- [ ] ~~단기 매매 청산선을 실현변동성 배수로 전환~~ (완료 — 위 진행 상태 참조) — `손절 2.5σ / 트레일링 2.0σ` 가 train·test 양 구간에서 현행 고정 10/10 을 앞섰다([_check_exit_rules.py](scripts/_check_exit_rules.py), 전체 +81.61% vs +65.64%). 현재 σ 5.16% 기준 환산 시 손절 -12.9% · 트레일링 -10.3%, 시장이 진정되면 자동으로 좁아진다. 적용 시 `EtfDayTradeStrategy` 가 진입 시점 σ 를 받아 청산선을 산출하도록 배선 + 배수 클램프(예: 5~20%) 필요
- [x] ~~**시뮬레이션 재현성 — 일봉 캐시 도입**~~ (2026-10-10 완료 — 캐시 대신 날짜 범위 조회로 해결, 위 진행 상태 참조) — `get_daily_ohlcv` 가 최근 약 100행만 반환해 **실행 날짜가 하루 지나면 표본 시작일도 하루 밀린다**. 20일 이평선 warm-up 까지 함께 밀려 첫 거래일이 이동하므로 같은 설정도 날짜마다 다른 수치가 나온다(실측: 09:05 설정이 08-03 실행 94일 +72.29% → 08-04 실행 93일 +60.83%, 차이는 빠진 +6.22% 거래 1건). 분봉은 이미 `data/.minute_bars_cache.json` 에 캐시하므로 **일봉도 같은 방식으로 캐시**하면 과거 결과를 그대로 재현할 수 있다. 같은 실행 안에서의 A/B 비교는 영향받지 않으므로 우선순위는 중간
- [ ] **🔴 호스트 간 설정 불일치 — 로컬과 AWS 의 `settings.json` 이 따로 논다** (2026-08-03 확인). `data/` 는 `.gitignore` 대상이라 설정이 **호스트별 런타임 파일**이고, 실제로 AWS 는 `short_term_close_at_market_end` 가 **ON**(로컬은 OFF)이었다 — 검증상 명확히 불리한 설정으로 운영되고 있었다. 로컬에서 값을 확인해도 운영을 대변하지 못한다는 뜻. 해결안: ① 대시보드 사이드바에 현재 적용값 요약 패널(운영 호스트에서 직접 확인) ② 기동 시 주요 설정값을 로그에 1회 덤프해 `logs/trader-*.log` 로 사후 추적 가능하게 ③ (선택) 권장값과 다른 항목을 대시보드에 경고 표시. 최소한 ② 는 비용이 거의 없다
- [ ] **장전 예상체결가 형성 시점 재관측** — 2026-08-03 관측은 08:28 에 중단되어 **08:30 이후 예상체결가·예상거래량이 실제로 형성되는지 미확인**이다(08:25~08:28 은 예상체결가 0 · 예상거래량 0 — 동시호가 개시 전이라 정상). 부수 확인된 것: `기준가`(108,820)는 전일 종가와 **일치**했고 `장운영구분코드`=112 였으므로 **stale 판정 자체는 통과**한다 — 예상거래량만 형성되면 갭 신호를 장전에도 쓸 수 있다. `.venv/bin/python -m scripts._watch_premarket` 를 평일 08:25 이전에 띄워 재확인. 2026-08-03 08:25~09:02 에 [scripts/_watch_premarket.py](scripts/_watch_premarket.py) 로 1분 간격 관측(기준가 롤오버·예상거래량 형성 시점·갭 사용 여부·예상체결가 vs 실제 시가 오차)을 시작했고, 기록은 `data/premarket_watch_YYYY-MM-DD.jsonl`. **개장 직후 최종 재판정 도입으로 최악의 경우(끝까지 stale)에도 갭이 실시간 등락률로 살아나 리스크는 낮아졌지만**, 장전 30분 동안 방향을 알 수 있는지는 이 관측이 답한다. 끝까지 stale 이면 판정 기준을 `장운영구분코드(antc_mkop_cls_code)` 기반으로 교체 검토
- [ ] ~~**🎯 리스크 줄이기 — 배정 자금(`short_term_budget`) 하향으로 MDD 조절**~~ (2026-11-22 운영 종료로 불필요) (2026-09-13 검증 완료, 실행만 남음). 현행 300만원 전액 투입의 MDD 는 **-20.39%**(실측: 2026-07-20 4,653,160원 → 07-30 3,704,250원, 열흘에 -94.9만원). 이 폭이 감당 범위를 넘는다면 **배정 자금을 낮추는 것이 유일하게 검증된 수단**이다.
  - **검증된 성질 — 고정 비율 축소는 Sharpe 를 바꾸지 않는다**(스케일 불변). 수익과 위험이 같은 비율로 줄 뿐이라 '효율' 손해가 없다:

    | 투입 비율 | 배정액 | 전체 수익률 | Sharpe | MDD |
    | --------- | ------ | ----------- | ------ | --- |
    | 100% (현행) | 300만 | +54.04% | +2.12 | **-20.39%** |
    | 75% | 225만 | +39.77% | +2.11 | -15.40% |
    | 50% | 150만 | +26.76% | +2.16 | **-10.27%** |
    | 30% | 90만 | +15.33% | +2.12 | -6.19% |

  - **이건 전략 변경이 아니라 리스크 선호 설정이다** — 표본 외 검증이 필요한 종류의 결정이 아니므로 바로 적용 가능하다. `settings.json::short_term_budget` 변경 시 자금 풀도 그 금액으로 재설정된다(대시보드 사이드바 '배정 자금')
  - **결정에 필요한 것**: ① 계좌 전체 자산 대비 단기 매매 비중 ② 감내 가능한 최대 손실액. 예) 감내 한도가 100만원이면 MDD -20% 기준 배정액 상한은 500만, -10%(150만 배정) 기준이면 훨씬 여유. 현재 300만이 계좌에서 차지하는 비중 확인 필요
  - **(2026-11-22) 변동성 타깃 사이징 도입으로 일부 대체** — 국면에 따라 투입을 줄이는 쪽이 같은 평균 투입의 고정 축소보다 수익·MDD·Sharpe 모두 나았다(위 진행 상태 '단기 매매 재평가'). 배정액 하향은 그 위에 얹는 리스크 선호 설정으로 여전히 유효하다
  - **다른 수단은 이미 배제됐다** — 당일 마감 청산은 Sharpe 를 떨어뜨리고(+1.96 → +1.56), 청산선 조정은 손익을 좌우하지만 꼬리를 줄이지 못하며, 확신 기반 사이징은 표본 외 검증에 실패해 보류 중이다([_check_conviction.py](scripts/_check_conviction.py)). **남은 정공법은 배정액 하향 하나뿐**
- [x] ~~단기 매매 진입 시각 상한 도입~~ (2026-10-10 완료 — 09:30 마감, 위 진행 상태 참조) — `short_term_buy_window_open()` 이 하한(개장+지연)만 검사해, 자동매매를 오후에 켜면 장 전 판정 그대로 14시에도 진입한다. '개장과 동시에 진입' 전제와 어긋남
- [ ] (약한 후보) 개장 직후 **평균회귀를 진입 타이밍에 활용** — 첫 10분 드리프트와 이후 수익률의 상관이 -0.241(n=79)로, 방향과 반대로 튄 날 기다렸다 사면 유리할 수 있다. 다만 지연 자체의 손익 효과는 유의하지 않았고(t=-0.84) 표본이 79일뿐이라, 규칙화하려면 표본 외 재현부터 확인 필요 ([_check_open_drift.py](scripts/_check_open_drift.py))
- [ ] 방향 판정 가중치 정기 재검증 — 7월 표본 외 검증은 통과했으나 3~7월이 모두 **하나의 고변동 국면**이다. 평균회귀는 고변동 국면의 특징이라 시장이 진정되면 사라질 수 있다. 분기 단위로 `scripts/_check_oos.py`(train/test 분할) 재실행 권장
- [ ] 갭 신호 적중률 관찰 — train 63.2% → 7월 47.6% (ETF 기준). n=21 · ±10.9%p 라 통계적으로 유의하지 않아 가중치 0.50 은 유지했으나, 다음 분기 재검증에서도 낮으면 하향 검토
- [ ] 중립 밴드(`neutral_band`) 사이드바 노출 — 방향 확신이 낮은 날 진입을 건너뛰는 옵션. 현재 0(항상 진입). 정규화 정상화로 점수가 연속값이 되어 이제 실효성이 생겼다
- [ ] 매도 주문도 매도가능수량(`inquire-psbl-sell`) 검증 추가 — 실계좌에서 지정가 매도 거부(2026-07-27 13:28 KODEX 인버스 2600주) 사례 확인. 당일 매수분 매도 제약 여부 점검 필요
- [ ] **(보류) 단기 매매 자금 선차감** — `execute_initial_buy` 가 주문가능금액 **전액**을 후보 수로 균등 분할하고 메인 루프에서 단기 매매보다 먼저 실행되므로, 일반 매수(`buy_enabled`)를 켜면 단기 매매가 "예산 부족" 으로 진입하지 못할 수 있다. 예산 상한은 한도일 뿐 예약이 아님. 해결안: `plan_initial_buy` 에 넘기는 cash 에서 자금 풀 잔액(포지션 미보유 시)을 미리 빼두어 물리적으로 예약. **현재는 자금 풀을 수동 관리하기로 하여 보류** — 두 매수를 함께 켤 계획이 생기면 착수
- [ ] 일반 매수 후보 선정도 장전 시세 반영 여부 점검 — 08:30~09:00 ranking API 가 전일 종가 기준이면 개장 후 1회 재스캔 트리거 고려
- [ ] 매도 발생 시 알림 (Telegram / 카카오톡 등) — 텔레그램 봇·전송 함수는 부팅 알림으로 이미 생겼다(`scripts/boot_notify.py::send_telegram`). 진입·청산 로그 지점에서 부르게 하면 된다 — 공용 모듈(`core/notify.py`)로 옮기는 게 먼저
- [x] ~~**운영 서버 1회 설정**~~ (2026-10-18 완료) — 로컬 AWS CLI(`stock-trade` 프로필) + **SSM Run Command** 로 SSH 없이 적용했다(인스턴스 역할 `stock-trade-ec2-ssm` 추가). systemd 등록 · 스케줄 `stock-trade-start`/`stop` **ENABLED**(실패 시 3회 재시도). **실 Stop → Start 1회로 전 경로 확인**: Stop 때 `ExecStop` 의 stop.sh 가 트레이더·streamlit 정리 → Start 요청 후 약 15초 만에 서비스 active · health ok · 새 IP(15.165.39.115) 인식 → 일요일이라 `휴장일 — 5분 뒤 자동 종료` → 정확히 5분 뒤 `Client.InstanceInitiatedShutdown` 으로 **stopped**. 서버 Python 3.11 에서도 회귀 26건 통과
  - [x] **부팅 알림을 이메일(Amazon SNS)로** (2026-10-18) — 텔레그램 대신 SNS topic `stock-trade-alerts` → 이메일 구독. 서버에 **비밀값이 없다** — 인스턴스 역할(`stock-trade-ec2-ssm`)에 이 topic 의 `sns:Publish` 만 붙였고, AL2023 기본 AWS CLI 로 보내 boto3 의존성도 늘리지 않았다. 메일 제목에 주소를 넣어(`StockTrader up 10-19 08:21 http://x.x.x.x:8501`, SNS 제약상 ASCII · 100자 미만) 알림 미리보기만으로 IP 가 보인다. 채널은 `.env` 에 설정된 것만 쓰고(`NOTIFY_SNS_TOPIC_ARN` / 텔레그램), 한 채널이 실패해도 나머지는 보낸다. 회귀 **+20건**(총 46 — 제목 제약 · publish 인자 · 리전은 ARN 에서 · CLI 없음/권한 오류/시간 초과 · 채널 분기). `any()` 단락 평가 · 제목 자르기 제거 · 리전 하드코딩 · ARN 검증 제거로 바꾸면 각각 실패하는 것까지 확인. **실 Stop → Start 로 메일 수신 · 메일의 URL 접속까지 확인**(16:50 부팅 → 메일 → 16:55 휴장일 자동 종료, SNS 전달 실패 0). 다른 topic 으로의 publish 는 `AuthorizationError` 로 거부됨을 서버에서 확인
    - **부수 수리 — 서버 `/usr/bin/python3` 링크 복구.** 배포 중 서버 AWS CLI 가 `cannot execute: required file not found` 로 죽었다. 원인은 bash history 의 `alternatives --remove python3 /usr/bin/python3.11` 로 링크가 사라진 것(`rpm -V python3` → `missing /usr/bin/python3`). 같은 shebang 을 쓰는 시스템 도구 **76개**(`aws` · `dnf` · `cfn-*` · SELinux 도구)가 함께 죽어 있었다. rpm 이 정의한 대로 `-> python3.9` 로 되돌려 `rpm -V` 차이 없음 · `aws` · `dnf` 정상. 트레이더 venv 는 python3.11 을 직접 써서 영향이 없었다
  - [x] **부팅 시 코드 자동 갱신 — 검증 게이트 통과분만** (2026-10-18, [scripts/update_code.py](scripts/update_code.py), systemd `ExecStartPre`) — 배포가 `git push` 하나로 끝나고 다음 날 08:20 에 반영된다(장중엔 코드가 바뀌지 않는다). 실거래 서버라 두 겹으로 막는다: ① **새 커밋을 임시 worktree 에 꺼내 서버 venv Python(3.11)으로 그 커밋의 회귀 테스트 전부를 돌리고** 통과할 때만 `merge --ff-only` — 로컬 3.14 통과가 서버 통과를 보장하지 않고(이날 f-string 차이를 실제로 겪음), 테스트가 임시 트리에서 돌아 운영 `data/` · `logs/` 를 건드리지 않는다. 전체 11종이 수 초다 ② **기동은 절대 막지 않는다** — fetch 실패(30초 · 비대화형 SSH) · 서버의 커밋 안 된 수정 · 서버에만 있는 커밋 · 테스트 실패/시간 초과 · pip 실패 · 예외 모두 기존 코드로 기동(`reset --hard` 미사용). 결과는 아침 메일 제목 태그(`[new 6c375f6]` · `[update REJECTED]` · `[update FAILED]`)와 본문(`🔄 코드 갱신 0ef9ab6 → 6c375f6 (2커밋, 회귀 11종 통과)`)으로 온다. 유닛 파일을 바꾼 커밋은 이번 기동에 반영되지 않으므로 설치본과 다르면 수동 반영 명령을 안내한다. **한계**: 테스트를 통과하는 전략 동작 변경은 그대로 반영된다 — main 에는 실거래에 넣어도 되는 커밋만 push 한다
    - **첫 실부팅에서 오탐 → 수정** — 17:24 부팅에서 README 만 바꾼 커밋이 `_test_bar_cache.py 실패 — AttributeError` 로 **거부**됐다(게이트는 설계대로 기존 코드로 기동 · `[update REJECTED]` 메일). 원인은 임시 worktree 에 `.env` 가 없어 `core/kis_api` 가 import 단계에서 죽는 것(`ACCOUNT_NO.replace`, 회귀 11종 중 8종). 게이트 테스트에 **더미 자격 증명**(`GATE_ENV`)을 준다 — 운영 키를 넘기면 테스트가 실수로 실제 API 를 부를 수 있지만 더미는 인증에서 막힌다. `load_dotenv` 는 기존 값을 덮어쓰지 않아 `.env` 가 있어도 더미가 이긴다. 놓쳤던 검증도 회귀로 넣었다 — git 이 아는 파일만 복사한 **깨끗한 사본(.env 없음)에서 실제 저장소 회귀 전부가 게이트 환경으로 통과**하는지(`_test_update_code` 28건). 주입을 빼면 서버와 똑같은 오류로 실패한다. 이 수정은 게이트를 돌리는 쪽 코드라 게이트로 스스로 반영될 수 없어 서버만 1회 수동 반영했다
    - 회귀 **25건** ([scripts/_test_update_code.py](scripts/_test_update_code.py) — 임시 디렉터리의 **실제 git 저장소**(bare origin ← dev push, server 가 받음): 최신 · 반영(작업 트리·커밋 수) · 테스트 실패/시간 초과/테스트 삭제 시 거부 + HEAD·worktree 보존 · 서버 로컬 수정/갈라짐 시 건너뜀 · untracked(venv.sh · logs) 무시 · fetch 실패 · requirements 변경 시 새 커밋 기준 pip · pip 실패 거부 · **새 커밋이 추가한 테스트로 검증** · 유닛 변경 감지 · 예외에도 0) + boot_notify **+15건**(결과별 본문·제목 태그 · 최장 조합 100자 미만 · 30분 지난/미래/깨진 상태 파일 무시). 게이트 제거 · 로컬 수정 검사 제거 · untracked 도 막음 · 옛 트리로 테스트 · pip 생략 · 갈라짐 검사 제거 6종을 넣으면 각각 실패한다(worktree `remove` 제거는 뒤의 `rmtree` + `prune` 이 같은 정리를 해서 결과가 같다 — 이중 정리로 둠). 전체 회귀 11종 통과
  - [ ] **남은 것** — ① (선택) 텔레그램 토큰 ② 8501·22 전체 개방(사용자 결정으로 유지) ③ 첫 평일(10-19) 08:20 기동 · 15:40 종료가 실제로 도는지 확인
- [ ] 확인 주기를 대시보드에서 실시간 변경
- [ ] 추가 매도 전략 (트레일링 스탑 + RSI/이평선 OR 결합 Composite)
- [ ] 매도 전략별 임계값(예: RSI `rsi_max`, 이평선 short/long)도 사이드바에서 변경 가능하게
- [ ] `_MAX_CALLS_PER_SEC`(throttle 초당 한도) 사이드바/설정 노출 — 현재 코드 상수(실전 10/모의 2). 스캔 속도 vs 한도 여유 튜닝용
- [ ] (선택) 대시보드를 trader 스냅샷 파일 read-only 소비자로 전환 — API 소비자를 1개로 축소하면 throttle 없이도 한도 여유 확보 (throttle 로 이미 burst 는 차단됨, 추가 최적화 성격)

---

## 설정값

| 항목           | 값                   |
| -------------- | -------------------- |
| 손절 기준      | 최고점 대비 10% 하락 |
| 가격 확인 주기 | 1분                  |
| 매수 방식      | 지정가 (매도호가 — 사이드바에서 시장가 전환 가능) |
| 매도 방식      | 시장가 (청산 속도 우선) |
| 장 운영 시간   | 평일 09:00 ~ 15:30   |
| 장 전 준비     | 평일 08:30 ~ 09:00 (조회·후보 사전 선정, 매매는 개장 후) |

### 일 단위 단기 매매 (ETF 방향 매매)

| 항목                | 값                                                          |
| ------------------- | ----------------------------------------------------------- |
| 대상                | 코스피200 지수 ETF (상승) / 인버스 ETF (하락) — ETF 로 제한 |
| 방향 판정 시점      | 장전 08:30~09:00 매 1분 재판정 + 09:00 개장 직후 최종 확정  |
| 방향 판정 신호      | 갭 0.50 · 전일등락(평균회귀) 0.25 · 이평선 0.15 · 3일 0.10  |
| 신호 정규화         | 일간 실현변동성(20일) × 배수 — 변동성 국면에 자동 적응        |
| 매수 시점           | 개장 즉시 (09:00, 지연 0분 — 사이드바에서 조절 가능)        |
| 진입 마감           | 09:30 (이후 신규 진입 없음 — 사용자 '교체' 만 예외, 청산은 종일) |
| 부분 체결           | 잔량 취소 확인 후 남은 예산으로 즉시 재주문 (최대 3회)        |
| 배정 자금 (씨드)    | 300만원 (사이드바 조절 — 변경 시 자금 풀 재설정)            |
| 진입 예산           | min(자금 풀 × **변동성 타깃 비율**, 주문가능금액) — 비율 = min(1, 3.0% ÷ max(20일, 5일) σ), 풀에 실현손익이 누적(복리) |
| 손익 정산           | 체결 조회 기반 실제 체결가·제비용 (주문가 근사 아님)         |
| 보유 기간           | 1일 (다음 거래일 개장 시 청산 후 그날 방향으로 재진입)      |
| 손절                | 매수가 대비 **-2.5σ** (진입 시점 실현변동성 배수, 5~15% 클램프) |
| 최고가 청산         | 매수 이후 최고가 대비 **-2.0σ** (사이드바에서 배수·클램프·고정% 전환) |
| 당일 마감 강제청산  | 옵션 (ON 시 15:15 전량 청산 — 오버나이트 미보유)            |
| 재진입 차단         | **그날 산 포지션**의 손절·최고가·마감 청산 시 당일 재진입 금지 (다음 거래일 재개). 전 거래일 포지션이 개장 갭으로 걸린 청산은 차단하지 않음 |
| 슬롯 분리           | 자체 원장(진입가·수량·최고가) + 겹치는 종목은 대체 ETF 로 회피 |

---

## 파일 구조

```
stock_trader/
├── main.py              # 진입점 (트레이더 + 대시보드 동시 구동)
├── config.py            # 설정값 (손절%, 주기, URL 등)
├── start.sh             # 실행 스크립트
├── stop.sh              # 종료 스크립트
├── deploy/
│   ├── README.md            # 운영 서버(EC2) 평일 장중 가동 — 스케줄러·systemd·텔레그램 설정 절차
│   └── stock-trade.service  # systemd 유닛 (기동 전 코드 갱신 → start.sh → 부팅 알림, 종료 시 stop.sh)
├── core/
│   ├── kis_api.py       # KIS API 호출 (인증, 잔고조회, 현재가, 예상체결가, 매도주문, 매수후보 탐색)
│   ├── trader.py        # Trader 클래스 (전략 주입, 매도/매수 루프 실행, 단기 매매 처리, 보유 분리)
│   ├── logger.py        # 로깅 유틸리티
│   ├── etf_universe.py  # 단기 매매 ETF 유니버스 (방향별 후보 + 대체 ETF 우선순위)
│   ├── market_direction.py  # 장 전 시장 방향 판정 (지수 일봉 추세 + 장전 예상체결가 갭)
│   ├── short_term.py    # 일 단위 ETF 방향 매매 — EtfDayTradeStrategy + 자체 원장·슬롯 헬퍼
│   ├── rebalance/       # 월 리밸런싱 (docs/rebalance-design.md)
│   │   ├── universe.py      # 자산 키 → 신호 · 주문 종목 (K N G B + C)
│   │   ├── strategy.py      # 목표 비중 순수 함수 — 백테스트 _check_alloc_long 과 같은 코드
│   │   ├── planner.py       # 정수 주 주문 계획 순수 함수 (floor + 탐욕 보정 · 매도 먼저)
│   │   ├── ledger.py        # 슬리브 원장 data/rebalance.json — 원자적 저장 · intent · 계좌 대조
│   │   └── executor.py      # 지정가 주문 · 체결 확인 · 잔량 취소 · 재주문 · 원장 반영
│   ├── winter.py        # 겨울 보유 · 변동성 비례 — 규칙 · 주간 계획 · 슬리브 원장 순수 함수 (조회 전용)
│   └── strategy/
│       ├── base.py                        # BuyStrategy / SellStrategy ABC
│       ├── _activate.py                   # 전략 레지스트리 + 활성 전략 팩토리 (settings.json 반영)
│       ├── buy/
│       │   ├── _pool.py                   # 모멘텀 전략 공통 풀 (시총 ∩ 일간등락률 + 보충)
│       │   ├── _indicators.py             # 기술 지표 헬퍼 (sma, rsi)
│       │   ├── volume_momentum.py         # 주간등락률·PER·EPS 가중 티어 (legacy)
│       │   ├── high_proximity.py          # 4주 신고가 근접도·PER 필터
│       │   ├── technical_momentum.py      # 이평선 정배열·RSI 필터 + 거래량폭증·20일수익률 티어
│       │   ├── quality_trend.py           # 우량(EPS/PER/PBR) + 우상향(20MA>60MA·RSI≤70) — 현재 매수 실행
│       │   ├── golden_cross.py            # 5MA가 최근 N일 내 20MA 상향 돌파
│       │   ├── low_per.py                 # 시총 100 ∩ 저PER 가치주 (PER 오름차순)
│       │   └── oversold_rebound.py        # 직전 RSI≤30 + 오늘 종가 반등 + RSI 회복
│       └── sell/
│           ├── trailing_stop.py           # 트레일링 스탑 — 최고가 대비 N% 하락 시 매도 (peak 영속화)
│           ├── rsi_overbought.py          # RSI(14) ≥ rsi_max 시 매도
│           └── ma_dead_cross.py           # 단기MA < 장기MA 시 매도 (데드크로스)
├── ui/
│   └── dashboard.py     # Streamlit 대시보드 UI
├── scripts/             # 전략 검증 도구 (조회 전용 — 주문 없음)
│   ├── boot_notify.py        # 부팅 알림 — 대시보드 주소(공인 IP) 이메일(SNS)·텔레그램 + 코드 갱신 결과 + 휴장일 자동 종료
│   ├── update_code.py        # 부팅 시 코드 갱신 — origin/main 을 서버 Python 회귀 테스트로 검증한 뒤에만 ff 반영
│   ├── rebalance.py          # 🔴 월 리밸런싱 CLI (init · deposit · dividend · status · plan · execute) — execute 만 주문을 낸다(y 확인 필수)
│   ├── _test_rebalance.py    # 리밸런싱 회귀 (가짜 브로커, API 불필요)
│   ├── winter.py             # ❄️ 겨울 보유 주간 계획 CLI (init · plan · status · adjust) — 조회 전용, 주문은 사람이
│   ├── _check_seasonal_long.py # 겨울 보유 18년 검증 (도구 함수 그대로 · 시가 체결 · 정수 주 · 겨울별 표)
│   ├── _test_winter.py       # 겨울 보유 회귀 (주문 함수 호출 시 실패하는 가짜 브로커)
│   ├── _test_direction.py    # 방향 판정 순수 로직 회귀 테스트 (API 불필요)
│   ├── _check_weights.py     # 신호별 적중률·상관·포화율
│   ├── _check_reversion.py   # 평균회귀 검증 + 무작위 가중치 한계효과
│   ├── _check_oos.py         # 표본 외 검증 (train/test 분할 + 지수 교차 확인)
│   ├── _calibrate_norm.py    # 정규화 배수 재산정
│   ├── _simulate_july.py     # 자금 곡선 시뮬레이션 (시드·기간 상수로 조절)
│   ├── _check_open_drift.py  # 개장 직후 진입 지연 효과 (1분봉 실측 + 분 단위 폴링 재현)
│   ├── _watch_premarket.py   # 장전 08:25~09:02 예상체결가 실시간 관측 (갭 신호 실장 확인)
│   ├── _compare_hold_mode.py # 1일 보유 vs 당일 마감 청산 비교 (구간 분해 포함)
│   ├── _check_exit_rules.py  # 청산 규칙 22종 비교 (train/test 분리 + 청산 건별 검증)
│   ├── _check_vol_estimator.py # σ 추정치 비교 (표준편차 vs MAD)
│   ├── _test_exit_thresholds.py # 변동성 배수 청산선 순수 로직 회귀
│   ├── _simulate_recent.py   # 최근 30거래일 일자별 시뮬레이션 (매수 종목·자산 표)
│   ├── _compare_reentry_block.py # 재진입 차단 규칙 비교 (사유만 vs 그날 산 포지션만 · 청산선 여유별)
│   ├── _test_reentry_block.py # 재진입 차단 순수 로직 + 10-19 재현 + 트레이더 사이클 회귀
│   └── _test_rejudge.py      # 장전 매분·개장 직후 재판정 순수 로직 + 메인 루프 배선 회귀
├── logs/
│   ├── trader.log       # 트레이더 실행 로그 (자동 생성)
│   └── startup.log      # 프로세스 시작 출력 (자동 생성)
├── data/
│   ├── rebalance.json       # 리밸런싱 슬리브 원장 (init 으로 생성 — 현금 · 보유 · intent · 입금 · 분배금 · 이력)
│   ├── winter.json          # 겨울 보유 슬리브 원장 (원금 · 시작일 · KIS 에서 수집한 체결 · 조정 · 지난 계획)
│   ├── buy_candidates.json  # 매수 후보 탐색 결과 (시작 시 자동 생성)
│   ├── peak_prices.json     # 종목별 최고가 (재시작 시 복원용)
│   └── trade_history.json   # 매수/매도 거래 이력
├── .env                 # API 키 (git에 올리면 안됨)
├── requirements.txt
└── README.md
```

> `scripts/` 실행은 프로젝트 루트에서 `PYTHONPATH=. .venv/bin/python scripts/_test_direction.py` 형태로 합니다.
> `_test_direction.py` 만 API 없이 돌고, 나머지는 KIS 조회를 사용합니다 (주문은 어느 것도 하지 않습니다).

---

## 시작 전 필수 준비

### 1. 한국투자증권 계좌 개설

1. "한국투자" 앱 설치 후 비대면 계좌 개설
2. **종합매매계좌(위탁계좌)** 선택 (CMA는 안됨)
3. 앱/홈페이지에서 온라인 ID 생성 후 계좌 연결

### 2. KIS Developers API 신청

1. [apiportal.koreainvestment.com](https://apiportal.koreainvestment.com) 접속
2. 한국투자증권 홈페이지 > Open API 서비스 신청
3. **APP Key / APP Secret 발급**
4. 모의투자 계좌도 별도 신청 (테스트용)

### 3. `.env` 파일 설정

실전·모의투자 키를 **분리**해서 넣습니다. `config.py` 의 `IS_MOCK` 값에 따라 알맞은 키 세트가 자동 선택되므로, 한 번 넣어두면 전환 시 키를 바꿔치기할 필요가 없습니다.

```
# 실전투자 (IS_MOCK=False 일 때 사용)
APP_KEY=실전_앱키
APP_SECRET=실전_앱시크릿
ACCOUNT_NO=실전_계좌번호       # 예: 12345678-01

# 모의투자 (IS_MOCK=True 일 때 사용 — 한국투자증권이 모의투자용으로 별도 발급)
MOCK_APP_KEY=모의_앱키
MOCK_APP_SECRET=모의_앱시크릿
MOCK_ACCOUNT_NO=모의_계좌번호

# 운영 서버 부팅 알림 (선택 — deploy/README.md §2, 설정된 채널로만 보낸다)
NOTIFY_SNS_TOPIC_ARN=arn:aws:sns:ap-northeast-2:<계정ID>:stock-trade-alerts
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_CHAT_ID=123456789
```

> 모의투자는 **실전과 다른 별도 APP Key/Secret/계좌번호**가 필요합니다 (실전 키로 모의 서버 접속 불가).
> `MOCK_*` 가 없으면 단일 키(`APP_KEY` …)로 fallback 하지만, 모의 서버에는 모의 키만 인증되므로 권장하지 않습니다.
> **실전 모드는 절대 `MOCK_*` 를 읽지 않으므로**, 모의 키가 실거래에 새어 들어갈 위험은 없습니다.

---

## 실행 방법

### 1. 가상환경 생성 및 패키지 설치 (최초 1회)

Python 3.14 기준 `.venv` 가상환경을 사용합니다.

```bash
# Python 3.14 설치 (Homebrew)
brew install python@3.14

# 가상환경 생성 + 패키지 설치
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2. 스크립트로 실행

```bash
# 실행 (백그라운드)
./start.sh

# 종료
./stop.sh
```

실행 후 브라우저에서 `http://localhost:8501` 로 접속합니다.

| 명령         | 설명                                                                     |
| ------------ | ------------------------------------------------------------------------ |
| `./start.sh` | 트레이더 + 대시보드를 백그라운드로 실행. 이미 실행 중이면 중복 실행 방지 |
| `./stop.sh`  | 실행 중인 트레이더 종료                                                  |

> 실행 중 오류는 `logs/startup.log` 파일에서 확인할 수 있습니다.

> **운영 서버(EC2)** 는 systemd 가 부팅 때 `start.sh` 를 실행하고, 평일 08:20~15:40 에만 켜집니다. 설정 절차와 배포 명령(`git pull && sudo systemctl restart stock-trade`)은 [deploy/README.md](deploy/README.md) 를 봅니다.

### 스크립트 실행 권한 설정 (최초 1회)

처음 클론하거나 권한이 없는 경우:

```bash
chmod +x start.sh stop.sh
```

### 겨울 보유 주간 계획 (조회 전용 — 주문은 앱에서 직접)

```bash
.venv/bin/python -m scripts.winter init --capital 4000000   # 처음 한 번 (이날부터의 069500 체결을 원장에 넣는다)
.venv/bin/python -m scripts.winter plan                     # 매주 금요일 장 마감 뒤 ~ 월요일 08:30 전
.venv/bin/python -m scripts.winter status                   # 슬리브 평가 · 체결 기록
.venv/bin/python -m scripts.winter adjust --amount 41000 --kind dividend --reason "1월 분배금"
```

`plan` 이 보여 주는 주문(종목 · 매수/매도 · 수량 · 지정가)을 한국투자 앱에 주문일 **08:20~09:00 일반 지정가 주문**(08:20 접수 시작 · 08:30~09:00 동시호가 · 09:00 시가 체결) 또는 **예약주문**(15:40 ~ 다음 영업일 07:30, 23:40~00:10 불가)으로 넣는다. 주문 구분은 '지정가'. 체결은 다음 `plan` 이 KIS 에서 자동으로 모은다.

### 운영 로그 점검 (조회 전용)

```bash
.venv/bin/python -m scripts.check_logs              # 가장 최근 개장일 상세 (실행 버전 확인 포함)
.venv/bin/python -m scripts.check_logs 2026-10-16   # 특정 날짜
.venv/bin/python -m scripts.check_logs --days 10    # 최근 개장일 10일 요약표
```

### 대시보드 기능

| 기능             | 설명                                                                              |
| ---------------- | --------------------------------------------------------------------------------- |
| 장 상태          | 현재 장 운영 여부 표시                                                            |
| 보유 종목 테이블 | 현재가, 최고가, 수익률, 최고가 대비 하락률 실시간 표시 + 종목별 **자동매도** 체크박스 (체크된 종목만 매도 실행). 단기 매매 물량은 차감되어 표시 |
| 상태 컬럼        | 🟢 정상 / 🟡 주의 / 🟠 손절 임박 / 🔴 손절 실행                                   |
| 단기 매매        | 오늘의 시장 방향(점수·신호별 근거) + ETF 후보 + 원장 기반 포지션(진입가·손절선·청산 예정) |
| 매수 후보 목록   | 전략별 그룹 표시 (primary = 매수 실행 / 보조 = view-only, 사이드바 multiselect 로 선택) |
| 매수 전략 선택   | 사이드바 selectbox: 활성 매수 전략(primary) 변경 가능 — 다음 스캔부터 즉시 반영             |
| 매도 전략 선택   | 사이드바 selectbox: 트레일링 스탑 / RSI 과열 / 이평선 데드크로스 (실시간 교체)            |
| 거래 이력        | 매수/매도 시각, 체결가, 수량, 메모 (최신순) |
| 최근 로그        | `logs/trader.log` 최근 50줄 표시                                                  |
| 자동 새로고침    | 사이드바에서 주기 설정 (기본 60초)                                                |

---

## 테스트 → 실전 전환

[config.py](config.py) 에서 한 줄만 변경 후 재시작(`./stop.sh && ./start.sh`):

```python
# 모의투자
IS_MOCK = True

# 실전투자로 전환 시
IS_MOCK = False
```

전환 시 자동으로 처리되는 것:
- KIS API 서버 (모의 `openapivts:29443` ↔ 실전 `openapi:9443`) 및 거래 tr_id (`VT...` ↔ `TT...`)
- 인증 키 세트 (`MOCK_APP_KEY ...` ↔ `APP_KEY ...`)
- 토큰 캐시 파일 (`data/.kis_token_mock.json` ↔ `.kis_token_real.json` — 서로 안 섞임)

**현재 모드 확인**: 대시보드 상단에 `🟢 모의투자(MOCK)` / `🔴 실전투자(LIVE)` 배지가 상시 표시되고,
브라우저 탭 제목(`트레이더 [모의]`/`[실전]`)과 `logs/trader.log` 시작 로그(`트레이더 시작 [모의투자]`)에도 찍힙니다.

> 반드시 모의투자로 먼저 테스트 후 실전 전환할 것

---

## 동작 흐름

```
실행
 ├─ Trader 인스턴스 생성 (BuyStrategy + SellStrategy 주입)
 │
 ├─ [초기화]
 │     ├─ SellStrategy.load() → 전략 내부 상태 복원 (예: peak_prices.json)
 │     └─ 기존 보유 종목을 _known_holdings 로 등록 (false-positive 매수 감지 방지)
 │           └─ SellStrategy.on_buy() 로 초기 상태 세팅
 │
 ├─ [1회] BuyStrategy.find_candidates() → data/buy_candidates.json 저장
 │     └─ QualityTrendBuyStrategy: 시총 100 ∩ 일간등락률 상위 50 → 종목별 PER/EPS/PBR + 80일 일봉 조회
 │       → EPS<0·PER 0~50·PBR 0~5 + 20MA>60MA·현재가>20MA·RSI(14)≤70 필터 → 4주 신고가 근접도 내림차순 상위 4
 │
 └─ 1분마다 반복 (장 운영시간 내)
      └─ 보유 종목 전체 조회
           ├─ 신규 편입 종목 감지 → trade_history.json 에 매수 기록 + SellStrategy.on_buy()
           └─ 각 종목 현재가 조회
                ├─ SellStrategy.observe() → 전략 내부 상태 갱신
                └─ SellStrategy.should_sell() 판단
                     └─ True → 시장가 전량 매도 + trade_history.json 에 매도 기록
                        (TrailingStopSellStrategy: 최고가 대비 10% 이상 하락)
```

## 확장 방법 (Strategy 패턴)

매수/매도 로직은 [core/strategy/base.py](core/strategy/base.py) 의 ABC 를 구현하여 교체할 수 있습니다.
`SellStrategy` 는 범용 훅만 노출하고, 전략별 내부 상태(최고가, RSI 지표 등)는 각 구현체가 소유·영속화합니다.

| 훅 | 호출 시점 | 기본 동작 |
| --- | --- | --- |
| `should_sell(code, current_price)` → `(bool, reason)` | 매 주기 매도 판단 | **필수 구현** (abstractmethod) |
| `observe(code, current_price)` | 매 주기 현재가 수신 시 | no-op (내부 상태 갱신용) |
| `on_buy(code, buy_price)` | 신규 매수 감지 · 시작 시 기존 보유 등록 | no-op (초기 상태 세팅용) |
| `load()` / `save()` | 시작 시 · 상태 변경 시 | no-op (영속화 필요 시 override) |
| `describe(code, current_price)` → `str` | 매 주기 로그 출력 | 빈 문자열 (상태 요약 문자열 반환) |

> **네이밍**: `check_sellable` 은 "지금 팔 수 있는 상태인가?"(수량·영업시간 등 capability 체크) 의미에 가깝고,
> 여기서 필요한 건 "지금 팔아야 하는가?"(전략의 policy 결정) 이므로 `should_sell` 을 유지합니다.

```python
# core/strategy/sell/rsi.py (예시)
class RsiSellStrategy(SellStrategy):
    def __init__(self, rsi_threshold: float):
        self.rsi_threshold = rsi_threshold
        self.history: dict[str, list[float]] = {}

    def observe(self, code, current_price):
        self.history.setdefault(code, []).append(current_price)

    def should_sell(self, code, current_price):
        rsi = compute_rsi(self.history.get(code, []))
        if rsi is not None and rsi >= self.rsi_threshold:
            return True, f"RSI 과열 ({rsi:.1f})"
        return False, ""

# main.py 에서 교체
trader = Trader(
    buy_strategy=VolumeMomentumBuyStrategy(),
    sell_strategy=RsiSellStrategy(rsi_threshold=70),
)
```

---

## 참고 링크

- KIS Developers 포털: https://apiportal.koreainvestment.com
- KIS 공식 GitHub 샘플: https://github.com/koreainvestment/open-trading-api
- 한국투자증권 고객센터: 1588-0012
