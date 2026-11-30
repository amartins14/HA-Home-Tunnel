// Where are we running?
// - 'panel':      custom panel inside HA's frontend; ha-* elements are registered.
// - 'ingress':    standalone page in an ingress iframe; ha-* elements
//                 are NOT available, so components use the kit's own HA-styled controls.
// - 'standalone': anything else (the demo page, tests).
export function hostContext() {
  if (customElements.get('home-assistant') || customElements.get('ha-card')) return 'panel';
  try {
    if (window.parent !== window && window.parent.document.querySelector('home-assistant')) return 'ingress';
  } catch {
    // cross-origin parent: treat as standalone
  }
  return 'standalone';
}

// True when an HA element can be used directly. Some (ha-selector, ha-date-input) are
// lazy-loaded by HA and only registered after HA itself first needs them.
export const hasHa = (tag) => !!customElements.get(tag);
