/**
 * Sub-Saharan Africa Interactive Continental Map Modal & Multi-Lens Gateway Controller
 * - Compact Split View: High-density vector map on Left (filling 98% canvas), Country Observatory Lenses on Right.
 * - Dynamic Grouping Switcher: Categorize lenses either by "Altitudes (Macro-Meso-Micro)" or "UNESCO 6-Pillars Framework".
 * - Interactive 4-KPI Benchmark Cards: Clear definitions on hover, direct click-through redirection.
 * - Quick Return to Map: Persistent floating shortcut button, toast shortcut, and 'M' keyboard shortcut.
 * - Zero Network Fetch: Uses window.AFRICA_GEOJSON and window.AFRICA_MAP_DATA directly.
 */

(function() {
  let activeCountryIso = 'KEN';
  let isMapModalOpen = false;
  let activeMetricMode = 'tier'; // 'tier' | 'elec' | 'speed'
  let activeSidebarGrouping = 'altitudes'; // 'altitudes' | 'pillars'

  // Deep cohorts metadata
  const DEEP_METADATA = {
    'KEN': { name: 'Kenya', flag: 'ke', archetype: 'East African Innovation Hub with High Pedagogical Qualifications', friction: '25/45 Moderate Friction', frictionClass: 'bg-amber-100 text-amber-900 border-amber-300' },
    'RWA': { name: 'Rwanda', flag: 'rw', archetype: 'State-Led Smart Classroom Push with Rural Grid Gap', friction: '30/45 Severe Gap', frictionClass: 'bg-rose-100 text-rose-900 border-rose-300' },
    'TZA': { name: 'Tanzania', flag: 'tz', archetype: 'Swahili Foundational Anchor with Severe Power Deficit', friction: '33/45 Severe Gap', frictionClass: 'bg-rose-100 text-rose-900 border-rose-300' },
    'GHA': { name: 'Ghana', flag: 'gh', archetype: 'West African Digital Frontrunner with Grid-Connected Schools', friction: '27/45 Moderate Friction', frictionClass: 'bg-amber-100 text-amber-900 border-amber-300' },
    'NGA': { name: 'Nigeria', flag: 'ng', archetype: 'Macro Startup Giant with Severe Grid Reliability Gap', friction: '36/45 Severe Gap', frictionClass: 'bg-rose-100 text-rose-900 border-rose-300' },
    'ZMB': { name: 'Zambia', flag: 'zm', archetype: 'Severe Rural Infrastructure Deficit with Heavy Tech Tax', friction: '29/45 Severe Gap', frictionClass: 'bg-rose-100 text-rose-900 border-rose-300' },
    'MUS': { name: 'Mauritius', flag: 'mu', archetype: 'High-Income SIDS Benchmark with Universal Electrification', friction: '14/45 Low Friction', frictionClass: 'bg-emerald-100 text-emerald-900 border-emerald-300' }
  };

  const DEEP_ISOS = ['KEN', 'RWA', 'TZA', 'GHA', 'NGA', 'ZMB', 'MUS'];

  function isCountryRemoved(iso) {
    return Boolean(iso && window._removedCountries && window._removedCountries.has(iso.toUpperCase()));
  }

  function getFirstAvailableDeepIso() {
    return DEEP_ISOS.find(iso => !isCountryRemoved(iso)) || 'KEN';
  }

  function init() {
    // 1. Restore saved state
    try {
      const saved = localStorage.getItem('edtech_selected_country');
      if (saved && !isCountryRemoved(saved) && (DEEP_ISOS.includes(saved) || (window.getAfricaCountryData && window.getAfricaCountryData(saved)))) {
        activeCountryIso = saved.toUpperCase();
      } else if (isCountryRemoved(activeCountryIso)) {
        activeCountryIso = getFirstAvailableDeepIso();
      }
      const savedGrouping = localStorage.getItem('edtech_sidebar_grouping');
      if (savedGrouping === 'altitudes' || savedGrouping === 'pillars') {
        activeSidebarGrouping = savedGrouping;
      }
    } catch (e) {}

    // 2. Initial UI sync
    updateTopBarCountry();

    // 3. Setup pill buttons
    setupPillButtons();

    // 4. Setup search input
    setupSearchInput();

    // 5. Global Keyboard shortcuts: Escape to close, 'M' to open map
    document.addEventListener('keydown', function(e) {
      if (e.key === 'Escape' && isMapModalOpen) {
        window.closeAfricaMapModal();
      } else if ((e.key === 'm' || e.key === 'M') && !isMapModalOpen) {
        const activeTag = document.activeElement ? document.activeElement.tagName.toLowerCase() : '';
        if (activeTag !== 'input' && activeTag !== 'textarea' && !document.activeElement.isContentEditable) {
          window.openAfricaMapModal();
        }
      }
    });
  }

  function getCountryMeta(iso) {
    if (!iso) iso = 'KEN';
    const upper = iso.toUpperCase();
    if (DEEP_METADATA[upper]) return DEEP_METADATA[upper];

    const cData = window.getAfricaCountryData ? window.getAfricaCountryData(upper) : null;
    const name = (cData && cData.name) ? cData.name : upper;
    const mappedFlag = typeof window.getCountryFlagCode === 'function' ? window.getCountryFlagCode(upper) : '';
    const iso2 = mappedFlag || ((cData && cData.iso2) ? cData.iso2.toLowerCase() : upper.toLowerCase().slice(0, 2));
    const isMacro = cData && cData.tier === 'macro';

    return {
      name,
      flag: iso2,
      archetype: cData ? (cData.archetype || 'Macro Monitored SSA Benchmark Economy') : 'Context Economy',
      friction: isMacro ? 'Macro Monitored SSA' : 'Outside Focus Cohorts',
      frictionClass: isMacro ? 'bg-slate-100 text-slate-800 border-slate-300' : 'bg-slate-50 text-slate-500 border-slate-200'
    };
  }

  // =========================================================================
  // 1. TOP BAR & FLOATING BUTTON UPDATES
  // =========================================================================
  function updateTopBarCountry() {
    const meta = getCountryMeta(activeCountryIso);

    const flagImg = document.getElementById('top-bar-flag');
    const nameEl = document.getElementById('top-bar-country-name');
    const pillEl = document.getElementById('top-bar-country-pill');
    const statusEl = document.getElementById('top-bar-country-status');

    if (flagImg) {
      flagImg.src = `https://flagcdn.com/w40/${meta.flag}.png`;
      flagImg.alt = activeCountryIso;
    }
    if (nameEl) nameEl.textContent = `${meta.name} (${activeCountryIso})`;
    if (statusEl) statusEl.textContent = `• ${meta.friction}`;
    if (pillEl) {
      pillEl.className = `inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border ${meta.frictionClass}`;
    }

    // Modal top chip
    const modalChip = document.getElementById('modal-active-country-chip');
    const modalFlag = document.getElementById('modal-chip-flag');
    const modalName = document.getElementById('modal-chip-name');
    if (modalChip && modalFlag && modalName) {
      modalFlag.src = `https://flagcdn.com/w40/${meta.flag}.png`;
      modalFlag.alt = activeCountryIso;
      modalName.textContent = `${meta.name} (${activeCountryIso})`;
    }

    // Floating quick return button pill
    const floatingIso = document.getElementById('floating-btn-country-iso');
    if (floatingIso) {
      floatingIso.textContent = activeCountryIso;
    }
  }

  // =========================================================================
  // 2. AFRICA MAP MODAL & MULTI-METRIC CHOROPLETH
  // =========================================================================
  window.openAfricaMapModal = function() {
    const modal = document.getElementById('africa-map-modal');
    if (!modal) return;
    modal.classList.remove('hidden');
    isMapModalOpen = true;

    // Render compact map and integrated right sidebar
    renderAfricaMap();
    renderModalSidebar(activeCountryIso);
    highlightActivePills();
    updateTopBarCountry();
  };

  window.closeAfricaMapModal = function() {
    const modal = document.getElementById('africa-map-modal');
    if (!modal) return;
    modal.classList.add('hidden');
    isMapModalOpen = false;
  };

  window.toggleCountrySidetab = function() {
    window.openAfricaMapModal();
  };

  // High-contrast, luminous, clean cartographic colors
  function getCountryColors(iso, tier, mode) {
    if (isCountryRemoved(iso)) {
      return {
        fill: '#f1f5f9',
        hoverFill: '#f1f5f9',
        stroke: '#e2e8f0',
        strokeWidth: 0.5
      };
    }

    // 1. Selected country: Radiant Warm Amber Gold
    if (iso === activeCountryIso) {
      return {
        fill: '#f59e0b',
        hoverFill: '#fbbf24',
        stroke: '#b45309',
        strokeWidth: 2.6
      };
    }

    const cData = window.getAfricaCountryData ? window.getAfricaCountryData(iso) : null;

    // 2. Mode: Rural Electrification %
    if (mode === 'elec' && cData && cData.kpis && cData.kpis.rural_elec) {
      const val = parseFloat(cData.kpis.rural_elec);
      if (!isNaN(val)) {
        if (val >= 65) return { fill: '#10b981', hoverFill: '#34d399', stroke: '#ffffff', strokeWidth: 1.0 };
        if (val >= 40) return { fill: '#f59e0b', hoverFill: '#fbbf24', stroke: '#ffffff', strokeWidth: 1.0 };
        return { fill: '#ef4444', hoverFill: '#f87171', stroke: '#ffffff', strokeWidth: 1.0 };
      }
    }

    // 3. Mode: Median Download Speed (Mbps)
    if (mode === 'speed' && cData && cData.kpis && cData.kpis.median_speed) {
      const speedVal = parseFloat(cData.kpis.median_speed);
      if (!isNaN(speedVal)) {
        if (speedVal >= 10) return { fill: '#0284c7', hoverFill: '#38bdf8', stroke: '#ffffff', strokeWidth: 1.0 };
        if (speedVal >= 5) return { fill: '#6366f1', hoverFill: '#818cf8', stroke: '#ffffff', strokeWidth: 1.0 };
        return { fill: '#f43f5e', hoverFill: '#fb7185', stroke: '#ffffff', strokeWidth: 1.0 };
      }
    }

    // 4. Default: Ecosystem Tier
    // Deep Focus Cohorts (7): Luminous Vivid Sapphire Blue
    if (tier === 'deep' || DEEP_ISOS.includes(iso)) {
      return {
        fill: '#3b82f6',
        hoverFill: '#60a5fa',
        stroke: '#ffffff',
        strokeWidth: 1.6
      };
    }
    // Macro-Monitored SSA (42): Crisp Clean Pearl / Silver Slate
    if (tier === 'macro' && cData && cData.tier === 'macro') {
      return {
        fill: '#e2e8f0',
        hoverFill: '#cbd5e1',
        stroke: '#ffffff',
        strokeWidth: 1.0
      };
    }

    // Other Context
    return {
      fill: '#f8fafc',
      hoverFill: '#f1f5f9',
      stroke: '#ffffff',
      strokeWidth: 0.5
    };
  }

  // Switch shading mode ('tier', 'elec', 'speed')
  window.switchMapMetricMode = function(mode) {
    activeMetricMode = mode;

    ['tier', 'elec', 'speed'].forEach(m => {
      const btn = document.getElementById(`btn-mode-${m}`);
      if (!btn) return;
      if (m === mode) {
        btn.className = 'px-2 py-0.5 rounded text-[10px] font-bold border border-indigo-600 bg-indigo-50 text-indigo-700 transition cursor-pointer';
      } else {
        btn.className = 'px-2 py-0.5 rounded text-[10px] font-medium border border-slate-300 bg-white text-slate-700 hover:bg-slate-100 transition cursor-pointer';
      }
    });

    updateMapLegend(mode);

    d3.selectAll('.africa-geo-path')
      .each(function(d) {
        const iso = d.properties.iso3;
        const tier = d.properties.tier;
        const colors = getCountryColors(iso, tier, activeMetricMode);
        d3.select(this)
          .attr('fill', colors.fill)
          .style('fill', colors.fill, 'important')
          .attr('stroke', colors.stroke)
          .style('stroke', colors.stroke, 'important')
          .attr('stroke-width', colors.strokeWidth)
          .style('stroke-width', `${colors.strokeWidth}px`, 'important');
      });
  };

  function updateMapLegend(mode) {
    const legendEl = document.getElementById('modal-map-legend');
    if (!legendEl) return;

    if (mode === 'elec') {
      legendEl.innerHTML = `
        <div class="flex flex-wrap items-center gap-3">
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#f59e0b;border:1.5px solid #b45309;"></span> <strong>Selected</strong></span>
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#10b981;"></span> <strong>≥65% Power</strong></span>
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#f59e0b;"></span> <strong>40-64%</strong></span>
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#ef4444;"></span> <strong>&lt;40% Deficit</strong></span>
        </div>
        <span class="text-slate-400">WB SE4ALL Power Metric</span>
      `;
    } else if (mode === 'speed') {
      legendEl.innerHTML = `
        <div class="flex flex-wrap items-center gap-3">
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#f59e0b;border:1.5px solid #b45309;"></span> <strong>Selected</strong></span>
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#0284c7;"></span> <strong>≥10 Mbps</strong></span>
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#6366f1;"></span> <strong>5–9.9 Mbps</strong></span>
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#f43f5e;"></span> <strong>&lt;5 Mbps</strong></span>
        </div>
        <span class="text-slate-400">M-Lab Median Download</span>
      `;
    } else {
      legendEl.innerHTML = `
        <div class="flex flex-wrap items-center gap-3">
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#f59e0b;border:1.5px solid #b45309;"></span> <strong>Selected</strong></span>
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#3b82f6;border:1px solid #1d4ed8;"></span> <strong>Deep Focus (7)</strong></span>
          <span class="flex items-center gap-1"><span style="display:inline-block;width:10px;height:10px;border-radius:9999px;background:#e2e8f0;border:1px solid #cbd5e1;"></span> <strong>Macro SSA (42)</strong></span>
        </div>
        <span class="text-slate-400">Equal Earth Projection</span>
      `;
    }
  }

  // Switch sidebar grouping ('altitudes' | 'pillars')
  window.switchSidebarGrouping = function(grouping) {
    activeSidebarGrouping = grouping;
    try {
      localStorage.setItem('edtech_sidebar_grouping', grouping);
    } catch (e) {}
    renderModalSidebar(activeCountryIso);
  };

  // Render the SVG Africa Map with tight bounds (zero wasted whitespace)
  function renderAfricaMap() {
    const container = document.getElementById('modal-africa-map-container');
    if (!container) return;

    if (!window.AFRICA_GEOJSON || !window.AFRICA_GEOJSON.features) {
      container.innerHTML = `<div class="p-6 text-center text-xs text-rose-500">Vector map data unavailable. Use buttons above.</div>`;
      return;
    }

    container.innerHTML = '';

    // Tight 550 x 620 aspect ratio perfectly matching continental Africa bounds
    const width = 550;
    const height = 620;

    const svg = d3.select(container)
      .append('svg')
      .attr('viewBox', `0 0 ${width} ${height}`)
      .attr('preserveAspectRatio', 'xMidYMid meet')
      .style('width', '100%')
      .style('height', '100%')
      .style('display', 'block')
      .style('user-select', 'none');

    // Tight fitExtent with 6px padding: fills 98% of viewBox!
    const projection = d3.geoEqualEarth().fitExtent([[6, 6], [width - 6, height - 6]], window.AFRICA_GEOJSON);
    const pathGenerator = d3.geoPath().projection(projection);

    const tooltip = document.getElementById('africa-modal-map-tooltip');
    const mapCol = document.querySelector('.africa-modal-map-col') || container;

    // Soft warm canvas background
    svg.append('rect')
      .attr('width', width)
      .attr('height', height)
      .attr('fill', '#fafaf9');

    const g = svg.append('g').attr('class', 'countries-group');

    // Render country paths with bright, clean colors & crisp white borders
    g.selectAll('path.africa-geo-path')
      .data(window.AFRICA_GEOJSON.features)
      .enter()
      .append('path')
      .attr('d', pathGenerator)
      .attr('data-iso', d => d.properties.iso3)
      .attr('class', d => `africa-geo-path ${d.properties.iso3 === activeCountryIso ? 'is-selected' : ''}`)
      .attr('fill', d => getCountryColors(d.properties.iso3, d.properties.tier, activeMetricMode).fill)
      .style('fill', d => getCountryColors(d.properties.iso3, d.properties.tier, activeMetricMode).fill, 'important')
      .attr('stroke', d => getCountryColors(d.properties.iso3, d.properties.tier, activeMetricMode).stroke)
      .style('stroke', d => getCountryColors(d.properties.iso3, d.properties.tier, activeMetricMode).stroke, 'important')
      .attr('stroke-width', d => getCountryColors(d.properties.iso3, d.properties.tier, activeMetricMode).strokeWidth)
      .style('stroke-width', d => `${getCountryColors(d.properties.iso3, d.properties.tier, activeMetricMode).strokeWidth}px`, 'important')
      .style('cursor', d => isCountryRemoved(d.properties.iso3) ? 'not-allowed' : 'pointer')
      .on('mouseenter', function(event, d) {
        const iso = d.properties.iso3;
        const name = d.properties.name;
        const tier = d.properties.tier;
        const removed = isCountryRemoved(iso);
        const cData = window.getAfricaCountryData ? window.getAfricaCountryData(iso) : null;
        const colors = getCountryColors(iso, tier, activeMetricMode);

        d3.select(this)
          .attr('fill', colors.hoverFill)
          .style('fill', colors.hoverFill, 'important')
          .attr('stroke', removed ? colors.stroke : '#1e293b')
          .style('stroke', removed ? colors.stroke : '#1e293b', 'important')
          .attr('stroke-width', removed ? colors.strokeWidth : 2.0)
          .style('stroke-width', removed ? `${colors.strokeWidth}px` : '2px', 'important');

        if (tooltip) {
          if (removed) {
            tooltip.innerHTML = `
              <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
                <span style="font-weight:800;font-size:11px;color:#64748b;">${name} (${iso || '—'})</span>
                <span style="padding:1px 5px;border-radius:4px;background:#f1f5f9;color:#64748b;font-size:9px;font-weight:700;">Removed</span>
              </div>
              <div style="font-size:10px;color:#64748b;margin-top:3px;">Removed from comparison — restore via <strong>+</strong> in Policymakers.</div>
            `;
            tooltip.classList.remove('hidden');
            return;
          }

          let badge = '<span style="padding:1px 5px;border-radius:4px;background:#f1f5f9;color:#475569;font-size:9px;font-weight:700;">Context</span>';
          let body = '<div style="font-size:10px;color:#64748b;margin-top:2px;">Outside SSA focus</div>';

          if ((tier === 'deep' || DEEP_ISOS.includes(iso)) && cData) {
            badge = '<span style="padding:1px 5px;border-radius:4px;background:#dbeafe;color:#1e40af;font-size:9px;font-weight:800;">Deep Focus</span>';
            body = `
              <div style="margin-top:3px;font-size:10px;border-top:1px solid #e2e8f0;padding-top:3px;line-height:1.4;color:#334155;">
                <div>Friction: <strong style="color:#0f172a;">${cData.misalignment}</strong></div>
                <div>Rural Power: <strong style="color:#0f172a;">${cData.kpis.rural_elec}</strong> · Speed: <strong style="color:#0f172a;">${cData.kpis.median_speed}</strong></div>
              </div>
            `;
          } else if (cData) {
            badge = '<span style="padding:1px 5px;border-radius:4px;background:#e0e7ff;color:#3730a3;font-size:9px;font-weight:800;">Macro SSA</span>';
            body = `
              <div style="margin-top:3px;font-size:10px;border-top:1px solid #e2e8f0;padding-top:3px;line-height:1.4;color:#334155;">
                <div>Rural Power: <strong style="color:#0f172a;">${cData.kpis.rural_elec}</strong></div>
                <div>School Grid: <strong style="color:#0f172a;">${cData.kpis.primary_school_grid}</strong></div>
              </div>
            `;
          }

          tooltip.innerHTML = `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
              <span style="font-weight:800;font-size:11px;color:#0f172a;">${name} (${iso || '—'})</span>
              ${badge}
            </div>
            ${body}
            <div style="font-size:9px;color:#4f46e5;font-weight:700;margin-top:3px;">Click to view lenses →</div>
          `;
          tooltip.classList.remove('hidden');
        }
      })
      .on('mousemove', function(event) {
        if (!tooltip || !mapCol) return;
        const rect = mapCol.getBoundingClientRect();
        const x = event.clientX - rect.left;
        const y = event.clientY - rect.top;
        const left = Math.min(Math.max(x + 12, 6), Math.max(6, rect.width - 205));
        const top = Math.min(Math.max(y - 18, 6), Math.max(6, rect.height - 95));
        tooltip.style.left = `${left}px`;
        tooltip.style.top = `${top}px`;
      })
      .on('mouseleave', function(event, d) {
        const colors = getCountryColors(d.properties.iso3, d.properties.tier, activeMetricMode);
        d3.select(this)
          .attr('fill', colors.fill)
          .style('fill', colors.fill, 'important')
          .attr('stroke', colors.stroke)
          .style('stroke', colors.stroke, 'important')
          .attr('stroke-width', colors.strokeWidth)
          .style('stroke-width', `${colors.strokeWidth}px`, 'important');

        if (tooltip) tooltip.classList.add('hidden');
      })
      .on('click', function(event, d) {
        event.stopPropagation();
        const iso = d.properties.iso3;
        if (iso && !isCountryRemoved(iso)) {
          applyCountrySelection(iso, false); // DO NOT CLOSE: Updates right sidebar!
        }
      });
  }

  function setupPillButtons() {
    document.querySelectorAll('.modal-country-pill').forEach(btn => {
      btn.addEventListener('click', function(e) {
        e.stopPropagation();
        const iso = this.getAttribute('data-iso');
        if (iso) applyCountrySelection(iso, false);
      });
    });
  }

  function setupSearchInput() {
    const input = document.getElementById('modal-country-search');
    if (!input) return;

    input.addEventListener('input', function() {
      const val = this.value.trim().toLowerCase();
      if (!val) return;

      const feature = window.AFRICA_GEOJSON?.features.find(f => {
        if (isCountryRemoved(f.properties.iso3)) return false;
        const name = (f.properties.name || '').toLowerCase();
        const iso = (f.properties.iso3 || '').toLowerCase();
        return name.includes(val) || iso === val;
      });

      if (feature && feature.properties.iso3) {
        applyCountrySelection(feature.properties.iso3, false);
      }
    });
  }

  function highlightActivePills() {
    document.querySelectorAll('.modal-country-pill').forEach(btn => {
      const iso = btn.getAttribute('data-iso');
      const hiddenClass = isCountryRemoved(iso) ? ' hidden' : '';
      if (iso === activeCountryIso) {
        btn.className = `modal-country-pill px-2 py-0.5 rounded border border-amber-600 bg-amber-500 text-white font-extrabold transition shadow-xs text-[11px]${hiddenClass}`;
      } else {
        btn.className = `modal-country-pill px-2 py-0.5 rounded border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition font-medium text-[11px]${hiddenClass}`;
      }
    });
  }

  // Core selection handler: Persists across entire app!
  // closeOnSelect is FALSE by default so the sidebar updates right next to the map!
  function applyCountrySelection(iso, closeOnSelect = false) {
    if (!iso || isCountryRemoved(iso)) return;
    activeCountryIso = iso.toUpperCase();

    // 1. Save persistence
    try {
      localStorage.setItem('edtech_selected_country', activeCountryIso);
    } catch (e) {}

    // 2. Trigger native dashboard selection if present
    if (typeof window.selectCountry === 'function') {
      try {
        window.selectCountry(activeCountryIso);
      } catch (e) {
        console.warn('selectCountry sync error:', e);
      }
    }

    // 3. Sync M-Lab explorer
    if (window.mlabExplorerApi && window.mlabExplorerApi.setCountry) {
      window.mlabExplorerApi.setCountry(activeCountryIso).catch(() => {});
    }

    // 4. Update UI states
    updateTopBarCountry();
    highlightActivePills();
    renderModalSidebar(activeCountryIso);

    // 5. Update map paths
    d3.selectAll('.africa-geo-path')
      .each(function(d) {
        const pathIso = d.properties.iso3;
        const tier = d.properties.tier;
        const isSel = (pathIso === activeCountryIso);
        const colors = getCountryColors(pathIso, tier, activeMetricMode);

        d3.select(this)
          .classed('is-selected', isSel)
          .attr('fill', colors.fill)
          .style('fill', colors.fill, 'important')
          .attr('stroke', colors.stroke)
          .style('stroke', colors.stroke, 'important')
          .attr('stroke-width', colors.strokeWidth)
          .style('stroke-width', `${colors.strokeWidth}px`, 'important');
      });

    // 6. Only close if explicitly requested
    if (closeOnSelect) {
      closeAfricaMapModal();
    }
  }

  window.refreshAfricaMapGateway = function() {
    if (isCountryRemoved(activeCountryIso)) {
      activeCountryIso = getFirstAvailableDeepIso();
    }
    updateTopBarCountry();
    highlightActivePills();
    if (isMapModalOpen) {
      renderModalSidebar(activeCountryIso);
      d3.selectAll('.africa-geo-path')
        .each(function(d) {
          const pathIso = d.properties.iso3;
          const tier = d.properties.tier;
          const isSel = (pathIso === activeCountryIso);
          const colors = getCountryColors(pathIso, tier, activeMetricMode);
          d3.select(this)
            .classed('is-selected', isSel)
            .attr('fill', colors.fill)
            .style('fill', colors.fill, 'important')
            .attr('stroke', colors.stroke)
            .style('stroke', colors.stroke, 'important')
            .attr('stroke-width', colors.strokeWidth)
            .style('stroke-width', `${colors.strokeWidth}px`, 'important')
            .style('cursor', isCountryRemoved(pathIso) ? 'not-allowed' : 'pointer');
        });
    }
  };

  // Sync gateway UI when country is changed from outside the map
  window.syncGatewayCountry = function(iso) {
    if (!iso || isCountryRemoved(iso)) return;
    const upper = iso.toUpperCase();
    if (upper === activeCountryIso) return;
    activeCountryIso = upper;
    updateTopBarCountry();
    highlightActivePills();
    if (isMapModalOpen) {
      renderModalSidebar(activeCountryIso);
      d3.selectAll('.africa-geo-path')
        .each(function(d) {
          const pathIso = d.properties.iso3;
          const tier = d.properties.tier;
          const isSel = (pathIso === activeCountryIso);
          const colors = getCountryColors(pathIso, tier, activeMetricMode);
          d3.select(this)
            .classed('is-selected', isSel)
            .attr('fill', colors.fill)
            .style('fill', colors.fill, 'important')
            .attr('stroke', colors.stroke)
            .style('stroke', colors.stroke, 'important')
            .attr('stroke-width', colors.strokeWidth)
            .style('stroke-width', `${colors.strokeWidth}px`, 'important');
        });
    }
  };

  // =========================================================================
  // 3. INTEGRATED COUNTRY OBSERVATORY SIDEBAR (INSIDE MODAL)
  // =========================================================================
  function renderModalSidebar(iso) {
    const sidebar = document.getElementById('africa-modal-sidebar-col');
    if (!sidebar) return;

    const meta = getCountryMeta(iso);
    const cData = window.getAfricaCountryData ? window.getAfricaCountryData(iso) : null;
    const ruralElec = cData && cData.kpis ? cData.kpis.rural_elec : '—';
    const schoolGrid = cData && cData.kpis ? cData.kpis.primary_school_grid : '—';
    const medianSpeed = cData && cData.kpis ? cData.kpis.median_speed : '—';
    const learningPov = cData && cData.kpis ? cData.kpis.learning_poverty : '—';
    const isDeep = DEEP_ISOS.includes(iso);
    const isMacro = cData?.tier === 'macro';

    // Build the dynamic grouping section (Altitudes vs 6-Pillars)
    let lensesNavigationHtml = '';

    if (activeSidebarGrouping === 'pillars') {
      // 🏛️ VIEW B: UNESCO 6-PILLARS SYSTEMIC FRAMEWORK
      lensesNavigationHtml = `
        <!-- PILLAR 1: HARDWARE & ACCESS -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">💻</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-indigo-700">Pillar 1: Hardware &amp; Devices</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('supply-matrix')" class="w-full text-left p-2 rounded-lg hover:bg-indigo-50 border border-slate-200 hover:border-indigo-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-indigo-900">🧩 Device Compatibility &amp; Utilization Gap</strong>
                <span class="text-[9px] text-slate-500 block">48 SSA demand profiles vs device specs in Supply Matrix</span>
              </div>
              <span class="text-slate-400 group-hover:text-indigo-600 font-bold ml-1.5 text-xs">→</span>
            </button>
            <button onclick="window.navigateToSection('stream-teachers')" class="w-full text-left p-2 rounded-lg hover:bg-emerald-50 border border-slate-200 hover:border-emerald-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-emerald-900">👩‍🏫 Classroom Device Constraints</strong>
                <span class="text-[9px] text-slate-500 block">Stream A: Self-reported hardware shortages &amp; broken tablets</span>
              </div>
              <span class="text-slate-400 group-hover:text-emerald-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>

        <!-- PILLAR 2: ELECTRIFICATION & ENERGY -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">⚡</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-amber-700">Pillar 2: Energy &amp; Electrical Grid</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('community-evidence-matrix')" class="w-full text-left p-2 rounded-lg hover:bg-amber-50 border border-slate-200 hover:border-amber-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-amber-900">🚨 Grid Commitment vs. Ground Reality</strong>
                <span class="text-[9px] text-slate-500 block">Paper targets vs rural blackouts &amp; battery degradation</span>
              </div>
              <span class="text-slate-400 group-hover:text-amber-600 font-bold ml-1.5 text-xs">→</span>
            </button>
            <button onclick="window.navigateToSection('policy-heatmap')" class="w-full text-left p-2 rounded-lg hover:bg-blue-50 border border-slate-200 hover:border-blue-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-blue-900">📊 Power Reliability Discrepancy Heatmap</strong>
                <span class="text-[9px] text-slate-500 block">Afrobarometer R10 citizen electricity vs official grid stats</span>
              </div>
              <span class="text-slate-400 group-hover:text-blue-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>

        <!-- PILLAR 3: CONNECTIVITY & LATENCY -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">📶</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-sky-700">Pillar 3: Connectivity &amp; Latency</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('mlab-regional')" class="w-full text-left p-2 rounded-lg hover:bg-sky-50 border border-slate-200 hover:border-sky-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-sky-900">📶 M-Lab Admin-1 Measured Speeds</strong>
                <span class="text-[9px] text-slate-500 block">Subnational throughput &amp; latency variance across regions</span>
              </div>
              <span class="text-slate-400 group-hover:text-sky-600 font-bold ml-1.5 text-xs">→</span>
            </button>
            <button onclick="window.navigateToSection('community-evidence-matrix')" class="w-full text-left p-2 rounded-lg hover:bg-indigo-50 border border-slate-200 hover:border-indigo-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-indigo-900">🚨 Mobile Data Tax Discrepancy</strong>
                <span class="text-[9px] text-slate-500 block">1GB data basket cost vs monthly household income share</span>
              </div>
              <span class="text-slate-400 group-hover:text-indigo-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>

        <!-- PILLAR 4: DIGITAL CONTENT & LOCALIZATION -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">📦</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-emerald-700">Pillar 4: Digital Content &amp; Localization</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('stream-providers')" class="w-full text-left p-2 rounded-lg hover:bg-amber-50 border border-slate-200 hover:border-amber-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-amber-900">🚀 EdTech Provider Architecture (Stream B)</strong>
                <span class="text-[9px] text-slate-500 block">Offline capability, local language sync &amp; business model</span>
              </div>
              <span class="text-slate-400 group-hover:text-amber-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>

        <!-- PILLAR 5: TEACHER CAPACITY & WORKLOAD -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">👩‍🏫</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-purple-700">Pillar 5: Teacher Capacity &amp; Workload</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('stream-teachers')" class="w-full text-left p-2 rounded-lg hover:bg-emerald-50 border border-slate-200 hover:border-emerald-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-emerald-900">👩‍🏫 Teacher Pedagogical Feasibility (Stream A)</strong>
                <span class="text-[9px] text-slate-500 block">Added workload burden, lack of training &amp; app rejection</span>
              </div>
              <span class="text-slate-400 group-hover:text-emerald-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>

        <!-- PILLAR 6: GOVERNANCE, PROCUREMENT & FISCAL -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">🏛️</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-blue-700">Pillar 6: Governance &amp; Procurement</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('stream-experts')" class="w-full text-left p-2 rounded-lg hover:bg-purple-50 border border-slate-200 hover:border-purple-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-purple-900">🏛️ System Experts &amp; Donor Exit Fate (Stream C)</strong>
                <span class="text-[9px] text-slate-500 block">Pilot collapse drivers, political capture &amp; fiscal cliff</span>
              </div>
              <span class="text-slate-400 group-hover:text-purple-600 font-bold ml-1.5 text-xs">→</span>
            </button>
            <button onclick="window.navigateToSection('policy-deepdive')" class="w-full text-left p-2 rounded-lg hover:bg-blue-50 border border-slate-200 hover:border-blue-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-blue-900">🌍 7-Country Comparative Deep Dive</strong>
                <span class="text-[9px] text-slate-500 block">National misalignment scores, policy cards &amp; quotes</span>
              </div>
              <span class="text-slate-400 group-hover:text-blue-600 font-bold ml-1.5 text-xs">→</span>
            </button>
            <button onclick="window.navigateToSection('policy-codebook')" class="w-full text-left p-2 rounded-lg hover:bg-blue-50 border border-slate-200 hover:border-blue-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-blue-900">📖 UNESCO 6-Pillars Variable Explorer</strong>
                <span class="text-[9px] text-slate-500 block">Econometric indicator lineage &amp; variable definitions</span>
              </div>
              <span class="text-slate-400 group-hover:text-blue-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>
      `;
    } else {
      // 🔭 VIEW A: BY ANALYTICAL ALTITUDES (MACRO - MESO - MICRO)
      lensesNavigationHtml = `
        <!-- MACRO ALTITUDE (30,000 ft) -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">🛫</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-blue-800">Macro Altitude (30,000 ft · Systemic Baseline)</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('community-evidence-matrix')" class="w-full text-left p-2 rounded-lg hover:bg-indigo-50 border border-slate-200 hover:border-indigo-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-indigo-900">🚨 Top-Down Macro vs. Field Reality</strong>
                <span class="text-[9px] text-slate-500 block">Discrepancy matrix on power, data tax &amp; tech fit</span>
              </div>
              <span class="text-slate-400 group-hover:text-indigo-600 font-bold ml-1.5 text-xs">→</span>
            </button>

            <button onclick="window.navigateToSection('policy-deepdive')" class="w-full text-left p-2 rounded-lg hover:bg-blue-50 border border-slate-200 hover:border-blue-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-blue-900">🌍 7-Country Comparative Deep Dive</strong>
                <span class="text-[9px] text-slate-500 block">National pillar cards, misalignment index &amp; field voices</span>
              </div>
              <span class="text-slate-400 group-hover:text-blue-600 font-bold ml-1.5 text-xs">→</span>
            </button>

            <button onclick="window.navigateToSection('policy-heatmap')" class="w-full text-left p-2 rounded-lg hover:bg-blue-50 border border-slate-200 hover:border-blue-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-blue-900">📊 Multi-Country Discrepancy Heatmap</strong>
                <span class="text-[9px] text-slate-500 block">Afrobarometer R10 × Macro national indicator matrix</span>
              </div>
              <span class="text-slate-400 group-hover:text-blue-600 font-bold ml-1.5 text-xs">→</span>
            </button>

            <button onclick="window.navigateToSection('policy-codebook')" class="w-full text-left p-2 rounded-lg hover:bg-blue-50 border border-slate-200 hover:border-blue-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-blue-900">📖 UNESCO 6-Pillars Variable Explorer</strong>
                <span class="text-[9px] text-slate-500 block">Variable taxonomy &amp; econometric lineage</span>
              </div>
              <span class="text-slate-400 group-hover:text-blue-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>

        <!-- MESO ALTITUDE (5,000 ft) -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">🚁</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-sky-800">Meso Altitude (5,000 ft · Regional &amp; Market Match)</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('mlab-regional')" class="w-full text-left p-2 rounded-lg hover:bg-sky-50 border border-slate-200 hover:border-sky-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-sky-900">📶 M-Lab Admin-1 Speed Tests</strong>
                <span class="text-[9px] text-slate-500 block">Subnational regional speed tests &amp; latency shifts</span>
              </div>
              <span class="text-slate-400 group-hover:text-sky-600 font-bold ml-1.5 text-xs">→</span>
            </button>

            <button onclick="window.navigateToSection('supply-matrix')" class="w-full text-left p-2 rounded-lg hover:bg-slate-100 border border-slate-200 hover:border-slate-300 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-slate-900">🧩 Supply-Demand Mismatch Matrix</strong>
                <span class="text-[9px] text-slate-500 block">48 SSA demand profiles vs curated solution catalog</span>
              </div>
              <span class="text-slate-400 group-hover:text-slate-600 font-bold ml-1.5 text-xs">→</span>
            </button>

            <button onclick="window.navigateToSection('stream-providers')" class="w-full text-left p-2 rounded-lg hover:bg-amber-50 border border-slate-200 hover:border-amber-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-amber-900">🚀 EdTech Provider Architecture (Stream B)</strong>
                <span class="text-[9px] text-slate-500 block">Offline capability, local sync &amp; commercial models</span>
              </div>
              <span class="text-slate-400 group-hover:text-amber-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>

        <!-- MICRO ALTITUDE (Ground Truth) -->
        <div>
          <div class="flex items-center gap-1 pb-1 mb-1 border-b border-slate-200 text-slate-500">
            <span class="text-xs">🔬</span>
            <span class="font-bold text-[10px] uppercase tracking-wider font-mono text-emerald-800">Micro Altitude (Ground Truth · Frontline Telemetry)</span>
          </div>
          <div class="space-y-1">
            <button onclick="window.navigateToSection('stream-teachers')" class="w-full text-left p-2 rounded-lg hover:bg-emerald-50 border border-slate-200 hover:border-emerald-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-emerald-900">👩‍🏫 Frontline Teacher Telemetry (Stream A)</strong>
                <span class="text-[9px] text-slate-500 block">Self-reported pedagogical feasibility &amp; workload impact</span>
              </div>
              <span class="text-slate-400 group-hover:text-emerald-600 font-bold ml-1.5 text-xs">→</span>
            </button>

            <button onclick="window.navigateToSection('stream-experts')" class="w-full text-left p-2 rounded-lg hover:bg-purple-50 border border-slate-200 hover:border-purple-200 transition group flex items-start justify-between cursor-pointer bg-white">
              <div>
                <strong class="text-slate-900 text-[11px] block group-hover:text-purple-900">🏛️ System Experts &amp; Donor Exit Fate (Stream C)</strong>
                <span class="text-[9px] text-slate-500 block">Pilot collapse drivers, donor exit cliff &amp; procurement</span>
              </div>
              <span class="text-slate-400 group-hover:text-purple-600 font-bold ml-1.5 text-xs">→</span>
            </button>
          </div>
        </div>
      `;
    }

    sidebar.innerHTML = `
      <!-- COMPACT STICKY SIDEBAR HEADER -->
      <div class="p-3 border-b border-slate-200 bg-slate-900 text-white shrink-0">
        <div class="flex items-center justify-between gap-2 mb-1">
          <span class="text-[9px] uppercase font-mono font-bold tracking-widest text-indigo-300">Selected Focal Economy</span>
          <span class="text-[9px] px-1.5 py-0.5 rounded font-mono font-bold ${isDeep ? 'bg-amber-400 text-slate-950' : 'bg-slate-700 text-slate-200'}">
            ${isDeep ? '★ Core 7 Cohort' : isMacro ? 'SSA Macro Benchmark' : 'Context Country · No SSA Profile'}
          </span>
        </div>

        <div class="flex items-center gap-2.5">
          <img src="https://flagcdn.com/w40/${meta.flag}.png" alt="${meta.name}" class="flag-img shadow-xs w-8 h-5 rounded-xs shrink-0">
          <div class="min-w-0">
            <h3 class="text-base font-black tracking-tight leading-tight truncate text-white">${meta.name} (${iso})</h3>
            <span class="text-[10px] font-bold px-2 py-0.5 rounded-full mt-0.5 inline-block ${meta.frictionClass}">
              ${meta.friction}
            </span>
          </div>
        </div>
      </div>

      <!-- INTERACTIVE 4-KPI BENCHMARK CARDS WITH DESCRIPTIVE HOVER TOOLTIPS -->
      <div class="grid grid-cols-2 gap-1.5 p-2 bg-slate-50 border-b border-slate-200 text-xs shrink-0">
        
        <!-- CARD 1: RURAL POWER -->
        <div onclick="window.navigateToSection('community-evidence-matrix')" 
             title="World Bank SE4ALL: Share of rural population with access to electricity (grid or mini-grid). Click to view Power Discrepancy Matrix."
             class="p-2 rounded bg-white border border-slate-200 hover:border-amber-400 hover:bg-amber-50/50 shadow-2xs transition cursor-pointer group">
          <div class="flex items-center justify-between">
            <span class="text-[9px] uppercase font-mono text-slate-500 block font-semibold group-hover:text-amber-800">⚡ Rural Power</span>
            <span class="text-[8px] text-slate-400 font-mono group-hover:text-amber-600">WB ↗</span>
          </div>
          <strong class="text-slate-900 text-xs font-black block mt-0.5 group-hover:text-amber-900">${ruralElec}</strong>
        </div>

        <!-- CARD 2: SCHOOL GRID -->
        <div onclick="window.navigateToSection('stream-teachers')" 
             title="UNESCO UIS / Giga: Percentage of primary schools with functional electricity connection. Click to inspect Teacher Telemetry on electrical reliability."
             class="p-2 rounded bg-white border border-slate-200 hover:border-emerald-400 hover:bg-emerald-50/50 shadow-2xs transition cursor-pointer group">
          <div class="flex items-center justify-between">
            <span class="text-[9px] uppercase font-mono text-slate-500 block font-semibold group-hover:text-emerald-800">🏫 School Grid</span>
            <span class="text-[8px] text-slate-400 font-mono group-hover:text-emerald-600">UIS ↗</span>
          </div>
          <strong class="text-slate-900 text-xs font-black block mt-0.5 group-hover:text-emerald-900">${schoolGrid}</strong>
        </div>

        <!-- CARD 3: MEDIAN SPEED -->
        <div onclick="window.navigateToSection('mlab-regional')" 
             title="M-Lab NDT: Median download throughput (Mbps) across subnational Admin-1 speed tests. Click to inspect Regional Choropleth & Latency."
             class="p-2 rounded bg-white border border-slate-200 hover:border-sky-400 hover:bg-sky-50/50 shadow-2xs transition cursor-pointer group">
          <div class="flex items-center justify-between">
            <span class="text-[9px] uppercase font-mono text-slate-500 block font-semibold group-hover:text-sky-800">📶 Median Speed</span>
            <span class="text-[8px] text-slate-400 font-mono group-hover:text-sky-600">M-Lab ↗</span>
          </div>
          <strong class="text-slate-900 text-xs font-black block mt-0.5 group-hover:text-sky-900">${medianSpeed}</strong>
        </div>

        <!-- CARD 4: LEARNING POVERTY -->
        <div onclick="window.navigateToSection('policy-deepdive')" 
             title="World Bank / UIS: Share of 10-year-olds unable to read and understand a simple text. Click to inspect 7-Country Comparative Deep Dive."
             class="p-2 rounded bg-white border border-slate-200 hover:border-indigo-400 hover:bg-indigo-50/50 shadow-2xs transition cursor-pointer group">
          <div class="flex items-center justify-between">
            <span class="text-[9px] uppercase font-mono text-slate-500 block font-semibold group-hover:text-indigo-800">📖 Learning Pov</span>
            <span class="text-[8px] text-slate-400 font-mono group-hover:text-indigo-600">WB/UIS ↗</span>
          </div>
          <strong class="text-slate-900 text-xs font-black block mt-0.5 group-hover:text-indigo-900">${learningPov}</strong>
        </div>

      </div>

      <!-- FRAMEWORK CATEGORY SWITCHER (Altitudes vs 6-Pillars) -->
      <div class="px-2.5 py-1.5 bg-slate-100 border-b border-slate-200 flex items-center justify-between gap-1 shrink-0">
        <span class="text-[9px] font-bold text-slate-500 uppercase font-mono">View Lenses:</span>
        <div class="flex items-center gap-1 bg-white p-0.5 rounded-md border border-slate-300">
          <button onclick="window.switchSidebarGrouping('altitudes')" 
                  class="px-2 py-0.5 rounded text-[10px] font-bold transition cursor-pointer ${activeSidebarGrouping === 'altitudes' ? 'bg-indigo-600 text-white shadow-2xs' : 'text-slate-600 hover:text-slate-900'}">
            🔭 Altitudes (Macro-Micro)
          </button>
          <button onclick="window.switchSidebarGrouping('pillars')" 
                  class="px-2 py-0.5 rounded text-[10px] font-bold transition cursor-pointer ${activeSidebarGrouping === 'pillars' ? 'bg-indigo-600 text-white shadow-2xs' : 'text-slate-600 hover:text-slate-900'}">
            🏛️ 6-Pillars
          </button>
        </div>
      </div>

      <!-- STRUCTURED LENSES NAVIGATION TREE -->
      <div class="p-2.5 overflow-y-auto space-y-3.5 text-xs flex-1">
        ${lensesNavigationHtml}
      </div>
    `;
  }

  // Redirection toast notification with immediate re-open map button
  function showRedirectToast(message) {
    const toast = document.getElementById('dashboard-redirect-toast');
    const msgEl = document.getElementById('dashboard-redirect-toast-msg');
    if (!toast || !msgEl) return;

    msgEl.textContent = message;
    toast.classList.add('show');
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => {
      toast.classList.remove('show');
    }, 4500);
  }

  // =========================================================================
  // 4. SMART SECTION REDIRECTION HANDLERS (ALWAYS IN OPEN CONDITION)
  // =========================================================================
  window.navigateToSection = function(sectionKey) {
    if (isCountryRemoved(activeCountryIso)) return;
    // 1. Close modal
    window.closeAfricaMapModal();

    // 2. Ensure country is synchronized
    applyCountrySelection(activeCountryIso, true);

    const meta = getCountryMeta(activeCountryIso);

    switch(sectionKey) {
      // 1. Discrepancy Matrix
      case 'community-evidence-matrix': {
        if (typeof window.switchLens === 'function') window.switchLens('landing');
        const content = document.getElementById('community-evidence-content');
        const button = document.getElementById('btn-toggle-community-evidence');
        if (content && content.classList.contains('hidden')) {
          content.classList.remove('hidden');
          if (button) {
            button.setAttribute('aria-expanded', 'true');
            button.textContent = '▾ Hide discrepancy';
          }
        }
        const section = document.getElementById('community-evidence-section');
        if (section) section.scrollIntoView({ behavior: 'smooth', block: 'start' });
        showRedirectToast(`Navigated to Top-Down vs Field Matrix • Active: ${meta.name} (${activeCountryIso})`);
        break;
      }

      // 2. Stream A: Teachers
      case 'stream-teachers': {
        if (typeof window.switchLens === 'function') window.switchLens('landing');
        const content = document.getElementById('community-evidence-content');
        const button = document.getElementById('btn-toggle-community-evidence');
        if (content && content.classList.contains('hidden')) {
          content.classList.remove('hidden');
          if (button) {
            button.setAttribute('aria-expanded', 'true');
            button.textContent = '▾ Hide discrepancy';
          }
        }
        if (typeof window.switchSurveyStream === 'function') window.switchSurveyStream('teachers');
        const streamRoot = document.getElementById('survey-stream-teachers') || document.getElementById('community-evidence-section');
        if (streamRoot) streamRoot.scrollIntoView({ behavior: 'smooth', block: 'start' });
        showRedirectToast(`Navigated to Frontline Teacher Telemetry • Active: ${meta.name} (${activeCountryIso})`);
        break;
      }

      // 3. Stream B: Providers
      case 'stream-providers': {
        if (typeof window.switchLens === 'function') window.switchLens('landing');
        const content = document.getElementById('community-evidence-content');
        const button = document.getElementById('btn-toggle-community-evidence');
        if (content && content.classList.contains('hidden')) {
          content.classList.remove('hidden');
          if (button) {
            button.setAttribute('aria-expanded', 'true');
            button.textContent = '▾ Hide discrepancy';
          }
        }
        if (typeof window.switchSurveyStream === 'function') window.switchSurveyStream('providers');
        const streamRoot = document.getElementById('survey-stream-providers') || document.getElementById('community-evidence-section');
        if (streamRoot) streamRoot.scrollIntoView({ behavior: 'smooth', block: 'start' });
        showRedirectToast(`Navigated to EdTech Provider Architecture • Active: ${meta.name} (${activeCountryIso})`);
        break;
      }

      // 4. Stream C: Experts
      case 'stream-experts': {
        if (typeof window.switchLens === 'function') window.switchLens('landing');
        const content = document.getElementById('community-evidence-content');
        const button = document.getElementById('btn-toggle-community-evidence');
        if (content && content.classList.contains('hidden')) {
          content.classList.remove('hidden');
          if (button) {
            button.setAttribute('aria-expanded', 'true');
            button.textContent = '▾ Hide discrepancy';
          }
        }
        if (typeof window.switchSurveyStream === 'function') window.switchSurveyStream('experts');
        const streamRoot = document.getElementById('survey-stream-experts') || document.getElementById('community-evidence-section');
        if (streamRoot) streamRoot.scrollIntoView({ behavior: 'smooth', block: 'start' });
        showRedirectToast(`Navigated to System Experts & Procurement • Active: ${meta.name} (${activeCountryIso})`);
        break;
      }

      // 5. M-Lab Regional Speeds
      case 'mlab-regional': {
        if (typeof window.switchLens === 'function') window.switchLens('landing');
        const digest = document.getElementById('mlab-admin1-explorer-root');
        const button = document.getElementById('btn-toggle-mlab-digest');
        if (digest && digest.classList.contains('hidden')) {
          digest.classList.remove('hidden');
          if (button) {
            button.setAttribute('aria-expanded', 'true');
            button.textContent = '▾ Hide Digest';
          }
        }
        if (window.mlabExplorerApi && window.mlabExplorerApi.setCountry) {
          window.mlabExplorerApi.setCountry(activeCountryIso).catch(() => {});
        }
        const section = document.getElementById('section-mlab-digest');
        if (section) section.scrollIntoView({ behavior: 'smooth', block: 'start' });
        showRedirectToast(`Navigated to M-Lab Regional Speed Tests • Active: ${meta.name} (${activeCountryIso})`);
        break;
      }

      // 6. Supply-Demand Matrix
      case 'supply-matrix': {
        if (typeof window.switchLens === 'function') window.switchLens('landing');
        const matrix = document.getElementById('supply-demand-mismatch-matrix');
        const button = document.getElementById('btn-toggle-supply-matrix');
        if (matrix && matrix.classList.contains('hidden')) {
          matrix.classList.remove('hidden');
          if (button) {
            button.setAttribute('aria-expanded', 'true');
            button.textContent = '▾ Hide Matrix';
          }
        }
        const searchInput = document.getElementById('matrix-search');
        if (searchInput) {
          searchInput.value = activeCountryIso;
          if (typeof window.renderSupplyMatrix === 'function') window.renderSupplyMatrix();
        }
        const section = document.getElementById('section-supply-matrix');
        if (section) section.scrollIntoView({ behavior: 'smooth', block: 'start' });
        showRedirectToast(`Navigated to Supply-Demand Matrix for ${meta.name} (${activeCountryIso})`);
        break;
      }

      // 7. Policymakers (7-Country Deep Dive)
      case 'policy-deepdive': {
        if (typeof window.switchLens === 'function') window.switchLens('systemic');
        if (typeof window.switchTab === 'function') window.switchTab('pilot-tab');
        if (typeof window.selectCountry === 'function') window.selectCountry(activeCountryIso);
        const card = document.getElementById('card-' + activeCountryIso);
        if (card) {
          card.scrollIntoView({ behavior: 'smooth', block: 'center' });
        } else {
          window.scrollTo({ top: 300, behavior: 'smooth' });
        }
        showRedirectToast(`Navigated to Policy Deep Dive • Active: ${meta.name} (${activeCountryIso})`);
        break;
      }

      // 8. Policymakers (Heatmap)
      case 'policy-heatmap': {
        if (typeof window.switchLens === 'function') window.switchLens('systemic');
        if (typeof window.switchTab === 'function') window.switchTab('dashboards-tab');
        const heatmap = document.getElementById('triangulation-heatmap-section');
        if (heatmap) heatmap.scrollIntoView({ behavior: 'smooth', block: 'start' });
        showRedirectToast(`Navigated to Discrepancy Heatmap • Active: ${meta.name} (${activeCountryIso})`);
        break;
      }

      // 9. Policymakers (Codebook)
      case 'policy-codebook': {
        if (typeof window.switchLens === 'function') window.switchLens('systemic');
        if (typeof window.switchTab === 'function') window.switchTab('codebook-tab');
        window.scrollTo({ top: 300, behavior: 'smooth' });
        showRedirectToast(`Navigated to UNESCO 6-Pillars Codebook • Active: ${meta.name} (${activeCountryIso})`);
        break;
      }
    }
  };

  // Expose selectGatewayCountry for external callers
  window.selectGatewayCountry = function(iso) {
    applyCountrySelection(iso, false);
  };

  // Mount on DOM ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
