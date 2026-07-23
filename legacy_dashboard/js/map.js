class MapController {
  constructor() {
    this.map = null;
    this.geoLayer = null;
    this.hoverTooltip = null;
    this.tileLayer = null;
    this.currentTheme = 'light';
  }

  initMap(containerId) {
    this.map = L.map(containerId, {
      center: [30.3753, 69.3451], // Center of Pakistan
      zoom: 6,
      minZoom: 5,
      maxZoom: 10,
      zoomControl: false,
      attributionControl: false
    });

    this.setMapTileLayer(this.currentTheme);
    L.control.zoom({ position: 'topleft' }).addTo(this.map);
    this.hoverTooltip = document.getElementById('hover-tooltip');
  }

  setTheme(theme) {
    this.currentTheme = theme;
    this.setMapTileLayer(theme);
    this.updateMap();
  }

  setMapTileLayer(theme) {
    if (!this.map) return;
    if (this.tileLayer) {
      this.map.removeLayer(this.tileLayer);
    }
    const tileUrl = theme === 'light'
      ? 'https://{s}.basemaps.cartocdn.com/rastertiles/voyager_nolabels/{z}/{x}/{y}{r}.png'
      : 'https://{s}.basemaps.cartocdn.com/dark_nolabels/{z}/{x}/{y}{r}.png';
    
    this.tileLayer = L.tileLayer(tileUrl, {
      opacity: theme === 'light' ? 0.7 : 0.4
    }).addTo(this.map);
  }

  getColor(rate, maxRate) {
    if (rate === 0 || !maxRate) {
      return this.currentTheme === 'light' ? 'rgb(204, 251, 241)' : 'rgb(17, 94, 89)';
    }
    const ratio = Math.min(1.0, Math.max(0.0, rate / maxRate));
    
    let r1, g1, b1;
    let r2, g2, b2;
    
    if (this.currentTheme === 'light') {
      // Start (Low): #ccfbf1 (RGB: 204, 251, 241)
      r1 = 204; g1 = 251; b1 = 241;
      // End (High): #4f46e5 (RGB: 79, 70, 229)
      r2 = 79; g2 = 70; b2 = 229;
    } else {
      // Start (Low): #115e59 (RGB: 17, 94, 89)
      r1 = 17; g1 = 94; b1 = 89;
      // End (High): #a78bfa (RGB: 167, 139, 250)
      r2 = 167; g2 = 139; b2 = 250;
    }
    
    const r = Math.round(r1 + (r2 - r1) * ratio);
    const g = Math.round(g1 + (g2 - g1) * ratio);
    const b = Math.round(b1 + (b2 - b1) * ratio);
    
    return `rgb(${r}, ${g}, ${b})`;
  }

  updateMap() {
    if (!this.map || !window.dataManager.idsrData) return;

    if (this.geoLayer) {
      this.map.removeLayer(this.geoLayer);
    }

    const dm = window.dataManager;
    const isProvince = dm.selectedLevel === 'province';
    const geoJson = isProvince ? dm.provinceGeo : dm.districtGeo;

    let maxRate = 0.01;
    geoJson.features.forEach(f => {
      const name = f.properties.shapeName;
      const rate = dm.getIncidenceRate(name, isProvince);
      if (rate > maxRate) maxRate = rate;
    });

    this.geoLayer = L.geoJSON(geoJson, {
      style: feature => {
        const name = feature.properties.shapeName;
        const provName = feature.properties.provinceName;
        const targetProv = isProvince ? name : provName;

        const activeProvinces = dm.getActiveProvinces();
        const normalizedProv = dm.idsrData.metadata.geo_province_map[targetProv] || targetProv;
        const hasData = activeProvinces.some(ap => ap.toLowerCase() === normalizedProv.toLowerCase());

        if (!hasData) {
          return {
            fillColor: this.currentTheme === 'light' ? '#cbd5e1' : '#1e293b',
            weight: 0.8,
            opacity: 0.25,
            color: this.currentTheme === 'light' ? '#94a3b8' : '#475569',
            dashArray: '3',
            fillOpacity: 0.15
          };
        }

        let opacity = 0.9;
        let fillOpacity = 0.8;
        if (dm.selectedProvince !== 'ALL') {
          if (isProvince && name !== dm.selectedProvince) {
            fillOpacity = 0.15;
            opacity = 0.3;
          } else if (!isProvince && provName !== dm.selectedProvince) {
            fillOpacity = 0.15;
            opacity = 0.3;
          }
        }

        const rate = dm.getIncidenceRate(name, isProvince);
        const isSelected = dm.selectedRegion === name;

        const strokeColor = isSelected 
          ? '#38bdf8' 
          : (this.currentTheme === 'light' ? 'rgba(15, 23, 42, 0.4)' : 'rgba(255, 255, 255, 0.3)');

        return {
          fillColor: this.getColor(rate, maxRate),
          weight: isSelected ? 3.5 : 1.2,
          opacity: opacity,
          color: strokeColor,
          dashArray: isSelected ? '' : '2',
          fillOpacity: isSelected ? 0.95 : fillOpacity
        };
      },
      onEachFeature: (feature, layer) => {
        const name = feature.properties.shapeName;
        const provName = feature.properties.provinceName;

        layer.on({
          mouseover: e => {
            const layer = e.target;
            
            // Do not highlight hover on inactive greyed out layers
            const targetProv = isProvince ? name : provName;
            const activeProvinces = dm.getActiveProvinces();
            const normalizedProv = dm.idsrData.metadata.geo_province_map[targetProv] || targetProv;
            const hasData = activeProvinces.some(ap => ap.toLowerCase() === normalizedProv.toLowerCase());
            if (!hasData) return;

            layer.setStyle({
              weight: 3,
              color: '#38bdf8',
              dashArray: '',
              fillOpacity: 0.95
            });
            if (!L.Browser.ie && !L.Browser.opera && !L.Browser.edge) {
              layer.bringToFront();
            }
            this.showTooltip(e, name, isProvince, provName);
          },
          mousemove: e => {
            this.moveTooltip(e);
          },
          mouseout: e => {
            if (dm.selectedRegion !== name) {
              this.geoLayer.resetStyle(e.target);
            }
            this.hideTooltip();
          },
          click: e => {
            // Disable click on inactive greyed out layers
            const targetProv = isProvince ? name : provName;
            const activeProvinces = dm.getActiveProvinces();
            const normalizedProv = dm.idsrData.metadata.geo_province_map[targetProv] || targetProv;
            const hasData = activeProvinces.some(ap => ap.toLowerCase() === normalizedProv.toLowerCase());
            if (!hasData) return;

            dm.selectedRegion = name;
            this.updateMap();
            if (window.appController) {
              window.appController.updateSidebar(name, isProvince);
            }
          }
        });
      }
    }).addTo(this.map);

    // Auto-zooming based on active data extent
    const activeProvinces = dm.getActiveProvinces();
    if (this.geoLayer && activeProvinces.length > 0) {
      const activeBounds = L.latLngBounds();
      let activeCount = 0;
      
      this.geoLayer.eachLayer(layer => {
        const fProps = layer.feature.properties;
        const name = fProps.shapeName;
        const provName = fProps.provinceName;
        const targetProv = isProvince ? name : provName;
        const normalizedProv = dm.idsrData.metadata.geo_province_map[targetProv] || targetProv;
        
        const isProvActive = activeProvinces.some(ap => ap.toLowerCase() === normalizedProv.toLowerCase());
        if (isProvActive) {
          activeBounds.extend(layer.getBounds());
          activeCount++;
        }
      });
      
      if (dm.selectedProvince === 'ALL') {
        if (activeCount > 0 && activeProvinces.length <= 4) {
          this.map.fitBounds(activeBounds, { padding: [40, 40], animate: true });
        } else {
          this.map.setView([30.3753, 69.3451], 6, { animate: true });
        }
      }
    }
  }

  showTooltip(e, regionName, isProvince, parentProv) {
    if (!this.hoverTooltip) return;
    const dm = window.dataManager;
    const cases = dm.getRegionCases(regionName, isProvince);
    const rate = dm.getIncidenceRate(regionName, isProvince);
    const pop = dm.getRegionPopulation(regionName, isProvince);
    const pctChange = dm.getPercentChange(regionName, isProvince);
    const breakdown = dm.getRegionDiseaseBreakdown(regionName, isProvince);
    const comp = dm.getNRDataCompleteness(regionName, isProvince);

    let topDis = 'None';
    let maxVal = -1;
    Object.entries(breakdown).forEach(([d, val]) => {
      if (val > maxVal) {
        maxVal = val;
        topDis = d;
      }
    });

    const changeBadge = pctChange > 0 
      ? `<span style="color: #f43f5e">↑ +${pctChange}% vs prev week</span>`
      : pctChange < 0 
        ? `<span style="color: #10b981">↓ ${pctChange}% vs prev week</span>`
        : `<span style="color: var(--text-muted)">No change</span>`;

    const popFormatted = pop >= 1000000 
      ? (pop / 1000000).toFixed(1) + 'M' 
      : (pop / 1000).toFixed(0) + 'k';

    let nrNoticeHTML = '';
    if (comp.status === 'TOTAL_MISSING') {
      nrNoticeHTML = `
        <div style="margin: 6px 0; padding: 6px 10px; border-radius: 8px; background: rgba(244, 63, 94, 0.12); border: 1px solid rgba(244, 63, 94, 0.3); font-size: 11px;">
          <div style="font-weight: 700; color: #f43f5e;">🔴 TOTAL DATA MISSING (100% NR)</div>
          <div style="color: var(--text-secondary); margin-top: 2px;">
            All ${comp.totalSelected} selected disease(s) NR in report. Est: <strong style="color: var(--text-primary);">~${cases.toLocaleString()} cases</strong>
          </div>
        </div>
      `;
    } else if (comp.status === 'PARTIAL_MISSING') {
      const missingList = comp.nrDiseases.map(d => d.length > 12 ? d.substring(0, 12) + '...' : d).join(', ');
      nrNoticeHTML = `
        <div style="margin: 6px 0; padding: 6px 10px; border-radius: 8px; background: rgba(245, 158, 11, 0.12); border: 1px solid rgba(245, 158, 11, 0.3); font-size: 11px;">
          <div style="font-weight: 700; color: #f59e0b;">🟡 PARTIAL DATA MISSING (${comp.missingPct}% NR)</div>
          <div style="color: var(--text-secondary); margin-top: 2px;">
            Reported: <strong>${comp.reportedCount}/${comp.totalSelected}</strong> | NR: <span style="color: var(--accent-amber); font-weight:600;">${missingList}</span>
          </div>
        </div>
      `;
    } else {
      nrNoticeHTML = `
        <div style="margin: 4px 0; font-size: 10px; color: var(--accent-emerald); font-weight: 600;">
          🟢 100% Complete Reported Data (${comp.reportedCount}/${comp.totalSelected} Diseases)
        </div>
      `;
    }

    this.hoverTooltip.innerHTML = `
      <div class="tooltip-header">
        ${regionName} ${!isProvince && parentProv ? `<span style="font-size:11px; font-weight:500; color:var(--text-secondary)">(${parentProv})</span>` : ''}
      </div>
      <div class="tooltip-row">
        <span class="label">Incidence Rate:</span>
        <span class="value" style="color: var(--accent-rose)">${rate} / 100k pop</span>
      </div>
      <div class="tooltip-row">
        <span class="label">Total Cases:</span>
        <span class="value">${cases.toLocaleString()}</span>
      </div>
      ${nrNoticeHTML}
      <div class="tooltip-row">
        <span class="label">Population:</span>
        <span class="value" style="color: var(--text-secondary)">${popFormatted}</span>
      </div>
      <div class="tooltip-row">
        <span class="label">Top Disease:</span>
        <span class="value" style="color: var(--accent-blue)">${topDis.length > 15 ? topDis.substring(0,15)+'...' : topDis} (${maxVal.toLocaleString()})</span>
      </div>
      <div class="tooltip-row" style="margin-top:6px; padding-top:6px; border-top:1px solid var(--border-glass)">
        <span class="label">Trend:</span>
        <span class="value">${changeBadge}</span>
      </div>
    `;

    this.hoverTooltip.style.display = 'block';
    this.moveTooltip(e);
  }

  moveTooltip(e) {
    if (!this.hoverTooltip) return;
    const offset = 18;
    let x = e.originalEvent.clientX + offset;
    let y = e.originalEvent.clientY + offset;

    const box = this.hoverTooltip.getBoundingClientRect();
    if (x + box.width > window.innerWidth) x = e.originalEvent.clientX - box.width - offset;
    if (y + box.height > window.innerHeight) y = e.originalEvent.clientY - box.height - offset;

    this.hoverTooltip.style.left = `${x}px`;
    this.hoverTooltip.style.top = `${y}px`;
  }

  hideTooltip() {
    if (this.hoverTooltip) {
      this.hoverTooltip.style.display = 'none';
    }
  }

  zoomToProvince(provName) {
    if (!this.map || !this.geoLayer) return;
    if (provName === 'ALL') {
      this.map.setView([30.3753, 69.3451], 6, { animate: true });
      return;
    }
    const targetLayer = Object.values(this.geoLayer._layers).find(l => {
      return l.feature.properties.shapeName === provName || l.feature.properties.provinceName === provName;
    });
    if (targetLayer) {
      this.map.fitBounds(targetLayer.getBounds(), { padding: [40, 40], animate: true });
    }
  }
}

window.mapController = new MapController();
