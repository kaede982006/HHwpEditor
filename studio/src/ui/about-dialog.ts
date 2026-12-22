import { AboutDialog as UpstreamAboutDialog } from '@/upstream/ui';
import { t } from '../hop-i18n';

/** 엔진(rhwp)의 정보 상자에 이 앱의 이름, 버전, 라이선스를 먼저 보여 준다. */
export class AboutDialog extends UpstreamAboutDialog {
  protected override createBody(): HTMLElement {
    const body = super.createBody();
    this.replace(body, '.about-product-name', 'HHwpEditor');
    this.replace(body, '.about-product-name-ko', t('hop.about.description'));
    this.replace(body, '.about-version', `${__HOP_VERSION__} · GPL-3.0-or-later`);
    this.replace(body, '.about-tech', `HOP 0.5.6 · rhwp ${__APP_VERSION__} (MIT)`);
    this.replace(body, '.about-copyright', '\u00A9 2026 HHwpEditor contributors · HOP contributors · Edward Kim (rhwp)');
    return body;
  }

  private replace(body: HTMLElement, selector: string, text: string): void {
    const element = body.querySelector(selector);
    if (element) element.textContent = text;
  }
}
