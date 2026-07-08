#!/usr/bin/env python3
import os
import shutil
import hashlib
import sqlite3

# Define base paths
BASE_DIR = "/home/ibtasaam/PCN/Data cleaning/CHIP"
INPUT_DIR = os.path.join(BASE_DIR, "input")
BRONZE_DIR = os.path.join(BASE_DIR, "bronze")
DB_PATH = os.path.join(BRONZE_DIR, "metadata.db")

def calculate_sha256(filepath):
    """Calculate SHA-256 checksum of a file to prevent duplicates."""
    sha256_hash = hashlib.sha256()
    with open(filepath, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()

def init_database():
    """Initializes the SQLite audit database."""
    os.makedirs(BRONZE_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ingestion_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_name TEXT NOT NULL,
            filename TEXT NOT NULL,
            source_path TEXT NOT NULL,
            bronze_path TEXT NOT NULL,
            file_hash TEXT UNIQUE NOT NULL,
            file_size_bytes INTEGER NOT NULL,
            ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

def is_already_ingested(file_hash):
    """Checks if a file with the given checksum is already in the database."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM ingestion_log WHERE file_hash = ?", (file_hash,))
    row = cursor.fetchone()
    conn.close()
    return row is not None

def log_ingestion(source_name, filename, source_path, bronze_path, file_hash, file_size):
    """Logs the ingestion details into the SQLite database."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO ingestion_log (source_name, filename, source_path, bronze_path, file_hash, file_size_bytes)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (source_name, filename, source_path, bronze_path, file_hash, file_size))
    conn.commit()
    conn.close()

def ingest_files():
    """Scans raw source directories inside the input folder and relays new files to the Bronze layer."""
    init_database()
    
    # Check if input directory exists, if not create template structure
    if not os.path.exists(INPUT_DIR):
        os.makedirs(INPUT_DIR, exist_ok=True)
        # Create templates for DHIS, NIH, WHO to guide the user
        for default_source in ["DHIS", "NIH", "WHO"]:
            os.makedirs(os.path.join(INPUT_DIR, default_source, "MD"), exist_ok=True)
            os.makedirs(os.path.join(INPUT_DIR, default_source, "TXT"), exist_ok=True)
        print(f"[INFO] Created landing input folder structure at: {INPUT_DIR}")
        print("[INFO] Please place your source folders (with MD and TXT subfolders) there and run ingest.py again.")
        return

    total_scanned = 0
    total_ingested = 0
    total_skipped = 0
    
    # Read subdirectories under input/ dynamically as sources
    sources = [d for d in os.listdir(INPUT_DIR) if os.path.isdir(os.path.join(INPUT_DIR, d))]
    
    if not sources:
        print(f"[WARNING] No source directories found in {INPUT_DIR}.")
        return

    for source_name in sources:
        source_path = os.path.join(INPUT_DIR, source_name)
        source_name_upper = source_name.upper()
            
        # Traverse both subdirectories (MD and TXT)
        for sub_dir in ["MD", "TXT"]:
            full_sub_dir = os.path.join(source_path, sub_dir)
            if not os.path.exists(full_sub_dir) or not os.path.isdir(full_sub_dir):
                continue
                
            # Create matching destination directory under bronze
            dest_dir = os.path.join(BRONZE_DIR, source_name.lower(), sub_dir.lower())
            os.makedirs(dest_dir, exist_ok=True)
            
            for file_name in os.listdir(full_sub_dir):
                if file_name.startswith('.'):
                    continue  # Ignore hidden files
                    
                src_file_path = os.path.join(full_sub_dir, file_name)
                if not os.path.isfile(src_file_path):
                    continue
                    
                total_scanned += 1
                try:
                    file_hash = calculate_sha256(src_file_path)
                    file_size = os.path.getsize(src_file_path)
                    
                    if is_already_ingested(file_hash):
                        total_skipped += 1
                        continue
                    
                    # Define target path
                    dest_file_path = os.path.join(dest_dir, file_name)
                    
                    # Copy file to Bronze Layer
                    shutil.copy2(src_file_path, dest_file_path)
                    
                    # Enforce POSIX read-only permissions (read-only for all: 0o444)
                    os.chmod(dest_file_path, 0o444)
                    
                    # Log to database
                    log_ingestion(source_name_upper, file_name, src_file_path, dest_file_path, file_hash, file_size)
                    total_ingested += 1
                    print(f"[INGESTED] {source_name_upper}/{sub_dir}/{file_name} -> {dest_file_path}")
                    
                except Exception as e:
                    print(f"[ERROR] Failed to ingest {src_file_path}: {e}")
                    
    print(f"\n--- Ingestion Summary ---")
    print(f"Total files scanned: {total_scanned}")
    print(f"Total new files ingested: {total_ingested}")
    print(f"Total skipped (already ingested): {total_skipped}")

if __name__ == "__main__":
    ingest_files()
