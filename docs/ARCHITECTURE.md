# HHwpEditor 구조

## 1-Pager

- **배경**: 이 프로젝트는 HOP에서 출발해 네 가지 앱을 담은 HOffice가 되었다.
- **문제**: 범위가 넓어 LibreOffice와 draw.io에 크게 기댔고, 정작 한글 문서 편집기는 HOP보다 기능이 적었다.
- **목표**: 한글 문서만 다룬다. HOP의 편집 화면 전체(메뉴, 도구 모음, 대화 상자)를 쓴다.
- **하지 않는 것**: Word·Excel·PowerPoint·도면 지원, 자체 HWP 엔진, 자동 업데이트, macOS·Windows 지원.
- **제약**: 배포판의 WebKitGTK만으로 돌아야 하고(Rust, Tauri, Node.js 불필요), 문서를 외부로 보내지 않는다.
- **구현**: HOP의 화면을 되도록 그대로 두고, Tauri와 Rust가 하던 일만 GTK/파이썬으로 바꾼다.
- **검증**: `make test`가 실제 WebKit 창에서 쓰기, 저장, 다시 열기, PDF, 닫기를 확인한다. `make studio`는 HOP의 단위 시험도 돌린다.
- **되돌리는 방법**: 문서 파일 형식은 그대로이므로 이전 커밋으로 돌아가면 된다.

## 구성

```text
studio/                 편집 화면의 소스 (TypeScript, HOP의 studio-host)
  overrides.json        rhwp-studio 가운데 HOP이 바꿔 끼우는 모듈 목록
  third_party/rhwp      rhwp 원본. make studio가 받아 오며 저장소에는 없다
hhwpeditor/
  __main__.py, app.py   명령줄, 앱(문서마다 창 하나, 두 번째 실행은 떠 있는 앱에 문서를 넘김)
  batch.py              창 없는 변환 (--convert)
  core/                 설정, 문서의 저장 상태, 파일 쓰기, 글꼴 목록
  ui/webview.py         WebKit 보기와 hhwp:// 주소
  ui/native.js          화면이 부르는 Tauri API를 /ipc/ 요청으로 바꾼다
  ui/commands.py        /ipc/ 명령 처리
  ui/window.py, dialogs.py, printing.py
  web/                  studio/의 빌드 결과. 손으로 고치지 않는다
data/engine, data/fonts rhwp WebAssembly 엔진, 글꼴
packaging/              배포판과 편집 화면 빌드
```

화면이 `invoke("이름", 인자)`를 부르면 `native.js`가 `hhwp://app/ipc/이름`에 요청하고, `Commands.run`이 답한다.
파일 내용은 JSON이 아니라 요청과 응답의 본문으로 오간다. 앱이 화면에 알릴 일은 `hhwpEmit`으로 보낸다.

## HOP에서 달라진 것

| 일 | HOP | HHwpEditor |
| --- | --- | --- |
| 파일, 창, 대화 상자 | Tauri(Rust) | `ui/commands.py`, `ui/window.py`, `ui/dialogs.py` |
| 저장할 내용 검증, 최근 문서 미리보기 | Rust의 rhwp | 화면의 WebAssembly (`studio/src/core/engine-check.ts`) |
| PDF | Rust가 SVG를 변환 | WebKit이 인쇄용 쪽을 PDF로 인쇄 (`ui/printing.py`) |
| HWPX 저장 | 지원하지 않음 | 지원. 담지 못하는 항목이 있으면 먼저 묻는다 |
| HML 열기, `--convert` | 없음 | 있음 (`studio/src/host/convert.ts`) |
| 큰 창에서 인쇄 | 빈 쪽이 하나 더 나옴 | 고침 (`studio/src/ui/print-dialog.ts`) |
| 설치된 글꼴 | 목록에는 나오지만 화면은 대체 글꼴로 그림 | 설치된 글꼴로 그림 (`studio/hop-overrides.ts`의 `useHopLocalFonts`) |
| 글꼴을 고르고 한글 쓰기 | 음절이 완성되면 원래 글꼴로 돌아감 | 고른 글꼴 유지 (`studio/src/host/input-handler.ts`) |

## 지켜야 하는 약속

- **원본은 마지막에 한 번에 바꾼다.** 화면이 내보낸 바이트를 엔진으로 다시 읽어 보고, 창 전용 임시 폴더에 받은 뒤
  `write_atomically`로 바꿔치기한다. 저장 도중 멈춰도 원본이 남는다.
- **밖에서 바뀐 파일을 말없이 덮어쓰지 않는다.** `core/documents.py`가 마지막으로 읽거나 쓴 내용과 비교한다.
- **화면은 정해 준 파일만 읽고 쓴다.** 읽기는 사용자가 연 한글 문서, 쓰기는 임시 폴더로 막는다. 새 명령도 이 경계를 지킨다.
- **화면은 네트워크에 나가지 못한다.** 모든 것을 `hhwp://`로 주고 CSP로 바깥 주소를 막는다.
- **보기는 창에 보인 뒤에 불러온다.** 숨은 상태로 불러오면 화면 크기를 0으로 알고 배율을 잘못 잡는다.
- **창을 닫을지는 화면이 정한다.** 앱은 `tauri://close-requested`만 보내고, 화면이 저장 여부를 물은 뒤 `destroy_current_window`를 부른다.

## 편집 화면 고치기

`studio/src/`를 고치고 `make studio`를 돌린다. 형식 검사와 단위 시험을 통과해야 `hhwpeditor/web/`이 바뀐다.
소스와 빌드 결과를 함께 커밋한다.

## rhwp 갱신

rhwp의 새 태그에 맞춰 `data/engine/rhwp_bg.wasm`, `studio/vendor/rhwp-core/`, `data/engine/PROVENANCE.json`의
버전·커밋·SHA-256을 함께 바꾸고 `studio/third_party/rhwp`를 지운 다음 `make studio`와 `make test`를 돌린다.
