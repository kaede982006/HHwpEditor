// 다른 프로그램이 만든 HTML을 rhwp가 정확히 읽는 단순한 꼴로 정리한다.
// rhwp는 공백을 HTML 규칙대로 합치지 않고 <font>나 겹친 태그의 서식을 놓친다.
// 그래서 글자마다 물려받은 서식을 계산해 한 겹짜리 <span>으로 다시 쓴다.
// SPDX-License-Identifier: GPL-3.0-or-later
const INLINE = 'font,span,b,strong,i,em,u,s,strike,del,ins,a,sup,sub,small,big,code,label';
const DROP = 'script,style,meta,link,title,colgroup,o\\:p';
const BLOCK = 'p,h1,h2,h3,h4,h5,h6,li,td,th,div,pre,blockquote,body';
const FONT_SIZES = [0, 8, 10, 12, 14, 18, 24, 36]; // <font size="1..7">의 pt 크기
const HEADINGS = { H1: '20pt', H2: '16pt', H3: '14pt', H4: '12pt', H5: '11pt', H6: '10pt' };
const BOLD = new Set(['B', 'STRONG', 'TH', ...Object.keys(HEADINGS)]);

/** 가까운 조상부터 살펴 글자에 적용되는 서식을 CSS로 만든다. */
function inherited(node) {
  const css = {};
  for (let el = node.parentElement; el && el.tagName !== 'BODY'; el = el.parentElement) {
    const { style, tagName } = el;
    const face = style.fontFamily || (tagName === 'FONT' && el.getAttribute('face'));
    const size = style.fontSize || HEADINGS[tagName]
      || (tagName === 'FONT' && FONT_SIZES[el.getAttribute('size')] && `${FONT_SIZES[el.getAttribute('size')]}pt`);
    const color = style.color || (tagName === 'FONT' && el.getAttribute('color'));
    // 글꼴 목록 가운데 첫 이름만 쓴다. HWP 글자 모양은 글꼴 하나만 담는다.
    if (face) css['font-family'] ??= `'${face.split(',')[0].replace(/["']/g, '').trim()}'`;
    if (size) css['font-size'] ??= size;
    if (color) css.color ??= color;
    if (style.fontWeight || BOLD.has(tagName)) css['font-weight'] ??= style.fontWeight || 'bold';
    if (style.fontStyle || /^(I|EM)$/.test(tagName)) css['font-style'] ??= style.fontStyle || 'italic';
    const line = style.textDecoration || style.textDecorationLine
      || (/^(U|INS)$/.test(tagName) && 'underline') || (/^(S|STRIKE|DEL)$/.test(tagName) && 'line-through');
    if (line && line !== 'none') css['text-decoration'] ??= line;
  }
  return Object.entries(css).map(([name, value]) => `${name}:${value}`).join(';');
}

/** HTML 규칙대로 공백을 합치고, 문단 앞뒤와 태그 사이의 공백은 없앤다. */
function collapse(texts) {
  let last = null;
  let block = null;
  const trimEnd = () => { if (last) last.data = last.data.replace(/ $/, ''); };
  for (const text of texts) {
    const own = text.parentElement.closest(BLOCK);
    const breaks = own !== block || text.previousSibling?.nodeName === 'BR';
    if (breaks) { trimEnd(); last = null; block = own; }
    let data = text.data.replace(/[\t\n\r ]+/g, ' ');
    if (!last || last.data.endsWith(' ')) data = data.replace(/^ /, '');
    text.data = data;
    if (data) last = text;
  }
  trimEnd();
}

export function cleanHtml(html) {
  const doc = new DOMParser().parseFromString(html, 'text/html');
  doc.querySelectorAll(DROP).forEach((el) => el.remove());
  const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (walker.nextNode()) texts.push(walker.currentNode);
  collapse(texts);
  for (const text of texts) {
    if (!text.data) { text.remove(); continue; }
    const css = inherited(text);
    text.data = text.data.replaceAll('\u00a0', ' ');
    const span = doc.createElement('span');
    if (css) span.setAttribute('style', css);
    text.replaceWith(span);
    span.dataset.run = '';
    span.append(text);
  }
  doc.body.querySelectorAll(INLINE).forEach((el) => { if (!('run' in el.dataset)) el.replaceWith(...el.childNodes); });
  doc.body.querySelectorAll('[align]').forEach((el) => { el.style.textAlign ||= el.getAttribute('align'); });
  doc.body.querySelectorAll('[data-run]').forEach((el) => { delete el.dataset.run; });
  return doc.body.innerHTML;
}
