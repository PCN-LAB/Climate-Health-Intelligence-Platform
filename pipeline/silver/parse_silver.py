#!/usr/bin/env python3
import os
import re
import json
import psycopg2
from psycopg2 import sql

# Database Connection Parameters
DB_PARAMS = {
    "host": os.environ.get("CHIP_DB_HOST", "localhost"),
    "port": os.environ.get("CHIP_DB_PORT", 5432),
    "database": os.environ.get("CHIP_DB_NAME", "chip_db"),
    "user": os.environ.get("CHIP_DB_USER", "admin"),
    "password": os.environ.get("CHIP_DB_PASSWORD", "12345")
}

# Directories
BASE_DIR = os.environ.get("CHIP_BASE", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
BRONZE_DIR = os.path.join(BASE_DIR, "bronze")

# Mapping of month names to numbers
MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12
}

# Reserved metadata columns that data headers must not conflict with
METADATA_COLS = {"id", "source_file", "year", "week_number", "month"}

def clean_sql_identifier(name):
    """Standardizes column/table names into valid PostgreSQL identifiers, avoiding reserved metadata conflicts."""
    if not name:
        return "unnamed_column"
    # Convert to lowercase and strip whitespace
    name = name.strip().lower()
    
    # Translate math symbols to readable words to avoid dropping meaningful symbols like < and >
    name = name.replace("<=", "_lte_").replace(">=", "_gte_")
    name = name.replace("<", "_lt_").replace(">", "_gt_")
    name = name.replace("%", "_pct_").replace("&", "_and_").replace("+", "_plus_")
    
    # Replace non-alphanumeric chars with underscores
    name = re.sub(r'[^a-z0-9_]', '_', name)
    # Remove duplicate underscores
    name = re.sub(r'_+', '_', name)
    # Strip leading/trailing underscores
    name = name.strip('_')
    # Prepend 'col_' if it starts with a digit
    if name and name[0].isdigit():
        name = "col_" + name
    # Avoid conflict with metadata columns
    if name in METADATA_COLS:
        name = "raw_" + name
    return name or "unnamed_column"

def deduplicate_columns(columns):
    """Appends unique suffix to duplicate column names to satisfy PostgreSQL constraints."""
    seen = {}
    dedup_cols = []
    for col in columns:
        if col in seen:
            seen[col] += 1
            dedup_cols.append(f"{col}_{seen[col]}")
        else:
            seen[col] = 0
            dedup_cols.append(col)
    return dedup_cols

def extract_temporal_metadata(file_name, file_content):
    """Extracts year, week_number, month, and temporal_grain from file name and content."""
    year = None
    week_number = None
    month = None
    grain = "UNKNOWN"

    file_name_lower = file_name.lower()
    
    # 1. Check for WHO format: 01-0801-2014.md (Week-Date-Year)
    who_match = re.match(r'^(\d{2})-\d{4}-(\d{4})\.md$', file_name_lower)
    if who_match:
        week_number = int(who_match.group(1))
        year = int(who_match.group(2))
        grain = "WEEK"
        return year, week_number, month, grain

    # 2. Check for NIH format: Week-01-2025.md or Weekly Report-01-2024.md or IDSR-Weekly-Report-2-2022.md
    nih_match = re.search(r'(?:week|report)[-_](\d{1,2})[-_](\d{4})', file_name_lower)
    if nih_match:
        week_number = int(nih_match.group(1))
        year = int(nih_match.group(2))
        grain = "WEEK"
        return year, week_number, month, grain

    # 3. Check for monthly reports: july_2020.md
    for m_name, m_num in MONTH_MAP.items():
        if m_name in file_name_lower:
            month = m_num
            grain = "MONTH"
            # Find year
            year_match = re.search(r'(\d{4})', file_name_lower)
            if year_match:
                year = int(year_match.group(1))
            break

    # 4. Check for annual reports: Annual_Report_2018.md
    if "annual" in file_name_lower:
        grain = "YEAR"
        year_match = re.search(r'(\d{4})', file_name_lower)
        if year_match:
            year = int(year_match.group(1))
        return year, week_number, month, grain

    # 5. Check for weekly report without year in filename: Week_1.md
    week_match = re.search(r'week[s]?[-_](\d{1,2})', file_name_lower)
    if week_match:
        week_number = int(week_match.group(1))
        grain = "WEEK"

    # Fallback: scan content for Year
    if not year:
        # Search for first 4-digit number between 2010 and 2030 in content
        year_match = re.search(r'\b(20\d{2})\b', file_content)
        if year_match:
            year = int(year_match.group(1))

    return year, week_number, month, grain

