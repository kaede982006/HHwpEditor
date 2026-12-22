// 한컴·MS 글꼴 이름을 재배포 가능한 글꼴로 대신한다. 같은 이름의 글꼴이
// 설치되어 있으면 그것을 먼저 쓴다. 대응표는 HOP(MIT, Edward Kim)에서 가져왔다.
// SPDX-License-Identifier: GPL-3.0-or-later AND MIT
const SUBSTITUTES = {
  'NotoSansKR-Regular': ['함초롬돋움', '함초롱돋움', '한컴돋움', '새돋움', 'HY그래픽', 'HYGraphic-Medium', 'HY그래픽M', 'HY중고딕', '돋움', '돋움체', '굴림', '새굴림', 'Noto Sans KR', '휴먼고딕'],
  'NotoSerifKR-Regular': ['함초롬바탕', '함초롱바탕', '한컴바탕', '새바탕', 'HY신명조', '바탕', 'Palatino Linotype', 'Noto Serif KR', '휴먼명조'],
  'NotoSansKR-Bold': ['HY헤드라인M', 'HYHeadLine M', 'HYHeadLine Medium', 'HY견고딕', 'HYGothic-Extra', '양재튼튼체B', '휴먼둥근헤드라인'],
  'NotoSerifKR-Bold': ['HY견명조', 'HYMyeongJo-Extra'],
  'Pretendard-Regular': ['Malgun Gothic', '맑은 고딕', 'Pretendard'],
  'Pretendard-Bold': ['Pretendard Bold'],
  'D2Coding-Regular': ['굴림체', '바탕체', 'D2Coding'],
  'GowunBatang-Regular': ['궁서', '궁서체', '새궁서', '고운바탕'],
  'GowunDodum-Regular': ['고운돋움'],
  'NanumGothic-Regular': ['나눔고딕'],
  'NanumMyeongjo-Regular': ['나눔명조'],
  'NanumGothicCoding-Regular': ['나눔고딕코딩'],
  'SpoqaHanSans-Regular': ['SpoqaHanSans'],
};

export function registerFonts() {
  const style = document.createElement('style');
  style.textContent = Object.entries(SUBSTITUTES).flatMap(([file, names]) => names.map((name) =>
    `@font-face{font-family:"${name}";src:local("${name}"),url("fonts/${file}.woff2") format("woff2")}`)).join('\n');
  document.head.append(style);
}

/** 문서가 쓰는 글꼴이 준비된 뒤에 그려야 글자 폭이 어긋나지 않는다. */
export async function loadFonts(names) {
  await Promise.allSettled([...new Set(names)].map(
    (name) => document.fonts.load(`16px ${JSON.stringify(name)}`, '가A1')));
}
