// rhwp 문서를 '위치' 하나로 다루게 해 주는 얇은 층.
// 위치 = {sec, para, path, off}. path가 null이면 본문, 아니면 para는 표가 붙은
// 본문 문단이고 path의 마지막 항목이 셀과 셀 안의 문단을 가리킨다.
// SPDX-License-Identifier: GPL-3.0-or-later
const last = (path) => path[path.length - 1];
const count = (text) => [...text].length;

export const paraIndex = (p) => (p.path ? last(p.path).cellParaIndex : p.para);

/** 같은 본문 또는 같은 셀 안에서 문단과 글자 위치만 바꾼 새 위치. */
export function at(p, index, off) {
  if (!p.path) return { ...p, para: index, off };
  const path = p.path.map((step) => ({ ...step }));
  last(path).cellParaIndex = index;
  return { ...p, path, off };
}

export function sameContainer(a, b) {
  if (a.sec !== b.sec || !a.path !== !b.path) return false;
  if (!a.path) return true;
  return a.para === b.para && JSON.stringify(at(a, 0, 0).path) === JSON.stringify(at(b, 0, 0).path);
}

/** 문서 순서 비교. 같은 표 안에서는 셀 번호로 비교한다. */
export function compare(a, b) {
  const key = (p) => [p.sec, p.para, ...(p.path ?? []).flatMap(
    (s) => [s.controlIndex, s.cellIndex, s.cellParaIndex]), p.off];
  const x = key(a), y = key(b);
  for (let i = 0; i < Math.min(x.length, y.length); i++) if (x[i] !== y[i]) return x[i] - y[i];
  return x.length - y.length;
}

export function fromEngine(r) {
  const inCell = r.parentParaIndex !== undefined && r.parentParaIndex !== null;
  const path = inCell ? (r.cellPath ?? [{ controlIndex: r.controlIndex, cellIndex: r.cellIndex, cellParaIndex: r.cellParaIndex }]) : null;
  return { sec: r.sectionIndex, para: inCell ? r.parentParaIndex : r.paragraphIndex, path, off: r.charOffset };
}

export class Model {
  constructor(doc) { this.doc = doc; }

  _pick(p, body, cell) { return p.path ? cell(JSON.stringify(p.path)) : body(); }

  length(p) {
    return this._pick(p, () => this.doc.getParagraphLength(p.sec, p.para),
      (path) => this.doc.getCellParagraphLengthByPath(p.sec, p.para, path));
  }

  paragraphs(p) {
    return this._pick(p, () => this.doc.getParagraphCount(p.sec),
      (path) => this.doc.getCellParagraphCountByPath(p.sec, p.para, path));
  }

  text(p, off, n) {
    return this._pick(p, () => this.doc.getTextRange(p.sec, p.para, off, n),
      (path) => this.doc.getTextInCellByPath(p.sec, p.para, path, off, n));
  }

  insert(p, text) {
    this._pick(p, () => this.doc.insertText(p.sec, p.para, p.off, text),
      (path) => this.doc.insertTextInCellByPath(p.sec, p.para, path, p.off, text));
    return { ...p, off: p.off + count(text) };
  }

  split(p) {
    this._pick(p, () => this.doc.splitParagraph(p.sec, p.para, p.off),
      (path) => this.doc.splitParagraphInCellByPath(p.sec, p.para, path, p.off));
    return at(p, paraIndex(p) + 1, 0);
  }

  /** 앞 문단에 붙이고 이어진 자리를 돌려준다. */
  mergeBack(p) {
    const previous = at(p, paraIndex(p) - 1, 0);
    const joint = this.length(previous);
    this._pick(p, () => this.doc.mergeParagraph(p.sec, p.para),
      (path) => this.doc.mergeParagraphInCellByPath(p.sec, p.para, path));
    return { ...previous, off: joint };
  }

  remove(a, b) {
    const from = paraIndex(a), to = paraIndex(b);
    this._pick(a, () => this.doc.deleteRange(a.sec, from, a.off, to, b.off),
      (path) => this.doc.deleteRangeInCellByPath(a.sec, a.para, path, from, a.off, to, b.off));
    return a;
  }

  caret(p) {
    return JSON.parse(this._pick(p, () => this.doc.getCursorRect(p.sec, p.para, p.off),
      (path) => this.doc.getCursorRectByPath(p.sec, p.para, path, p.off)));
  }

  rects(a, b) {
    const from = paraIndex(a), to = paraIndex(b);
    return JSON.parse(this._pick(a, () => this.doc.getSelectionRects(a.sec, from, a.off, to, b.off),
      (path) => this.doc.getSelectionRectsInCellByPath(a.sec, a.para, path, from, a.off, to, b.off)));
  }

  hit(page, x, y) { return fromEngine(JSON.parse(this.doc.hitTest(page, x, y))); }

