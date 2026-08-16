import os
import sqlite3
import re
import json

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, 'CHIP_DB', 'chip_db.sqlite')

PROVINCES_LIST = ["AJK", "Balochistan", "GB", "ICT", "KP", "Punjab", "Sindh"]
PROV_SET = {p.lower() for p in PROVINCES_LIST}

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
    'ajk': 'Azad Kashmir', 'ict': 'Islamabad Capital Territory',
    'muzaffarabad': 'Azad Kashmir', 'jhelum valley': 'Azad Kashmir', 'jhelum_valley': 'Azad Kashmir',
    'neelum': 'Azad Kashmir', 'poonch': 'Azad Kashmir', 'bagh': 'Azad Kashmir', 'sudhnoti': 'Azad Kashmir',
    'haveli': 'Azad Kashmir', 'kotli': 'Azad Kashmir', 'mirpur': 'Azad Kashmir', 'bhimber': 'Azad Kashmir',
    'aj_and_k': 'Azad Kashmir', 'azad jammu & kashmir': 'Azad Kashmir', 'azad jammu and kashmir': 'Azad Kashmir'
}

# Cache geo districts and district-to-province mappings to avoid loading on every query
GEO_DISTRICTS = {}
DISTRICT_TO_PROV = {}
try:
    with open(os.path.join(BASE_DIR, 'data', 'geo', 'pakistan_districts.geojson')) as f:
        gj = json.load(f)
    GEO_DISTRICTS = {f['properties']['shapeName'].strip().lower(): f['properties']['shapeName'] for f in gj['features']}
    
    # Map province names to standard case-sensitive PROVINCES_LIST values
    pname_map = {
        "azad kashmir": "AJK",
        "balochistan": "Balochistan",
        "gilgit-baltistan": "GB",
        "islamabad capital territory": "ICT",
        "khyber pakhtunkhwa": "KP",
        "kp": "KP",
        "punjab": "Punjab",
        "sindh": "Sindh"
    }
    for f in gj['features']:
        dname = f['properties']['shapeName'].strip().lower()
        pname = f['properties']['provinceName'].strip()
        mapped_pname = pname_map.get(pname.lower(), pname)
        DISTRICT_TO_PROV[dname] = mapped_pname
except Exception as e:
    print("Warning: could not load pakistan_districts.geojson:", e)

def normalize_district(name_str):
    if not name_str: return None
    name = name_str.replace('Ʃ', 'tt').replace('Ɵ', 'ti').replace('ƭ', 't')
    name = re.sub(r'([a-zA-Z])-([a-zA-Z])', r'\1\2', name).strip()
    low = name.lower()
    if low in GEO_DISTRICTS: return GEO_DISTRICTS[low]
    if low in DISTRICT_SYNONYMS: return DISTRICT_SYNONYMS[low]
    return None

def normalize_disease(name_str):
    if not name_str: return None
    t = name_str.lower().strip()
    if any(k in t for k in ['ad ', 'ad(', 'non-cholera', 'non cholera', 'diarrhoea (acute)', 'diarrhoea']): return 'Acute Diarrhea (Non-Cholera)'
    if 'malaria' in t: return 'Malaria'
    if any(k in t for k in ['ili', 'influenza']): return 'Influenza-Like Illness (ILI)'
    if any(k in t for k in ['alri', '5 years', '5years']): return 'ALRI < 5 Years'
    if any(k in t for k in ['tb', 'tuberculosis']): return 'Tuberculosis (TB)'
    if 'dog bite' in t: return 'Dog Bite'
    if any(k in t for k in ['b. diarrhea', 'b.diarrhea', 'bloody', 's. cholera', 'awd', 'bd/dysentery', 'bd / dysentery']): return 'Bloody Diarrhea'
    if any(k in t for k in ['vh ', 'vh(', 'b, c & d', 'b,c & d', 'hepatitis (b']): return 'Viral Hepatitis (B, C & D)'
    if any(k in t for k in ['typhoid', 'enteric']): return 'Typhoid'
    if any(k in t for k in ['sari', 'ari <', 'ari >', 'ari ≤']): return 'Severe Acute Respiratory Infection (SARI)'
    if any(k in t for k in ['avh', 'a&e', 'a & e', 'acute viral hepatitis']): return 'Acute Viral Hepatitis (A&E)'
    if 'measles' in t: return 'Measles'
    if 'rubella' in t: return 'Rubella'
    if 'dengue' in t: return 'Dengue'
    if any(k in t for k in ['chickenpox', 'varicella']): return 'Chickenpox / Varicella'
    if 'brucellosis' in t: return 'Brucellosis'
    if 'cchf' in t: return 'CCHF'
    if any(k in t for k in ['cl', 'leishmaniasis', 'cutaneous leishmaniasis']) or t == 'cl': return 'Cutaneous Leishmaniasis (CL)'
    return None

def clean_count(val_str):
    if not val_str: return 0
    clean = re.sub(r'[^0-9]', '', str(val_str))
    if not clean: return 0
    try:
        return int(clean)
    except:
        return 0

