# HOffice 구조

## 1-Pager

- **배경**: HOP는 HWP/HWPX만 여는 앱이었다. 한컴·MS·오픈 문서를 모두 다루려면 문서 엔진이 더 필요하다.
- **문제**: DOCX, XLSX, PPTX, ODF 엔진을 새로 만드는 것은 현실적이지 않다. 이미 검증된 엔진을 편집 화면에 붙여야 한다.
- **목표**: 네 앱이 한 가지 조작 방식을 쓰고, 각 형식은 그 형식을 가장 잘 아는 엔진이 맡는다.
- **하지 않는 것**: 새 OOXML/ODF 엔진, 매크로 실행, 공동 편집, macOS·Windows 지원.
- **제약**: 표준 배포판 패키지만으로 실행되고, 문서를 외부로 보내지 않는다.
- **검증**: `make test`가 실제 창과 실제 파일로 형식 변환과 편집을 확인한다.

## 엔진 세 개

| 엔진 | 맡는 문서 | 붙이는 방법 |
| --- | --- | --- |
| LibreOfficeKit | docx, xlsx, pptx, odf, vsdx, svg 등 | `core/lok_ffi.py`가 C ABI를 ctypes로 부른다. 타일을 cairo로 그린다 |
| rhwp (WebAssembly) | hwp, hwpx, hml | `hwp/view.py`의 WebKit 창에서 `hwp/web/`의 편집기가 부른다 |
| HOffice 도면 엔진 | drawio | `design/`. cairo와 Pango로 직접 그린다 |

HOP는 Tauri(Rust, TypeScript) 앱이었다. HOffice는 LibreOfficeKit과 GTK를 같은 프로세스에서 쓰려고
Python으로 새로 만들었고, HOP에서는 rhwp 엔진, 글꼴, 글꼴 대응표를 가져왔다.

## 폴더

```text
hoffice/
  __main__.py   명령줄 진입점       batch.py     창 없는 변환
  formats.py    확장자와 앱 대응표
  core/         LibreOfficeKit 연결, 전용 프로필, CSV 판별, 설정
  ui/           창, 리본, 편집 화면, 대화 상자 (앱 공통)
  apps/         Writer, Present, Matric 창
  hwp/          한글 문서 보기와 웹 편집기, 형식 변환
  design/       도면 모델, 도형, 경로, 그리기, draw.io 형식, 편집 화면
data/           스타일, 아이콘, 글꼴
packaging/      배포판 만들기
tests/          시험
```

## 지켜야 하는 약속

- **창 하나가 프로세스 하나다.** 한 문서가 멈추거나 죽어도 다른 문서는 안전하다. 새 창은 `ui/launch.py`의 `spawn`으로 띄운다.
- **보기는 `DocView`를 따른다.** 창과 리본은 엔진을 모르고 `execute`, `save`, `find` 같은 공통 메서드만 부른다.
- **LibreOffice 콜백은 다른 스레드에서 온다.** `core/engine.py`의 `_Mailbox`가 메인 루프로 옮긴다. 콜백에서 위젯을 직접 만지지 않는다.
- **열기와 저장은 작업 스레드에서 한다.** 엔진이 암호나 확인 창을 띄우면 메인 루프가 그려야 하므로, 메인 루프에서 기다리면 멈춘다.
- **`Batch=true`는 변환 프로세스에서만 쓴다.** 이 설정은 엔진 전체에 남아 이후의 대화 상자까지 막는다. 그래서 CSV는 다른 프로세스에서 ODS로 바꾼 뒤 연다.
- **엔진 프로필은 실행마다 새로 만든다.** 매크로와 외부 링크 갱신을 끄며, 사용자의 LibreOffice 설정을 건드리지 않는다.
- **HOffice가 직접 쓰는 파일(hwp, hwpx, drawio)은 `write_atomically`로 바꿔치기한다.** 저장 도중 멈춰도 원본이 남는다.
- **한글 문서 화면은 네트워크와 다른 주소로 이동할 수 없다.** 리소스는 `hoffice://` 주소로만 준다.

## rhwp 갱신

`hoffice/hwp/web/engine/`은 고치지 않는다. 새 안정 태그의 파일로 바꾼 다음 `PROVENANCE.json`의
버전, 커밋, SHA-256을 맞추고 `make test ONLY=hwp`를 돌린다.
