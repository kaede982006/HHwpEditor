// 커서·선택·입력을 문서 변경으로 옮기는 편집기.
// SPDX-License-Identifier: GPL-3.0-or-later
import { Model, at, compare, paraIndex, sameContainer } from './model.js';
import { cleanHtml } from './clean.js';
import { History } from './history.js';

const HWP_UNITS_PER_PX = 75; // 7200/인치 ÷ 96px/인치
const ALIGN = { LeftPara: 'left', CenterPara: 'center', RightPara: 'right', JustifyPara: 'justify' };
const TOGGLES = { Bold: 'bold', Italic: 'italic', Underline: 'underline', Strikeout: 'strikethrough', SuperScript: 'superscript', SubScript: 'subscript' };
const SPACING = { SpacePara1: 100, SpacePara15: 150, SpacePara2: 200 };

export class Editor {
  constructor(doc, pages, notify) {
    this.doc = doc;
    this.pages = pages;
    this.notify = notify;
    this.model = new Model(doc);
    this.history = new History(doc);
    this.caret = { sec: 0, para: 0, path: null, off: 0 };
    this.anchor = null;
    this.pending = null; // 선택 없이 고른 서식: 다음에 입력할 글자에 적용
    this.preferredX = -1;
    this.composing = 0;
  }

  // 선택 ---------------------------------------------------------------
  get range() {
    if (!this.anchor || !sameContainer(this.anchor, this.caret)) return null;
    const order = compare(this.anchor, this.caret);
    if (order === 0) return null;
    return order < 0 ? [this.anchor, this.caret] : [this.caret, this.anchor];
  }

  moveTo(pos, extend = false) {
    if (extend) this.anchor ??= this.caret;
    else this.anchor = null;
    // 표 안팎에 걸친 선택은 엔진이 다루지 못하므로 같은 셀 안으로 제한한다.
    if (extend && !sameContainer(this.anchor, pos)) return;
    this.caret = pos;
    this.pending = null;
    this.show();
  }

  show(reveal = true) {
    const range = this.range;
    this.pages.showSelection(range ? this.model.rects(...range) : []);
    const box = this.pages.showCaret(this.model.caret(this.caret), reveal);
    this.notify(this.state(), box);
  }

  state() {
    const chars = { ...this.model.charProps(this.caret), ...this.pending };
    const para = this.model.paraProps(this.caret);
    const state = { CharFontName: chars.fontFamily, FontHeight: String(chars.fontSize / 100) };
    for (const [command, key] of Object.entries(TOGGLES)) state[command] = String(Boolean(chars[key]));
    for (const [command, value] of Object.entries(ALIGN)) state[command] = String(para.alignment === value);
    const inTable = Boolean(this.caret.path);
    for (const command of ['InsertRowsAfter', 'InsertColumnsAfter', 'DeleteRows', 'DeleteColumns', 'DeleteTable']) {
      state[command] = inTable ? 'enabled' : 'disabled';
    }
    return state;
  }

  // 변경 ---------------------------------------------------------------
  /** 모든 변경은 여기를 거친다: 되돌리기 기록 → 변경 → 다시 그리기. */
  change(kind, action) {
    this.history.before(kind, this.caret);
    const pos = action();
    if (pos) this.caret = pos;
    this.anchor = null;
    this.preferredX = -1;
    this.pages.refresh();
    this.show();
    this.changed = true;
  }

  _dropSelection() {
    const range = this.range;
    if (range) {
      this.caret = this.model.remove(...range);
      this.anchor = null;
    }
  }

  type(text) {
    if (!text) return;
    this.change('typing', () => {
      this._dropSelection();
      let pos = this.caret;
      text.replace(/\r\n?/g, '\n').split('\n').forEach((line, index) => {
        if (index) pos = this.model.split(pos);
        if (line) pos = this._insertStyled(pos, line);
      });
      return pos;
    });
  }

  _insertStyled(pos, text) {
    const end = this.model.insert(pos, text);
    if (this.pending) {
      this.model.formatChars(pos, end, this._engineProps(this.pending));
      this.pending = null;
    }
    return end;
  }

