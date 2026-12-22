// 쪽을 캔버스에 그리고 선택 영역과 커서를 겹쳐 보여 준다. 보이는 쪽만 그린다.
// SPDX-License-Identifier: GPL-3.0-or-later
export class Pages {
  constructor(root) {
    this.root = root;
    this.zoom = 1;
    this.items = [];
    this.observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        entry.target.item.visible = entry.isIntersecting;
        if (entry.isIntersecting) this.draw(entry.target.item);
      }
    }, { rootMargin: '400px' });
    this.caret = Object.assign(document.createElement('div'), { className: 'caret' });
  }

  attach(doc) {
    this.doc = doc;
    this.items.forEach((item) => { this.observer.unobserve(item.element); item.element.remove(); });
    this.items = [];
    this.refresh();
  }

  _add(index) {
    const element = Object.assign(document.createElement('div'), { className: 'page' });
    const canvas = document.createElement('canvas');
    element.append(canvas);
    const item = { index, element, canvas, visible: index === 0, dirty: true };
    element.item = item;
    this.root.append(element);
    this.items.push(item);
    this.observer.observe(element);
  }

  /** 문서가 바뀐 뒤: 쪽 수와 크기를 맞추고 보이는 쪽을 다시 그린다. */
  refresh() {
    const total = this.doc.pageCount();
    while (this.items.length > total) {
      const item = this.items.pop();
      this.observer.unobserve(item.element);
      item.element.remove();
    }
    while (this.items.length < total) this._add(this.items.length);
    for (const item of this.items) {
      const info = JSON.parse(this.doc.getPageInfo(item.index));
      Object.assign(item, { width: info.width, height: info.height, dirty: true });
      item.element.style.width = `${info.width * this.zoom}px`;
      item.element.style.height = `${info.height * this.zoom}px`;
      if (item.visible) this.draw(item);
    }
  }

  draw(item) {
    if (!item.dirty) return;
    item.dirty = false;
    this.doc.renderPageToCanvas(item.index, item.canvas, this.zoom * window.devicePixelRatio);
    item.canvas.style.width = item.canvas.style.height = '100%';
  }

  setZoom(zoom) {
    const center = document.documentElement.scrollTop / Math.max(1, document.documentElement.scrollHeight);
    this.zoom = zoom;
    this.refresh();
    document.documentElement.scrollTop = center * document.documentElement.scrollHeight;
  }

  /** 마우스 위치를 {page, x, y}(쪽 좌표)로 바꾼다. */
  locate(event) {
    let best = null, distance = Infinity;
    for (const item of this.items) {
      const box = item.element.getBoundingClientRect();
      const d = Math.max(box.top - event.clientY, event.clientY - box.bottom, 0);
      if (d < distance) { best = { item, box }; distance = d; }
    }
    const { item, box } = best;
    return {
      page: item.index,
      x: Math.min(item.width - 1, Math.max(0, (event.clientX - box.left) / this.zoom)),
      y: Math.min(item.height - 1, Math.max(0, (event.clientY - box.top) / this.zoom)),
    };
  }

  showSelection(rects) {
    this.root.querySelectorAll('.selection').forEach((node) => node.remove());
    for (const r of rects) {
      const node = Object.assign(document.createElement('div'), { className: 'selection' });
      this._place(node, r);
      node.style.width = `${Math.max(3, r.width) * this.zoom}px`;
      this.items[r.pageIndex]?.element.append(node);
    }
  }

  showCaret(rect, reveal) {
    this._place(this.caret, rect);
    this.items[rect.pageIndex]?.element.append(this.caret);
    this.caret.style.animation = 'none';
    void this.caret.offsetWidth; // 움직인 직후에는 깜박임을 처음부터 시작한다
    this.caret.style.animation = '';
    if (reveal) this.caret.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    return this.caret.getBoundingClientRect();
  }

  _place(node, r) {
    node.style.left = `${r.x * this.zoom}px`;
    node.style.top = `${r.y * this.zoom}px`;
    node.style.height = `${r.height * this.zoom}px`;
  }
}
