# 토마토 캘린더 폰 앱 (Kotlin)

예전 폰 앱(`phone/`, Python·Flet)을 Kotlin(Jetpack Compose)으로 옮긴 것입니다.
패키지 이름과 서명 키가 같아서 예전 앱 위에 덮어 깔면 일정과 연동 설정이 그대로 남습니다.

- `Store.kt`, `Sync.kt`, `Theme.kt`는 PC 앱의 `mycal/store.py`, `sync.py`, `theme.py`와 같은 규칙입니다. 한쪽을 고치면 다른 쪽도 고쳐야 합니다.
- `app/src/test`의 시험은 Python 쪽이 만든 결과와 똑같이 나오는지 비교합니다.
- 서명 키는 저장소에 두지 않습니다. 빌드할 때 `TOMATO_KEYSTORE`, `TOMATO_KEY_ALIAS`, `TOMATO_KEYSTORE_PASSWORD` 환경 변수로 넘깁니다.