def build_dataset_from_db(source_name="nih"):
    if not os.path.exists(DB_PATH):
        return {"error": "Database not found"}

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Get all tables for the specified source
    prefix = f"tbl_{source_name.lower()}_%"
    tables = [t[0] for t in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ?", (prefix,)).fetchall()]
    
    province_data_raw = {}
    district_data = {}
    province_nr_status = {}
    all_years = set()
    all_diseases = set()

    for tbl in tables:
        # Get column names
        c.execute(f"PRAGMA table_info({tbl})")
        columns = [col[1] for col in c.fetchall()]
        
        # Check if table has year, week_number
        if 'year' not in columns or 'week_number' not in columns:
            continue
            
        # Determine table type (Province vs District)
        prov_cols = {}
        for idx, col in enumerate(columns):
            col_clean = col.lower().replace('_', '')
            if col_clean in ('disease', 'diseases', 'diseasecategory', 'category'):
                prov_cols['disease'] = col
            elif 'ajk' in col_clean or 'azad' in col_clean:
                prov_cols['AJK'] = col
            elif 'baloch' in col_clean or 'baluch' in col_clean:
                prov_cols['Balochistan'] = col
            elif 'gb' in col_clean or 'gilgit' in col_clean:
                prov_cols['GB'] = col
            elif 'ict' in col_clean or 'isl' in col_clean or 'islam' in col_clean:
                prov_cols['ICT'] = col
            elif 'kp' in col_clean or 'khyber' in col_clean:
                prov_cols['KP'] = col
            elif 'punjab' in col_clean:
                prov_cols['Punjab'] = col
            elif 'sindh' in col_clean:
                prov_cols['Sindh'] = col

        is_prov_table = len(prov_cols) >= 3 and 'disease' in prov_cols
        
        is_dist_table = False
        dist_col = None
        for col in columns:
            if col.lower() in ('district', 'districts'):
                is_dist_table = True
                dist_col = col
                break
                
        # Detect row-based disease tables (like WHO alert logs)
        dis_val_col = None
        count_val_col = None
        for col in columns:
            col_lower = col.lower()
            if col_lower in ('disease', 'diseases', 'disease_types_pie_chart_composition', 'disease_early_warning_system_numbers_and_type_of_outbreak_alert'):
                dis_val_col = col
            if col_lower in ('total_alerts', 'cases', 'alerts', 'count', 'value', 'numerical_value', 'no_of_cases', 'number_of_cases'):
                count_val_col = col
        is_row_based_table = dis_val_col is not None and count_val_col is not None

        # Detect disease-by-district tables (columns are districts, rows are diseases)
        disease_col = None
        found_dist_cols = {}
        for col in columns:
            col_lower = col.lower()
            if col_lower in ('disease', 'diseases', 'diseasecategory', 'category', 'disease_name', 'diseases_name'):
                disease_col = col
            else:
                d_norm = normalize_district(col)
                if d_norm:
                    found_dist_cols[col] = d_norm
        is_disease_by_district_table = disease_col is not None and len(found_dist_cols) >= 3

        # Deduce parent province from table name
        inferred_prov = None
        tbl_lower = tbl.lower()
        if 'punjab' in tbl_lower: inferred_prov = 'Punjab'
        elif 'sindh' in tbl_lower: inferred_prov = 'Sindh'
        elif 'baloch' in tbl_lower: inferred_prov = 'Balochistan'
        elif 'kp' in tbl_lower or 'khyber' in tbl_lower: inferred_prov = 'KP'
        elif 'ict' in tbl_lower or 'islamabad' in tbl_lower: inferred_prov = 'ICT'
        elif 'ajk' in tbl_lower or 'azad' in tbl_lower: inferred_prov = 'AJK'
        elif 'gb' in tbl_lower or 'gilgit' in tbl_lower: inferred_prov = 'GB'
        
        # Fallback to Punjab for HRS and DHIS if no province is inferred
        if not inferred_prov:
            if any(k in tbl_lower for k in ['hrs_', 'dhis', 'punjab']):
                inferred_prov = 'Punjab'

        # Detect summary tables (no region column, but columns represent diseases)
        disease_col_map = {}
        for col in columns:
            if col in ('id', 'source_file', 'year', 'week_number', 'month'):
                continue
            dis_norm = normalize_disease(col)
            if dis_norm:
                disease_col_map[col] = dis_norm
        is_summary_table = len(disease_col_map) >= 1 and not is_prov_table and not is_dist_table and not is_row_based_table and not is_disease_by_district_table and not is_disease_by_district_table

        # Query all rows
        rows = c.execute(f"SELECT * FROM {tbl}").fetchall()
        
        for row in rows:
            row_dict = dict(zip(columns, row))
            year = row_dict.get('year')
            week = row_dict.get('week_number')
            if not year:
                continue
            if not week:
                month = row_dict.get('month')
                if month:
                    try:
                        week = int(month) * 4
                    except:
                        week = 1
                else:
                    week = 1
                
            time_key = f"{year}-W{week:02d}"
            all_years.add(year)
            
            if time_key not in province_data_raw: province_data_raw[time_key] = {}
            if time_key not in district_data: district_data[time_key] = {}
            if time_key not in province_nr_status: province_nr_status[time_key] = {}

            if is_disease_by_district_table:
                dis_val = row_dict.get(disease_col)
                dis_norm = normalize_disease(dis_val)
                if dis_norm:
                    all_diseases.add(dis_norm)
                    for col_name, d_norm in found_dist_cols.items():
                        val = clean_count(row_dict.get(col_name))
                        if val > 0:
                            if d_norm not in district_data[time_key]:
                                district_data[time_key][d_norm] = {}
                            district_data[time_key][d_norm][dis_norm] = (
                                district_data[time_key][d_norm].get(dis_norm, 0) + val
                            )
                            pName = inferred_prov or DISTRICT_TO_PROV.get(d_norm.lower())
                            if pName:
                                if pName not in province_data_raw[time_key]:
                                    province_data_raw[time_key][pName] = {}
                                province_data_raw[time_key][pName][dis_norm] = (
                                    province_data_raw[time_key][pName].get(dis_norm, 0) + val
                                )
                                
            elif is_summary_table:
                pName = inferred_prov or 'Punjab'
                for col_name, dis_norm in disease_col_map.items():
                    val = clean_count(row_dict.get(col_name))
                    if val > 0:
                        all_diseases.add(dis_norm)
                        if pName not in province_data_raw[time_key]:
                            province_data_raw[time_key][pName] = {}
                        province_data_raw[time_key][pName][dis_norm] = (
                            province_data_raw[time_key][pName].get(dis_norm, 0) + val
                        )
                                
            elif is_row_based_table:
                dis_val = row_dict.get(dis_val_col)
                dis_norm = normalize_disease(dis_val)
                val = clean_count(row_dict.get(count_val_col))
                if dis_norm and val > 0:
                    all_diseases.add(dis_norm)
                    if dist_col:
                        d_val = row_dict.get(dist_col)
                        d_norm = normalize_district(d_val)
                        if d_norm:
                            pName = inferred_prov or DISTRICT_TO_PROV.get(d_norm.lower())
                            if d_norm not in district_data[time_key]:
                                district_data[time_key][d_norm] = {}
                            district_data[time_key][d_norm][dis_norm] = (
                                district_data[time_key][d_norm].get(dis_norm, 0) + val
                            )
                            if pName:
                                if pName not in province_data_raw[time_key]:
                                    province_data_raw[time_key][pName] = {}
                                province_data_raw[time_key][pName][dis_norm] = (
                                    province_data_raw[time_key][pName].get(dis_norm, 0) + val
                                )
                    else:
                        pName = inferred_prov
                        if pName:
                            if pName not in province_data_raw[time_key]:
                                province_data_raw[time_key][pName] = {}
                            province_data_raw[time_key][pName][dis_norm] = (
                                province_data_raw[time_key][pName].get(dis_norm, 0) + val
                            )
                            
            elif is_prov_table:
                dis_val = row_dict.get(prov_cols['disease'])
                dis_norm = normalize_disease(dis_val)
                if dis_norm:
                    all_diseases.add(dis_norm)
                    for prov_name, col_name in prov_cols.items():
                        if prov_name == 'disease':
                            continue
                        val_str = str(row_dict.get(col_name, '')).strip().upper()
                        if val_str in ['NR', 'NOT REPORTED']:
                            if prov_name not in province_nr_status[time_key]:
                                province_nr_status[time_key][prov_name] = {}
                            province_nr_status[time_key][prov_name][dis_norm] = True
                        val = clean_count(val_str)
                        if prov_name not in province_data_raw[time_key]:
                            province_data_raw[time_key][prov_name] = {}
                        province_data_raw[time_key][prov_name][dis_norm] = (
                            province_data_raw[time_key][prov_name].get(dis_norm, 0) + val
                        )
                        
            elif is_dist_table:
                d_val = row_dict.get(dist_col)
                d_norm = normalize_district(d_val)
                if d_norm:
                    pName = inferred_prov or DISTRICT_TO_PROV.get(d_norm.lower())
                    for col in columns:
                        if col in ('id', 'source_file', 'year', 'week_number', 'month', dist_col):
                            continue
                        dis_norm = normalize_disease(col)
                        if dis_norm:
                            all_diseases.add(dis_norm)
                            val = clean_count(row_dict.get(col))
                            if d_norm not in district_data[time_key]:
                                district_data[time_key][d_norm] = {}
                            district_data[time_key][d_norm][dis_norm] = (
                                district_data[time_key][d_norm].get(dis_norm, 0) + val
                            )
                            
                            # Sum up cases for the province aggregates
                            if pName:
                                if pName not in province_data_raw[time_key]:
                                    province_data_raw[time_key][pName] = {}
                                province_data_raw[time_key][pName][dis_norm] = (
                                    province_data_raw[time_key][pName].get(dis_norm, 0) + val
                                )

    conn.close()

    # Form timeline list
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

    for pName in PROVINCES_LIST:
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
            "provinces": PROVINCES_LIST,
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
        "province_data": province_data_interp,
        "province_data_raw": province_data_raw,
        "province_nr_status": province_nr_status,
        "district_data": district_data
    }
    
    return output_data