  /** 입력기 조합: 이전 조합 글자를 지우고 새 조합 글자로 바꾼다. */
  compose(text, done) {
    const kept = this.pending;
    this.change('typing', () => {
      if (!this.composing) this._dropSelection();
      let pos = this.caret;
      if (this.composing) {
        pos = this.model.remove({ ...pos, off: pos.off - this.composing }, pos);
      }
      return text ? this._insertStyled(pos, text) : pos;
    });
    this.composing = done ? 0 : [...text].length;
    if (!done) this.pending = kept;
  }

  enter() {
    this.change('enter', () => { this._dropSelection(); return this.model.split(this.caret); });
  }

  erase(direction) {
    if (this.range) {
      this.change('erase', () => { this._dropSelection(); return this.caret; });
      return;
    }
    const p = this.caret, index = paraIndex(p), length = this.model.length(p);
    if (direction < 0 && p.off > 0) {
      this.change('typing', () => this.model.remove({ ...p, off: p.off - 1 }, p));
    } else if (direction > 0 && p.off < length) {
      this.change('typing', () => this.model.remove(p, { ...p, off: p.off + 1 }));
    } else if (direction < 0 && index > 0) {
      this.change('erase', () => this.model.mergeBack(p));
    } else if (direction > 0 && index + 1 < this.model.paragraphs(p)) {
      this.change('erase', () => this.model.mergeBack(at(p, index + 1, 0)));
    }
  }

  swap(entry) {
    if (!entry) return;
    this.caret = entry;
    this.anchor = this.pending = null;
    this.pages.refresh();
    this.show();
    this.changed = true;
  }

  // 이동 ---------------------------------------------------------------
  horizontal(delta, extend, word) {
    if (this.range && !extend) {
      this.moveTo(this.range[delta < 0 ? 0 : 1]);
      return;
    }
    const p = this.caret, index = paraIndex(p), length = this.model.length(p);
    let next = p.off + delta;
    if (word) next = this._wordEdge(p, delta, length);
    this.preferredX = -1;
    if (next >= 0 && next <= length && next !== p.off) this.moveTo({ ...p, off: next }, extend);
    else if (delta < 0 && index > 0) {
      const previous = at(p, index - 1, 0);
      this.moveTo({ ...previous, off: this.model.length(previous) }, extend);
    } else if (delta > 0 && index + 1 < this.model.paragraphs(p)) this.moveTo(at(p, index + 1, 0), extend);
    else if (p.path && !extend) this.nextCell(delta);
  }

  _wordEdge(p, delta, length) {
    const chars = [...this.model.text(p, 0, length)];
    const space = (i) => /\s/.test(chars[i] ?? ' ');
    let i = p.off;
    if (delta > 0) {
      while (i < length && !space(i)) i++;
      while (i < length && space(i)) i++;
    } else {
      while (i > 0 && space(i - 1)) i--;
      while (i > 0 && !space(i - 1)) i--;
    }
    return i === p.off ? p.off + delta : i;
  }

  vertical(delta, extend) {
    const { pos, preferredX } = this.model.vertical(this.caret, delta, this.preferredX);
    this.moveTo(pos, extend);
    this.preferredX = preferredX;
  }

  lineEdge(end, extend) {
    const line = this.model.line(this.caret);
    this.moveTo({ ...this.caret, off: end ? line.charEnd : line.charStart }, extend);
  }

  documentEdge(end, extend) {
    const sec = end ? this.doc.getSectionCount() - 1 : 0;
    const start = { sec, para: 0, path: null, off: 0 };
    if (!end) { this.moveTo(start, extend); return; }
    const final = at(start, this.model.paragraphs(start) - 1, 0);
    this.moveTo({ ...final, off: this.model.length(final) }, extend);
  }

  nextCell(delta) {
    const path = this.caret.path.map((step) => ({ ...step }));
    const step = path[path.length - 1];
    const { cellCount } = JSON.parse(this.doc.getTableDimensionsByPath(this.caret.sec, this.caret.para, JSON.stringify(path)));
    const cellIndex = step.cellIndex + delta;
    if (cellIndex < 0 || cellIndex >= cellCount) {
      this._leaveTable(delta);
      return;
    }
    Object.assign(step, { cellIndex, cellParaIndex: 0 });
    this.moveTo({ ...this.caret, path, off: 0 });
  }

