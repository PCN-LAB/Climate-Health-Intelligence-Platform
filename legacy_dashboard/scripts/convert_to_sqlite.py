#!/usr/bin/env python3
import os
import re
import sqlite3

BASE_DIR = "/home/pcn/Desktop/DashBoard"
SQL_DUMP_PATH = os.path.join(BASE_DIR, "CHIP_DB", "chip_db_dump.sql")
SQLITE_DB_PATH = os.path.join(BASE_DIR, "CHIP_DB", "chip_db.sqlite")

def convert():
    print(f"Reading SQL dump from {SQL_DUMP_PATH}...")
    if not os.path.exists(SQL_DUMP_PATH):
        print("Error: SQL dump not found!")
        return

    # Delete existing SQLite DB
    if os.path.exists(SQLITE_DB_PATH):
        os.remove(SQLITE_DB_PATH)

    conn = sqlite3.connect(SQLITE_DB_PATH)
    conn.isolation_level = None
    cursor = conn.cursor()
    cursor.execute("PRAGMA synchronous = OFF;")
    cursor.execute("PRAGMA journal_mode = MEMORY;")
    cursor.execute("BEGIN;")

    with open(SQL_DUMP_PATH, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()

    print(f"Parsing {len(lines)} lines of SQL dump...")
    
    in_create_table = False
    create_table_sql = []
    current_table = None

    in_copy = False
    copy_table = None
    copy_columns = []
    copy_rows = []

    # Regex patterns
    create_table_start = re.compile(r"^CREATE TABLE public\.(\w+)\s*\($")
    copy_start = re.compile(r"^COPY public\.(\w+)\s*\((.*?)\)\s*FROM stdin;$")

    for line_idx, line in enumerate(lines):
        striped = line.strip()

        # Handle COPY FROM stdin blocks
        if in_copy:
            if striped == "\\.":
                # Execute insert for accumulated rows
                if copy_rows:
                    cols_str = ", ".join(copy_columns)
                    placeholders = ", ".join(["?"] * len(copy_columns))
                    insert_query = f"INSERT INTO {copy_table} ({cols_str}) VALUES ({placeholders})"
                    
                    try:
                        cursor.executemany(insert_query, copy_rows)
                    except Exception as e:
                        print(f"Error inserting into {copy_table}: {e}")
                
                in_copy = False
                copy_table = None
                copy_columns = []
                copy_rows = []
            else:
                # Raw row data separated by tabs
                row_values = []
                for val in line.rstrip("\n").split("\t"):
                    if val == "\\N":
                        row_values.append(None)
                    else:
                        row_values.append(val)
                # Ensure correct column count match
                if len(row_values) == len(copy_columns):
                    copy_rows.append(row_values)
                else:
                    # Pad or truncate row values
                    row_values = (row_values + [None] * len(copy_columns))[:len(copy_columns)]
                    copy_rows.append(row_values)
            continue

        # Handle CREATE TABLE blocks
        if in_create_table:
            create_table_sql.append(line)
            if striped.endswith(");"):
                full_sql = "".join(create_table_sql)
                # Convert Postgres specific types to SQLite friendly types
                full_sql = full_sql.replace("public.", "")
                full_sql = re.sub(r"character varying\(\d+\)", "TEXT", full_sql)
                full_sql = full_sql.replace(" integer", " INTEGER")
                full_sql = full_sql.replace(" text", " TEXT")
                full_sql = full_sql.replace(" serial", " INTEGER")
                # Remove serial primary key postgres specifics if any
                try:
                    cursor.execute(full_sql)
                except Exception as e:
                    print(f"Error creating table {current_table}: {e}")
                in_create_table = False
                create_table_sql = []
                current_table = None
            continue

        # Detect CREATE TABLE start
        m_create = create_table_start.match(striped)
        if m_create:
            in_create_table = True
            current_table = m_create.group(1)
            create_table_sql = [f"CREATE TABLE {current_table} (\n"]
            continue

        # Detect COPY start
        m_copy = copy_start.match(striped)
        if m_copy:
            in_copy = True
            copy_table = m_copy.group(1)
            copy_columns = [col.strip() for col in m_copy.group(2).split(",")]
            copy_rows = []
            continue

    cursor.execute("COMMIT;")
    conn.close()
    print("Conversion completed successfully!")
    print(f"SQLite DB created at: {SQLITE_DB_PATH}")

if __name__ == "__main__":
    convert()
