import { readFileSync } from 'node:fs';
import { isAbsolute, resolve } from 'node:path';
import { normalizePath, type Plugin } from 'vite';

type OverrideStrategy = 'extension' | 'fork' | 'contribution';

interface OverrideEntry {
  id: string;
  specifier?: string;
  strategy: OverrideStrategy;
  reason: string;
}

interface OverrideManifest {
  schemaVersion: number;
  overrides: OverrideEntry[];
}

const manifestUrl = new URL('./overrides.json', import.meta.url);
const manifest = JSON.parse(readFileSync(manifestUrl, 'utf8')) as OverrideManifest;

validateManifest(manifest);

export const hopOverrides = manifest.overrides;

export function createHopOverrides(hopSrc: string) {
  return hopOverrides.map(({ id, specifier }) => ({
    find: specifier ?? `@/${id}`,
    replacement: resolve(hopSrc, id),
  }));
}

/**
 * rhwp의 글꼴 치환 코드도 HOP이 찾은 설치 글꼴 목록을 보게 한다. 그 코드는 별칭(`@/`)이 아니라 상대 경로로
 * 원본 local-fonts를 불러와서, 그대로 두면 설치된 글꼴을 모두 없는 글꼴로 알고 다른 글꼴로 그린다.
 */
export function useHopLocalFonts(upstreamSrc: string, hopSrc: string): Plugin {
  const importers = new Set([normalizePath(resolve(upstreamSrc, 'core/font-substitution.ts'))]);
  return {
    name: 'use-hop-local-fonts',
    enforce: 'pre',
    resolveId(source, importer) {
      if (source !== './local-fonts.ts' || !importer || !importers.has(normalizePath(importer))) return null;
      return normalizePath(resolve(hopSrc, 'core/local-fonts.ts'));
    },
  };
}

function validateManifest(candidate: OverrideManifest): void {
  if (candidate.schemaVersion !== 1 || !Array.isArray(candidate.overrides)) {
    throw new Error('Unsupported rhwp studio override manifest');
  }
  const ids = new Set<string>();
  for (const entry of candidate.overrides) {
    if (!entry.id || ids.has(entry.id)) throw new Error(`Invalid or duplicate HOP override: ${entry.id}`);
    const segments = entry.id.split(/[\\/]+/);
    const isForeignAbsolutePath = /^[A-Za-z]:[\\/]/.test(entry.id) || /^[\\/]{2}/.test(entry.id);
    if (isAbsolute(entry.id) || isForeignAbsolutePath || segments.includes('..')) {
      throw new Error(`HOP override escapes the source root: ${entry.id}`);
    }
    if (!['extension', 'fork', 'contribution'].includes(entry.strategy)) {
      throw new Error(`Invalid strategy for HOP override: ${entry.id}`);
    }
    if (!entry.reason.trim()) throw new Error(`Missing reason for HOP override: ${entry.id}`);
    ids.add(entry.id);
  }
}