def is_line_noise(line):
    """Determines if a markdown line is page break / PDF conversion noise."""
    line = line.strip()
    if not line:
        return True
    if line == "---":
        return True
    # Page numbers: "4 | Page", "Page 4", "pg. 4", standalone digit
    if re.match(r'^\d+\s*\|\s*page$', line, re.I) or re.match(r'^page\s*\|\s*\d+$', line, re.I):
        return True
    if re.match(r'^pg\.\s*\d+$', line, re.I) or re.match(r'^\d+$', line):
        return True
    # Logos and repeated headers
    noise_phrases = [
        "health security agency logo", "usaid logo", "organization logo", "unicef",
        "idsr weekly", "bulletin", "dhis2 weekly bulletin", "directorate general",
        "cooper road", "cooper-road", "hmis.pb@yahoo.com", "photograph of",
        "ministry of national health services", "national institute of health",
        "disease early warning system", "weekly epidemiological bulletin",
        "pakistan logo", "globe illustration"
    ]
    for phrase in noise_phrases:
        if phrase in line.lower():
            return True
    return False

def parse_html_table(table_html):
    """Parses HTML table structure into headers and list of rows."""
    headers = []
    rows = []
    
    # Simple regex parsing for rows and cells to handle potentially malformed HTML
    row_blocks = re.findall(r'<tr[^>]*>(.*?)</tr>', table_html, re.DOTALL | re.IGNORECASE)
    
    for row_block in row_blocks:
        # Check for headers in this row
        th_cells = re.findall(r'<th[^>]*>(.*?)</th>', row_block, re.DOTALL | re.IGNORECASE)
        td_cells = re.findall(r'<td[^>]*>(.*?)</td>', row_block, re.DOTALL | re.IGNORECASE)
        
        # Clean function to strip HTML tags inside cell
        def clean_cell(cell_content):
            cell_text = re.sub(r'<[^>]+>', ' ', cell_content) # strip html tags
            cell_text = cell_text.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
            cell_text = cell_text.strip()
            # Convert N/A, NR, -, empty string to None (SQL NULL)
            if cell_text.upper() in ["NR", "N/A", "-", "", "COL-1"]:
                return None
            return cell_text

        if th_cells:
            row_headers = [clean_cell(cell) for cell in th_cells]
            # Replace None in headers with temporary names
            row_headers = [h if h is not None else f"col_{i}" for i, h in enumerate(row_headers)]
            # If we don't have headers yet, take these
            if not headers:
                headers = row_headers
        elif td_cells:
            row_data = [clean_cell(cell) for cell in td_cells]
            rows.append(row_data)
            
    # Fallback: if no <th> was found, the first row of <td> might be headers (if not all cells are numbers)
    if not headers and rows:
        first_row = rows[0]
        # Check if first row looks like text headers rather than numeric data
        has_text_headers = False
        for cell in first_row:
            if cell and not re.match(r'^-?\d+(?:[.,]\d+)?%?$', cell):
                has_text_headers = True
                break
        if has_text_headers:
            headers = [h if h is not None else f"col_{i}" for i, h in enumerate(first_row)]
            rows = rows[1:]
        else:
            headers = [f"col_{i}" for i in range(len(first_row))]
            
    return headers, rows

