import { WasmBridge } from '@/upstream/core';
import type { DocumentInfo } from '@/upstream/core';
import { buildContentLossNotice } from '@upstream/core/export-content-loss';
import type { DocumentExportArtifact } from '@upstream/core/export-content-loss';
import { remove, stat } from '@tauri-apps/plugin-fs';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { finiteFileSize, readFileInChunks, writeFileInChunks } from './chunked-fs';
import { loadDocumentForOpen } from './document-open';
import { renderFirstPage, verifyExport } from './engine-check';
import { openPrintDialog } from '@/ui/print-dialog';
import type { PaperSize } from '@/ui/print-dialog';
import { t } from '../hop-i18n';

type SaveFormat = 'hwp' | 'hwpx';
type DocumentFormat = SaveFormat | 'hml';

const PREVIEW_SIZE_LIMIT = 20 * 1024 * 1024;

interface NativeOpenResult {
  docId: string;
  fileName: string;
  sourcePath?: string | null;
  format: DocumentFormat;
  pageCount: number;
  revision: number;
  dirty: boolean;
  warnings: unknown[];
}

interface SourceFingerprint {
  len: number;
  modifiedMillis: number;
  contentHash: number;
}

interface ExternalModificationStatus {
  changed: boolean;
  sourcePath?: string | null;
  reason?: string | null;
}

export type DesktopUpdateState =
  | { status: 'idle' }
  | {
      status: 'available';
      version: string;
    }
  | {
      status: 'downloading';
      version: string;
      downloadedBytes: number;
      totalBytes?: number | null;
    }
  | {
      status: 'ready';
      version: string;
    }
  | {
      status: 'error';
      version: string;
      message: string;
    };

export interface DesktopSaveResult {
  docId: string;
  sourcePath?: string | null;
  format: DocumentFormat;
  revision: number;
  dirty: boolean;
  warnings: unknown[];
}

export interface RecentDocument {
  path: string;
  fileName: string;
}

export interface DesktopLoadPayload {
  docInfo: DocumentInfo;
  message: string;
}

export interface DesktopBridgeApi {
  openDocumentFromDialog(): Promise<DesktopLoadPayload | null>;
  openDocumentByPath(path: string): Promise<DesktopLoadPayload | null>;
  takePendingOpenPaths(): Promise<string[]>;
  createNewDocumentAsync(): Promise<DesktopLoadPayload | null>;
  createNewWindow(): Promise<string>;
  saveDocumentFromCommand(): Promise<DesktopSaveResult | null>;
  saveDocumentAsFromCommand(): Promise<DesktopSaveResult | null>;
  exportPdfFromCommand(): Promise<string | null>;
  printCurrentWebview(paper: PaperSize): Promise<void>;
  destroyCurrentWindow(): Promise<void>;
  cancelAppQuit(): Promise<void>;
  revealInFolder(): Promise<void>;
  listRecentDocuments(): Promise<RecentDocument[]>;
  clearRecentDocuments(): Promise<void>;
  renderDocumentPreview(path: string): Promise<string>;
  getUpdateState(): Promise<DesktopUpdateState>;
  startUpdateInstall(): Promise<void>;
  restartToApplyUpdate(): Promise<void>;
  hasUnsavedChanges(): boolean;
  markDocumentDirty(): void;
  confirmWindowClose(): Promise<boolean>;
}

export class TauriBridge extends WasmBridge implements DesktopBridgeApi {
  private docId: string | null = null;
  private sourcePath: string | null = null;
  private sourceFormat: DocumentFormat = 'hwp';
  private revision = 0;
  private dirty = false;
  private documentOperationPending = false;
  private acceptedLoss: SaveFormat | null = null;
  private previewQueue: Promise<unknown> = Promise.resolve();

