// 문서 전체를 HTML로 바꾼다. 다른 문서 형식으로 옮길 때 중간 형식으로 쓴다.
// SPDX-License-Identifier: GPL-3.0-or-later
import { at } from './model.js';

const inner = (html) => html.replace(/^[\s\S]*<!--StartFragment-->/, '').replace(/<!--EndFragment-->[\s\S]*$/, '').trim();

function tableHtml(model, p, control) {
  const path = [...(p.path ?? []), { controlIndex: control }];
  const { cellCount } = JSON.parse(model.doc.getTableDimensionsByPath(p.sec, p.para, JSON.stringify(path)));
  const rows = [];
  for (let cellIndex = 0; cellIndex < cellCount; cellIndex++) {
    const cellPath = [...(p.path ?? []), { controlIndex: control, cellIndex, cellParaIndex: 0 }];
    const info = JSON.parse(model.doc.getCellInfoByPath(p.sec, p.para, JSON.stringify(cellPath)));
    const span = `${info.rowSpan > 1 ? ` rowspan="${info.rowSpan}"` : ''}${info.colSpan > 1 ? ` colspan="${info.colSpan}"` : ''}`;
    (rows[info.row] ??= []).push(`<td${span}>${containerHtml(model, { sec: p.sec, para: p.para, path: cellPath, off: 0 })}</td>`);
  }
  return `<table border="1" cellspacing="0" cellpadding="4" width="100%">${rows.map((cells) => `<tr>${cells.join('')}</tr>`).join('')}</table>`;
}

function imageHtml(model, p, control) {
  const cell = p.path ? JSON.stringify(p.path) : '';
  const bytes = model.doc.getControlImageData(p.sec, p.para, cell, control);
  if (!bytes?.length) return '';
  const mime = model.doc.getControlImageMime(p.sec, p.para, cell, control);
  let binary = '';
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return `<p><img src="data:${mime};base64,${btoa(binary)}"></p>`;
}

function controlsHtml(model, p) {
  let html = '';
  // 컨트롤 종류를 미리 알 수 없어 표, 그림 순서로 시도한다. 둘 다 아니면 건너뛴다.
  for (let control = 0, misses = 0; misses < 3; control++) {
    let part = '';
    for (const convert of [tableHtml, imageHtml]) {
      try { part = convert(model, p, control); } catch { part = ''; }
      if (part) break;
    }
    misses = part ? 0 : misses + 1;
    html += part;
  }
  return html;
}

function containerHtml(model, start) {
  let html = '';
  for (let i = 0; i < model.paragraphs(start); i++) {
    const p = at(start, i, 0);
    const length = model.length(p);
    const controls = controlsHtml(model, p);
    if (length) html += inner(model.selectionHtml(p, { ...p, off: length }));
    else if (!controls) html += '<p><br></p>';
    html += controls;
  }
  return html;
}

export function documentHtml(model) {
  let body = '';
  for (let sec = 0; sec < model.doc.getSectionCount(); sec++) {
    body += containerHtml(model, { sec, para: 0, path: null, off: 0 });
  }
  return `<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"></head><body>${body}</body></html>`;
}
