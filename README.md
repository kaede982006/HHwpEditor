# HHwpEditor

리눅스에서 한글 문서(HWP, HWPX)를 열고 편집하는 프로그램입니다.
[HOP](https://github.com/golbin/hop)의 편집 화면과 [rhwp](https://github.com/edwardkim/rhwp) 엔진을 GTK 창에서 돌립니다.

- HWP, HWPX, HML 문서 열기 (암호 문서 포함), HWP와 HWPX로 저장
- 글자·문단 모양, 스타일, 문단 번호, 표, 그림, 도형, 수식, 머리말·꼬리말, 각주·미주, 찾기·바꾸기
- PDF 내보내기와 인쇄
- 최근 문서 미리보기, 끌어다 놓아 열기, 문서마다 창 하나

## 설치

Debian 13, Ubuntu 24.04 이후처럼 Python 3.11과 WebKitGTK 4.1이 있는 배포판이 필요합니다.

```bash
sudo apt install ./build/hhwpeditor_1.0.0_all.deb
```

관리자 권한 없이 현재 사용자에게만 설치할 수도 있습니다.

```bash
./build/HHwpEditor-1.0.0/install.sh
```

설치하지 않고 바로 실행하려면 다음과 같이 합니다.

```bash
./build/HHwpEditor-1.0.0/bin/hhwpeditor
```

## 명령줄

```bash
hhwpeditor 보고서.hwpx                       # 열기
hhwpeditor --convert pdf 보고서.hwp          # 창 없이 변환 (pdf, hwp, hwpx)
hhwpeditor --convert hwpx --out 새글.hwpx 보고서.hwp
```

## 알아 둘 점

- **저장하면 사라질 내용이 있으면 먼저 묻습니다.** 엔진이 고른 형식에 담지 못하는 항목을 찾으면 그 수를 알려 줍니다.
  엔진이 스스로 알아채지 못하는 차이도 있을 수 있으니, 중요한 문서는 사본으로 작업해 주세요.
- **암호 문서는 원본에 바로 저장하지 못합니다.** `다른 이름으로 저장`에서 암호 없는 파일로 저장합니다.
- HML은 열기만 하고, 저장할 때는 HWPX나 HWP를 고릅니다.
- 인쇄와 PDF의 용지는 첫 쪽의 크기를 따릅니다. 크기가 다른 쪽은 그 용지에 맞춰 줄어듭니다.
- 함초롬체처럼 배포할 수 없는 글꼴은 들어 있지 않습니다. 컴퓨터에 없으면 비슷한 공개 글꼴로 보여 줍니다.
- 컴퓨터에 설치한 글꼴은 글꼴 목록의 `로컬 글꼴`에 나옵니다. 앱을 켠 뒤에 설치했다면 창을 새로 열어 주세요.
- 문서의 첫 글자 바로 앞에 쓰거나 문서 전체를 선택해 덮어쓰면 글꼴 같은 서식이 문서 기본값으로 돌아갑니다. 글꼴을 다시 고르면 됩니다.
- 자동 저장은 없습니다.
- 문서를 외부로 보내지 않습니다. 편집 화면은 인터넷에 접속하지 못합니다.

## 개발

```bash
make run      # 소스에서 실행
make test     # 시험 (make test ONLY=convert 처럼 고를 수 있음)
make studio   # 편집 화면(studio/)을 고친 뒤 다시 빌드, Node.js 필요
make build    # build/에 배포판 만들기
```

구조는 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), 기여 규칙은 [AGENTS.md](AGENTS.md)에 있습니다.

## 라이선스

GPL-3.0-or-later. 바탕이 된 HOP과 rhwp는 MIT 라이선스입니다.
포함한 구성 요소는 [THIRD_PARTY.md](THIRD_PARTY.md)에 정리했습니다.

본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.
