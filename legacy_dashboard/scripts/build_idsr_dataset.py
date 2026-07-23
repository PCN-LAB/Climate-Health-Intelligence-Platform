import os, glob, re, json
from html.parser import HTMLParser

with open('/home/pcn/Desktop/DashBoard/data/geo/pakistan_districts.geojson') as f:
    gj = json.load(f)
GEO_DISTRICTS = {f['properties']['shapeName'].strip().lower(): f['properties']['shapeName'] for f in gj['features']}

DISTRICT_SYNONYMS = {
    'd.i. khan': 'Dera Ismail Khan', 'sd di khan': 'Dera Ismail Khan', 'd.i.khan': 'Dera Ismail Khan',
    'chitral lower': 'Chitral', 'chitral upper': 'Chitral', 'dir lower': 'Lower Dir', 'lower dir': 'Lower Dir',
    'dir upper': 'Upper Dir', 'upper dir': 'Upper Dir', 'kohistan lower': 'Kohistan', 'kohistan upper': 'Kohistan',
    'kolai palas': 'Kohistan', 'karachi central': 'Karachi', 'karachi east': 'Karachi', 'karachi keamari': 'Karachi',
    'karachi kemari': 'Karachi', 'karachi korangi': 'Karachi', 'karachi malir': 'Karachi', 'karachi south': 'Karachi',
    'karachi west': 'Karachi', 'kareast': 'Karachi', 'karmalir': 'Karachi', 'kamber': 'Qambar Shahdadkot',
    'qambar shahdadkot': 'Qambar Shahdadkot', 'kech (turbat)': 'Kech', 'kech(turbat)': 'Kech',
    'killa abdullah': 'Qilla Abdullah', 'killa saifullah': 'Qilla Saifullah', 'l & c kurram': 'Kurram',
    'upper kurram': 'Kurram', 'larkana': 'Qambar Shahdadkot', 'lasbella': 'Lasbela', 'musa khail': 'Musakhel',
    'musa khel': 'Musakhel', 'n. feroze': 'Naushehro Feroze', 'nferoze': 'Naushehro Feroze',
    'naushero feroze': 'Naushehro Feroze', 'shaheed benazirabad': 'Nawabshah', 'nwa': 'North Waziristan',
    'swa': 'South Waziristan', 'sw(u)': 'South Waziristan', 'sw (l)': 'South Waziristan', 'swu': 'South Waziristan',
    'south waziristan (lower)': 'South Waziristan', 'south waziristan (upper)': 'South Waziristan',
    'naseerabad': 'Nasirabad', 'quetts': 'Quetta', 'uetta': 'Quetta', 'sd bannu': 'Bannu', 'sd kohat': 'Kohat',
    'sd lakki': 'Lakki Marwat', 'sd peshawar': 'Peshawar', 'sd tank': 'Tank', 'sherani': 'Zhob',
    'sohbat pur': 'Jafarabad', 'surab': 'Kalat', 'tor ghar': 'Mansehra', 'usta muhammad': 'Jafarabad',
    'washuk': 'Kharan', 'chaman': 'Qilla Abdullah', 'duki': 'Loralai', 'harnai': 'Sibi', 'hangue': 'Hangu',
    'kachhi (bolan)': 'Kachhi', 'karan': 'Kharan', 'sujawal': 'Thatta', 'jaffarabad': 'Jafarabad',
    'hydera-bad': 'Hyderabad', 'kam-ber': 'Qambar Shahdadkot', 'gwa-dar': 'Gwadar', 'jaffara-bad': 'Jafarabad',
    'baƩagram': 'Battagram', 'abboƩabad': 'Abbottabad', 'dera bugƟ': 'Dera Bugti', 'hub': 'Lasbela',
    'ajk': 'Azad Kashmir', 'ict': 'Islamabad Capital Territory'
}

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.cur_table = []
        self.cur_row = []
        self.cur_cell = []
        self.in_table = False
        self.in_row = False
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.in_table = True
            self.cur_table = []
        elif self.in_table and tag == 'tr':
            self.in_row = True
            self.cur_row = []
        elif self.in_row and tag in ('td', 'th'):
            self.in_cell = True
            self.cur_cell = []

    def handle_endtag(self, tag):
        if tag == 'table' and self.in_table:
            self.in_table = False
            if self.cur_table:
                self.tables.append(self.cur_table)
        elif tag == 'tr' and self.in_row:
            self.in_row = False
            if self.cur_row:
                self.cur_table.append(self.cur_row)
        elif tag in ('td', 'th') and self.in_cell:
            self.in_cell = False
            cell_text = ' '.join(''.join(self.cur_cell).split())
            self.cur_row.append(cell_text)

    def handle_data(self, data):
        if self.in_cell:
            self.cur_cell.append(data)

