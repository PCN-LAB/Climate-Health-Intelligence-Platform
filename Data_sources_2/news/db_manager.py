import sqlite3
import os
import pandas as pd
import time
from datetime import datetime
from config import DB_FILE, SCRAPE_FOLDER

CSV_COLUMNS = [
    "Video ID",
    "Channel",
    "Title",
    "Upload Date",
    "Original Transcript",
    "English Translation",
    "Urdu Translation"
]

def get_db_connection():
    conn = sqlite3.connect(DB_FILE, timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL")  # Enable Write-Ahead Logging for parallel monitoring & scraping
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS headlines (
            video_id TEXT PRIMARY KEY,
            channel TEXT,
            title TEXT,
            upload_date TEXT,
            original_transcript TEXT,
            english_translation TEXT,
            urdu_translation TEXT,
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    # Ensure all columns exist if database was created by an older script version
    for col_def in [
        ("channel", "TEXT"),
        ("upload_date", "TEXT"),
        ("original_transcript", "TEXT"),
        ("english_translation", "TEXT"),
        ("urdu_translation", "TEXT"),
        ("scraped_at", "TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
    ]:
        try:
            cursor.execute(f"ALTER TABLE headlines ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass # Column already exists
            
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS pending_videos (
            video_id TEXT PRIMARY KEY,
            channel TEXT,
            title TEXT,
            upload_date TEXT,
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            next_check_time REAL,
            check_count INTEGER DEFAULT 1
        )
    ''')
    for col_def in [
        ("channel", "TEXT"),
        ("upload_date", "TEXT"),
        ("added_at", "TIMESTAMP DEFAULT CURRENT_TIMESTAMP"),
        ("check_count", "INTEGER DEFAULT 1")
    ]:
        try:
            cursor.execute(f"ALTER TABLE pending_videos ADD COLUMN {col_def[0]} {col_def[1]}")
        except Exception:
            pass

    conn.commit()
    conn.close()

def video_exists(video_id: str) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT 1 FROM headlines WHERE video_id = ?', (video_id,))
    exists = cursor.fetchone() is not None
    conn.close()
    return exists

def is_pending(video_id: str) -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT 1 FROM pending_videos WHERE video_id = ?', (video_id,))
    exists = cursor.fetchone() is not None
    conn.close()
    return exists

def is_processed(video_id: str) -> bool:
    """Check if video is either already fully scraped or currently queued as pending."""
    return video_exists(video_id) or is_pending(video_id)

def get_all_processed_ids() -> set:
    """Returns an in-memory set of all processed and pending video IDs for instant O(1) skipping without DB overhead."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT video_id FROM headlines')
    h_ids = {row[0] for row in cursor.fetchall()}
    cursor.execute('SELECT video_id FROM pending_videos')
    p_ids = {row[0] for row in cursor.fetchall()}
    conn.close()
    return h_ids | p_ids

import re
import csv

def clean_single_line(text: str) -> str:
    if not text or text == "nan":
        return ""
    # Convert double quotes to single quotes and remove backslashes to prevent CSV parser column-splitting in Excel
    s = str(text).replace('"', "'").replace('\\', ' ')
    # Strip all carriage returns, newlines, tabs, and normalize consecutive spaces into one clean space
    return re.sub(r'[\r\n\t\v]+', ' ', s).strip()

def save_to_db_and_csv(video_id: str, channel: str, title: str, upload_date: str, original_transcript: str, english_translation: str, urdu_translation: str = ""):
    # Ensure all text fields are strictly single-line and quote-safe to prevent column/row overflow in Excel/CSV viewers
    title = clean_single_line(title)
    original_transcript = clean_single_line(original_transcript)
    english_translation = clean_single_line(english_translation)
    urdu_translation = clean_single_line(urdu_translation)

    # 1. Save to SQLite DB
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT OR REPLACE INTO headlines (
                video_id, channel, title, upload_date, original_transcript, english_translation, urdu_translation
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (video_id, channel, title, upload_date, original_transcript, english_translation, urdu_translation))
        cursor.execute('DELETE FROM pending_videos WHERE video_id = ?', (video_id,))
        conn.commit()
    finally:
        conn.close()

    # 2. Save to separate per-channel CSV
    csv_file = os.path.join(SCRAPE_FOLDER, f"{channel}.csv")
    file_exists = os.path.exists(csv_file)
    
    new_row = pd.DataFrame([{
        "Video ID": video_id,
        "Channel": channel,
        "Title": title,
        "Upload Date": upload_date,
        "Original Transcript": original_transcript,
        "English Translation": english_translation,
        "Urdu Translation": urdu_translation
    }])
    
    new_row.to_csv(
        csv_file,
        mode='a',
        header=not file_exists,
        index=False,
        columns=CSV_COLUMNS,
        quoting=csv.QUOTE_ALL
    )

def clean_existing_csvs():
    """Reads all existing CSV files in SCRAPE_FOLDER, sanitizes quotes and newlines from cells, and rewrites them in strict QUOTE_ALL format."""
    if not os.path.exists(SCRAPE_FOLDER):
        return
    for fname in os.listdir(SCRAPE_FOLDER):
        if fname.endswith(".csv"):
            fpath = os.path.join(SCRAPE_FOLDER, fname)
            try:
                df = pd.read_csv(fpath)
                for col in df.columns:
                    if df[col].dtype == object:
                        df[col] = df[col].astype(str).apply(lambda x: clean_single_line(x) if str(x) != 'nan' else '')
                df.to_csv(fpath, index=False, columns=CSV_COLUMNS, quoting=csv.QUOTE_ALL)
                print(f"[CSV CLEANUP] -> Repaired multiline/column breaks cleanly inside {fname}")
            except Exception as e:
                print(f"[CSV CLEANUP ERROR] -> Could not clean {fname}: {e}")

def add_to_pending(video_id: str, channel: str, title: str, upload_date: str, next_check_time: float):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO pending_videos (video_id, channel, title, upload_date, next_check_time, check_count)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(video_id) DO UPDATE SET
                next_check_time = excluded.next_check_time,
                check_count = check_count + 1
        ''', (video_id, channel, title, upload_date, next_check_time))
        conn.commit()
    except Exception as e:
        print(f"[DB ERROR] Failed to add to pending {video_id}: {e}")
    finally:
        conn.close()

def get_due_pending_videos():
    conn = get_db_connection()
    cursor = conn.cursor()
    current_time = time.time()
    cursor.execute('SELECT video_id, channel, title, upload_date, check_count FROM pending_videos WHERE next_check_time <= ?', (current_time,))
    rows = cursor.fetchall()
    conn.close()
    return [{
        "video_id": row[0],
        "channel": row[1],
        "title": row[2],
        "upload_date": row[3],
        "check_count": row[4]
    } for row in rows]

def get_all_pending_videos():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT video_id, channel, title, upload_date, check_count, next_check_time FROM pending_videos ORDER BY next_check_time ASC')
    rows = cursor.fetchall()
    conn.close()
    return [{
        "video_id": row[0],
        "channel": row[1],
        "title": row[2],
        "upload_date": row[3],
        "check_count": row[4],
        "next_check_time": row[5]
    } for row in rows]

def remove_pending(video_id: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('DELETE FROM pending_videos WHERE video_id = ?', (video_id,))
    conn.commit()
    conn.close()

def migrate_old_csvs_if_needed():
    """Migrates existing scraped records from Success.csv and achieved_headlines.csv into the DB and per-channel CSVs if they match headline criteria."""
    init_db()
    migrated_count = 0
    import csv
    from config import is_target_headline
    
    # 1. Check Success.csv
    if os.path.exists("Success.csv"):
        try:
            with open("Success.csv", "r", encoding="utf-8", errors="ignore") as f:
                reader = csv.reader(f)
                header = next(reader, None)
                for row in reader:
                    if row and len(row) >= 3:
                        vid = row[0].strip()
                        title = row[1].strip()
                        orig = row[2].strip() if len(row) > 2 else ""
                        eng = row[3].strip() if len(row) > 3 else ""
                        ur = row[4].strip() if len(row) > 4 else ""
                        if vid and not video_exists(vid) and is_target_headline(title):
                            save_to_db_and_csv(vid, "GeoNews", title, "", orig, eng, ur)
                            migrated_count += 1
        except Exception as e:
            print(f"[MIGRATION WARNING] Could not read Success.csv: {e}")

    # 2. Check achieved_headlines.csv
    if os.path.exists("achieved_headlines.csv"):
        try:
            with open("achieved_headlines.csv", "r", encoding="utf-8", errors="ignore") as f:
                reader = csv.reader(f)
                header = next(reader, None)
                for row in reader:
                    if row and len(row) >= 2:
                        vid = row[0].strip()
                        title = row[1].strip()
                        orig = row[2].strip() if len(row) > 2 else ""
                        if vid and not video_exists(vid) and is_target_headline(title):
                            save_to_db_and_csv(vid, "GeoNews", title, "", orig, "", "")
                            migrated_count += 1
        except Exception as e:
            print(f"[MIGRATION WARNING] Could not read achieved_headlines.csv: {e}")
            
    if migrated_count > 0:
        print(f"[SYSTEM] Migrated {migrated_count} existing historical records matching target criteria into DB and per-channel CSVs.")

def purge_non_criteria_records():
    """Scans geonews.db and all per-channel CSV files, checking against target headline criteria. Deletes any non-matching records."""
    from config import is_target_headline
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Purge non-criteria rows from headlines table
    cursor.execute('SELECT video_id, title, upload_date FROM headlines')
    rows = cursor.fetchall()
    deleted_db_count = 0
    for vid, title, udate in rows:
        valid_title = is_target_headline(title)
        if not valid_title:
            cursor.execute('DELETE FROM headlines WHERE video_id = ?', (vid,))
            deleted_db_count += 1
            print(f"[CRITERIA PURGE -> DB] Removed non-criteria record {vid} ('{title[:45]}...') [Date: {udate}]")
            
    # 2. Purge non-criteria rows from pending_videos table
    cursor.execute('SELECT video_id, title, upload_date FROM pending_videos')
    p_rows = cursor.fetchall()
    for vid, title, udate in p_rows:
        valid_title = is_target_headline(title)
        if not valid_title:
            cursor.execute('DELETE FROM pending_videos WHERE video_id = ?', (vid,))
            deleted_db_count += 1
            print(f"[CRITERIA PURGE -> PENDING] Removed non-criteria pending {vid} ('{title[:45]}...')")
            
    conn.commit()
    conn.close()
    
    # 3. Purge non-criteria rows from every per-channel CSV file
    if os.path.exists(SCRAPE_FOLDER):
        for fname in os.listdir(SCRAPE_FOLDER):
            if fname.endswith(".csv"):
                fpath = os.path.join(SCRAPE_FOLDER, fname)
                try:
                    df = pd.read_csv(fpath)
                    orig_len = len(df)
                    keep_mask = []
                    for _, row in df.iterrows():
                        title_val = str(row.get('Title', ''))
                        if not is_target_headline(title_val):
                            keep_mask.append(False)
                            continue
                        keep_mask.append(True)
                    df_filtered = df[keep_mask]
                    if len(df_filtered) < orig_len:
                        df_filtered.to_csv(fpath, index=False, columns=CSV_COLUMNS, quoting=csv.QUOTE_ALL)
                        print(f"[CRITERIA PURGE -> CSV] Removed {orig_len - len(df_filtered)} non-criteria rows from {fname}")
                except Exception as e:
                    print(f"[PURGE ERROR] Could not purge {fname}: {e}")

if __name__ == "__main__":
    init_db()
    migrate_old_csvs_if_needed()
    purge_non_criteria_records()
    print("Database manager ready.")
