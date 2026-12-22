// SPDX-License-Identifier: GPL-3.0-or-later
import { loadWebFonts } from '@/core/font-loader';
import type { TauriBridge } from '@/core/tauri-bridge';

/** 명령줄 변환(--convert)이 부른다. 열린 문서도 화면도 없는 창에서만 쓴다. */
export function installConverter(bridge: TauriBridge): void {
  Object.assign(window, {
    hhwpConvert: async (source: string, target: string) => {
      const info = await bridge.loadForConversion(source);
      await loadWebFonts(info.fontsUsed ?? []);
      await bridge.exportTo(target);
    },
  });
}