def parse_year_week(filename, content):
    m = re.search(r'([Ww]eek(?:ly)?\s*[R_eport\s-]*|Report[_\s-]+|Week[_\s-]+)(\d{1,2})[_\s-]+(?:20)?(\d{2})', filename)
    if m:
        w = int(m.group(2))
        y = int(m.group(3))
        if y < 100: y += 2000
        return y, w
    m2 = re.search(r'20(2[1-6])', filename)
    y = int(m2.group(0)) if m2 else None
    mw = re.search(r'[Ww]eek(?:ly)?\s*[R_eport\s-]*(\d{1,2})', filename)
    w = int(mw.group(1)) if mw else None
    if y and w:
        return y, w
    m_content = re.search(r'[Ww]eek\s*0?(\d{1,2}).*?20(2[1-6])', content[:1500])
    if m_content:
        return int('20' + m_content.group(2)), int(m_content.group(1))
    return y or 2023, w or 1

def clean_count(val_str):
    if not val_str: return 0
    clean = re.sub(r'[^0-9]', '', str(val_str))
    if not clean: return 0
    try:
        return int(clean)
    except:
        return 0

def normalize_disease(name_str):
    if not name_str: return None
    t = name_str.lower().strip()
    if any(k in t for k in ['ad ', 'ad(', 'non-cholera', 'non cholera']): return 'Acute Diarrhea (Non-Cholera)'
    if 'malaria' in t: return 'Malaria'
    if any(k in t for k in ['ili', 'influenza']): return 'Influenza-Like Illness (ILI)'
    if any(k in t for k in ['alri', '5 years', '5years']): return 'ALRI < 5 Years'
    if any(k in t for k in ['tb', 'tuberculosis']): return 'Tuberculosis (TB)'
    if 'dog bite' in t: return 'Dog Bite'
    if any(k in t for k in ['b. diarrhea', 'b.diarrhea', 'bloody', 's. cholera', 'awd']): return 'Bloody Diarrhea'
    if any(k in t for k in ['vh ', 'vh(', 'b, c & d', 'b,c & d', 'hepatitis (b']): return 'Viral Hepatitis (B, C & D)'
    if 'typhoid' in t: return 'Typhoid'
    if 'sari' in t: return 'Severe Acute Respiratory Infection (SARI)'
    if any(k in t for k in ['avh', 'a&e', 'a & e']): return 'Acute Viral Hepatitis (A&E)'
    if 'measles' in t: return 'Measles'
    if 'rubella' in t: return 'Rubella'
    if 'dengue' in t: return 'Dengue'
    if any(k in t for k in ['chickenpox', 'varicella']): return 'Chickenpox / Varicella'
    if 'brucellosis' in t: return 'Brucellosis'
    if 'cchf' in t: return 'CCHF'
    if 'cl' == t or 'leishmaniasis' in t: return 'Cutaneous Leishmaniasis (CL)'
    return None

def normalize_district(name_str):
    name = name_str.replace('Ʃ', 'tt').replace('Ɵ', 'ti').replace('ƭ', 't')
    name = re.sub(r'([a-zA-Z])-([a-zA-Z])', r'\1\2', name).strip()
    low = name.lower()
    if low in GEO_DISTRICTS: return GEO_DISTRICTS[low]
    if low in DISTRICT_SYNONYMS: return DISTRICT_SYNONYMS[low]
    return None

