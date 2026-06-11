# Task List: FPL 주말 예상 포인트 시뮬레이터 및 원클릭 구단별 자동 완성 구현

- [x] 1. 데이터베이스 스키마 수정 및 동기화 (`update_data.py`)
  - [x] `players` 테이블에 `ep_next REAL` 컬럼 추가
  - [x] FPL API에서 `ep_next` 추출 및 데이터베이스 적재 로직 수정
  - [x] `update_data.py`를 실행하여 새로운 컬럼이 포함된 DB 갱신
- [x] 2. 백엔드 연동 및 점수 계산 로직 구현 (`app.py`)
  - [x] `fetch_all_players()`, `fetch_players_by_ids()`, `find_best_replacements()` 쿼리에 `ep_next` 추가
  - [x] 선발 11명 및 주장의 2배 점수 반영 계산용 `calculate_expected_points(starting_11, captain_id)` 구현
  - [x] `dashboard()` 라우트에서 초기 예상 점수 계산 후 템플릿에 전달
- [x] 3. 프론트엔드 UI/UX 구현 (`templates/dashboard.html`)
  - [x] 대시보드 상단에 '주말 예상 포인트 시뮬레이터' 카드 추가
  - [x] 점수별 코멘트 다르게 출력 (70점 이상 "대박 예감!", 40점 이하 "이적 필요!" 등)
  - [x] Tailwind CSS 기반의 부드러운 게이지 바 차오름 애니메이션 적용
  - [x] 포메이션 실시간 변경 시 자바스크립트(`updateLineup()`)를 통해 예상 점수 및 게이지바, 코멘트 동적 갱신
- [x] 4. 시뮬레이터 테스트 및 검증
  - [x] `test_app.py`에 예상 기대 포인트 합산 및 주장 가중치 반영 유닛 테스트 추가 및 수행 (성공)
  - [x] Flask 서버 실행 후 수동 검증 수행

- [x] 5. 원클릭 구단별 자동 완성 백엔드 구현 (`app.py`)
  - [x] `index()` 라우트에서 DB `teams` 테이블을 조회하여 템플릿으로 전달
  - [x] 구단 우선 배정 및 타 구단 후보 연동, 예산 보정이 포함된 `fill_squad_by_club()` 헬퍼 구현
  - [x] `/api/club-squad` 비동기 GET API 엔드포인트 구현
- [x] 6. 원클릭 구단별 자동 완성 프론트엔드 구현 (`templates/form.html`)
  - [x] 폼 최상단에 구단 선택 드롭다운 및 자동 완성 버튼 UI 추가
  - [x] 버튼 클릭 시 `/api/club-squad` 비동기 호출 및 반환된 선수단 ID를 각 포지션 슬롯에 일괄 바인딩하는 JS 구축
  - [x] 스쿼드 가치 및 총 예산 실시간 재연산 트리거 연동
- [x] 7. 검증 및 테스트
  - [x] `test_app.py`에 `test_api_club_squad` 유닛 테스트 설계 및 구동 (성공)
  * [x] Flask 웹 서버에서 구단별 스쿼드 자동 매핑 및 예산 보정 기능 최종 확인