  _leaveTable(delta) {
    const body = { sec: this.caret.sec, para: this.caret.para, path: null, off: 0 };
    const target = body.para + (delta > 0 ? 1 : 0);
    if (this.caret.path.length === 1 && target < this.model.paragraphs(body)) this.moveTo(at(body, target, 0));
  }

  selectAll() {
    const count = this.model.paragraphs(this.caret);
    const end = at(this.caret, count - 1, 0);
    this.anchor = at(this.caret, 0, 0);
    this.caret = { ...end, off: this.model.length(end) };
    this.show(false);
  }

  selectWord() {
    const p = this.caret, chars = [...this.model.text(p, 0, this.model.length(p))];
    let start = p.off, end = p.off;
    while (start > 0 && !/\s/.test(chars[start - 1])) start--;
    while (end < chars.length && !/\s/.test(chars[end])) end++;
    this.anchor = { ...p, off: start };
    this.caret = { ...p, off: end };
    this.show();
  }

  // 서식 ---------------------------------------------------------------
  _engineProps(props) {
    const { fontFamily, ...rest } = props;
    return fontFamily ? { ...rest, fontId: this.doc.findOrCreateFontId(fontFamily) } : rest;
  }

  formatChars(props) {
    const range = this.range;
    if (!range) {
      this.pending = { ...this.pending, ...props };
      this.notify(this.state());
      return;
    }
    const { anchor, caret } = this;
    this.change('format', () => { this.model.formatChars(...range, this._engineProps(props)); });
    Object.assign(this, { anchor, caret });
    this.show(false);
  }

  formatParagraphs(props) {
    const { anchor, caret } = this;
    const [a, b] = this.range ?? [caret, caret];
    this.change('format', () => { this.model.formatParagraphs(a, b, props); });
    Object.assign(this, { anchor, caret });
    this.show(false);
  }

  // 표와 그림 -------------------------------------------------------------
  insertTable(rows, columns) {
    const p = this.caret;
    if (p.path) throw new Error('표 안에는 새 표를 넣을 수 없습니다. 본문에서 삽입해 주세요.');
    this.change('table', () => {
      const r = JSON.parse(this.doc.createTable(p.sec, p.para, p.off, rows, columns));
      return { sec: p.sec, para: r.paraIdx, path: [{ controlIndex: r.controlIdx, cellIndex: 0, cellParaIndex: 0 }], off: 0 };
    });
  }

  editTable(command) {
    const p = this.caret;
    if (!p.path) throw new Error('표 안에 커서를 두고 실행해 주세요.');
    if (p.path.length > 1) throw new Error('표 속의 표는 행과 열을 바꿀 수 없습니다.');
    const { controlIndex, cellIndex } = p.path[0];
    const cell = JSON.parse(this.doc.getCellInfo(p.sec, p.para, controlIndex, cellIndex));
    const target = [p.sec, p.para, controlIndex];
    const outside = { sec: p.sec, para: p.para, path: null, off: 0 };
    const first = { ...p, path: [{ controlIndex, cellIndex: 0, cellParaIndex: 0 }], off: 0 };
    this.change('table', () => {
      if (command === 'InsertRowsAfter') this.doc.insertTableRow(...target, cell.row + cell.rowSpan - 1, true);
      else if (command === 'InsertColumnsAfter') this.doc.insertTableColumn(...target, cell.col + cell.colSpan - 1, true);
      else if (command === 'DeleteRows') this.doc.deleteTableRow(...target, cell.row);
      else if (command === 'DeleteColumns') this.doc.deleteTableColumn(...target, cell.col);
      else { this.doc.deleteTableControl(...target); return outside; }
      return first;
    });
  }

  insertImage(bytes, extension, width, height, name) {
    const p = this.caret;
    if (p.path) throw new Error('그림은 표 밖 본문에 넣을 수 있습니다.');
    const page = JSON.parse(this.doc.getPageInfo(this.model.caret(p).pageIndex));
    const ratio = Math.min(1, page.columns[0].width / width);
    this.change('image', () => {
      const r = JSON.parse(this.doc.insertPicture(p.sec, p.para, p.off, '', bytes,
        Math.round(width * ratio * HWP_UNITS_PER_PX), Math.round(height * ratio * HWP_UNITS_PER_PX),
        width, height, extension, name));
      return { ...p, para: r.paraIdx, off: Math.min(p.off, this.doc.getParagraphLength(p.sec, r.paraIdx)) };
    });
  }

