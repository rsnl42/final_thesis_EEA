/**
 * Client-side Visualization & Panel Exporter (PNG with Title, Active Context, & Timestamp)
 * Captures the live rendered DOM/SVG state (preserving active filters, dropdowns, and selections)
 * without external dependencies or server round-trips.
 */
(function () {
  'use strict';

  const MAX_CANVAS_W = 2800;
  const MAX_CANVAS_H = 4400;
  const LARGE_NODE_THRESHOLD = 2200;
  const LARGE_PIXEL_THRESHOLD = 7500000;
  const LARGE_BLOB_BYTES = 2 * 1024 * 1024; // 2 MB

  function formatTimestamp(date) {
    const d = date || new Date();
    const pad = (n) => String(n).padStart(2, '0');
    const yyyy = d.getUTCFullYear();
    const mm = pad(d.getUTCMonth() + 1);
    const dd = pad(d.getUTCDate());
    const hh = pad(d.getUTCHours());
    const min = pad(d.getUTCMinutes());
    return `${yyyy}-${mm}-${dd} ${hh}:${min} UTC`;
  }

  function slugify(str) {
    return String(str || 'dashboard-viz')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 60) || 'dashboard-viz';
  }

  function collectActiveContext(rootEl, explicitContext) {
    if (explicitContext) return explicitContext;
    const parts = [];

    // 1. Capture active <select> values inside the target container
    if (rootEl) {
      const selects = rootEl.querySelectorAll('select');
      selects.forEach((sel) => {
        if (sel.offsetParent === null) return; // skip hidden controls
        const opt = sel.options[sel.selectedIndex];
        if (!opt) return;
        let label = '';
        const lbl = sel.closest('label');
        if (lbl) {
          const span = lbl.querySelector('span');
          if (span) label = span.textContent.trim();
        }
        parts.push(label ? `${label}: ${opt.text.trim()}` : opt.text.trim());
      });

      // 2. Capture active search inputs with values
      const inputs = rootEl.querySelectorAll('input[type="text"], input[type="search"]');
      inputs.forEach((inp) => {
        if (inp.offsetParent !== null && inp.value && inp.value.trim()) {
          parts.push(`Filter: "${inp.value.trim()}"`);
        }
      });

      // 3. Capture active pressed filter pills inside container
      const activeBtns = rootEl.querySelectorAll('button[aria-pressed="true"], button.active');
      activeBtns.forEach((btn) => {
        if (btn.offsetParent === null) return;
        const txt = btn.textContent.replace(/\s+/g, ' ').trim();
        if (txt && txt.length <= 40 && !parts.includes(txt)) {
          parts.push(txt);
        }
      });
    }

    // 4. Fallback to active country pill if inside systemic/landing context and nothing else captured
    if (parts.length === 0) {
      const countryEl = document.getElementById('country-name-text');
      const systemic = document.getElementById('canvas-systemic');
      if (countryEl && systemic && !systemic.classList.contains('hidden')) {
        parts.push(`Country: ${countryEl.textContent.trim()}`);
      }
    }

    return parts.slice(0, 5).join(' · ');
  }

  const STYLE_PROPS = [
    'display', 'position', 'box-sizing', 'width', 'height', 'min-width', 'max-width',
    'margin', 'padding', 'border-top', 'border-right', 'border-bottom', 'border-left',
    'border-radius', 'background-color', 'background-image', 'box-shadow',
    'color', 'font-family', 'font-size', 'font-weight', 'font-style', 'font-variant-numeric',
    'line-height', 'letter-spacing', 'text-align', 'text-transform', 'text-decoration',
    'white-space', 'word-break', 'overflow-wrap',
    'flex', 'flex-direction', 'flex-wrap', 'align-items', 'justify-content', 'gap',
    'grid-template-columns', 'grid-column', 'vertical-align', 'opacity', 'overflow',
    'border-collapse', 'table-layout', 'fill', 'fill-opacity', 'stroke', 'stroke-opacity',
    'stroke-width', 'stroke-dasharray', 'stroke-linecap', 'stroke-linejoin'
  ];

  const SKIP_VALUES = new Set(['none', 'normal', 'auto', 'static', 'visible', 'rgba(0, 0, 0, 0)', '0px', '0px none rgb(0, 0, 0)']);

  function inlineComputedStyles(srcNode, dstNode) {
    if (srcNode.nodeType !== 1 || dstNode.nodeType !== 1) return;
    const isSvg = srcNode.namespaceURI === 'http://www.w3.org/2000/svg';
    const cs = window.getComputedStyle(srcNode);
    let styleStr = '';
    for (let i = 0; i < STYLE_PROPS.length; i++) {
      const prop = STYLE_PROPS[i];
      if (isSvg && (prop.startsWith('border') || prop.startsWith('flex') || prop.startsWith('grid') || prop === 'background-color' || prop === 'background-image' || prop === 'padding' || prop === 'margin')) {
        continue;
      }
      const val = cs.getPropertyValue(prop);
      if (!val || SKIP_VALUES.has(val)) continue;
      if (prop === 'background-image' && val.includes('url(') && !val.includes('gradient')) continue;
      styleStr += `${prop}:${val};`;
    }
    if (styleStr) {
      dstNode.setAttribute('style', styleStr + (dstNode.getAttribute('style') || ''));
    }
    const srcChildren = srcNode.children;
    const dstChildren = dstNode.children;
    const len = Math.min(srcChildren.length, dstChildren.length);
    for (let i = 0; i < len; i++) {
      inlineComputedStyles(srcChildren[i], dstChildren[i]);
    }
  }

  function showToast(msg, durationMs) {
    let toast = document.getElementById('viz-export-toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.id = 'viz-export-toast';
      toast.style.cssText =
        'position:fixed;bottom:20px;left:50%;transform:translateX(-50%);z-index:9999;' +
        'background:#0f172a;color:#f8fafc;padding:8px 16px;border-radius:10px;' +
        'font-size:12px;font-weight:600;box-shadow:0 10px 25px rgba(0,0,0,0.25);' +
        'border:1px solid rgba(255,255,255,0.12);transition:opacity 0.2s;pointer-events:none;';
      document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.style.opacity = '1';
    clearTimeout(toast._timer);
    if (durationMs !== 0) {
      toast._timer = setTimeout(() => {
        toast.style.opacity = '0';
      }, durationMs || 2600);
    }
  }

  function hideToast() {
    const toast = document.getElementById('viz-export-toast');
    if (toast) toast.style.opacity = '0';
  }

  const _dataUriCache = new Map();

  function iso2ToFlagEmoji(code) {
    const c = String(code || '').trim().toUpperCase();
    if (!/^[A-Z]{2}$/.test(c)) return '';
    return String.fromCodePoint(0x1F1E6 + c.charCodeAt(0) - 65, 0x1F1E6 + c.charCodeAt(1) - 65);
  }

  async function fetchAsDataUri(src) {
    if (_dataUriCache.has(src)) return _dataUriCache.get(src);
    try {
      const resp = await fetch(src, { mode: 'cors' });
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      const blob = await resp.blob();
      const dataUri = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onloadend = () => resolve(reader.result);
        reader.onerror = reject;
        reader.readAsDataURL(blob);
      });
      _dataUriCache.set(src, dataUri);
      return dataUri;
    } catch (_) {
      _dataUriCache.set(src, null);
      return null;
    }
  }

  async function sanitizeCloneForExport(clone) {
    // Remove export buttons and non-export UI
    clone.querySelectorAll('.no-export, [data-no-export="true"]').forEach((el) => el.remove());

    // Expand scrollable containers so wide tables/charts aren't clipped
    clone.querySelectorAll('.overflow-x-auto, .overflow-auto, .overflow-y-auto').forEach((el) => {
      el.style.overflow = 'visible';
      el.style.maxHeight = 'none';
      el.style.maxWidth = 'none';
    });

    // Inline external <img> (e.g. flagcdn PNGs) as CORS-safe data URIs.
    // Convert twemoji SVG <img> elements back to native Unicode emoji text to avoid
    // nested data:image/svg+xml inside <foreignObject> (which fails rasterization in Chrome/Safari).
    const imgs = Array.from(clone.querySelectorAll('img'));
    await Promise.all(imgs.map(async (img) => {
      const src = img.getAttribute('src') || '';
      const alt = (img.getAttribute('alt') || '').trim();
      if (img.classList.contains('emoji') || /twemoji/i.test(src)) {
        const span = document.createElement('span');
        span.textContent = alt || '';
        span.style.cssText = 'font-family:"Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji",sans-serif;font-size:1em;';
        img.replaceWith(span);
        return;
      }
      if (!src || src.startsWith('data:image/png') || src.startsWith('data:image/jpeg') || src.startsWith('data:image/webp')) return;
      try {
        const url = new URL(src, window.location.href);
        if (url.origin !== window.location.origin) {
          const dataUri = await fetchAsDataUri(url.href);
          if (dataUri && !dataUri.startsWith('data:image/svg')) {
            img.setAttribute('src', dataUri);
            return;
          }
          const m = url.pathname.match(/\/([a-z]{2})\.png$/i);
          const emoji = iso2ToFlagEmoji(m ? m[1] : (alt.length === 2 ? alt : ''));
          const span = document.createElement('span');
          span.textContent = emoji ? `${emoji} ` : (alt ? `[${alt}] ` : '');
          span.style.cssText = 'font-size:12px;margin-right:2px;';
          img.replaceWith(span);
        }
      } catch (_) {
        img.remove();
      }
    }));

    // Sync live <select> values into rendered text or selected attribute so cloned state matches view
    clone.querySelectorAll('select').forEach((sel) => {
      const idx = sel.selectedIndex;
      if (idx >= 0 && sel.options[idx]) {
        sel.options[idx].setAttribute('selected', 'selected');
      }
    });
  }

  function triggerBlobDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      a.remove();
      URL.revokeObjectURL(url);
    }, 1500);
  }

  function escapeXml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function detectDataStatusAndSource(el, opts) {
    // Only show mode pill when data is DEMO/SYNTHETIC, SANDBOX, or FALLBACK/PROXY (omit for normal real data)
    let modeLabel = '';
    let modeTone = ''; // '' | 'demo' | 'fallback'
    let caveat = (opts && opts.caveat) || '';
    let source = (opts && opts.source) || el.getAttribute('data-export-source') || '';

    const elId = el.id || '';
    const gigaPill = document.getElementById('giga-status-pill');
    const commBadge = document.getElementById('community-evidence-mode-badge');

    // 1. Check GIGA Connectivity Monitor mode
    if (elId === 'giga-connectivity-monitor' && gigaPill) {
      const txt = gigaPill.textContent.trim();
      if (/fallback|osm|ookla/i.test(txt)) {
        modeLabel = 'FALLBACK PROXY';
        modeTone = 'fallback';
        source = source || 'OpenStreetMap (amenity=school) + Ookla Open Data (~600 m tiles)';
        caveat = caveat || 'Area-level connectivity proxy (~600 m tile), not direct school-router measurements or official UNICEF-ITU Giga statistics.';
      } else {
        source = source || 'UNICEF-ITU Giga Project Connect API';
      }
    }
    // 2. Check Admin-1 Explorer
    else if (elId === 'mlab-admin1-explorer-root' || el.classList.contains('a1x')) {
      modeLabel = 'AREA PROXY';
      modeTone = 'fallback';
      source = source || 'M-Lab Admin-1 measurements; OSM schools + Ookla (~600 m tile) speed proxies';
      caveat = caveat || 'School dots show OSM locations with Ookla area-level speed proxies, not direct in-school measurements.';
    }
    // 3. Check Survey / Matrix / Heatmap / Observatory charts against surveyDataMode
    else {
      const surveyMode = (typeof window.surveyDataMode === 'string') ? window.surveyDataMode : '';
      const badgeVisible = commBadge && !commBadge.classList.contains('hidden');
      const badgeTxt = commBadge ? commBadge.textContent.trim() : '';

      const isSurveyChart = /^(card-elec-by-loc|card-internet-dist|card-connection-source|card-workload-dist|card-provider-|card-expert-|triangulation-heatmap-section|supply-demand-mismatch-matrix|tab3-comparison-table-wrapper)/.test(elId);

      if (surveyMode === 'demo' || (badgeVisible && /demo|synthetic/i.test(badgeTxt))) {
        if (isSurveyChart || elId === 'africa-map-export-panel') {
          modeLabel = 'DEMO / SYNTHETIC';
          modeTone = 'demo';
          caveat = caveat || 'Includes calibrated synthetic/demo survey baseline — not verified live Kobo field responses.';
        }
      } else if (surveyMode === 'sandbox' || (badgeVisible && /sandbox/i.test(badgeTxt))) {
        modeLabel = 'SESSION SANDBOX';
        modeTone = 'demo';
        caveat = caveat || 'Client-side sandbox session data (not persisted to the verified observatory database).';
      }

      if (!source) {
        if (elId === 'triangulation-heatmap-section') {
          source = 'World Bank WDI · UNESCO UIS · ITU · Afrobarometer R10 (N=11,200) · AoA Teacher Survey';
        } else if (elId === 'supply-demand-mismatch-matrix') {
          source = 'World Bank / UNESCO Learning Poverty · WDI · ITU · Curated SSA EdTech Supply Catalog';
          caveat = caveat || 'PROXY learning-poverty values use UNESCO adult-illiteracy deficit where standardized data is unavailable.';
        } else if (elId === 'macro-fiscal-table-container') {
          source = 'IMF GFS COFOG (2017-2024) · IATI Datastore · World Bank EdStats';
        } else if (elId === 'tab3-comparison-table-wrapper') {
          source = 'WDI · UNESCO UIS · ITU · IMF COFOG · World Bank SPI · AfroBench';
        } else if (elId === 'africa-map-export-panel') {
          source = 'World Bank WDI · UNESCO UIS · M-Lab · Afrobarometer R10 · Natural Earth';
        } else if (elId.startsWith('card-')) {
          source = 'AoA Community Evidence & Survey Instrument Layer';
        } else {
          source = 'EdTech Policy Observatory (WDI · UIS · ITU · Afrobarometer · M-Lab)';
        }
      }
    }

    return { modeLabel, modeTone, source, caveat };
  }

  /**
   * Export a target element (or selector/ID) as a crisp PNG with Title, Active Context, & Date/Time.
   * @param {string|HTMLElement} targetOrId
   * @param {Object} [options]
   * @param {string} [options.title]
   * @param {string} [options.context]
   * @param {string} [options.source]
   * @param {string} [options.caveat]
   * @param {string} [options.filename]
   * @param {HTMLElement} [options.button]
   */
  async function exportDashboardViz(targetOrId, options) {
    const opts = options || {};
    const el = typeof targetOrId === 'string'
      ? document.getElementById(targetOrId) || document.querySelector(targetOrId)
      : targetOrId;

    if (!el) {
      showToast('Could not locate visualization to export.');
      return;
    }

    const title = opts.title || el.getAttribute('data-export-title') || 'EdTech Policy Observatory Export';
    const contextText = collectActiveContext(el, opts.context);
    const timestamp = formatTimestamp(new Date());
    const provenance = detectDataStatusAndSource(el, opts);
    const filename = (opts.filename || slugify(title)) + '_' + timestamp.slice(0, 10) + '.png';

    // Measure live element dimensions (temporarily expand inner scroll containers so clipped content is measured)
    const expandedScrolls = [];
    el.querySelectorAll('.overflow-y-auto, .overflow-auto').forEach((sc) => {
      expandedScrolls.push({ el: sc, overflow: sc.style.overflow, maxHeight: sc.style.maxHeight });
      sc.style.overflow = 'visible';
      sc.style.maxHeight = 'none';
    });
    const rect = el.getBoundingClientRect();
    const scrollW = Math.max(Math.ceil(rect.width), el.scrollWidth || 0, 480);
    const scrollH = Math.max(Math.ceil(rect.height), el.scrollHeight || 0, 160);
    const nodeCount = el.querySelectorAll('*').length;
    expandedScrolls.forEach(({ el: sc, overflow, maxHeight }) => {
      sc.style.overflow = overflow;
      sc.style.maxHeight = maxHeight;
    });

    const headerHeight = contextText ? 68 : 52;
    const footerHeight = provenance.caveat ? 54 : 34;
    const pad = 20;
    const totalW = scrollW + pad * 2;
    const totalH = scrollH + headerHeight + footerHeight + pad * 2;

    // Choose balanced scale (2x for legibility, capped to avoid excessive memory/CPU)
    let scale = Math.min(2, window.devicePixelRatio || 2);
    if (totalW * scale > MAX_CANVAS_W) scale = MAX_CANVAS_W / totalW;
    if (totalH * scale > MAX_CANVAS_H) scale = Math.min(scale, MAX_CANVAS_H / totalH);
    scale = Math.max(1, scale);

    const estPixels = totalW * totalH * scale * scale;
    if (nodeCount > LARGE_NODE_THRESHOLD || estPixels > LARGE_PIXEL_THRESHOLD) {
      const proceed = window.confirm(
        `Large visualization warning:\n\n` +
        `"${title}" contains ${nodeCount.toLocaleString()} elements (~${Math.round(totalW * scale)}×${Math.round(totalH * scale)} px).\n` +
        `Rendering and downloading may take a few seconds or use extra memory.\n\nProceed with download?`
      );
      if (!proceed) return;
    }

    if (opts.button) opts.button.disabled = true;
    showToast('Preparing PNG export...', 0);

    try {
      const clone = el.cloneNode(true);
      inlineComputedStyles(el, clone);
      await sanitizeCloneForExport(clone);
      clone.style.margin = '0';
      clone.style.width = scrollW + 'px';
      clone.style.maxWidth = 'none';
      clone.style.boxShadow = 'none';

      const badgeColors = provenance.modeTone === 'demo'
        ? 'background:#fef3c7;color:#92400e;border:1px solid #f59e0b;'
        : provenance.modeTone === 'fallback'
          ? 'background:#e0f2fe;color:#075985;border:1px solid #38bdf8;'
          : 'background:#d1fae5;color:#065f46;border:1px solid #10b981;';

      const wrapperDiv = document.createElement('div');
      wrapperDiv.setAttribute('xmlns', 'http://www.w3.org/1999/xhtml');
      wrapperDiv.style.cssText = `font-family:'Plus Jakarta Sans',system-ui,-apple-system,sans-serif;background:#ffffff;color:#0f172a;width:${totalW}px;padding:${pad}px;box-sizing:border-box;`;
      wrapperDiv.innerHTML = `
        <div style="border-bottom:2px solid #e2e8f0;padding-bottom:10px;margin-bottom:14px;display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">
          <div style="min-width:0;">
            <div style="font-size:16px;font-weight:800;color:#0f172a;line-height:1.25;">${escapeXml(title)}</div>
            ${contextText ? `<div style="font-size:11px;font-weight:600;color:#475569;margin-top:3px;">${escapeXml(contextText)}</div>` : ''}
          </div>
          <div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px;white-space:nowrap;">
            ${provenance.modeLabel ? `<span style="font-size:10px;font-weight:800;letter-spacing:0.04em;padding:2px 8px;border-radius:9999px;${badgeColors}">${escapeXml(provenance.modeLabel)}</span>` : ''}
            <div style="font-size:10px;font-family:ui-monospace,SFMono-Regular,monospace;color:#64748b;">${escapeXml(timestamp)}</div>
          </div>
        </div>
        <div id="viz-export-body"></div>
        <div style="margin-top:12px;padding-top:8px;border-top:1px solid #e2e8f0;font-size:10px;color:#475569;line-height:1.35;">
          <div><strong>Source:</strong> ${escapeXml(provenance.source)}</div>
          ${provenance.caveat ? `<div style="color:#92400e;margin-top:2px;"><strong>Caveat:</strong> ${escapeXml(provenance.caveat)}</div>` : ''}
        </div>
      `;
      wrapperDiv.querySelector('#viz-export-body').appendChild(clone);

      const svgDoc = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svgDoc.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
      svgDoc.setAttribute('width', String(totalW));
      svgDoc.setAttribute('height', String(totalH));
      svgDoc.setAttribute('viewBox', `0 0 ${totalW} ${totalH}`);

      const fo = document.createElementNS('http://www.w3.org/2000/svg', 'foreignObject');
      fo.setAttribute('x', '0');
      fo.setAttribute('y', '0');
      fo.setAttribute('width', String(totalW));
      fo.setAttribute('height', String(totalH));
      fo.appendChild(wrapperDiv);
      svgDoc.appendChild(fo);

      const serialized = new XMLSerializer().serializeToString(svgDoc);
      const base64Svg = btoa(unescape(encodeURIComponent(serialized)));
      const svgDataUrl = 'data:image/svg+xml;base64,' + base64Svg;

      const img = new Image();
      await new Promise((resolve, reject) => {
        img.onload = resolve;
        img.onerror = () => reject(new Error('SVG rasterization failed'));
        img.src = svgDataUrl;
      });

      const canvas = document.createElement('canvas');
      canvas.width = Math.round(totalW * scale);
      canvas.height = Math.round(totalH * scale);
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.scale(scale, scale);
      ctx.drawImage(img, 0, 0, totalW, totalH);

      const pngBlob = await new Promise((resolve, reject) => {
        try {
          canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('PNG encoding returned null'))), 'image/png');
        } catch (e) {
          reject(e);
        }
      });

      if (pngBlob.size > LARGE_BLOB_BYTES) {
        const mb = (pngBlob.size / (1024 * 1024)).toFixed(1);
        const ok = window.confirm(
          `Large file warning: The generated PNG is ${mb} MB (${canvas.width}×${canvas.height} px).\n\nDownload anyway?`
        );
        if (!ok) {
          hideToast();
          return;
        }
      }

      triggerBlobDownload(pngBlob, filename);
      showToast(`Downloaded ${filename}`);
    } catch (err) {
      console.error('Export failed:', err);
      hideToast();
      window.alert('Could not generate PNG image in this browser. You can use Ctrl+P / Cmd+P to save as PDF instead.');
    } finally {
      if (opts.button) opts.button.disabled = false;
    }
  }

  /**
   * Creates a compact, accessible ⬇️ export button element.
   */
  function createExportButton(targetOrId, options) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className =
      'no-export inline-flex items-center justify-center px-2 py-1 rounded-lg border border-slate-300 bg-white/90 hover:bg-slate-100 text-slate-700 text-xs font-semibold shadow-2xs transition cursor-pointer shrink-0';
    btn.title = (options && options.tooltip) || 'Download current view as PNG (with title & timestamp)';
    btn.setAttribute('aria-label', btn.title);
    btn.textContent = '⬇️';
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      exportDashboardViz(targetOrId, Object.assign({}, options, { button: btn }));
    });
    return btn;
  }

  window.exportDashboardViz = exportDashboardViz;
  window.createVizExportButton = createExportButton;
})();
