#!/usr/bin/env python3
import os
import re
import sys
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BRONZE_NIH_DIR = os.path.join(BASE_DIR, "bronze", "nih")
DB_PATH = os.path.join(BASE_DIR, "bronze", "metadata.db")
SQL_DUMP = os.path.join(BASE_DIR, "chip_db_dump.sql")

def get_nih_bronze_files():
    files = {"md": [], "txt": []}
    for sub in ["md", "txt"]:
        subpath = os.path.join(BRONZE_NIH_DIR, sub)
        if os.path.exists(subpath):
            files[sub] = sorted(os.listdir(subpath))
    return files

def get_sqlite_nih_logs():
    if not os.path.exists(DB_PATH):
        return []
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT filename, file_hash, file_size_bytes, ingested_at FROM ingestion_log WHERE source_name = 'NIH'")
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_postgres_nih_tables():
    if not os.path.exists(SQL_DUMP):
        return []
    with open(SQL_DUMP, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    tables = re.findall(r'CREATE TABLE public\.(tbl_nih_\w+)', content)
    return sorted(list(set(tables)))

def print_summary():
    files = get_nih_bronze_files()
    logs = get_sqlite_nih_logs()
    tables = get_postgres_nih_tables()
    
    print("=" * 60)
    print("🏥 CHIP DB - NIH DATA FILTER SUMMARY")
    print("=" * 60)
    print(f"📁 Bronze Layer Raw MD Files:  {len(files['md'])}")
    print(f"📁 Bronze Layer Raw TXT Files: {len(files['txt'])}")
    print(f"📊 SQLite Ingestion Records:   {len(logs)}")
    print(f"🗄️ PostgreSQL NIH Tables:      {len(tables)}")
    print("=" * 60)
    print("\nSample PostgreSQL NIH Tables (showing 10 of", len(tables), "):")
    for t in tables[:10]:
        print(f"  • {t}")
    print("\nSQL Query to select all NIH tables:")
    print("  SELECT table_name FROM information_schema.tables WHERE table_name LIKE 'tbl_nih_%';")

if __name__ == "__main__":
    print_summary()
