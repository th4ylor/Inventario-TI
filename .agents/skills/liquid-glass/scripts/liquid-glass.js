/**
 * Vanilla JS Liquid Glass SVG Displacement & Refraction Engine
 * Adapted from https://github.com/nikdelvin/liquid-glass
 * Uses same-document <svg><filter id="lg-filter-*"> for strict CSP compatibility (default-src 'self').
 */
'use strict';

(function (global) {
  const SVG_NS = 'http://www.w3.org/2000/svg';
  let filterCounter = 0;

  function detectBackdropUrlSupport() {
    if (typeof document === 'undefined') return false;
    const testEl = document.createElement('div');
    testEl.style.cssText = 'backdrop-filter: url(#lg-support-test)';
    return (
      testEl.style.backdropFilter === 'url(#lg-support-test)' ||
      testEl.style.backdropFilter === 'url("#lg-support-test")'
    );
  }

  function ensureSvgContainer() {
    let svg = document.getElementById('lg-svg-defs');
    if (!svg) {
      svg = document.createElementNS(SVG_NS, 'svg');
      svg.id = 'lg-svg-defs';
      svg.setAttribute('aria-hidden', 'true');
      svg.setAttribute('width', '0');
      svg.setAttribute('height', '0');
      svg.style.cssText =
        'position:fixed;width:0;height:0;overflow:hidden;pointer-events:none;opacity:0;';
      const defs = document.createElementNS(SVG_NS, 'defs');
      svg.appendChild(defs);
      document.body.appendChild(svg);
    }
    return svg.querySelector('defs');
  }

  function getDisplacementMap({ height, width, radius, depth }) {
    const safeW = Math.max(24, Math.round(width));
    const safeH = Math.max(24, Math.round(height));
    const safeD = Math.max(2, Math.min(depth, Math.floor(Math.min(safeW, safeH) / 3)));
    const safeR = Math.max(2, Math.min(radius, Math.floor(Math.min(safeW, safeH) / 2)));
    const yPct = Math.min(45, Math.max(2, Math.ceil((safeR / safeH) * 15)));
    const xPct = Math.min(45, Math.max(2, Math.ceil((safeR / safeW) * 15)));

    return (
      'data:image/svg+xml;utf8,' +
      encodeURIComponent(
        `<svg height="${safeH}" width="${safeW}" viewBox="0 0 ${safeW} ${safeH}" xmlns="${SVG_NS}">
          <style>.mix { mix-blend-mode: screen; }</style>
          <defs>
            <linearGradient id="Y" x1="0" x2="0" y1="${yPct}%" y2="${100 - yPct}%">
              <stop offset="0%" stop-color="#0F0" />
              <stop offset="100%" stop-color="#000" />
            </linearGradient>
            <linearGradient id="X" x1="${xPct}%" x2="${100 - xPct}%" y1="0" y2="0">
              <stop offset="0%" stop-color="#F00" />
              <stop offset="100%" stop-color="#000" />
            </linearGradient>
          </defs>
          <rect x="0" y="0" height="${safeH}" width="${safeW}" fill="#808080" />
          <g filter="blur(2px)">
            <rect x="0" y="0" height="${safeH}" width="${safeW}" fill="#000080" />
            <rect x="0" y="0" height="${safeH}" width="${safeW}" fill="url(#Y)" class="mix" />
            <rect x="0" y="0" height="${safeH}" width="${safeW}" fill="url(#X)" class="mix" />
            <rect x="${safeD}" y="${safeD}" height="${Math.max(1, safeH - 2 * safeD)}" width="${Math.max(1, safeW - 2 * safeD)}" fill="#808080" rx="${safeR}" ry="${safeR}" filter="blur(${safeD}px)" />
          </g>
        </svg>`
      )
    );
  }

  function upsertFilterNode(filterId, { height, width, radius, depth, strength, chromaticAberration }) {
    const defs = ensureSvgContainer();
    const safeW = Math.max(24, Math.round(width));
    const safeH = Math.max(24, Math.round(height));
    const mapUrl = getDisplacementMap({ height: safeH, width: safeW, radius, depth });

    let filter = document.getElementById(filterId);
    if (!filter) {
      filter = document.createElementNS(SVG_NS, 'filter');
      filter.id = filterId;
      filter.setAttribute('color-interpolation-filters', 'sRGB');
      defs.appendChild(filter);
    }

    filter.innerHTML = `
      <feImage x="0" y="0" height="${safeH}" width="${safeW}" href="${mapUrl}" result="displacementMap" />
      <feDisplacementMap in="SourceGraphic" in2="displacementMap" scale="${strength + chromaticAberration * 2}" xChannelSelector="R" yChannelSelector="G" />
      <feColorMatrix type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="displacedR" />
      <feDisplacementMap in="SourceGraphic" in2="displacementMap" scale="${strength + chromaticAberration}" xChannelSelector="R" yChannelSelector="G" />
      <feColorMatrix type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="displacedG" />
      <feDisplacementMap in="SourceGraphic" in2="displacementMap" scale="${strength}" xChannelSelector="R" yChannelSelector="G" />
      <feColorMatrix type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="displacedB" />
      <feBlend in="displacedR" in2="displacedG" mode="screen" result="displacedRG" />
      <feBlend in="displacedRG" in2="displacedB" mode="screen" />
    `;
    return `#${filterId}`;
  }

  function applyLiquidGlass(element, supportsUrl) {
    if (!element || !element.isConnected) return;
    const rect = element.getBoundingClientRect();
    const width = Math.round(rect.width);
    const height = Math.round(rect.height);
    if (width < 16 || height < 16) return;

    const sizeKey = `${width}x${height}`;
    if (element.dataset.lgLastSize === sizeKey) return;
    element.dataset.lgLastSize = sizeKey;

    const computed = getComputedStyle(element);
    const radius = parseFloat(computed.borderTopLeftRadius) || 16;
    const blur = parseFloat(element.dataset.lgBlur ?? '12');
    const cab = parseFloat(element.dataset.lgCab ?? '1.5');
    const depth = parseFloat(element.dataset.lgDepth ?? '10');
    const strength = parseFloat(element.dataset.lgStrength ?? '32');
    const saturate = parseFloat(element.dataset.lgSaturate ?? '1.45');
    const brightness = parseFloat(element.dataset.lgBrightness ?? '1.04');

    if (supportsUrl) {
      if (!element.dataset.lgFilterId) {
        element.dataset.lgFilterId = `lg-filter-${++filterCounter}`;
      }
      const filterRef = upsertFilterNode(element.dataset.lgFilterId, {
        height,
        width,
        radius,
        depth,
        strength,
        chromaticAberration: cab,
      });
      const filterValue = `blur(${Math.round(blur / 2)}px) url("${filterRef}") blur(${blur}px) brightness(${brightness}) saturate(${saturate})`;
      element.style.backdropFilter = filterValue;
      element.style.webkitBackdropFilter = filterValue;
    } else {
      const fallbackBlur = Math.max(12, Math.min(24, Math.round(blur * 1.4)));
      const fallback = `blur(${fallbackBlur}px) saturate(180%)`;
      element.style.webkitBackdropFilter = fallback;
      element.style.backdropFilter = fallback;
    }
  }

  function initLiquidGlass(root = document) {
    const reduceTransparency =
      typeof matchMedia === 'function' &&
      matchMedia('(prefers-reduced-transparency: reduce)').matches;
    if (reduceTransparency) return;

    const supportsUrl = detectBackdropUrlSupport();
    const nodes = [...root.querySelectorAll('[data-liquid-glass]')];

    nodes.forEach((el) => {
      if (el.dataset.lgBound) {
        applyLiquidGlass(el, supportsUrl);
        return;
      }
      el.dataset.lgBound = '1';
      applyLiquidGlass(el, supportsUrl);
      if (typeof ResizeObserver === 'function') {
        const ro = new ResizeObserver(() => applyLiquidGlass(el, supportsUrl));
        ro.observe(el);
      }
    });
  }

  global.LiquidGlassEngine = {
    getDisplacementMap,
    initLiquidGlass,
    detectBackdropUrlSupport,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => initLiquidGlass());
  } else {
    initLiquidGlass();
  }
})(window);
