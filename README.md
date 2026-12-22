# HOffice

한컴오피스, Microsoft Office, LibreOffice 문서를 한곳에서 열고 편집하는 리눅스용 오피스입니다.

| 앱 | 하는 일 | 여는 형식 | 저장하는 형식 |
| --- | --- | --- | --- |
| **HOffice Writer** | 문서 | hwp hwpx hml · docx doc docm dotx dot rtf wps · odt ott fodt · txt html wpd epub | docx odt hwp hwpx doc rtf txt |
| **HOffice Present** | 발표 | pptx ppt pptm ppsx pps potx pot · odp otp fodp · show* | pptx odp ppt |
| **HOffice Matric** | 표 계산 | xlsx xls xlsm xlsb xltx · ods ots fods · csv tsv · cell* | xlsx ods xls csv |
| **HOffice Design** | 도면 | drawio dio · odg otg fodg · vsdx vsd · svg cdr wmf emf | drawio odg |

모든 앱이 PDF로 내보냅니다. Writer는 HTML(한글 문서가 아니면 EPUB도), Matric은 HTML,
Present와 Design은 PNG와 SVG로도 내보냅니다.

\* 한쇼·한셀 파일은 안쪽 구조가 OOXML인 파일만 열 수 있습니다. 옛 이진 형식은 열지 못합니다.

## 설치

Debian 13, Ubuntu 24.04 이후처럼 Python 3.11과 WebKitGTK 4.1이 있는 배포판이 필요합니다.
Word, Excel, PowerPoint, ODF 문서는 시스템에 설치된 LibreOffice가 처리합니다.

```bash
sudo apt install ./build/hoffice_1.0.0_all.deb
```

관리자 권한 없이 현재 사용자에게만 설치할 수도 있습니다.

```bash
./build/HOffice-1.0.0/install.sh
```

설치하지 않고 바로 실행하려면 다음과 같이 합니다.

```bash
./build/HOffice-1.0.0/bin/hoffice
```

## 명령줄

```bash
hoffice 보고서.hwpx 예산.xlsx          # 형식에 맞는 앱으로 열기
hoffice --app design                   # 새 도면
hoffice --hwp                          # 새 한글 문서
hoffice --convert pdf 보고서.hwp       # 창 없이 변환
hoffice --convert docx --out 결과.docx 보고서.hwp
```

## 알아 둘 점

- **한글 ↔ Word 변환은 완전하지 않습니다.** 글자, 표, 그림, 기본 서식은 옮겨지지만 머리말,
  각주, 개체 배치, 쪽 설정은 달라지거나 빠질 수 있습니다. 그래서 이 변환은 원본을 두고 사본을 만듭니다.
- 한글 문서에서는 글자와 문단 서식, 표, 그림, 찾기·바꾸기를 편집합니다. 스타일, 도형, 각주, 머리말은
  보여 주고 보존하지만 편집 기능은 아직 없습니다.
- 슬라이드 쇼는 정지 화면입니다. 화면 전환과 애니메이션은 파일에 남지만 재생하지 않습니다.
- Design은 draw.io의 기본 도형과 연결선을 읽습니다. 지원하지 않는 도형은 사각형으로 보이며,
  저장하면 원래 도형 정보를 잃을 수 있습니다.
- 인쇄는 PDF를 만들어 시스템의 PDF 보기로 넘깁니다.
- 받은 문서의 매크로는 실행하지 않습니다.

## 단축키

| 키 | 동작 |
| --- | --- |
| Ctrl+N / O / S / Shift+S / P / W | 새로 만들기 / 열기 / 저장 / 다른 이름으로 / 인쇄 / 닫기 |
| Ctrl+Z / Y | 실행 취소 / 다시 실행 |
| Ctrl+C / X / V / Shift+V | 복사 / 잘라내기 / 붙여넣기 / 글자만 붙여넣기 |
| Ctrl+F | 찾기·바꾸기 |
| Ctrl+휠, Ctrl++ / − / 0 | 확대·축소 |
| F5 / Shift+F5 | 처음부터 / 지금 슬라이드부터 쇼 (Present) |
| Ctrl+D / G / Shift+G, 화살표 | 복제 / 묶기 / 풀기, 10px 이동 (Design) |

## 개발

```bash
make run      # 소스에서 실행
make test     # 시험 (make test ONLY=hwp 처럼 고를 수 있음)
make build    # build/에 배포판 만들기
```

구조는 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), 기여 규칙은 [AGENTS.md](AGENTS.md)에 있습니다.

## 라이선스

GPL-3.0-or-later. 한글 문서 엔진 [rhwp](https://github.com/edwardkim/rhwp)와
이 프로젝트의 출발점인 [HOP](https://github.com/golbin/hop)는 MIT 라이선스입니다.
포함한 구성 요소는 [THIRD_PARTY.md](THIRD_PARTY.md)에 정리했습니다.

본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.
