// HA theme variables, and nothing else. The kit has no colours or sizes of its own:
// every rule reads an HA theme variable, and when a theme doesn't set one it falls back
// to HA's own current default (HA frontend, 2026.11). Inside HA the variables are always
// set; the fallbacks only matter on a page opened outside HA.
//
// Defaults that differ between HA's light and dark mode use CSS light-dark(), which
// follows the page's color-scheme. The kit never sets color-scheme itself: HA, the
// ingress theme sync or a standalone page decides it.

const LD = (light, dark) => `light-dark(${light}, ${dark})`;

export const HA_DEFAULTS = {
  // Colours
  'primary-color': 'var(--ha-color-primary-40, #009ac7)',
  'rgb-primary-color': '0, 154, 199',
  'accent-color': '#ff9800',
  'text-primary-color': '#ffffff',
  'primary-text-color': LD('#141414', '#e1e1e1'),
  'secondary-text-color': LD('#5e5e5e', '#9b9b9b'),
  'disabled-text-color': LD('#bdbdbd', '#6f6f6f'),
  'disabled-color': LD('#bdbdbd', '#464646'),
  'primary-background-color': LD('#fafafa', '#111111'),
  'secondary-background-color': LD('#e5e5e5', '#282828'),
  'card-background-color': LD('#ffffff', '#1c1c1c'),
  'divider-color': LD('rgba(0, 0, 0, 0.12)', 'rgba(225, 225, 225, 0.12)'),
  'input-fill-color': LD('rgb(245, 245, 245)', 'rgba(255, 255, 255, 0.05)'),
  'error-color': '#db4437',
  'rgb-error-color': '219, 68, 55',
  'warning-color': '#ffa600',
  'rgb-warning-color': '255, 166, 0',
  'success-color': '#43a047',
  'rgb-success-color': '67, 160, 71',
  'info-color': '#039be5',
  'state-icon-color': '#44739e',
  // Header, as HA's app header reads it (the sidebar colours)
  'app-header-background-color': 'var(--sidebar-background-color, var(--card-background-color, ' + LD('#ffffff', '#1c1c1c') + '))',
  'app-header-text-color': 'var(--sidebar-text-color, var(--primary-text-color, ' + LD('#141414', '#e1e1e1') + '))',
  // The selected-tab line in the header, as HA's dashboards read it
  'app-header-selection-bar-color': 'var(--app-header-text-color, var(--sidebar-text-color, var(--primary-text-color, ' + LD('#141414', '#e1e1e1') + ')))',
  'code-font-family': 'var(--ha-font-family-code, monospace)',
  // Cards, as ha-card reads them
  'ha-card-background': 'var(--card-background-color, ' + LD('#ffffff', '#1c1c1c') + ')',
  'ha-card-border-radius': 'var(--ha-border-radius-lg, 12px)',
  'ha-card-border-width': '1px',
  'ha-card-border-color': 'var(--divider-color, ' + LD('rgba(0, 0, 0, 0.12)', 'rgba(225, 225, 225, 0.12)') + ')',
  'ha-card-box-shadow': 'none',
  'ha-card-header-color': 'var(--primary-text-color, ' + LD('#141414', '#e1e1e1') + ')',
  'ha-card-header-font-size': 'var(--ha-font-size-2xl, 24px)',
  // Buttons and dialogs, as ha-button / ha-dialog read them
  'ha-button-border-radius': 'var(--ha-border-radius-pill, 9999px)',
  'ha-dialog-border-radius': 'var(--ha-border-radius-3xl, 24px)',
  'ha-dialog-surface-background': 'var(--card-background-color, ' + LD('#ffffff', '#1c1c1c') + ')',
  // Switches, as ha-switch reads them (48x24 track, 18px thumb)
  'ha-switch-background-color': 'var(--ha-color-fill-disabled-quiet-resting, ' + LD('#f3f3f3', '#202020') + ')',
  'ha-switch-border-color': 'var(--ha-color-border-neutral-normal, ' + LD('#989898', '#7a7a7a') + ')',
  'ha-switch-thumb-background-color': 'var(--ha-color-on-neutral-normal, ' + LD('#5e5e5e', '#989898') + ')',
  'ha-switch-checked-background-color': 'var(--ha-color-fill-primary-normal-resting, ' + LD('#dff3fc', '#002e3e') + ')',
  'ha-switch-checked-border-color': 'var(--ha-color-border-primary-loud, #009ac7)',
  'ha-switch-checked-thumb-background-color': 'var(--ha-color-on-primary-normal, ' + LD('#009ac7', '#37c8fd') + ')',
  // Checkboxes, as ha-checkbox reads them (radios are drawn to match)
  'ha-checkbox-size': '20px',
  'ha-checkbox-border-radius': 'var(--ha-border-radius-sm, 4px)',
  'ha-color-border-neutral-normal': LD('#989898', '#7a7a7a'),
  'ha-color-fill-primary-loud-resting': 'var(--ha-color-primary-40, #009ac7)',
  'ha-checkbox-checked-icon-color': '#ffffff',
  // Sliders, as ha-slider reads them (4px track, 16px thumb)
  'ha-slider-track-color': 'var(--secondary-background-color, ' + LD('#e5e5e5', '#282828') + ')',
  'ha-slider-indicator-color': 'var(--primary-color, #009ac7)',
  'ha-slider-thumb-color': 'var(--primary-color, #009ac7)',
  // Screen insets HA sets on phones with a notch or home bar
  'safe-area-inset-left': '0px', 'safe-area-inset-right': '0px', 'safe-area-inset-bottom': '0px',
  // HA's header and bottom tab bar height
  'header-height': '56px',
  // Core size and type tokens
  'ha-space-1': '4px', 'ha-space-2': '8px', 'ha-space-3': '12px', 'ha-space-4': '16px', 'ha-space-5': '20px', 'ha-space-6': '24px',
  'ha-border-radius-sm': '4px', 'ha-border-radius-md': '8px', 'ha-border-radius-lg': '12px', 'ha-border-radius-xl': '16px', 'ha-border-radius-6xl': '36px',
  'ha-border-radius-pill': '9999px',
  'ha-font-family-body': 'Roboto, Noto, sans-serif',
  'ha-font-family-code': 'monospace',
  'ha-font-size-s': '12px', 'ha-font-size-m': '14px', 'ha-font-size-l': '16px', 'ha-font-size-xl': '20px', 'ha-font-size-2xl': '24px',
  'ha-font-weight-normal': '400', 'ha-font-weight-medium': '500', 'ha-font-weight-bold': '700',
  'ha-line-height-condensed': '1.2', 'ha-line-height-normal': '1.6',
};

// v('primary-color') -> 'var(--primary-color, var(--ha-color-primary-40, #009ac7))'
export function v(name) {
  if (!(name in HA_DEFAULTS)) throw new Error(`ha-panel-kit: unknown HA variable --${name}`);
  return `var(--${name}, ${HA_DEFAULTS[name]})`;
}

// rgba() from an HA rgb- triplet variable: rgb('primary', .15)
export const rgb = (name, alpha) => `rgba(${v(`rgb-${name}-color`)}, ${alpha})`;

// Base text style for a kit root, the same as HA's body text.
export const tokens = /* css */ `
:host{font-family:${v('ha-font-family-body')};font-size:${v('ha-font-size-m')};color:${v('primary-text-color')};-webkit-font-smoothing:antialiased}
`;

// HA conventions that aren't theme variables.
export const BREAKPOINT = 600; // one column under this container width (px)
export const TOUCH = 44; // minimum touch target (px)