  vertical(p, delta, preferredX) {
    const none = 0xffffffff;
    const r = JSON.parse(this._pick(p,
      () => this.doc.moveVertical(p.sec, p.para, p.off, delta, preferredX, none, none, none, none),
      (path) => this.doc.moveVerticalByPath(p.sec, p.para, path, p.off, delta, preferredX)));
    return { pos: fromEngine(r), preferredX: r.preferredX };
  }

  line(p) {
    if (p.path && p.path.length > 1) return { charStart: 0, charEnd: this.length(p) };
    const step = p.path && last(p.path);
    return JSON.parse(step
      ? this.doc.getLineInfoInCell(p.sec, p.para, step.controlIndex, step.cellIndex, step.cellParaIndex, p.off)
      : this.doc.getLineInfo(p.sec, p.para, p.off));
  }

  charProps(p) {
    const off = Math.max(0, p.off - 1);
    return JSON.parse(this._pick(p, () => this.doc.getCharPropertiesAt(p.sec, p.para, off),
      (path) => this.doc.getCellCharPropertiesAtByPath(p.sec, p.para, path, off)));
  }

  paraProps(p) {
    return JSON.parse(this._pick(p, () => this.doc.getParaPropertiesAt(p.sec, p.para),
      (path) => this.doc.getCellParaPropertiesAtByPath(p.sec, p.para, path)));
  }

  /** a~b에 걸친 문단마다 fn(문단 위치, 시작, 끝)을 부른다. */
  eachParagraph(a, b, fn) {
    for (let i = paraIndex(a); i <= paraIndex(b); i++) {
      const p = at(a, i, 0);
      fn(p, i === paraIndex(a) ? a.off : 0, i === paraIndex(b) ? b.off : this.length(p));
    }
  }

  formatChars(a, b, props) {
    const json = JSON.stringify(props);
    this.eachParagraph(a, b, (p, start, end) => {
      if (start === end) return;
      this._pick(p, () => this.doc.applyCharFormat(p.sec, p.para, start, end, json),
        (path) => this.doc.applyCharFormatInCellByPath(p.sec, p.para, path, start, end, json));
    });
  }

  formatParagraphs(a, b, props) {
    const json = JSON.stringify(props);
    this.eachParagraph(a, b, (p) => this._pick(p,
      () => this.doc.applyParaFormat(p.sec, p.para, json),
      (path) => this.doc.applyParaFormatInCellByPath(p.sec, p.para, path, json)));
  }

  selectionText(a, b) {
    const parts = [];
    this.eachParagraph(a, b, (p, start, end) => parts.push(this.text(p, start, end - start)));
    return parts.join('\n');
  }

  selectionHtml(a, b) {
    const from = paraIndex(a), to = paraIndex(b);
    return this._pick(a, () => this.doc.exportSelectionHtml(a.sec, from, a.off, to, b.off),
      (path) => this.doc.exportSelectionInCellHtmlByPath(a.sec, a.para, path, from, a.off, to, b.off));
  }

  /** 엔진 내부 클립보드에도 담아 HWP 서식을 잃지 않고 붙일 수 있게 한다. */
  copyInternal(a, b) {
    const from = paraIndex(a), to = paraIndex(b);
    this._pick(a, () => this.doc.copySelection(a.sec, from, a.off, to, b.off),
      (path) => this.doc.copySelectionInCellByPath(a.sec, a.para, path, from, a.off, to, b.off));
  }

  _pasted(p, json) {
    const r = JSON.parse(json);
    return at(p, r.cellParaIdx ?? r.paraIdx ?? paraIndex(p), r.charOffset ?? p.off);
  }

  pasteInternal(p) {
    return this._pasted(p, this._pick(p, () => this.doc.pasteInternal(p.sec, p.para, p.off),
      (path) => this.doc.pasteInternalInCellByPath(p.sec, p.para, path, p.off)));
  }

  pasteHtml(p, html) {
    return this._pasted(p, this._pick(p, () => this.doc.pasteHtml(p.sec, p.para, p.off, html),
      (path) => this.doc.pasteHtmlInCellByPath(p.sec, p.para, path, p.off, html)));
  }

  findAll(query) {
    const found = JSON.parse(this.doc.searchAllText(query, false, true));
    return (Array.isArray(found) ? found : found.matches ?? found.results ?? []).map((m) => {
      const c = m.cellContext;
      const path = c ? [{ controlIndex: c.ctrlIdx, cellIndex: c.cellIdx, cellParaIndex: c.cellPara }] : null;
      const start = { sec: m.sec, para: c ? c.parentPara : m.para, path, off: m.charOffset };
      return { start, end: { ...start, off: m.charOffset + m.length } };
    }).sort((x, y) => compare(x.start, y.start));
  }
}
