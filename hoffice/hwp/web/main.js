// 파이썬 쪽(HwpView)과 편집기를 잇는 진입점.
// SPDX-License-Identifier: GPL-3.0-or-later
import init, { HwpDocument } from './engine/rhwp.js';
import { Editor } from './editor.js';
import { documentHtml } from './html.js';
import { loadFonts, registerFonts } from './fonts.js';
import { Pages } from './pages.js';

const post = (message) => window.webkit.messageHandlers.hoffice.postMessage(JSON.stringify(message));
const input = document.getElementById('input');
const pages = new Pages(document.getElementById('pages'));
const ready = (async () => { registerFonts(); await init({ module_or_path: 'hoffice://app/engine/rhwp_bg.wasm' }); })();
let editor = null;
let dragging = false;

function notify(state, box) {
  if (box) {
    input.style.left = `${box.left + scrollX}px`;
    input.style.top = `${box.top + scrollY}px`;
  }
  const page = editor ? editor.model.caret(editor.caret).pageIndex + 1 : 1;
  post({ type: 'state', state, page, pages: pages.items.length });
}

/** 편집 명령을 실행하고, 실패하면 이유를 상태줄에 보여 준다. */
function guard(action) {
  if (!editor) return undefined;
  editor.changed = false;
  try {
    return action();
  } catch (error) {
    post({ type: 'status', text: String(error.message ?? error) });
    return undefined;
  } finally {
    if (editor.changed) post({ type: 'modified' });
  }
}