  async openDocumentFromDialog(): Promise<DesktopLoadPayload | null> {
    return this.withDocumentOperation(async () => {
      const { open } = await import('@tauri-apps/plugin-dialog');
      const selected = await open({
        multiple: false,
        filters: [{ name: t('hop.save.filterHwpHwpx'), extensions: ['hwp', 'hwpx', 'hml'] }],
      });
      if (!selected || Array.isArray(selected)) return null;
      return this.openDocumentPath(selected);
    });
  }

  async openDocumentByPath(path: string): Promise<DesktopLoadPayload | null> {
    return this.withDocumentOperation(() => this.openDocumentPath(path));
  }

  private async openDocumentPath(path: string): Promise<DesktopLoadPayload | null> {
    if (!(await this.confirmReadyForDocumentReplacement())) return null;

    await this.invoke<void>('prepare_document_open', { path });
    const { bytes, sourceFingerprint } = await this.readFileForOpen(path);
    const result = await this.invoke<NativeOpenResult>('open_document_tracking', {
      path,
      sourceFingerprint,
    });
    const previousDocId = this.docId;
    try {
      const info = await loadDocumentForOpen(this, bytes, result.fileName);
      if (!info) {
        await this.closeNativeDocument(result.docId);
        return null;
      }
      this.applyNativeOpenResult(result, this.normalizedSourceFormat(super.getSourceFormat()));
      await this.noteFinderRecentDocument(path);
      await this.recordRecentDocument(path);
      await this.closeReplacedDocument(previousDocId, result.docId);
      return {
        docInfo: info,
        message: t('ui.sbMessage.filePages', { p1: result.fileName, p2: info.pageCount }),
      };
    } catch (error) {
      await this.closeNativeDocument(result.docId);
      throw error;
    }
  }

  async takePendingOpenPaths(): Promise<string[]> {
    return this.invoke<string[]>('take_pending_open_paths');
  }

  async createNewDocumentAsync(): Promise<DesktopLoadPayload | null> {
    return this.withDocumentOperation(() => this.createDocument());
  }

  private async createDocument(): Promise<DesktopLoadPayload | null> {
    if (!(await this.confirmReadyForDocumentReplacement())) return null;

    const result = await this.invoke<NativeOpenResult>('create_document');
    const previousDocId = this.docId;
    try {
      const info = super.createNewDocument();
      this.applyNativeOpenResult(result);
      await this.closeReplacedDocument(previousDocId, result.docId);
      return {
        docInfo: info,
        message: t('ui.sbMessage.filePages', { p1: result.fileName, p2: info.pageCount }),
      };
    } catch (error) {
      await this.closeNativeDocument(result.docId);
      throw error;
    }
  }

  async createNewWindow(): Promise<string> {
    return this.invoke<string>('create_editor_window');
  }

  getSourceFormat(): string {
    return this.sourceFormat;
  }

  async saveDocumentFromCommand(): Promise<DesktopSaveResult | null> {
    return this.withDocumentOperation(() => this.saveDocument());
  }

  private async saveDocument(): Promise<DesktopSaveResult | null> {
    const docId = this.ensureDocumentLoaded();
    if (this.requiresPasswordForSave) {
      throw new Error(t('hop.save.encryptedInPlace'));
    }
    if (!this.sourcePath) {
      return this.saveDocumentAs();
    }
    if (this.sourceFormat === 'hml') {
      return this.saveDocumentAs();
    }
    return this.saveThroughStaging(docId, null);
  }

  async saveDocumentAsFromCommand(): Promise<DesktopSaveResult | null> {
    return this.withDocumentOperation(() => this.saveDocumentAs());
  }

  private async saveDocumentAs(): Promise<DesktopSaveResult | null> {
    const docId = this.ensureDocumentLoaded();
    const targetPath = await this.selectDocumentSavePath();
    if (!targetPath) return null;
    if (this.requiresPasswordForSave) {
      const { message } = await import('@tauri-apps/plugin-dialog');
      const saveWithoutPassword = t('dialog.saveAs.plaintextButton.text');
      const choice = await message(t('hop.save.withoutPasswordPrompt'), {
        title: saveWithoutPassword, kind: 'warning',
        buttons: { ok: saveWithoutPassword, cancel: t('hop.common.cancel') },
      });
      if (choice !== saveWithoutPassword && choice !== 'Ok') return null;
    }
    return this.saveThroughStaging(docId, targetPath);
  }