def parse_markdown_file(filepath):
    """Parses markdown file block-by-block, extracting and stitching split tables."""
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    # Split content into lines
    lines = content.splitlines()
    
    parsed_tables = []
    current_heading = "unknown_section"
    
    # We find all table blocks and record their positions
    table_matches = list(re.finditer(r'<table[^>]*>.*?</table>', content, re.DOTALL | re.IGNORECASE))
    
    for idx, match in enumerate(table_matches):
        table_html = match.group(0)
        table_start_char = match.start()
        
        # 1. Determine preceding heading
        # Look backwards from the start of the table for heading lines (# Heading)
        preceding_text = content[:table_start_char]
        heading_matches = list(re.finditer(r'^\s*(#+)\s*(.*?)\s*$', preceding_text, re.MULTILINE))
        if heading_matches:
            current_heading = heading_matches[-1].group(2).strip()
            
        # 2. Parse the table html
        headers, rows = parse_html_table(table_html)
        if not rows:
            continue # Skip empty tables
            
        # 3. Check for stitching with the previous table
        stitched = False
        if parsed_tables:
            prev_table = parsed_tables[-1]
            prev_table_end_char = table_matches[idx-1].end()
            
            # Extract gap text between Table A end and Table B start
            gap_text = content[prev_table_end_char:table_start_char]
            gap_lines = gap_text.splitlines()
            
            # Check if gap contains only noise
            is_gap_noise = True
            for g_line in gap_lines:
                if not is_line_noise(g_line):
                    is_gap_noise = False
                    break
                    
            # Check column counts match
            columns_match = False
            if len(rows[0]) == len(prev_table["rows"][0]):
                # If current has headers, they must match prev headers (or current has no headers)
                if not headers or headers == prev_table["headers"]:
                    columns_match = True
                    
            if is_gap_noise and columns_match:
                # Merge current rows into previous table!
                prev_table["rows"].extend(rows)
                stitched = True
                print(f"  [STITCHED] Spanning table in {os.path.basename(filepath)} merged under section '{prev_table['preceding_heading']}'")
                
        if not stitched:
            parsed_tables.append({
                "headers": headers,
                "rows": rows,
                "preceding_heading": current_heading
            })
            
    return parsed_tables, content

def unpivot_monthly_table(headers, rows):
    """Detects if columns represent months, and unpivots them into 1NF rows."""
    if not headers or len(headers) < 3:
        return headers, rows, False
        
    # Standardize headers to check for months
    std_headers = [h.lower() for h in headers]
    
    # Identify month columns
    month_indices = []
    dimension_indices = []
    
    for idx, h in enumerate(std_headers):
        if h in MONTH_MAP:
            month_indices.append(idx)
        else:
            dimension_indices.append(idx)
            
    # Rule: if table contains 3 or more month columns, we unpivot it
    if len(month_indices) >= 3:
        new_headers = [headers[idx] for idx in dimension_indices] + ["month_name", "month_index", "value"]
        new_rows = []
        
        for row in rows:
            # Dimension cell values
            dim_values = [row[idx] if idx < len(row) else None for idx in dimension_indices]
            
            for m_idx in month_indices:
                if m_idx < len(row):
                    val = row[m_idx]
                    month_name = headers[m_idx]
                    month_num = MONTH_MAP[month_name.lower()]
                    
                    new_rows.append(dim_values + [month_name, month_num, val])
                    
        return new_headers, new_rows, True
        
    return headers, rows, False

def write_table_to_postgres(conn, table_name, headers, rows, source_file, year, week, month):
    """Dynamically creates a PostgreSQL table and inserts parsed rows."""
    cursor = conn.cursor()
    
    # 1. Clean columns
    clean_columns = [clean_sql_identifier(h) for h in headers]
    
    # 2. Deduplicate columns
    clean_columns = deduplicate_columns(clean_columns)
    
    # 3. Build CREATE TABLE statement
    # Standard metadata columns + dynamic data columns (all as TEXT for raw ingest)
    create_cols = [
        "id SERIAL PRIMARY KEY",
        "source_file VARCHAR(255)",
        "year INTEGER",
        "week_number INTEGER",
        "month INTEGER"
    ]
    for col in clean_columns:
        create_cols.append(f"{col} TEXT")
        
    create_query = f"CREATE TABLE IF NOT EXISTS {table_name} ({', '.join(create_cols)});"
    cursor.execute(create_query)
    
    # 4. Insert rows
    insert_cols = ["source_file", "year", "week_number", "month"] + clean_columns
    placeholders = ["%s"] * len(insert_cols)
    insert_query = f"INSERT INTO {table_name} ({', '.join(insert_cols)}) VALUES ({', '.join(placeholders)});"
    
    insert_count = 0
    for row in rows:
        # Pad row if columns don't match row cell count
        row_padded = list(row) + [None] * (len(headers) - len(row))
        row_padded = row_padded[:len(headers)]
        
        insert_data = [source_file, year, week, month] + row_padded
        cursor.execute(insert_query, insert_data)
        insert_count += 1
        
    conn.commit()
    return insert_count

