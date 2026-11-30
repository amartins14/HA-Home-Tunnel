// ha-panel-kit public API. Plain ES module, no dependencies, no build step required.
// Nothing here registers global custom elements, so several apps can load different
// kit versions on the same HA page without "already defined" collisions.
import { tokens } from './theme/tokens.js';
import { helpCss } from './components/help.js';
import { cardCss } from './components/card.js';
import { layoutCss } from './layout/cols.js';
import { selCss } from './ha/sel.js';
import { overlayCss } from './components/overlay.js';
import { dateTimeCss } from './components/datetime.js';
import { colorCss } from './components/color.js';
import { controlsCss } from './components/controls.js';
import { dialogCss } from './components/dialog.js';
import { textCss } from './components/text.js';
import { pageCss } from './components/page.js';
import { chartCss } from './components/chart.js';
import { uploadCss } from './components/upload.js';
import { wheelCss } from './components/wheel.js';
import { colorDialogCss } from './components/colordialog.js';

export { el, svg, mdi } from './core/el.js';
export { hostContext, hasHa } from './core/context.js';
export { tokens, v, rgb, HA_DEFAULTS, BREAKPOINT, TOUCH } from './theme/tokens.js';
export { adopt } from './theme/style.js';
export { syncThemeFromParent, THEME_VARS } from './theme/sync.js';
export { tooltip, helpLabel, helpIcon, hideTip, tipShown, onTipHide, helpCss } from './components/help.js';
export { cols, layoutCss } from './layout/cols.js';
export { card, button, cardCss } from './components/card.js';
export { sel, loadHaSelector, cardHelpers, loadPanelCode, selCss } from './ha/sel.js';
export { loadHa, missingHa, HA_ELEMENTS } from './ha/load.js';
export { openOverlay, closeOverlay, placeNear, overlayCss } from './components/overlay.js';
export { dropdown, openMenu } from './components/menu.js';
export { dateTimeField, dateTimeCss } from './components/datetime.js';
export { colorField, colorCss } from './components/color.js';
export { ask, dialogCss } from './components/dialog.js';
export { slider, numberField, switchToggle, checkbox, radioGroup, toggleGroup, controlsCss } from './components/controls.js';
export { textField, textCss } from './components/text.js';
export { icon, iconButton, menuButton, backButton, tabs, page, fab, pageCss } from './components/page.js';
export { chart, chartCss } from './components/chart.js';
export { pictureUpload, uploadCss } from './components/upload.js';
export { colorWheel, rgb2hs, hs2rgb, wheelCss } from './components/wheel.js';
export { colorDialog, kelvin2rgb, colorDialogCss } from './components/colordialog.js';

// All kit CSS, for adopt(shadowRoot, kitCss) in one call.
export const kitCss = [tokens, helpCss, cardCss, layoutCss, selCss, overlayCss, dateTimeCss, colorCss, controlsCss, dialogCss, textCss, pageCss, chartCss, uploadCss, wheelCss, colorDialogCss].join('\n');

export const VERSION = '0.5.6';