  async exportPdfFromCommand(): Promise<string | null> {
    return this.withDocumentOperation(() => this.exportPdf());
  }

  private async exportPdf(): Promise<string | null> {
    this.ensureDocumentLoaded();
    const { save } = await import('@tauri-apps/plugin-dialog');
    const targetPath = await save({
      defaultPath: `${this.documentName()}.pdf`,
      filters: [{ name: t('hop.save.filterPdf'), extensions: ['pdf'] }],
    });
    if (!targetPath) return null;
    const finalPath = this.withExtension(targetPath, 'pdf');
    await this.writePdf(finalPath, true);
    return finalPath;
  }

  private async writePdf(targetPath: string, openAfter: boolean): Promise<void> {
    await openPrintDialog(this, {
      print: (paper) => this.invoke<void>('print_to_pdf', { targetPath, openAfter, ...paper }),
    });
  }

  /** 명령줄 변환: 묻지 않고 연다. 암호 문서는 엔진의 오류를 그대로 돌려준다. */
  async loadForConversion(path: string): Promise<DocumentInfo> {
    await this.invoke<void>('prepare_document_open', { path });
    const { bytes } = await readFileInChunks(path);
    return super.loadDocument(bytes, path.split('/').pop());
  }

  /** 명령줄 변환: 화면의 저장 상태는 건드리지 않고 파일만 만든다. */
  async exportTo(targetPath: string): Promise<void> {
    if (/\.pdf$/i.test(targetPath)) return this.writePdf(targetPath, false);
    const { bytes, contentLoss } = this.exportVerified(this.saveFormatOf(targetPath));
    const stagedPath = await this.invoke<string>('prepare_staged_hwp_save', { targetPath });
    await writeFileInChunks(stagedPath, bytes);
    await this.invoke<void>('commit_conversion', { stagedPath, targetPath, notice: buildContentLossNotice(contentLoss) });
  }

  async printCurrentWebview(paper: PaperSize): Promise<void> {
    await this.withDocumentOperation(() => this.invoke<void>('print_webview', { ...paper }));
  }

  async destroyCurrentWindow(): Promise<void> {
    await this.invoke<void>('destroy_current_window');
  }

  async cancelAppQuit(): Promise<void> {
    await this.invoke<void>('cancel_app_quit');
  }

  async revealInFolder(): Promise<void> {
    if (!this.sourcePath) return;
    await this.invoke<void>('reveal_in_folder', { path: this.sourcePath });
  }

  async listRecentDocuments(): Promise<RecentDocument[]> {
    return this.invoke<RecentDocument[]>('list_recent_documents');
  }

  async clearRecentDocuments(): Promise<void> {
    await this.invoke<void>('clear_recent_documents');
  }

  async renderDocumentPreview(path: string): Promise<string> {
    // 여러 문서를 한꺼번에 읽으면 화면이 멈추므로 하나씩 그린다.
    const preview = this.previewQueue.then(async () => {
      await this.invoke<void>('prepare_document_open', { path });
      if ((await stat(path)).size > PREVIEW_SIZE_LIMIT) throw new Error('문서가 커서 미리보기를 생략합니다.');
      return renderFirstPage((await readFileInChunks(path)).bytes);
    });
    this.previewQueue = preview.catch(() => undefined);
    return preview;
  }

  async getUpdateState(): Promise<DesktopUpdateState> {
    return this.invoke<DesktopUpdateState>('get_update_state');
  }

  async startUpdateInstall(): Promise<void> {
    await this.invoke<void>('start_update_install');
  }

  async restartToApplyUpdate(): Promise<void> {
    await this.invoke<void>('restart_to_apply_update');
  }

