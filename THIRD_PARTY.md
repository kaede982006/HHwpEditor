# 함께 쓰는 소프트웨어와 글꼴

HOffice 자체는 GPL-3.0-or-later로 배포합니다([LICENSE](LICENSE)).

## HOffice에 들어 있는 것

| 구성 요소 | 위치 | 라이선스 |
| --- | --- | --- |
| [rhwp](https://github.com/edwardkim/rhwp) 0.9.1 WebAssembly 엔진 | `hoffice/hwp/web/engine/` | MIT, Copyright (c) 2025-2026 Edward Kim ([전문](licenses/rhwp-MIT.txt)) |
| [HOP](https://github.com/golbin/hop)의 글꼴 대응표 | `hoffice/hwp/web/fonts.js` | MIT, Copyright (c) 2025-2026 Edward Kim ([전문](licenses/rhwp-MIT.txt)) |
| 아래 글꼴 | `data/fonts/` | SIL OFL 1.1 ([전문](licenses/OFL-1.1.txt)) |

rhwp 엔진은 HOP에 들어 있던 파일을 고치지 않고 가져왔습니다. 소스는 위 저장소의
`v0.9.1` 태그(커밋 `981ce66b4183b13c1a3b5907e04a8969c8c42034`)이고, 빌드 도구의 버전과
파일의 SHA-256은 [PROVENANCE.json](hoffice/hwp/web/engine/PROVENANCE.json)에 있습니다.

| 글꼴 | 출처 |
| --- | --- |
| Pretendard | Kil Hyung-jin |
| Noto Sans KR, Noto Serif KR | Google, Adobe |
| 나눔고딕, 나눔명조, 나눔고딕코딩, D2Coding | NAVER |
| 고운바탕, 고운돋움 | Yanghee Ryu |
| Spoqa Han Sans | Spoqa |

각 글꼴의 저작권 표시는 글꼴 파일의 이름표에 들어 있습니다.

## 실행할 때 쓰는 것 (들어 있지 않음)

| 구성 요소 | 쓰임 | 라이선스 |
| --- | --- | --- |
| LibreOffice | Word, Excel, PowerPoint, ODF, Visio 등의 문서 엔진과 리본 아이콘 | MPL-2.0 |
| GTK 3, Pango, cairo, PyGObject | 화면 | LGPL-2.1+ / MPL-1.1 |
| WebKitGTK | 한글 문서 화면 | LGPL-2.1+ / BSD |
| Python 3 | 실행 환경 | PSF-2.0 |

## 한글 문서 형식

본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.

HOffice는 한글과컴퓨터, Microsoft, The Document Foundation과 관계가 없습니다.
제품 이름과 상표는 각 소유자의 것입니다.