  // 클립보드와 찾기 ----------------------------------------------------------
  copy(cut) {
    const range = this.range;
    if (!range) return null;
    const content = { text: this.model.selectionText(...range), html: this.model.selectionHtml(...range) };
    this.model.copyInternal(...range);
    if (cut) this.erase(-1);
    return content;
  }

  paste({ internal, html, text }) {
    if (!internal && !html) { this.type(text ?? ''); return; }
    this.change('paste', () => {
      this._dropSelection();
      return internal ? this.model.pasteInternal(this.caret) : this.model.pasteHtml(this.caret, cleanHtml(html));
    });
  }

  find(query, backward) {
    const matches = this.model.findAll(query);
    if (!matches.length) return 0;
    const from = this.range?.[backward ? 0 : 1] ?? this.caret;
    const hit = backward
      ? matches.findLast((m) => compare(m.end, from) <= 0) ?? matches[matches.length - 1]
      : matches.find((m) => compare(m.start, from) >= 0) ?? matches[0];
    this.anchor = hit.start;
    this.caret = hit.end;
    this.show();
    return matches.length;
  }

  replace(query, replacement, everything) {
    if (everything) {
      const matches = this.model.findAll(query);
      if (matches.length) {
        // 뒤에서부터 바꿔야 앞쪽 일치 위치가 밀리지 않는다.
        this.change('replace', () => matches.reverse().map((m) => this._swapText(m.start, m.end, replacement)).pop());
      }
      return matches.length;
    }
    const range = this.range;
    if (range && this.model.selectionText(...range).toLowerCase() === query.toLowerCase()) {
      this.change('replace', () => this._swapText(...range, replacement));
    }
    return this.find(query, false);
  }

  _swapText(start, end, text) {
    // 새 글자가 원래 글자의 서식을 잇도록 먼저 넣고 나서 지운다.
    const inserted = text ? this.model.insert(end, text) : end;
    const size = end.off - start.off;
    this.model.remove(start, end);
    return { ...inserted, off: inserted.off - size };
  }

  // 명령 ---------------------------------------------------------------
  execute(command, args = {}) {
    if (command in TOGGLES) {
      const key = TOGGLES[command];
      const current = { ...this.model.charProps(this.range?.[1] ?? this.caret), ...this.pending };
      this.formatChars({ [key]: !current[key] });
    } else if (command in ALIGN) this.formatParagraphs({ alignment: ALIGN[command] });
    else if (command in SPACING) this.formatParagraphs({ lineSpacing: SPACING[command], lineSpacingType: 'Percent' });
    else if (command === 'CharFontName') this.formatChars({ fontFamily: args.value });
    else if (command === 'FontHeight') this.formatChars({ fontSize: Math.round(Number(args.value) * 100) });
    else if (command === 'Grow' || command === 'Shrink') {
      const { fontSize } = { ...this.model.charProps(this.caret), ...this.pending };
      this.formatChars({ fontSize: Math.max(100, fontSize + (command === 'Grow' ? 100 : -100)) });
    } else if (command === 'Color') this.formatChars({ textColor: args.value });
    else if (command === 'CharBackColor') this.formatChars({ shadeColor: args.value });
    else if (command === 'Undo') this.swap(this.history.undo(this.caret));
    else if (command === 'Redo') this.swap(this.history.redo(this.caret));
    else if (command === 'SelectAll') this.selectAll();
    else if (command === 'InsertTable') this.insertTable(args.rows, args.columns);
    else if (command === 'InsertPagebreak') this._pageBreak();
    else this.editTable(command);
  }

  _pageBreak() {
    const p = this.caret;
    if (p.path) throw new Error('표 안에서는 쪽을 나눌 수 없습니다.');
    this.change('break', () => {
      const r = JSON.parse(this.doc.insertPageBreak(p.sec, p.para, p.off));
      return { ...p, para: r.paraIdx ?? p.para + 1, off: 0 };
    });
  }
}