  hasUnsavedChanges(): boolean {
    return Boolean(this.docId && this.dirty);
  }

  markDocumentDirty(): void {
    if (!this.docId || this.dirty) return;
    this.dirty = true;
    void this.invoke<void>('mark_document_dirty', { docId: this.docId }).catch((error: unknown) => {
      console.warn('[TauriBridge] native dirty state update failed:', error);
    });
    this.updateDocumentTitle();
  }

  async confirmWindowClose(): Promise<boolean> {
    if (this.documentOperationPending) return false;
    return this.withDocumentOperation(async () => {
      const canClose = await this.confirmReadyForDocumentReplacement();
      if (canClose) await this.releaseCurrentNativeDocument();
      return canClose;
    });
  }

  // A password or native dialog can stay open while Finder/menu events arrive.
  // Keep each document transaction exclusive; internal safety saves share its lock.
  private async withDocumentOperation<T>(operation: () => Promise<T>): Promise<T> {
    if (this.documentOperationPending) {
      throw new Error(t('hop.save.busy'));
    }
    this.documentOperationPending = true;
    try {
      return await operation();
    } finally {
      this.documentOperationPending = false;
    }
  }

  private async invoke<T>(command: string, args: Record<string, unknown> = {}): Promise<T> {
    const { invoke } = await import('@tauri-apps/api/core');
    return invoke<T>(command, args);
  }

  private async closeNativeDocument(docId: string): Promise<void> {
    try {
      await this.invoke<void>('close_document', { docId });
    } catch (error) {
      console.warn('[TauriBridge] native document cleanup failed:', error);
    }
  }

  private async recordRecentDocument(path: string): Promise<void> {
    await this.invoke<void>('record_recent_document', { path }).catch((error: unknown) => {
      console.warn('[TauriBridge] recent document update failed:', error);
    });
  }

  private async noteFinderRecentDocument(path: string): Promise<void> {
    await this.invoke<void>('note_finder_recent_document', { path }).catch((error: unknown) => {
      console.warn('[TauriBridge] Finder recent document update failed:', error);
    });
  }

  private async closeReplacedDocument(previousDocId: string | null, nextDocId: string): Promise<void> {
    if (previousDocId && previousDocId !== nextDocId) {
      await this.closeNativeDocument(previousDocId);
    }
  }

  private async releaseCurrentNativeDocument(): Promise<void> {
    if (this.docId) {
      await this.closeNativeDocument(this.docId);
    }
    this.docId = null;
    this.sourcePath = null;
    this.dirty = false;
    this.updateDocumentTitle();
  }

  private ensureDocumentLoaded(): string {
    if (!this.docId) throw new Error(t('hop.save.noDocument'));
    return this.docId;
  }

  private async selectDocumentSavePath(): Promise<string | null> {
    const { save } = await import('@tauri-apps/plugin-dialog');
    const formats: SaveFormat[] = this.sourceFormat === 'hwp' ? ['hwp', 'hwpx'] : ['hwpx', 'hwp'];
    const names = { hwp: t('hop.save.filterHwp'), hwpx: t('hop.save.filterHwpx') };
    const path = await save({
      defaultPath: `${this.documentName()}.${formats[0]}`,
      filters: formats.map((format) => ({ name: names[format], extensions: [format] })),
    });
    if (!path) return null;
    return /\.hwpx?$/i.test(path) ? path : `${path}.${formats[0]}`;
  }

  private saveFormatOf(path: string): SaveFormat {
    return /\.hwpx$/i.test(path) ? 'hwpx' : 'hwp';
  }

  private exportVerified(format: SaveFormat): DocumentExportArtifact {
    const artifact = format === 'hwpx' ? super.exportHwpxWithReport() : super.exportHwpWithReport();
    verifyExport(artifact.bytes);
    return artifact;
  }

