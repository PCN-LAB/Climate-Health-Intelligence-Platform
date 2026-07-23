import sqlite3
import re
import json

DB_PATH = 'CHIP_DB/chip_db.sqlite'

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
    'ajk': 'Azad Kashmir', 'ict': 'Islamabad Capital Territory'
}

with open('data/geo/pakistan_districts.geojson') as f:
    gj = json.load(f)
GEO_DISTRICTS = {f['properties']['shapeName'].strip().lower(): f['properties']['shapeName'] for f in gj['features']}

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

def clean_count(val_str):
    if not val_str: return 0
    clean = re.sub(r'[^0-9]', '', str(val_str))
    if not clean: return 0
    try:
        return int(clean)
    except:
        return 0

def extract_from_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Get all tbl_nih_ tables
    tables = [t[0] for t in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'tbl_nih_%'").fetchall()]
    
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
        # Province table has columns matching province list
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
        
        # District table has a column representing districts
        is_dist_table = False
        dist_col = None
        for col in columns:
            if col.lower() in ('district', 'districts'):
                is_dist_table = True
                dist_col = col
                break
                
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

        # Query all rows
        rows = c.execute(f"SELECT * FROM {tbl}").fetchall()
        
        for row in rows:
            # Map row to dictionary
            row_dict = dict(zip(columns, row))
            year = row_dict.get('year')
            week = row_dict.get('week_number')
            if not year or not week:
                continue
                
            time_key = f"{year}-W{week:02d}"
            all_years.add(year)
            
            if time_key not in province_data_raw: province_data_raw[time_key] = {}
            if time_key not in district_data: district_data[time_key] = {}
            if time_key not in province_nr_status: province_nr_status[time_key] = {}

            if is_prov_table:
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
                        
            elif is_dist_table and inferred_prov:
                d_val = row_dict.get(dist_col)
                d_norm = normalize_district(d_val)
                if d_norm:
                    # District tables have diseases as columns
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

    print("Extracted timeline periods count:", len(province_data_raw))
    print("Extracted diseases:", len(all_diseases))
    conn.close()

if __name__ == '__main__':
    extract_from_db()
