// SPDX-License-Identifier: GPL-3.0-or-later
import { HwpDocument } from '@wasm/rhwp.js';

/** 편집 중인 문서와 별개로 바이트를 새로 읽어 일을 하고 메모리를 바로 돌려준다. */
function withDocument<T>(bytes: Uint8Array, work: (document: HwpDocument) => T): T {
  const document = new HwpDocument(bytes);
  try {
    return work(document);
  } finally {
    document.free();
  }
}

/** 원본을 바꾸기 전에, 저장할 바이트를 다시 열 수 있는지 확인한다. */
export function verifyExport(bytes: Uint8Array): void {
  if (withDocument(bytes, (document) => document.pageCount()) < 1) {
    throw new Error('저장할 내용을 다시 읽지 못했습니다.');
  }
}

export function renderFirstPage(bytes: Uint8Array): string {
  return withDocument(bytes, (document) => document.renderPageSvg(0));
}