  /** 형식에 담지 못하는 내용이 있으면 원본을 바꾸기 전에 한 번 묻는다. */
  private async exportConfirmingLoss(format: SaveFormat): Promise<Uint8Array | null> {
    const { bytes, contentLoss } = this.exportVerified(format);
    if (contentLoss.count === 0 || this.acceptedLoss === format) return bytes;
    const { message } = await import('@tauri-apps/plugin-dialog');
    const saveLabel = t('command.file.save.label');
    const choice = await message(
      t('hop.save.lossPrompt', { format: format.toUpperCase(), count: contentLoss.count }),
      {
        title: t('hop.save.lossTitle'),
        kind: 'warning',
        buttons: { ok: saveLabel, cancel: t('hop.common.cancel') },
      },
    );
    if (choice !== saveLabel && choice !== 'Ok') return null;
    this.acceptedLoss = format;
    return bytes;
  }

  private async saveThroughStaging(
    docId: string,
    targetPath: string | null,
  ): Promise<DesktopSaveResult | null> {
    const finalPath = targetPath ?? this.sourcePath;
    if (!finalPath) throw new Error(t('hop.save.needsPath'));

    const allowExternalOverwrite = await this.confirmExternalOverwriteIfNeeded(docId, finalPath);
    if (allowExternalOverwrite === null) return null;
    const bytes = await this.exportConfirmingLoss(this.saveFormatOf(finalPath));
    if (!bytes) return null;

    const stagedPath = await this.invoke<string>('prepare_staged_hwp_save', { targetPath: finalPath });
    try {
      await writeFileInChunks(stagedPath, bytes);
      const result = await this.invoke<DesktopSaveResult>('commit_staged_hwp_save', {
        docId,
        stagedPath,
        targetPath: finalPath,
        expectedRevision: this.revision,
        allowExternalOverwrite,
      });
      this.applyNativeSaveResult(result);
      this.requiresPasswordForSave = false;
      await this.noteFinderRecentDocument(finalPath);
      return result;
    } finally {
      await remove(stagedPath).catch(() => undefined);
    }
  }

  private async confirmExternalOverwriteIfNeeded(
    docId: string,
    targetPath: string | null,
  ): Promise<boolean | null> {
    const effectivePath = targetPath ?? this.sourcePath;
    const status = await this.invoke<ExternalModificationStatus>('check_external_modification', {
      docId,
      targetPath: effectivePath,
    });
    if (!status.changed) return false;

    const { message } = await import('@tauri-apps/plugin-dialog');
    const overwriteLabel = t('hop.save.overwrite');
    const cancelLabel = t('hop.save.cancelSave');
    const result = await message(
      [
        t('hop.save.externalChanged'),
        status.sourcePath ? t('hop.save.externalFile', { path: status.sourcePath }) : '',
        status.reason ?? '',
        '',
        t('hop.save.externalWarning'),
      ].filter(Boolean).join('\n'),
      {
        title: t('hop.save.externalTitle'),
        kind: 'warning',
        buttons: {
          yes: overwriteLabel,
          no: cancelLabel,
          cancel: t('hop.common.cancel'),
        },
      },
    );

    return result === overwriteLabel || result === 'Yes' ? true : null;
  }

  private async confirmReadyForDocumentReplacement(): Promise<boolean> {
    if (!this.hasUnsavedChanges()) return true;

    const decision = await this.promptUnsavedChanges();
    if (decision === 'cancel') return false;
    if (decision === 'discard') return true;

    try {
      const result = await this.saveCurrentDocumentForSafety();
      return result !== null;
    } catch (error) {
      await this.showError(t('hop.save.failedTitle'), t('hop.save.failedBody', { error: String(error) }));
      return false;
    }
  }

  private async saveCurrentDocumentForSafety(): Promise<DesktopSaveResult | null> {
    if (this.requiresPasswordForSave) {
      return this.saveDocumentAs();
    }
    return this.saveDocument();
  }

