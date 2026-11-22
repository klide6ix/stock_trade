"""월 리밸런싱 모듈 — 저회전 다자산 배분 (설계: docs/rebalance-design.md).

  universe  자산 키 → 신호 · 주문 종목
  strategy  목표 비중 (순수 함수, 백테스트 `scripts/_check_alloc_long.py` 와 같은 코드)
  planner   정수 주 주문 계획 (순수 함수)
  ledger    슬리브 원장 `data/rebalance.json` — 원자적 저장 · intent · 계좌 대조
  executor  주문 · 체결 확인 · 재주문 · 원장 반영

CLI 는 `scripts/rebalance.py`.
"""