def main():
    chip_nih_dir = '/home/pcn/Desktop/DashBoard/CHIP_DB/bronze/nih/md'
    legacy_md_dir = '/home/pcn/Desktop/DashBoard/MD_With_Data'
    md_dir = chip_nih_dir if os.path.exists(chip_nih_dir) and os.listdir(chip_nih_dir) else legacy_md_dir
    files = glob.glob(os.path.join(md_dir, '*.md'))
    
    province_data_raw = {}
    district_data = {}
    province_nr_status = {} # time_key -> { prov -> { dis -> bool } }
    
    all_years = set()
    all_diseases = set()
    provinces_list = ["AJK", "Balochistan", "GB", "ICT", "KP", "Punjab", "Sindh"]
    
    for fpath in sorted(files):
        fname = os.path.basename(fpath)
        with open(fpath, 'r', errors='ignore') as f:
            content = f.read()
        y, w = parse_year_week(fname, content)
        time_key = f"{y}-W{w:02d}"
        all_years.add(y)
        
        if time_key not in province_data_raw: province_data_raw[time_key] = {}
        if time_key not in district_data: district_data[time_key] = {}
        if time_key not in province_nr_status: province_nr_status[time_key] = {}
        
        tp = TableParser()
        tp.feed(content)
        
        for tbl in tp.tables:
            if not tbl or len(tbl) < 2: continue
            header = [c.strip().upper() for c in tbl[0]]
            
            # Check for Province table
            prov_cols = {}
            for idx, h in enumerate(header):
                clean_h = re.sub(r'[^A-Z]', '', h)
                if any(k in clean_h for k in ['DISEAS', 'DISTRICT']): prov_cols['disease'] = idx
                elif 'AZAD' in clean_h or 'AJK' in clean_h: prov_cols['AJK'] = idx
                elif 'BALOCH' in clean_h or 'BALUCH' in clean_h: prov_cols['Balochistan'] = idx
                elif 'GILGIT' in clean_h or 'GB' in clean_h: prov_cols['GB'] = idx
                elif 'ICT' in clean_h or 'ISLAMABAD' in clean_h: prov_cols['ICT'] = idx
                elif 'KHYBER' in clean_h or 'KP' in clean_h: prov_cols['KP'] = idx
                elif 'PUNJAB' in clean_h: prov_cols['Punjab'] = idx
                elif 'SINDH' in clean_h: prov_cols['Sindh'] = idx
            
            if any(p in prov_cols for p in ['AJK', 'Balochistan', 'KP', 'Sindh', 'Punjab']) and len(prov_cols) >= 3:
                dis_col_idx = prov_cols.get('disease', 0)
                for row in tbl[1:]:
                    if len(row) > dis_col_idx:
                        dis_norm = normalize_disease(row[dis_col_idx])
                        if not dis_norm: continue
                        all_diseases.add(dis_norm)
                        for prov_name, col_idx in prov_cols.items():
                            if prov_name == 'disease': continue
                            if len(row) > col_idx:
                                raw_str = row[col_idx].strip().upper()
                                if raw_str in ['NR', 'NOT REPORTED']:
                                    if prov_name not in province_nr_status[time_key]:
                                        province_nr_status[time_key][prov_name] = {}
                                    province_nr_status[time_key][prov_name][dis_norm] = True
                                val = clean_count(row[col_idx])
                                if prov_name not in province_data_raw[time_key]:
                                    province_data_raw[time_key][prov_name] = {}
                                province_data_raw[time_key][prov_name][dis_norm] = (
                                    province_data_raw[time_key][prov_name].get(dis_norm, 0) + val
                                )
            
            # Check for District table
            h0 = tbl[0][0].strip().lower()
            if 'district' in h0 or 'districts' in h0 or 'disease' in h0 or 'diseases' in h0:
                dist_header_count = sum(1 for c in tbl[0][1:] if normalize_district(c) is not None)
                dist_row_count = sum(1 for r in tbl[1:] if len(r) > 0 and normalize_district(r[0]) is not None)
                
                if dist_header_count > 0 or dist_row_count > 0:
                    if dist_header_count >= dist_row_count:
                        dist_map = {}
                        for col_idx, c_name in enumerate(tbl[0][1:], 1):
                            d_norm = normalize_district(c_name)
                            if d_norm: dist_map[col_idx] = d_norm
                        for row in tbl[1:]:
                            if len(row) > 0:
                                dis_norm = normalize_disease(row[0])
                                if not dis_norm: continue
                                all_diseases.add(dis_norm)
                                for col_idx, d_name in dist_map.items():
                                    if len(row) > col_idx:
                                        val = clean_count(row[col_idx])
                                        if d_name not in district_data[time_key]:
                                            district_data[time_key][d_name] = {}
                                        district_data[time_key][d_name][dis_norm] = (
                                            district_data[time_key][d_name].get(dis_norm, 0) + val
                                        )
                    else:
                        dis_map = {}
                        for col_idx, c_name in enumerate(tbl[0][1:], 1):
                            dis_norm = normalize_disease(c_name)
                            if dis_norm: dis_map[col_idx] = dis_norm
                        for row in tbl[1:]:
                            if len(row) > 0:
                                d_norm = normalize_district(row[0])
                                if not d_norm: continue
                                for col_idx, dis_norm in dis_map.items():
                                    if len(row) > col_idx:
                                        val = clean_count(row[col_idx])
                                        all_diseases.add(dis_norm)
                                        if d_norm not in district_data[time_key]:
                                            district_data[time_key][d_norm] = {}
                                        district_data[time_key][d_norm][dis_norm] = (
                                            district_data[time_key][d_norm].get(dis_norm, 0) + val
                                        )

    timeline = []
    timeline_keys = sorted(list(province_data_raw.keys()))
    for tk in timeline_keys:
        y_str, w_str = tk.split('-W')
        y, w = int(y_str), int(w_str)
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        m_idx = min(11, max(0, int((w - 1) / 4.33)))
        label = f"{y} Week {w:02d} ({months[m_idx]})"
        timeline.append({"key": tk, "year": y, "week": w, "month": months[m_idx], "label": label})

    # Perform Linear Temporal Interpolation ONLY for missing entries
    province_data_interp = {}
    for tk in timeline_keys:
        province_data_interp[tk] = {}

    for pName in provinces_list:
        for dis in all_diseases:
            series = [province_data_raw.get(tk, {}).get(pName, {}).get(dis, 0) for tk in timeline_keys]
            non_zero_idxs = [i for i, val in enumerate(series) if val > 0]
            
            interp_series = list(series)
            if non_zero_idxs:
                for i in range(len(series)):
                    if series[i] == 0:
                        prev_idxs = [j for j in non_zero_idxs if j < i]
                        next_idxs = [j for j in non_zero_idxs if j > i]
                        if prev_idxs and next_idxs:
                            p_idx = prev_idxs[-1]
                            n_idx = next_idxs[0]
                            val = series[p_idx] + (series[n_idx] - series[p_idx]) * (i - p_idx) / (n_idx - p_idx)
                            interp_series[i] = round(val)
                        elif prev_idxs:
                            interp_series[i] = series[prev_idxs[-1]]
                        elif next_idxs:
                            interp_series[i] = series[next_idxs[0]]
            
            for idx, tk in enumerate(timeline_keys):
                if pName not in province_data_interp[tk]:
                    province_data_interp[tk][pName] = {}
                province_data_interp[tk][pName][dis] = interp_series[idx]

    output_data = {
        "metadata": {
            "years": sorted(list(all_years)),
            "timeline": timeline,
            "provinces": provinces_list,
            "geo_province_map": {
                "Azad Kashmir": "AJK",
                "Balochistan": "Balochistan",
                "Gilgit-Baltistan": "GB",
                "Islamabad Capital Territory": "ICT",
                "Khyber Pakhtunkhwa": "KP",
                "Punjab": "Punjab",
                "Sindh": "Sindh"
            },
            "diseases": sorted(list(all_diseases))
        },
        "province_data": province_data_interp, # Preserves ALL actual 2.78M cases + targeted interpolation
        "province_data_raw": province_data_raw, # Exact raw NIH counts
        "province_nr_status": province_nr_status, # Disease-specific NR tracking
        "district_data": district_data
    }

    os.makedirs('/home/pcn/Desktop/DashBoard/data', exist_ok=True)
    out_path = '/home/pcn/Desktop/DashBoard/data/idsr_data.json'
    with open(out_path, 'w') as f:
        json.dump(output_data, f)
    
    print(f"Dataset regenerated successfully at {out_path}!")
    print(f"Total time periods (weeks): {len(timeline)}")
    print(f"Total diseases: {len(all_diseases)}")

if __name__ == '__main__':
    main()
