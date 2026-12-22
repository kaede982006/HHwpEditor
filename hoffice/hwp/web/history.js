// 엔진 스냅샷으로 실행 취소를 구현한다. 이어 친 글자는 한 단계로 묶는다.
// SPDX-License-Identifier: GPL-3.0-or-later
const MERGE_MS = 1000;
const LIMIT = 40; // 되돌리기와 다시 실행을 합쳐 엔진 보관 한도(100) 안에 둔다

export class History {
  constructor(doc) {
    this.doc = doc;
    this.undoStack = [];
    this.redoStack = [];
    this.lastKind = null;
    this.lastTime = 0;
  }

  /** 문서를 바꾸기 직전에 부른다. */
  before(kind, pos) {
    const now = performance.now();
    const merge = kind === 'typing' && this.lastKind === 'typing' && now - this.lastTime < MERGE_MS;
    this.lastKind = kind;
    this.lastTime = now;
    if (merge) return;
    this.undoStack.push({ id: this.doc.saveSnapshot(), pos });
    if (this.undoStack.length > LIMIT) this.doc.discardSnapshot(this.undoStack.shift().id);
    this.redoStack.splice(0).forEach((entry) => this.doc.discardSnapshot(entry.id));
  }

  _swap(from, to, pos) {
    const entry = from.pop();
    if (!entry) return null;
    to.push({ id: this.doc.saveSnapshot(), pos });
    this.doc.restoreSnapshot(entry.id);
    this.doc.discardSnapshot(entry.id);
    this.lastKind = null;
    return entry.pos;
  }

  undo(pos) { return this._swap(this.undoStack, this.redoStack, pos); }

  redo(pos) { return this._swap(this.redoStack, this.undoStack, pos); }
}
