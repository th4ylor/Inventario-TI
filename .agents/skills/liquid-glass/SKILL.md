---
name: liquid-glass
description: Pure CSS + SVG filter Liquid Glass refraction engine adapted from nikdelvin/liquid-glass. Use when styling web interfaces, navigation chrome, floating bars, hero cards, modals, buttons, or glass controls with realistic optical edge refraction, chromatic aberration, specular rim highlights, and automatic Safari glassmorphism fallback.
---

# Liquid Glass (nikdelvin/liquid-glass)

Pure CSS + SVG filter implementation of Apple's **Liquid Glass** optical material for web applications, adapted from [`nikdelvin/liquid-glass`](https://github.com/nikdelvin/liquid-glass).

## Core Mechanism

1. **Displacement Map (`getDisplacementMap`)**:
   - Generates a procedural SVG map sized to the element (`width` × `height`) with `#808080` neutral center and red/green edge gradients (`X` in `#F00` → `#000` for `xChannelSelector="R"`, `Y` in `#0F0` → `#000` for `yChannelSelector="G"`), plus a blurred inner `rx`/`ry` inset rect controlled by `depth`.
2. **Refraction & Chromatic Aberration Filter (`getDisplacementFilter`)**:
   - Uses `<filter color-interpolation-filters="sRGB">` with `<feImage>` + three `<feDisplacementMap>` passes offset by `strength + chromaticAberration * 2` (R), `strength + chromaticAberration` (G), and `strength` (B), isolated via `<feColorMatrix>` and recombined with `<feBlend mode="screen"/>`.
3. **CSS Backdrop Composition**:
   - Applies `backdrop-filter: blur(blur/2 px) url('#filter-or-data-uri') blur(blur px) brightness(brightness) saturate(saturate)` on browsers supporting `backdrop-filter: url(...)` (Chrome 76+, Edge 79+, Firefox 103+).
   - Automatically degrades on Safari / unsupported engines via `supportsBackdropFilterUrl` to `-webkit-backdrop-filter: blur(...) saturate(180%)` glassmorphism.
4. **Specular Rim & Layering**:
   - Uses three stacked layers inside `.liquid-glass`:
     - `.lg-overlay-bg` (`z-index: 1`) for subtle tinting
     - `.lg-filter-layer` / `.glass-box` (`z-index: 2`) holding the `backdrop-filter` + specular `box-shadow: inset 0 1px 0 rgba(255,255,255,.55), inset 0 0 6px rgba(255,255,255,.28)`
     - `.lg-content` (`z-index: 3`) keeping typography and controls crisp above the distortion layer.

## When & How to Apply in Web Apps (Combined with UI/UX Pro Max)

* **Apply to navigation, chrome, floating bars, modals, auth cards, and hero containers** — never distort dense data tables, form inputs, or long-form body copy.
* **Preserve Contrast (>= 4.5:1):** Ensure `.lg-overlay-bg` provides enough tint/opacity behind text so foreground labels remain WCAG AA compliant over any background.
* **CSP Compliance (`default-src 'self'`):** If the app enforces strict CSP without external scripts or `data:` filter URIs, inject inline `<svg><defs><filter id="lg-filter-...">` elements into the DOM and reference `url(#lg-filter-...)` (see [scripts/liquid-glass.js](./scripts/liquid-glass.js)), or use `data:image/svg+xml` when `img-src data:` is permitted.
* **Accessibility Fallbacks:**
  - Under `@media (prefers-reduced-transparency: reduce)`, switch to opaque high-contrast surfaces.
  - Under `@media (prefers-reduced-motion: reduce)`, disable hover scale/tilt transitions and background motion.

## Reference Assets

* Original SVG displacement & chromatic aberration math: [references/liquidGlass.ts](./references/liquidGlass.ts)
* Original Astro component & styles: [references/LiquidGlass.astro](./references/LiquidGlass.astro)
* Vanilla JS runtime helper (zero dependencies, `ResizeObserver` aware): [scripts/liquid-glass.js](./scripts/liquid-glass.js)
