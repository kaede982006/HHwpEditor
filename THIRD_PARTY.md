# 함께 쓰는 소프트웨어와 글꼴

HHwpEditor 자체는 GPL-3.0-or-later로 배포합니다([LICENSE](LICENSE)).

## 들어 있는 것

| 구성 요소 | 위치 | 라이선스 |
| --- | --- | --- |
| [HOP](https://github.com/golbin/hop) 0.5.6의 편집 화면(studio-host) | `studio/`, 빌드 결과는 `hhwpeditor/web/` | MIT, Copyright (c) 2025-2026 Edward Kim ([전문](licenses/rhwp-MIT.txt)) |
| [rhwp](https://github.com/edwardkim/rhwp) 0.9.1 편집기(rhwp-studio) | 빌드 결과 `hhwpeditor/web/` | 위와 같음 |
| rhwp 0.9.1 WebAssembly 엔진 | `data/engine/`, `studio/vendor/rhwp-core/` | 위와 같음. 엔진에 든 Rust 라이브러리는 [별도 목록](licenses/rhwp-THIRD_PARTY_LICENSES.md) |
| [@tauri-apps/api, plugin-dialog, plugin-fs](https://github.com/tauri-apps) | 빌드 결과 `hhwpeditor/web/` | MIT 또는 Apache-2.0, Copyright Tauri Programme within The Commons Conservancy |
| [@noble/hashes](https://github.com/paulmillr/noble-hashes) | 빌드 결과 `hhwpeditor/web/` | MIT, Copyright (c) 2022 Paul Miller |
| 아래 글꼴 | `data/fonts/` | 표에 적은 라이선스 |

HOP은 커밋 `17dcacf`의 소스를 가져와 고쳤습니다. 고친 내용은 [구조 문서](docs/ARCHITECTURE.md#hop에서-달라진-것)에 있습니다.
rhwp는 `v0.9.1` 태그(커밋 `981ce66b4183b13c1a3b5907e04a8969c8c42034`)를 고치지 않고 씁니다. 빌드 도구의 버전과 파일의
SHA-256은 [PROVENANCE.json](data/engine/PROVENANCE.json)에 있습니다.

### 글꼴

| 글꼴 | 출처 | 라이선스 |
| --- | --- | --- |
| Pretendard | Kil Hyung-jin | SIL OFL 1.1 ([전문](licenses/OFL-1.1.txt)) |
| Noto Sans KR, Noto Serif KR | Google, Adobe | SIL OFL 1.1 |
| 나눔고딕, 나눔명조, 나눔고딕코딩, D2Coding | NAVER | SIL OFL 1.1 |
| 고운바탕, 고운돋움 | Yanghee Ryu | SIL OFL 1.1 |
| Spoqa Han Sans | Spoqa | SIL OFL 1.1 |
| Latin Modern Math (수식) | GUST e-foundry | [GUST Font License](https://www.gust.org.pl/projects/e-foundry/licenses) |

각 글꼴의 저작권 표시는 글꼴 파일의 이름표에 들어 있습니다. HOP에 있던 Cafe24, 행복고흥(Happiness Sans) 글꼴은
OFL이 아닌 별도의 무료 글꼴 조건을 따르므로 넣지 않았습니다.

## 실행할 때 쓰는 것 (들어 있지 않음)

| 구성 요소 | 쓰임 | 라이선스 |
| --- | --- | --- |
| GTK 3, PyGObject | 창과 대화 상자 | LGPL-2.1+ |
| WebKitGTK, libsoup | 편집 화면, 인쇄 | LGPL-2.1+ / BSD |
| fontconfig | 설치된 글꼴 목록 | MIT 계열 |
| Python 3 | 실행 환경 | PSF-2.0 |

## 한글 문서 형식

본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.

HHwpEditor는 한글과컴퓨터와 관계가 없습니다. 제품 이름과 상표는 각 소유자의 것입니다.
