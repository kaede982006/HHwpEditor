// HOP 편집 화면이 부르는 Tauri API를 앱(파이썬)으로 이어 준다. 화면보다 먼저 실행된다.
// SPDX-License-Identifier: GPL-3.0-or-later
(() => {
  'use strict';
  const callbacks = new Map();
  const listeners = new Map(); // 사건 이름 → Map(번호, 콜백 번호)
  let next = 1;

  const listen = ({ event, handler }) => {
    if (!listeners.has(event)) listeners.set(event, new Map());
    listeners.get(event).set(next, handler);
    return next++;
  };

  async function invoke(command, args = {}) {
    if (command === 'plugin:event|listen') return listen(args);
    if (command === 'plugin:event|unlisten') return listeners.get(args.event)?.delete(args.eventId);
    // 파일 내용은 JSON으로 바꾸지 않고 본문에 그대로 싣는다.
    const { data, ...rest } = args;
    const binary = data instanceof Uint8Array;
    const response = await fetch(`/ipc/${encodeURIComponent(command)}`, {
      method: 'POST',
      headers: { 'X-Arguments': encodeURIComponent(JSON.stringify(binary ? rest : args)) },
      body: binary ? data : undefined,
    });
    if (response.headers.get('Content-Type') === 'application/octet-stream') return response.arrayBuffer();
    const { value, error } = await response.json();
    if (error !== undefined) throw error; // Tauri처럼 문자열을 던진다
    return value;
  }

  const label = 'main';
  Object.assign(window, {
    isTauri: true,
    __TAURI_INTERNALS__: {
      invoke,
      metadata: { currentWindow: { label }, currentWebview: { windowLabel: label, label } },
      transformCallback(callback, once = false) {
        const id = next++;
        callbacks.set(id, (value) => {
          if (once) callbacks.delete(id);
          return callback?.(value);
        });
        return id;
      },
      unregisterCallback: (id) => callbacks.delete(id),
    },
    __TAURI_EVENT_PLUGIN_INTERNALS__: {
      unregisterListener: (event, id) => listeners.get(event)?.delete(id),
    },
    // 앱이 화면에 사건을 알릴 때 부른다. 듣는 곳이 없으면 false.
    hhwpEmit(event, payload) {
      const handlers = [...(listeners.get(event) ?? [])];
      handlers.forEach(([id, handler]) => callbacks.get(handler)?.({ event, id, payload }));
      return handlers.length > 0;
    },
  });
})();
