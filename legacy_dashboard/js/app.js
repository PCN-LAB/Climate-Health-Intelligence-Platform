class AppController {
  constructor() {
    this.isPlaying = false;
    this.playInterval = null;
    this.playSpeedMs = 500; // 500ms default per week
    this.currentTheme = 'light';
  }

  async init() {
    console.log("Initializing Pakistan IDSR Dashboard...");
    try {
      const { metadata } = await window.dataManager.loadAll();
      
      // Init Map & Charts
      window.mapController.initMap('map');
      window.chartController.initTrendChart('trend-chart');
      window.chartController.initBreakdownChart('breakdown-chart');

      // Populate UI elements
      this.populateTimelineSlider(metadata.timeline);
      this.populateDiseaseDropdown(metadata.diseases);
      this.populateProvinceFilter(metadata.provinces);
      this.setupEventListeners();

      // Initial render
      this.updateAll();
      console.log("Dashboard fully operational!");
    } catch (err) {
      console.error("Failed to initialize dashboard:", err);
    }
  }

  populateTimelineSlider(timeline) {
    const slider = document.getElementById('timeline-slider');
    const badge = document.getElementById('timeline-badge');
    if (!slider || !badge) return;

    slider.max = timeline.length - 1;
    slider.value = window.dataManager.currentWeekIndex;

    const currentObj = timeline[window.dataManager.currentWeekIndex];
    if (currentObj) {
      badge.textContent = currentObj.label;
    }
  }

  populateDiseaseDropdown(diseases) {
    const listContainer = document.getElementById('disease-list-checkboxes');
    if (!listContainer) return;

    listContainer.innerHTML = '';
    const selected = window.dataManager.selectedDiseases;

    diseases.forEach(d => {
      const item = document.createElement('label');
      item.className = 'checkbox-item';
      const isChecked = selected.has(d);
      item.innerHTML = `
        <input type="checkbox" value="${d}" ${isChecked ? 'checked' : ''} />
        <span>${d}</span>
      `;
      const cb = item.querySelector('input');
      cb.addEventListener('change', e => {
        if (e.target.checked) {
          selected.add(d);
        } else {
          if (selected.size <= 1) {
            e.target.checked = true; // Prevent unchecking last disease
            return;
          }
          selected.delete(d);
        }
        this.updateSelectedDiseaseText();
        this.updateAll();
      });
      listContainer.appendChild(item);
    });

    this.updateSelectedDiseaseText();
  }

  updateSelectedDiseaseText() {
    const btnText = document.getElementById('dropdown-btn-text');
    if (!btnText) return;
    const size = window.dataManager.selectedDiseases.size;
    const total = window.dataManager.idsrData.metadata.diseases.length;
    if (size === total) {
      btnText.textContent = `All Priority Diseases (${total})`;
    } else if (size === 1) {
      const first = Array.from(window.dataManager.selectedDiseases)[0];
      btnText.textContent = first.length > 20 ? first.substring(0, 20) + '...' : first;
    } else {
      btnText.textContent = `${size} Diseases Selected`;
    }
  }

  populateProvinceFilter(provinces) {
    const select = document.getElementById('province-filter');
    if (!select) return;
    select.innerHTML = `<option value="ALL">All Pakistan</option>`;
    const fullNames = [
      { code: 'Punjab', name: 'Punjab' },
      { code: 'Sindh', name: 'Sindh' },
      { code: 'Balochistan', name: 'Balochistan' },
      { code: 'KP', name: 'Khyber Pakhtunkhwa' },
      { code: 'AJK', name: 'Azad Kashmir' },
      { code: 'GB', name: 'Gilgit-Baltistan' },
      { code: 'ICT', name: 'Islamabad Capital Territory' }
    ];
    fullNames.forEach(p => {
      const opt = document.createElement('option');
      opt.value = p.name;
      opt.textContent = p.name;
      select.appendChild(opt);
    });
  }

  setupEventListeners() {
    // Source slider toggle
    const sourceSlider = document.getElementById('source-slider');
    
    const handleSourceChange = async (idx) => {
      const sources = [
        'nih', 'dhis', 'who', 'ajk', 'kpk2017reports', 
        'punjabhealthweek17', 'hrs_bulletin_2015', 'hrs_bulletin_2016', 
        'hrs_bulletin_2017', 'hrs_bulletin_2018'
      ];
      const sourceLabels = {
        'nih': 'NIH (National)',
        'dhis': 'DHIS (Punjab)',
        'who': 'WHO DEWS',
        'ajk': 'AJK Bulletin',
        'kpk2017reports': 'KPK 2017 Reports',
        'punjabhealthweek17': 'Punjab Health Week',
        'hrs_bulletin_2015': 'HRS Bulletin 2015',
        'hrs_bulletin_2016': 'HRS Bulletin 2016',
        'hrs_bulletin_2017': 'HRS Bulletin 2017',
        'hrs_bulletin_2018': 'HRS Bulletin 2018'
      };
      
      const selectedSource = sources[idx];
      
      const labelBadge = document.getElementById('source-label');
      if (labelBadge) {
        labelBadge.textContent = 'Data Source: ' + (sourceLabels[selectedSource] || selectedSource.toUpperCase());
      }
      
      if (sourceSlider) {
        sourceSlider.value = idx;
      }
      
      const badge = document.getElementById('timeline-badge');
      if (badge) {
        badge.textContent = "Querying SQLite DB...";
      }
      
      try {
        await window.dataManager.loadSourceData(selectedSource);
        
        const timeline = window.dataManager.idsrData.metadata.timeline;
        this.populateTimelineSlider(timeline);
        this.populateDiseaseDropdown(window.dataManager.idsrData.metadata.diseases);
        this.populateProvinceFilter(window.dataManager.idsrData.metadata.provinces);
        
        window.dataManager.selectedRegion = null;
        window.mapController.hideTooltip();
        this.updateAll();
      } catch (err) {
        console.error("Failed to load source data:", err);
      }
    };

    if (sourceSlider) {
      sourceSlider.addEventListener('change', e => {
        const idx = parseInt(e.target.value, 10);
        handleSourceChange(idx);
      });
      sourceSlider.addEventListener('input', e => {
        // Update label badge in real-time as they drag the slider
        const idx = parseInt(e.target.value, 10);
        const sources = [
          'nih', 'dhis', 'who', 'ajk', 'kpk2017reports', 
          'punjabhealthweek17', 'hrs_bulletin_2015', 'hrs_bulletin_2016', 
          'hrs_bulletin_2017', 'hrs_bulletin_2018'
        ];
        const sourceLabels = {
          'nih': 'NIH (National)',
          'dhis': 'DHIS (Punjab)',
          'who': 'WHO DEWS',
          'ajk': 'AJK Bulletin',
          'kpk2017reports': 'KPK 2017 Reports',
          'punjabhealthweek17': 'Punjab Health Week',
          'hrs_bulletin_2015': 'HRS Bulletin 2015',
          'hrs_bulletin_2016': 'HRS Bulletin 2016',
          'hrs_bulletin_2017': 'HRS Bulletin 2017',
          'hrs_bulletin_2018': 'HRS Bulletin 2018'
        };
        const selectedSource = sources[idx];
        const labelBadge = document.getElementById('source-label');
        if (labelBadge) {
          labelBadge.textContent = 'Data Source: ' + (sourceLabels[selectedSource] || selectedSource.toUpperCase());
        }
      });
    }

    // Theme Toggle
    const themeBtn = document.getElementById('btn-theme-toggle');
    const themeIcon = document.getElementById('theme-icon');
    const themeText = document.getElementById('theme-text');

    if (themeBtn) {
      themeBtn.addEventListener('click', () => {
        if (this.currentTheme === 'dark') {
          this.currentTheme = 'light';
          document.body.setAttribute('data-theme', 'light');
          if (themeIcon) themeIcon.textContent = '🌙';
          if (themeText) themeText.textContent = 'Dark Mode';
        } else {
          this.currentTheme = 'dark';
          document.body.removeAttribute('data-theme');
          if (themeIcon) themeIcon.textContent = '☀️';
          if (themeText) themeText.textContent = 'Light Mode';
        }
        window.mapController.setTheme(this.currentTheme);
        window.chartController.setTheme(this.currentTheme);
      });
    }

    // Timeline slider
    const slider = document.getElementById('timeline-slider');
    if (slider) {
      slider.addEventListener('input', e => {
        if (this.isPlaying) this.togglePlay();
        window.dataManager.currentWeekIndex = parseInt(e.target.value, 10);
        const currentObj = window.dataManager.getCurrentTimelineObj();
        if (currentObj) {
          document.getElementById('timeline-badge').textContent = currentObj.label;
        }
        this.updateAll();
      });
    }

    // Play / Pause button
    const playBtn = document.getElementById('btn-play');
    if (playBtn) {
      playBtn.addEventListener('click', () => this.togglePlay());
    }

    // Speed button
    const speedBtn = document.getElementById('btn-speed');
    if (speedBtn) {
      speedBtn.addEventListener('click', () => {
        if (this.playSpeedMs === 500) {
          this.playSpeedMs = 250;
          speedBtn.textContent = "2x Speed";
        } else if (this.playSpeedMs === 250) {
          this.playSpeedMs = 120;
          speedBtn.textContent = "4x Speed";
        } else {
          this.playSpeedMs = 500;
          speedBtn.textContent = "1x Speed";
        }
        if (this.isPlaying) {
          this.stopPlay();
          this.startPlay();
        }
      });
    }

    // Level toggle (Province vs District)
    const toggleBtns = document.querySelectorAll('.toggle-btn[data-level]');
    toggleBtns.forEach(btn => {
      btn.addEventListener('click', e => {
        toggleBtns.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        window.dataManager.selectedLevel = btn.getAttribute('data-level');
        window.dataManager.selectedRegion = null;
        window.mapController.hideTooltip();
        this.updateAll();
      });
    });

    // Province filter change
    const provSelect = document.getElementById('province-filter');
    if (provSelect) {
      provSelect.addEventListener('change', e => {
        const val = e.target.value;
        window.dataManager.selectedProvince = val;
        window.mapController.zoomToProvince(val);
        window.mapController.hideTooltip();
        this.updateAll();
      });
    }

    // Dropdown toggle
    const dropdownBtn = document.getElementById('disease-dropdown-btn');
    const dropdownMenu = document.getElementById('disease-dropdown-menu');
    if (dropdownBtn && dropdownMenu) {
      dropdownBtn.addEventListener('click', e => {
        e.stopPropagation();
        window.mapController.hideTooltip();
        dropdownMenu.classList.toggle('show');
      });
      document.addEventListener('click', e => {
        if (!dropdownMenu.contains(e.target)) {
          dropdownMenu.classList.remove('show');
        }
      });
    }

    // Select All / Clear links
    document.getElementById('btn-select-all')?.addEventListener('click', () => {
      window.dataManager.idsrData.metadata.diseases.forEach(d => window.dataManager.selectedDiseases.add(d));
      document.querySelectorAll('#disease-list-checkboxes input[type="checkbox"]').forEach(cb => cb.checked = true);
      this.updateSelectedDiseaseText();
      this.updateAll();
    });

    document.getElementById('btn-clear-all')?.addEventListener('click', () => {
      const first = window.dataManager.idsrData.metadata.diseases[0];
      window.dataManager.selectedDiseases.clear();
      window.dataManager.selectedDiseases.add(first);
      document.querySelectorAll('#disease-list-checkboxes input[type="checkbox"]').forEach((cb, i) => cb.checked = i === 0);
      this.updateSelectedDiseaseText();
      this.updateAll();
    });

    // Reset view button in sidebar
    document.getElementById('btn-reset-region')?.addEventListener('click', () => {
      window.dataManager.selectedRegion = null;
      window.mapController.hideTooltip();
      this.updateAll();
    });
  }

  togglePlay() {
    if (this.isPlaying) {
      this.stopPlay();
    } else {
      this.startPlay();
    }
  }

  startPlay() {
    this.isPlaying = true;
    const playBtn = document.getElementById('btn-play');
    if (playBtn) playBtn.innerHTML = `⏸`;

    const slider = document.getElementById('timeline-slider');
    const maxIdx = window.dataManager.idsrData.metadata.timeline.length - 1;

    if (window.dataManager.currentWeekIndex >= maxIdx) {
      window.dataManager.currentWeekIndex = 0;
    }

    this.playInterval = setInterval(() => {
      if (window.dataManager.currentWeekIndex >= maxIdx) {
        this.stopPlay();
        return;
      }
      window.dataManager.currentWeekIndex++;
      if (slider) slider.value = window.dataManager.currentWeekIndex;
      const currentObj = window.dataManager.getCurrentTimelineObj();
      if (currentObj) {
        document.getElementById('timeline-badge').textContent = currentObj.label;
      }
      this.updateAll();
    }, this.playSpeedMs);
  }

  stopPlay() {
    this.isPlaying = false;
    if (this.playInterval) clearInterval(this.playInterval);
    const playBtn = document.getElementById('btn-play');
    if (playBtn) playBtn.innerHTML = `▶`;
  }

  updateAll() {
    // 1. Update Map
    window.mapController.updateMap();

    // 2. Update Header Live Stats
    this.updateHeaderStats();

    // 3. Update Sidebar (National or Selected Region)
    const dm = window.dataManager;
    const regionName = dm.selectedRegion || 'NATIONAL';
    const isProvince = dm.selectedLevel === 'province' && regionName !== 'NATIONAL';
    this.updateSidebar(regionName, isProvince);
  }

  updateHeaderStats() {
    const dm = window.dataManager;
    const summary = dm.getNationalSummary();

    const statCases = document.getElementById('stat-total-cases');
    const statDistricts = document.getElementById('stat-districts');
    const statProvinces = document.getElementById('stat-provinces');

    if (statCases) statCases.textContent = summary.total.toLocaleString();
    if (statDistricts) statDistricts.textContent = "126";
    if (statProvinces) statProvinces.textContent = "7";
  }

  updateSidebar(regionName, isProvince) {
    const dm = window.dataManager;
    const titleEl = document.getElementById('sidebar-region-title');
    const badgeEl = document.getElementById('sidebar-region-badge');
    const subtitleEl = document.getElementById('sidebar-region-subtitle');
    const resetBtn = document.getElementById('btn-reset-region');

    if (regionName === 'NATIONAL') {
      if (titleEl) titleEl.textContent = "National Overview";
      if (badgeEl) badgeEl.textContent = "All Pakistan";
      if (subtitleEl) subtitleEl.textContent = "Aggregated surveillance across 7 Provinces & 126 Districts";
      if (resetBtn) resetBtn.style.display = 'none';
    } else {
      const comp = dm.getNRDataCompleteness(regionName, isProvince);
      if (titleEl) titleEl.textContent = regionName;
      if (badgeEl) badgeEl.textContent = isProvince ? "Province Level" : "District Level";
      if (subtitleEl) {
        if (comp.status === 'TOTAL_MISSING') {
          subtitleEl.textContent = `🔴 TOTAL DATA MISSING (100% NR) - All ${comp.totalSelected} selected diseases NR in bulletin`;
        } else if (comp.status === 'PARTIAL_MISSING') {
          subtitleEl.textContent = `🟡 PARTIAL DATA MISSING (${comp.missingPct}% NR) - ${comp.reportedCount}/${comp.totalSelected} Diseases Reported (${comp.nrDiseases.join(', ')} NR)`;
        } else {
          subtitleEl.textContent = `🟢 100% Complete Data (${comp.reportedCount}/${comp.totalSelected} Diseases Reported)`;
        }
      }
      if (resetBtn) resetBtn.style.display = 'inline-block';
    }

    // Update Trend Chart
    const tsData = dm.getRegionTimeSeries(regionName, isProvince);
    window.chartController.updateTrend(tsData.labels, tsData.values);

    // Update Breakdown Chart
    const breakdown = regionName === 'NATIONAL' 
      ? dm.getNationalSummary().breakdown 
      : dm.getRegionDiseaseBreakdown(regionName, isProvince);
    window.chartController.updateBreakdown(breakdown);

    // Update Disease Breakdown HTML List
    this.updateDiseaseListUI(breakdown);
  }

  updateDiseaseListUI(breakdownMap) {
    const listContainer = document.getElementById('sidebar-disease-list');
    if (!listContainer) return;

    listContainer.innerHTML = '';
    const sorted = Object.entries(breakdownMap)
      .filter(([_, count]) => count > 0)
      .sort((a, b) => b[1] - a[1]);

    const colors = [
      '#38bdf8', '#818cf8', '#22d3ee', '#10b981', '#f59e0b',
      '#f43f5e', '#ec4899', '#a855f7', '#6366f1', '#14b8a6'
    ];

    if (sorted.length === 0) {
      listContainer.innerHTML = `<div style="color: var(--text-muted); font-size: 13px; text-align: center; padding: 20px;">No cases reported in selected timeframe.</div>`;
      return;
    }

    sorted.forEach(([dName, count], idx) => {
      const row = document.createElement('div');
      row.className = 'disease-row';
      const color = colors[idx % colors.length];
      row.innerHTML = `
        <div class="disease-name">
          <span class="disease-dot" style="background-color: ${color}"></span>
          <span>${dName}</span>
        </div>
        <div class="disease-count" style="color: ${color}">${count.toLocaleString()}</div>
      `;
      listContainer.appendChild(row);
    });
  }
}

window.addEventListener('DOMContentLoaded', () => {
  window.appController = new AppController();
  window.appController.init();
});