  private async promptUnsavedChanges(): Promise<'save' | 'discard' | 'cancel'> {
    const { message } = await import('@tauri-apps/plugin-dialog');
    const saveLabel = t('command.file.save.label');
    const discardLabel = t('dialog.unsavedChanges.discardBtn.text');
    const result = await message(
      t('hop.save.confirmPrompt', { name: this.fileName || t('hop.save.currentDocument') }),
      {
        title: t('dialog.unsavedChanges.title'),
        kind: 'warning',
        buttons: {
          yes: saveLabel,
          no: discardLabel,
          cancel: t('hop.common.cancel'),
        },
      },
    );

    if (result === saveLabel || result === 'Yes') return 'save';
    if (result === discardLabel || result === 'No') return 'discard';
    return 'cancel';
  }

  private async showError(title: string, text: string): Promise<void> {
    const { message } = await import('@tauri-apps/plugin-dialog');
    await message(text, {
      title,
      kind: 'error',
      buttons: { ok: t('hop.common.ok') },
    });
  }

  private withExtension(path: string, extension: string): string {
    const escaped = extension.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp(`\\.${escaped}$`, 'i').test(path) ? path : `${path}.${extension}`;
  }

  private async readFileForOpen(path: string): Promise<{
    bytes: Uint8Array;
    sourceFingerprint?: SourceFingerprint;
  }> {
    const before = await stat(path);
    const { bytes, contentHash } = await readFileInChunks(path, finiteFileSize(before.size));
    const after = await stat(path);
    const beforeFingerprint = this.statFingerprint(before);
    const afterFingerprint = this.statFingerprint(after);
    if (
      beforeFingerprint &&
      afterFingerprint &&
      (beforeFingerprint.len !== afterFingerprint.len ||
        beforeFingerprint.modifiedMillis !== afterFingerprint.modifiedMillis)
    ) {
      throw new Error(t('hop.save.changedWhileReading'));
    }
    return {
      bytes,
      sourceFingerprint: afterFingerprint
        ? {
            ...afterFingerprint,
            contentHash,
          }
        : undefined,
    };
  }

  private statFingerprint(
    info: Partial<{
      size: number;
      mtime: Date | null;
    }>,
  ): Pick<SourceFingerprint, 'len' | 'modifiedMillis'> | undefined {
    const size = finiteFileSize(info.size);
    const modifiedMillis = info.mtime instanceof Date ? info.mtime.getTime() : undefined;
    if (size === undefined || modifiedMillis === undefined || !Number.isFinite(modifiedMillis)) {
      return undefined;
    }
    return { len: size, modifiedMillis };
  }

  private normalizedSourceFormat(value: string): DocumentFormat {
    return value === 'hwpx' || value === 'hml' ? value : 'hwp';
  }

  private applyNativeOpenResult(result: NativeOpenResult, sourceFormat = result.format): void {
    this.docId = result.docId;
    this.sourcePath = result.sourcePath ?? null;
    this.sourceFormat = sourceFormat;
    this.revision = result.revision;
    this.dirty = result.dirty;
    this.fileName = result.fileName;
    this.acceptedLoss = null;
    this.updateDocumentTitle();
  }

  private applyNativeSaveResult(result: DesktopSaveResult): void {
    this.docId = result.docId;
    this.sourcePath = result.sourcePath ?? null;
    this.sourceFormat = result.format;
    this.revision = result.revision;
    this.dirty = result.dirty;
    if (this.sourcePath) {
      this.fileName = this.sourcePath.split(/[\\/]/).pop() || this.fileName;
    }
    this.updateDocumentTitle();
  }

  private documentName(): string {
    return this.fileName.replace(/\.(hwpx?|hml)$/i, '') || 'document';
  }

  private updateDocumentTitle(): void {
    const title = this.docId
      ? `${this.dirty ? '• ' : ''}${this.fileName || t('hop.window.untitled')} - HHwpEditor`
      : 'HHwpEditor';
    document.title = title;
    void getCurrentWindow().setTitle(title).catch(() => {
      console.warn('[TauriBridge] native window title update failed');
    });
  }
}
