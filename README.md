# 네이버 예약 빈자리 알림 (무료 + 아이폰 푸시)

`당일 제외`, **당일+1일 ~ 당일+25일**(KST 기준) 구간에서 매진이 아닌 예약 가능한 날짜/시간이 발견되면 **아이폰으로 무료 푸시 알림**을 보냅니다.
- 별도 패키지 설치 불필요 (Python 표준 라이브러리만 사용)
- 브라우저/셀레니움 없이 네이버 예약 공개 API(`api.booking.naver.com`)를 직접 조회해 가볍고 빠름
- 중복 알림 방지 (`state.json`에 이전 예약 가능 슬롯을 저장하고, **새로 열리거나 잔여석이 늘어날 때만** 알림 전송)

---

## 1. 아이폰 무료 알림 설정 (`ntfy` 추천 — 회원가입 불필요)

1. 아이폰 App Store에서 무료 앱 **`ntfy`** 설치
2. 앱 실행 → **`+`** 버튼 → 남들이 추측하기 어려운 **비밀 토픽명** 입력 (예: `chiikawa-ys-948271-myalert`) 후 Subscribe
3. [config.example.json](config.example.json)을 복사해 `config.json`으로 저장하고, `ntfy_topic`에 위 토픽명을 입력

> 참고: `ntfy.sh`는 토픽명만 알면 누구나 구독/전송할 수 있으므로 영문+숫자를 섞은 길고 예측 불가능한 이름을 쓰세요.

### 알림 테스트
```powershell
cd naver_booking_watcher
python check_booking.py --test-notify
```
아이폰에 테스트 알림이 오고, 탭했을 때 네이버 예약 페이지가 열리면 성공입니다.

---

## 2. 백그라운드 자동 실행 (둘 중 편한 무료 방법 선택)

### 방법 A. 내 Windows PC 백그라운드 (작업 스케줄러)
PC가 켜져 있을 때 5분마다 창 없이 조용히 실행됩니다.
```powershell
cd naver_booking_watcher
.\setup_task_scheduler.ps1 -IntervalMinutes 5
```
삭제/중지:
```powershell
Unregister-ScheduledTask -TaskName 'NaverBookingWatcher' -Confirm:$false
```

### 방법 B. GitHub Actions (완전 무료 클라우드 — PC 꺼져도 24시간 작동)
1. GitHub에 **Private 저장소** 생성 후 이 폴더 파일 업로드
2. `github_actions_workflow.yml`을 저장소의 `.github/workflows/check_booking.yml` 위치로 복사
3. GitHub 저장소 **Settings → Secrets and variables → Actions → New repository secret**에서:
   - `NTFY_TOPIC`: 아이폰에 등록한 비밀 토픽명 추가
4. `Actions` 탭에서 워크플로우 활성화 (수동 `Run workflow`로 1회 테스트 가능)

---

## 3. 수동 실행 옵션
```powershell
python check_booking.py --dry-run --verbose   # 알림 없이 25일치 전체 상태 확인
python check_booking.py --test-notify         # 아이폰 테스트 알림 발송
python check_booking.py                       # 실제 체크 + 조건 충족 시 알림
```
