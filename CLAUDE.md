# 작업 노트 (Claude용)

이 저장소에서 작업을 이어갈 때 먼저 읽는 파일. 공개 저장소라서 키·비밀번호·개인 연락처는 적지 않는다.
짝꿍 앱 에그투두(github.com/mysunshinedying/egg-todo)에도 같은 형식의 노트가 있다.

## 사용자와 일하는 방식
- 한국어, 존댓말 섞인 편한 말투(반말로만 말하지 않는다. 사용자가 반말을 싫어함). 짧고 솔직하게. 안 되는 건 "안 된다"고만 하고 다른 핑계를 대지 않는다.
- 사용자가 따로 부탁하기 전에는 말의 단위·문장 정확성을 지적하지 않는다.
- 느린 앱을 아주 싫어한다. 시작 속도와 반응 속도를 늘 챙긴다.
- PC 앱은 Python(PySide6). 폰 앱은 Kotlin(사용자가 Kotlin은 읽을 수 있어서 유지보수에 낫다고 정함). node는 쓰지 않는다.
- 사용자가 GitHub에서 README를 직접 고치기도 한다. 커밋 전에 항상 `git pull` 하고, 사용자가 쓴 문장은 그대로 둔다.
- 프로그램 정보 문구는 사용자가 쓴 그대로 쓴다 (`mycal/about.py`, 폰은 `Ui.kt`의 `About`).

## 꼭 지킬 것
- Firebase 서비스 계정 키(.json)와 안드로이드 서명 키(upload.jks, 비밀번호)는 저장소·채팅에 절대 올리지 않는다. 서명 키는 사용자가 따로 보관한다.
- 릴리스 공개(Publish)는 사용자가 한다. Claude는 초안(draft)까지만 만든다. 이 환경에서는 릴리스 초안을 지우거나 고칠 권한이 없다.
- 다른 사람에게 닿는 일(메일, 게시 등)은 먼저 묻는다. 메일 주소를 mailto 링크로 만들지 않는다.

## 구조
- `mycal/` PC 앱. `view.py`(달력 창, 직접 그림), `panels.py`(일정 창·설정 메뉴), `store.py`(SQLite), `sync.py`(Firestore REST, 표준 라이브러리만), `theme.py`(테마 8개 + 직접 고른 색), `holidays.py`(공휴일 갱신), `updater.py`(GitHub 릴리스 확인 → setup.exe /S /UPDATE).
- `android/` 폰 앱(Kotlin, Jetpack Compose, 위젯은 Glance). 자세한 것은 `android/README.md`.
- `phone/` 예전 폰 앱(Python·Flet). Kotlin으로 옮겨서 더는 안 쓴다. 사용자 확인 뒤 지울 예정.
- `packaging/` 설치 파일 만들기: 임베디드 Python 3.12 + PySide6, C 런처, NSIS. `app.json`의 version이 앱 버전.
- `holidays.json` 공휴일 표. `.github/workflows/holidays.yml`이 매달 `packaging/make_holidays.py`로 다시 만든다. 앱은 하루 한 번 raw 주소에서 받는다.

## 동기화 규칙 (PC·폰 공통, 어기면 예전 버전과 연동이 깨진다)
- Firestore `events` 컬렉션, 문서마다 date/name/time/cat/created/updated/deleted + 서버 시각 `at`. 늦게 고친 쪽(updated)이 이긴다.
- 일정이 아닌 공유 값은 "지운 일정"(deleted=1, date=0001-01-01)인 숨은 줄에 JSON으로 넣는다: `category-names`(분류 이름), `repeat-rules`(매년·음력 반복), `theme-info`(PC 테마, 폰의 "PC와 같게"용).
- `store.py`·`sync.py`·`theme.py`(Python)와 `Store.kt`·`Sync.kt`·`Theme.kt`(Kotlin)는 같은 규칙이다. 한쪽을 고치면 다른 쪽도 고친다.
- 음력 반복은 days.json 범위(2010~2050) 안에서만 된다.

## 시험
- PC: `QT_QPA_PLATFORM=offscreen`으로 창을 띄워 그림을 찍어 확인. 윈도우 동작은 GitHub Actions `release.yml`의 `packaging/check.ps1`(실제 설치·실행·업데이트·제거).
- 폰: `android/app/src/test`가 Python이 만든 기준 자료(/tmp/ref, `phone/src/core`의 Python 코드로 생성)와 결과를 비교하고, 가짜 Firestore로 PC(Python)와 주고받는다. 화면은 Compose Desktop으로 컴퓨터에서 그려 확인했다(작업 공간의 별도 프로젝트). 위젯은 컴퓨터에서 못 그리므로 사용자 캡처로 확인.
- 실제 폰 에뮬레이터는 이 환경에서 못 돌린다. 폰 쪽은 "실제 폰에서는 확인 못 함"을 꼭 말한다.

## 릴리스
- PC: `packaging/app.json` 버전 올리기 → push → Actions의 release.yml을 `workflow_dispatch`, version 입력 → 초안 생성 → 사용자가 설명 붙이고 Publish. 앱이 자동으로 업데이트 알림.
- 폰: 서명 키로 `assembleRelease`(키는 환경 변수 `TOMATO_KEYSTORE` 등으로). APK는 사용자에게 파일로 주고, 사용자가 릴리스에 직접 첨부한다.
- 버전 번호: 앞으로 PC와 폰을 같은 번호로 맞춘다. 폰은 이름(versionName)은 같게 두고 내부 번호(versionCode)만 올려도 된다(지금 14 = 1.0.7).
- 릴리스 설명은 한국어로 "새 기능 / 고친 점 / 알아두기" 형식으로 정리해서 사용자에게 준다.

## 지금 상태 (2026-12-23)
- 공개된 최신: PC v1.0.5. (짝꿍 앱 브로콜리 스케줄러: github.com/mysunshinedying/broccoli-scheduler, 바탕화면에 같이 붙으면 브로콜리가 캘린더 바로 위에 선다)
- v1.0.6 초안: PC는 테마를 연동으로 올리는 기능(폰이 따라가게). 폰은 Kotlin 1.0.6(versionCode 13: 화면 색, 다크 모드, 위젯 4종, 위젯 밝기·투명도, 30분마다 백그라운드 동기화). APK는 사용자가 릴리스에 첨부.
- v1.0.7: 폰도 1.0.7(versionCode 14, 4×2 위젯이 앱을 다녀온 뒤 달력이 사라지던 것 — 양쪽 폭을 비율 대신 실제 크기 SizeMode.Exact·LocalSize로). APK는 사용자가 릴리스에 첨부. PC: Win+D 뒤 다른 프로그램 창(항상 위·작업 표시줄에 안 보이는 에그투두 포함)을 꺼내도 캘린더가 위에 남던 문제. `winpin.someone_else_in_front`: 앞에 있는 창이 다른 프로그램이면 '바탕화면 보기' 상태를 끝낸다. 브로콜리 winpin도 같은 코드.

## 할 일
- `phone/`(Python 폰 앱) 지우기 (사용자 확인 뒤).
- 폰 프로그램 정보의 "개발은 Python으로…" 문구를 바꿀지 사용자에게 답 받기.

## 하지 않기로 한 것
- 날짜 칸 그림을 폰·다른 PC와 연동 (무거워서 추천 안 함, 지금은 그 PC에만 저장).
- "일정 되돌리기" 이름 바꾸기 (보류).
- 캘린더에 에그투두 마감 표시 (안 하기로 함).