function base64(bytes) {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

const fromBase64 = (text) => Uint8Array.from(atob(text), (char) => char.charCodeAt(0));

function safeSvg(markup) {
  const svg = new DOMParser().parseFromString(markup, 'image/svg+xml').documentElement;
  svg.querySelectorAll('script, foreignObject, iframe, object, embed').forEach((node) => node.remove());
  for (const node of [svg, ...svg.querySelectorAll('*')]) {
    for (const { name, value } of [...node.attributes]) {
      if (/^on/i.test(name) || /javascript:/i.test(value)) node.removeAttribute(name);
    }
  }
  return document.importNode(svg, true);
}

window.hoffice = {
  async open(name, password) {
    await ready;
    let doc;
    if (name) {
      const bytes = new Uint8Array(await (await fetch('hoffice://app/document')).arrayBuffer());
      doc = password === null ? new HwpDocument(bytes) : HwpDocument.openWithPassword(bytes, password);
      doc.setFileName(name);
      doc.convertToEditable();
    } else {
      doc = HwpDocument.createEmpty();
      doc.createBlankDocument();
    }
    await loadFonts(JSON.parse(doc.getDocumentInfo()).fontsUsed ?? []);
    pages.attach(doc);
    editor = new Editor(doc, pages, notify);
    editor.show(false);
    // 그림은 비동기로 풀리므로 처음 그린 뒤 한 번 더 그린다.
    setTimeout(() => pages.refresh(), 300);
    return pages.items.length;
  },
  execute: (command, args) => guard(() => editor.execute(command, args ?? undefined)),
  copy: (cut) => JSON.stringify(guard(() => editor.copy(cut)) ?? null),
  paste: (content) => guard(() => editor.paste(content)),
  find: (query, backward) => guard(() => editor.find(query, backward)) ?? 0,
  replace: (query, text, all) => guard(() => editor.replace(query, text, all)) ?? 0,
  insertImage: (data, extension, width, height, name) => guard(() => {
    editor.insertImage(fromBase64(data), extension, width, height, name);
    setTimeout(() => pages.refresh(), 300);
  }),
  setZoom(zoom) { pages.setZoom(zoom); editor.show(false); },
  fit(mode) {
    const { width, height } = pages.items[0];
    const wide = (document.documentElement.clientWidth - 40) / width;
    return mode === 'width' ? wide : Math.min(wide, (document.documentElement.clientHeight - 32) / height);
  },
  /** 저장할 바이트와 엔진이 보고한 내용 손실 수를 함께 준다. */
  save(format) {
    if (format === 'hml') return JSON.stringify({ data: base64(editor.doc.exportHml()), losses: 0 });
    const result = format === 'hwpx' ? editor.doc.exportHwpxWithReport() : editor.doc.exportHwpWithReport();
    const losses = JSON.parse(result.contentLoss()).count;
    return JSON.stringify({ data: base64(result.takeBytes()), losses });
  },
  html: () => documentHtml(editor.model),
  importHtml(html) {
    editor.paste({ html });
    return editor.doc.getSectionCount();
  },
  preparePrint() {
    const root = document.getElementById('print');
    root.replaceChildren();
    for (let i = 0; i < editor.doc.pageCount(); i++) root.append(safeSvg(editor.doc.renderPageSvg(i)));
    const { width, height } = pages.items[0];
    return JSON.stringify({ width, height });
  },
  finishPrint() { document.getElementById('print').replaceChildren(); },
  focus() { input.focus({ preventScroll: true }); },
};

// 마우스 ---------------------------------------------------------------
const hit = (event) => { const { page, x, y } = pages.locate(event); return editor.model.hit(page, x, y); };

document.getElementById('pages').addEventListener('mousedown', (event) => {
  if (event.button !== 0 || !editor) return;
  event.preventDefault();
  input.focus({ preventScroll: true });
  guard(() => editor.moveTo(hit(event), event.shiftKey));
  editor.preferredX = -1;
  if (event.detail === 2) editor.selectWord();
  dragging = event.detail === 1;
});
document.addEventListener('mousemove', (event) => { if (dragging) guard(() => editor.moveTo(hit(event), true)); });
document.addEventListener('mouseup', () => { dragging = false; });
document.addEventListener('contextmenu', (event) => event.preventDefault());
document.addEventListener('wheel', (event) => {
  if (!event.ctrlKey) return;
  event.preventDefault();
  post({ type: 'zoom', direction: event.deltaY < 0 ? 1 : -1 });
}, { passive: false });

// 키보드와 입력기 ----------------------------------------------------------
const KEYS = {
  ArrowLeft: (e) => editor.horizontal(-1, e.shiftKey, e.ctrlKey),
  ArrowRight: (e) => editor.horizontal(1, e.shiftKey, e.ctrlKey),
  ArrowUp: (e) => editor.vertical(-1, e.shiftKey),
  ArrowDown: (e) => editor.vertical(1, e.shiftKey),
  Home: (e) => (e.ctrlKey ? editor.documentEdge(false, e.shiftKey) : editor.lineEdge(false, e.shiftKey)),
  End: (e) => (e.ctrlKey ? editor.documentEdge(true, e.shiftKey) : editor.lineEdge(true, e.shiftKey)),
  Backspace: () => editor.erase(-1),
  Delete: () => editor.erase(1),
  Enter: (e) => (e.ctrlKey ? editor.execute('InsertPagebreak') : editor.enter()),
  Tab: (e) => (editor.caret.path ? editor.nextCell(e.shiftKey ? -1 : 1) : editor.type('\t')),
  Escape: () => editor.moveTo(editor.caret),
  PageDown: () => scrollBy(0, innerHeight * 0.9),
  PageUp: () => scrollBy(0, -innerHeight * 0.9),
};
const CONTROL_KEYS = { KeyA: 'SelectAll', KeyB: 'Bold', KeyI: 'Italic', KeyU: 'Underline', KeyE: 'CenterPara', KeyL: 'LeftPara', KeyR: 'RightPara', KeyJ: 'JustifyPara' };

input.addEventListener('keydown', (event) => {
  if (event.isComposing || event.keyCode === 229) return;
  const command = event.ctrlKey && CONTROL_KEYS[event.code];
  const action = command ? () => editor.execute(command) : KEYS[event.key];
  if (!action) return;
  event.preventDefault();
  guard(() => action(event));
});
input.addEventListener('compositionupdate', (event) => guard(() => editor.compose(event.data, false)));
input.addEventListener('compositionend', (event) => { guard(() => editor.compose(event.data, true)); input.value = ''; });
input.addEventListener('input', (event) => {
  if (event.isComposing) return;
  const text = input.value;
  input.value = '';
  if (event.inputType !== 'insertFromComposition') guard(() => editor.type(text));
});

ready.then(() => post({ type: 'ready' }), (error) => post({ type: 'failed', text: String(error) }));
