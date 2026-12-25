# 온다듬 (one-dadeum)

내 폰을 온전히 다듬다, ON. USB로 연결한 안드로이드 폰의 설정을 컴퓨터에서 바꾼다.

- 카메라 촬영음 끄기 (갤럭시 전용)
- 화면 전환 빠르게 하기
- 안전하게 마무리: 개발자 옵션 끄기, 보안 위험 자동 차단 켜기, USB 디버깅 끄기

## 실행

[최신 릴리즈](https://github.com/kuri-dev9/OneDadeum/releases/latest)에서 내려받는다.

| | 파일 | 여는 법 |
|---|---|---|
| 맥 | `OneDadeum-mac-….zip` | 압축을 풀고 `온다듬` 실행 |
| 윈도우 10·11 | `OneDadeum-windows-….zip` | 압축을 모두 풀고 `온다듬.exe` 실행 |

검은 창 없이 브라우저 화면만 뜬다. 창을 닫거나 "끝내기"를 누르면 몇 초 뒤 프로그램도 종료된다.
처음 실행할 때는 연결 도구(adb)를 받으므로 인터넷이 필요하다.

서명하지 않은 앱이라 다른 컴퓨터에서는 처음 한 번 확인 창이 뜰 수 있다.

- 맥: 시스템 설정 → 개인정보 보호 및 보안 → "확인 없이 열기"
- 윈도우: "추가 정보" → "실행"

윈도우에서 폰을 찾지 못하면 제조사 USB 드라이버(갤럭시는 삼성 통합 USB 드라이버)를 설치한다.

## 개발

- `src/one_dadeum.py`: 프로그램 본체 (Python 기본 라이브러리만 사용)
- `src/page.html`: 화면과 사용법 카드
- `packaging/`: 맥·윈도우 실행부와 아이콘
- `./build.sh`: `dist/`를 새로 만든다 (맥에서 실행)
- `./release.sh 설명.md`: 빌드해서 릴리즈로 올린다. 먼저 `src/one_dadeum.py`의 `VERSION`을 올리고 커밋한다

내려받은 파일은 맥은 `~/Library/Application Support/one-dadeum`, 윈도우는 `%LOCALAPPDATA%\one-dadeum`에 둔다.
