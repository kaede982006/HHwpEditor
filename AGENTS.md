# HHwpEditor 작업 지침

HHwpEditor는 리눅스용 한글 문서(HWP, HWPX) 편집기다. Python 3.11+, GTK 3, WebKitGTK를 쓰고, 편집 화면은 HOP의 TypeScript다.
구조와 지켜야 하는 약속은 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)에 있다.

## 하지 말 것

- `data/engine/`과 `studio/vendor/`(rhwp 원본), `hhwpeditor/web/`(빌드 결과)을 손으로 고치지 않는다.
- 문서 내용, 비밀번호, 토큰을 기록(log)하지 않는다.
- 사용자가 분명히 요청하지 않으면 커밋, 버전 변경, 태그 이동, 강제 푸시, 이력 수정을 하지 않는다.
- 관계없는 작업 트리 변경을 건드리지 않는다.
- 재배포가 금지된 글꼴(한컴, Microsoft)을 넣지 않는다.

## 계획

작은 수정은 주변 코드를 읽고 바로 한다. 크거나 모호하거나 배포에 영향을 주는 일은 먼저 짧은 1-Pager
(배경, 문제, 목표, 하지 않는 것, 제약, 구현, 검증, 되돌리는 방법)를 쓴다.

## 코드

- 고치기 전에 주변 코드를 읽는다. 숨은 동작보다 드러나는 코드를 쓴다.
- 파일 접근과 엔진 호출 같은 부작용은 경계(`core/`, `ui/commands.py`)에 둔다.
- 중복이 실제로 생겼을 때만 추상화한다.
- 새 파일에는 `SPDX-License-Identifier: GPL-3.0-or-later`를 적는다.
- 권장 크기: 파일 300줄, 함수 50줄, 매개변수 5개. 창(`window.py`)처럼 상태가 한데 묶인 파일은 넘을 수 있다.

## 검증

```bash
make test              # 전부
make test ONLY=convert # 이름에 convert가 든 시험만
make studio            # 편집 화면을 고쳤을 때 (형식 검사, 단위 시험, 빌드)
make build             # 배포판
```

시험은 화면 밖에 실제 창을 띄우므로 디스플레이가 필요하다. 입력, 저장, 창 닫기를
고쳤다면 관련 시험을 여러 번 돌려 경쟁 상태가 없는지 본다.
