// Attach kit CSS to a shadow root (or document) once, via constructable stylesheets.
// Sheets are cached per CSS text, so many components share one CSSStyleSheet.
const cache = new Map();

export function adopt(root, ...cssTexts) {
  const sheets = cssTexts.filter(Boolean).map((css) => {
    if (!cache.has(css)) {
      const s = new CSSStyleSheet();
      s.replaceSync(css);
      cache.set(css, s);
    }
    return cache.get(css);
  });
  const target = root instanceof ShadowRoot || root instanceof Document ? root : root.shadowRoot;
  target.adoptedStyleSheets = [...new Set([...target.adoptedStyleSheets, ...sheets])];
}