def process_silver_layer(target_source=None):
    """Scans Bronze layer and builds PostgreSQL Silver layer database."""
    print("Connecting to PostgreSQL...")
    try:
        conn = psycopg2.connect(**DB_PARAMS)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS table_registry (
                signature TEXT PRIMARY KEY,
                table_name TEXT UNIQUE NOT NULL,
                columns_json TEXT NOT NULL
            );
        """)
        conn.commit()
    except Exception as e:
        print(f"[FATAL] Failed to connect to PostgreSQL: {e}")
        return

    # Scan directories
    if target_source:
        sources = [target_source.lower()]
    else:
        sources = ["dhis", "nih", "who", "pitb", "ajk", "kpk", "punjab_health_week"]
    
    total_files_processed = 0
    total_tables_extracted = 0
    total_rows_inserted = 0
    
    for source in sources:
        md_dir = os.path.join(BRONZE_DIR, source, "md")
        if not os.path.exists(md_dir):
            print(f"[WARNING] Directory does not exist: {md_dir}")
            continue
            
        print(f"\nProcessing source: {source.upper()}")
        for file_name in os.listdir(md_dir):
            if not file_name.endswith(".md"):
                continue
                
            file_path = os.path.join(md_dir, file_name)
            
            try:
                # Parse markdown and stitch tables
                parsed_tables, file_content = parse_markdown_file(file_path)
                if not parsed_tables:
                    continue
                    
                # Extract temporal metadata
                year, week, month, grain = extract_temporal_metadata(file_name, file_content)
                
                print(f"  File: {file_name} -> Year: {year}, Week: {week}, Month: {month} ({grain})")
                
                for tbl_idx, tbl in enumerate(parsed_tables):
                    headers = tbl["headers"]
                    rows = tbl["rows"]
                    raw_heading = tbl["preceding_heading"]
                    
                    # Try to unpivot months first
                    headers, rows, unpivoted = unpivot_monthly_table(headers, rows)
                    if unpivoted:
                        print(f"    [UNPIVOTED] Monthly columns unpivoted for table under '{raw_heading}'")
                        
                    # Generate a column signature (sorted header keys) to group identical tables
                    clean_headers = [clean_sql_identifier(h) for h in headers]
                    clean_headers = deduplicate_columns(clean_headers)
                    signature = ",".join(sorted(clean_headers))
                    
                    # Resolve signature to table name
                    cursor = conn.cursor()
                    cursor.execute("SELECT table_name FROM table_registry WHERE signature = %s", (signature,))
                    row_reg = cursor.fetchone()
                    if row_reg:
                        table_name = row_reg[0]
                    else:
                        # Create descriptive SQL name
                        clean_heading = clean_sql_identifier(raw_heading)
                        if not clean_heading or clean_heading == "unknown_section":
                            clean_heading = "table_" + clean_sql_identifier(headers[0])
                        base_name = f"tbl_{source}_{clean_heading}"[:55]
                        
                        final_name = base_name
                        suffix = 1
                        while True:
                            cursor.execute("SELECT signature FROM table_registry WHERE table_name = %s", (final_name,))
                            if not cursor.fetchone():
                                break
                            final_name = f"{base_name}_{suffix}"
                            suffix += 1
                            
                        # Save mapping
                        cursor.execute(
                            "INSERT INTO table_registry (signature, table_name, columns_json) VALUES (%s, %s, %s)",
                            (signature, final_name, json.dumps(headers))
                        )
                        conn.commit()
                        table_name = final_name
                        
                    # Write rows to Postgres
                    rows_written = write_table_to_postgres(conn, table_name, headers, rows, file_name, year, week, month)
                    total_tables_extracted += 1
                    total_rows_inserted += rows_written
                    
                total_files_processed += 1
                
            except Exception as e:
                # ROLLBACK transaction so that subsequent files are not blocked by the aborted transaction state
                conn.rollback()
                print(f"[ERROR] Failed to process file {file_name}: {e}")
                
    conn.close()
    
    print(f"\n--- Silver Layer Ingestion Summary ---")
    print(f"Total markdown files processed: {total_files_processed}")
    print(f"Total logical tables extracted: {total_tables_extracted}")
    print(f"Total database rows inserted: {total_rows_inserted}")

if __name__ == "__main__":
    import sys
    target = None
    if len(sys.argv) > 1:
        arg = sys.argv[1].replace("--source=", "").replace("--source", "")
        if not arg and len(sys.argv) > 2:
            arg = sys.argv[2]
        target = arg
    process_silver_layer(target_source=target)
