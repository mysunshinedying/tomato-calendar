# 토마토 캘린더

윈도우 바탕화면에 붙어 있는 달력입니다. 안드로이드 폰 앱과 함께 쓸 수 있습니다.

## 설치

1. [최신 버전](https://github.com/mysunshinedying/tomato-calendar/releases/latest)에서 `TomatoCalendar_Setup_….exe`를 받습니다. (exe가 막히면 zip을 받아 압축을 풀어주세요.)
2. 실행해서 설치합니다. 윈도우 10/11 64비트용이고, 파이썬은 없어도 됩니다.

아직 전자서명이 없어서 "Windows의 PC 보호" 창이 뜰 수 있습니다. 위 주소에서 받은 파일이면 **추가 정보 → 실행**을 누르면 됩니다.

새 버전이 나오면 앱이 알려주고, 원할 때 업데이트할 수 있습니다.

## 할 수 있는 것

- 날짜를 더블클릭해서 바로 입력 (`19:30 저녁 약속`처럼 쓰면 시간도 알아서)
- 분류 6개와 색, 분류별로 골라 보기, 이름 바꾸기
- 음력, 24절기, 공휴일 (임시공휴일도 인터넷으로 갱신)
- 생일, 기념일은 매년 또는 음력 매년 반복
- 날짜 칸에 그림 붙이기 (크기 조절, 매년 같은 날에도)
- 파스텔 테마 8개와 어두운 버전, 버튼·칸·글자 색 직접 고르기, 위쪽 그림, 스티커, 투명도
- 앱 아이콘을 내 그림으로 바꾸기
- 하루 한 번 자동 백업, 되돌리기

## 여러 기기에서 쓰기

본인의 무료 Firebase 프로젝트를 연결하면 됩니다.

- Firestore 데이터베이스를 [firebase 콘솔](https://console.firebase.google.com/)로 들어가 프로젝트를 생성한 뒤 **데이터베이스 및 스토리지 → Firestore → 데이터베이스 생성**으로 생성합니다.
- 이후 프로젝트 설정 → 서비스 계정 → **새 비공개 키 생성**으로 받은 `.json` 파일을 앱에서 고르세요. **이 파일이 있으면 누구나 내용을 볼 수 있으니 다른 사람에게 보내거나 올리지 마세요.**

## 개인정보

- 적은 내용은 내 컴퓨터(`%APPDATA%`)에만 저장됩니다. 만든 사람에게는 아무것도 전송되지 않습니다.
- 연동을 켰을 때만 본인의 Firebase로 내용을 보냅니다.
- 새 버전과 공휴일 목록을 하루에 한 번쯤 GitHub에서 확인합니다.

## 폰 앱

[최신 버전](https://github.com/mysunshinedying/tomato-calendar/releases/latest)에서 `.apk`를 받아 설치하고, PC와 같은 키 파일을 고르면 일정이 맞춰집니다.
코드는 [phone](phone)에 있습니다. 

## 직접 만들기

파이썬 3.12(x64), NSIS, MinGW-w64가 있는 윈도우에서:

```
python packaging/build.py
```

코드만 바로 실행하려면 `pip install PySide6-Essentials` 뒤에 `python app.pyw`를 실행하세요.

## 만든 사람

[@mysunshinedying](https://github.com/mysunshinedying)

개발은 Claude를 통해 바이브코딩으로 만들었습니다.
유지보수는 정기적으로 이루어질 예정입니다.

버그는 [Issues](https://github.com/mysunshinedying/tomato-calendar/issues)나 앱의 프로그램 정보에 있는 메일로 알려주세요.

## 라이선스

코드는 [MIT](LICENSE)입니다. 아이콘은 [Phosphor Icons](https://phosphoricons.com) (MIT), 글꼴은 [SUIT](https://sun.fo/suit) (OFL 1.1)입니다. 전체 목록은 [licenses](licenses)에 있습니다.

## 공휴일 고치기 (관리자용)

공휴일 목록은 매달 1일 자동으로 갱신됩니다. 자료에 아직 없는 임시공휴일은 `holidays_extra.json`에 `"20270101": "임시공휴일"`처럼 한 줄 넣고 저장하면, 몇 분 안에 `holidays.json`이 다시 만들어지고 앱에는 하루 안에 반영됩니다. 새 버전을 낼 필요는 없습니다.
