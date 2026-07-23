class DataManager {
  constructor() {
    this.idsrData = null;
    this.provinceGeo = null;
    this.districtGeo = null;
    this.currentWeekIndex = 0;
    this.selectedDiseases = new Set();
    this.selectedProvince = 'ALL';
    this.selectedLevel = 'district';
    this.selectedRegion = null;
    
    this.districtToProvMap = {};
    this.provDistrictCounts = {};

    this.currentSource = 'nih';
    this.provPops = {
      'Punjab': 127688922,
      'Sindh': 55696147,
      'KP': 40856097,
      'Khyber Pakhtunkhwa': 40856097,
      'Balochistan': 14894402,
      'AJK': 4045000,
      'Azad Kashmir': 4045000,
      'GB': 1500000,
      'Gilgit-Baltistan': 1500000,
      'ICT': 2363863,
      'Islamabad Capital Territory': 2363863
    };
  }

  async loadAll() {
    const [dataResp, provResp, distResp] = await Promise.all([
      fetch(`/data/idsr_data.json?source=${this.currentSource}`),
      fetch('/data/geo/pakistan_provinces.geojson'),
      fetch('/data/geo/pakistan_districts.geojson')
    ]);

    this.idsrData = await dataResp.json();
    this.provinceGeo = await provResp.json();
    this.districtGeo = await distResp.json();

    // Map districts to parent province & count districts per province
    this.districtGeo.features.forEach(f => {
      const dName = f.properties.shapeName;
      const pName = f.properties.provinceName;
      if (dName && pName) {
        this.districtToProvMap[dName] = pName;
        this.provDistrictCounts[pName] = (this.provDistrictCounts[pName] || 0) + 1;
      }
    });

    // Default: select the top 3 most common diseases
    const allDiseases = this.idsrData.metadata.diseases;
    if (allDiseases.includes('Acute Diarrhea (Non-Cholera)')) {
      this.selectedDiseases.add('Acute Diarrhea (Non-Cholera)');
    }
    if (allDiseases.includes('Malaria')) {
      this.selectedDiseases.add('Malaria');
    }
    if (allDiseases.includes('Influenza-Like Illness (ILI)')) {
      this.selectedDiseases.add('Influenza-Like Illness (ILI)');
    }
    if (this.selectedDiseases.size === 0) {
      allDiseases.slice(0, 3).forEach(d => this.selectedDiseases.add(d));
    }

    // Default to the latest week
    this.currentWeekIndex = this.idsrData.metadata.timeline.length - 1;

    return {
      metadata: this.idsrData.metadata,
      provinceGeo: this.provinceGeo,
      districtGeo: this.districtGeo
    };
  }

  async loadSourceData(sourceName) {
    this.currentSource = sourceName;
    const dataResp = await fetch(`/data/idsr_data.json?source=${sourceName}`);
    this.idsrData = await dataResp.json();

    // Reset current selected diseases based on new metadata
    this.selectedDiseases.clear();
    const allDiseases = this.idsrData.metadata.diseases;
    if (allDiseases.includes('Acute Diarrhea (Non-Cholera)')) {
      this.selectedDiseases.add('Acute Diarrhea (Non-Cholera)');
    }
    if (allDiseases.includes('Malaria')) {
      this.selectedDiseases.add('Malaria');
    }
    if (allDiseases.includes('Influenza-Like Illness (ILI)')) {
      this.selectedDiseases.add('Influenza-Like Illness (ILI)');
    }
    if (this.selectedDiseases.size === 0) {
      allDiseases.slice(0, 3).forEach(d => this.selectedDiseases.add(d));
    }

    // Default to the latest week of the new source
    this.currentWeekIndex = this.idsrData.metadata.timeline.length - 1;
  }

  getCurrentTimelineObj() {
    if (!this.idsrData) return null;
    return this.idsrData.metadata.timeline[this.currentWeekIndex];
  }

  getDistrictParentProvince(districtName) {
    return this.districtToProvMap[districtName] || null;
  }

  getRegionPopulation(regionName, isProvince = false) {
    if (isProvince || this.provPops[regionName]) {
      return this.provPops[regionName] || 10000000;
    } else if (regionName === 'NATIONAL') {
      return 247000000;
    } else {
      const parentProv = this.getDistrictParentProvince(regionName);
      const parentPop = this.provPops[parentProv] || 10000000;
      const distCount = this.provDistrictCounts[parentProv] || 34;
      return Math.round(parentPop / distCount);
    }
  }

  getIncidenceRate(regionName, isProvince = false) {
    const cases = this.getRegionCases(regionName, isProvince);
    const pop = this.getRegionPopulation(regionName, isProvince);
    if (!pop || pop === 0) return 0;
    return Math.round((cases / pop) * 100000 * 100) / 100;
  }

  // Calculate detailed data completeness & extent of NR for a region
  getNRDataCompleteness(regionName, isProvince = false) {
    const timelineObj = this.getCurrentTimelineObj();
    if (!timelineObj) {
      return { totalSelected: 0, reportedCount: 0, nrCount: 0, status: 'FULL_DATA', missingPct: 0, nrDiseases: [] };
    }

    const timeKey = timelineObj.key;
    const provMap = this.idsrData.metadata.geo_province_map;
    const targetProv = isProvince 
      ? (provMap[regionName] || regionName)
      : (provMap[this.getDistrictParentProvince(regionName)] || this.getDistrictParentProvince(regionName));

    if (!targetProv) {
      return { totalSelected: this.selectedDiseases.size, reportedCount: this.selectedDiseases.size, nrCount: 0, status: 'FULL_DATA', missingPct: 0, nrDiseases: [] };
    }

    const nrDict = this.idsrData.province_nr_status?.[timeKey]?.[targetProv] || {};

    let totalSelected = this.selectedDiseases.size;
    let nrCount = 0;
    let reportedCount = 0;
    const nrDiseases = [];
    const reportedDiseases = [];

    this.selectedDiseases.forEach(d => {
      if (nrDict[d]) {
        nrCount++;
        nrDiseases.push(d);
      } else {
        reportedCount++;
        reportedDiseases.push(d);
      }
    });

    const missingPct = totalSelected > 0 ? Math.round((nrCount / totalSelected) * 100) : 0;
    let status = 'FULL_DATA';
    if (nrCount === totalSelected && totalSelected > 0) {
      status = 'TOTAL_MISSING';
    } else if (nrCount > 0) {
      status = 'PARTIAL_MISSING';
    }

    return {
      totalSelected,
      reportedCount,
      nrCount,
      status,
      missingPct,
      nrDiseases,
      reportedDiseases
    };
  }

  // Legacy single boolean status check
  isNRStatus(regionName, isProvince = false) {
    return this.getNRDataCompleteness(regionName, isProvince).status !== 'FULL_DATA';
  }

  // Get total cases for a specific region at current week for selected diseases
  getRegionCases(regionName, isProvince = false) {
    const timelineObj = this.getCurrentTimelineObj();
    if (!timelineObj) return 0;
    const timeKey = timelineObj.key;

    if (isProvince) {
      const provMap = this.idsrData.metadata.geo_province_map;
      const mappedProv = provMap[regionName] || regionName;
      const provData = this.idsrData.province_data[timeKey]?.[mappedProv];
      if (!provData) return 0;

      let total = 0;
      this.selectedDiseases.forEach(d => {
        total += (provData[d] || 0);
      });
      return total;
    } else {
      const distData = this.idsrData.district_data[timeKey]?.[regionName];
      let distTotal = 0;
      if (distData) {
        this.selectedDiseases.forEach(d => {
          distTotal += (distData[d] || 0);
        });
      }
      return distTotal;
    }
  }

  // Get disease breakdown map { disease: count } for a region at current week
  getRegionDiseaseBreakdown(regionName, isProvince = false) {
    const timelineObj = this.getCurrentTimelineObj();
    if (!timelineObj) return {};
    const timeKey = timelineObj.key;

    const breakdown = {};
    if (isProvince) {
      const provMap = this.idsrData.metadata.geo_province_map;
      const mappedProv = provMap[regionName] || regionName;
      const provData = this.idsrData.province_data[timeKey]?.[mappedProv] || {};
      this.selectedDiseases.forEach(d => {
        breakdown[d] = provData[d] || 0;
      });
    } else {
      const distData = this.idsrData.district_data[timeKey]?.[regionName] || {};
      this.selectedDiseases.forEach(d => {
        breakdown[d] = distData[d] || 0;
      });
    }
    return breakdown;
  }

  // Get national total and breakdown for current week
  getNationalSummary() {
    const timelineObj = this.getCurrentTimelineObj();
    if (!timelineObj) return { total: 0, breakdown: {} };

    const breakdown = {};
    let total = 0;

    const provList = ["AJK", "Balochistan", "GB", "ICT", "KP", "Punjab", "Sindh"];
    provList.forEach(pName => {
      const pCases = this.getRegionCases(pName, true);
      const pBreakdown = this.getRegionDiseaseBreakdown(pName, true);
      total += pCases;
      Object.entries(pBreakdown).forEach(([d, val]) => {
        breakdown[d] = (breakdown[d] || 0) + val;
      });
    });

    return { total, breakdown };
  }

  // Get historical time series for a region across all weeks
  getRegionTimeSeries(regionName, isProvince = false) {
    const labels = [];
    const values = [];

    const origWeekIdx = this.currentWeekIndex;

    this.idsrData.metadata.timeline.forEach((tObj, idx) => {
      labels.push(tObj.label);
      this.currentWeekIndex = idx;

      if (regionName === 'NATIONAL') {
        values.push(this.getNationalSummary().total);
      } else {
        values.push(this.getRegionCases(regionName, isProvince));
      }
    });

    this.currentWeekIndex = origWeekIdx;
    return { labels, values };
  }

  // Get percentage change from previous week for a region
  getPercentChange(regionName, isProvince = false) {
    if (this.currentWeekIndex === 0) return 0;
    
    const currTotal = regionName === 'NATIONAL' 
      ? this.getNationalSummary().total 
      : this.getRegionCases(regionName, isProvince);

    const origIdx = this.currentWeekIndex;
    this.currentWeekIndex -= 1;
    const prevTotal = regionName === 'NATIONAL' 
      ? this.getNationalSummary().total 
      : this.getRegionCases(regionName, isProvince);
    this.currentWeekIndex = origIdx;

    if (prevTotal === 0) return currTotal > 0 ? 100 : 0;
    const change = ((currTotal - prevTotal) / prevTotal) * 100;
    return Math.round(change * 10) / 10;
  }

  // Determine which provinces have active data in the current source
  getActiveProvinces() {
    if (!this.idsrData) return [];
    const active = new Set();
    const timeline = this.idsrData.metadata.timeline;
    const provList = ["AJK", "Balochistan", "GB", "ICT", "KP", "Punjab", "Sindh"];
    
    timeline.forEach(t => {
      const weekData = this.idsrData.province_data[t.key] || {};
      provList.forEach(prov => {
        const provCases = weekData[prov] || {};
        const totalCases = Object.values(provCases).reduce((a, b) => a + b, 0);
        if (totalCases > 0) {
          active.add(prov);
        }
      });
    });
    return Array.from(active);
  }
}

window.dataManager = new DataManager();
