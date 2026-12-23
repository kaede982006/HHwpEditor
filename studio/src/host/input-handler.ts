// SPDX-License-Identifier: GPL-3.0-or-later
import { InputHandler as UpstreamInputHandler, InsertTextCommand } from '@/upstream/editor';

type Position = Parameters<UpstreamInputHandler['applyPendingCharShapeToRange']>[0];
type Operation = Parameters<UpstreamInputHandler['executeOperation']>[0];

/**
 * 선택 없이 고른 글꼴 같은 서식은 다음에 쓸 글자용으로 예약된다. rhwp 0.9.1은 한글 한 음절이 조합되는 동안
 * (ㅎ → 하 → 한) 두 번째 갱신에서 예약을 버려, 완성된 글자가 원래 서식으로 돌아간다. 쓰던 예약을 조합 끝으로 옮겨 잇는다.
 */
export class InputHandler extends UpstreamInputHandler {
  override applyPendingCharShapeToRange(anchor: Position, count: number): void {
    const pending = this.getPendingCharShape();
    super.applyPendingCharShapeToRange(anchor, count);
    if (!pending) return;
    this['pendingCharShape'] = pending;
    this['pendingCharShapeAnchor'] = { ...anchor, charOffset: anchor.charOffset + count };
  }

  /** 조합이 끝난 글자의 기록에도 예약 서식을 남겨, 되돌린 뒤 다시 실행해도 서식이 유지되게 한다. */
  override executeOperation(operation: Operation): void {
    if (operation.kind === 'record' && operation.command instanceof InsertTextCommand) {
      operation.command['charFormat'] ??= this.getPendingCharShape();
    }
    super.executeOperation(operation);
  }
}
