#!/usr/bin/env python3
import sqlite3
import pandas as pd
import argparse
import json
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_FILE = os.path.join(ROOT_DIR, "natural_disasters_llm.db")
EXPORTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports")

def get_connection():
    if not os.path.exists(DB_FILE):
        print(f"[ERROR] Database '{DB_FILE}' not found!")
        exit(1)
    return sqlite3.connect(DB_FILE)

def show_summary():
    conn = get_connection()
    cur = conn.cursor()
    print("="*65)
    print(" 🚨 MULTI-KEY LLM DISASTER KNOWLEDGE GRAPH SUMMARY 🚨")
    print("="*65)
    
    cur.execute("SELECT count(*) FROM disaster_events")
    events_cnt = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM disaster_locations")
    loc_cnt = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM kg_relationships")
    kg_cnt = cur.fetchone()[0]
    
    print(f"Total Verified Disaster Events  : {events_cnt:,}")
    print(f"Unique Locations / Entities     : {loc_cnt:,}")
    print(f"Knowledge Graph Relationships   : {kg_cnt:,}\n")
    
    if events_cnt > 0:
        print("📊 EVENTS BY DISASTER TYPE:")
        cur.execute("SELECT disaster_type, count(*) FROM disaster_events GROUP BY disaster_type ORDER BY count(*) DESC")
        for row in cur.fetchall():
            print(f"  - {row[0]:<35} : {row[1]:,} events")
            
        print("\n📍 TOP 10 MOST MENTIONED LOCATIONS:")
        cur.execute("SELECT source_entity, count(*) as cnt FROM kg_relationships WHERE relation_type IN ('EXPERIENCED_DISASTER', 'LOCATED_IN') GROUP BY source_entity ORDER BY cnt DESC LIMIT 10")
        for row in cur.fetchall():
            print(f"  - {row[0]:<25} : {row[1]:,} mentions")
    print("="*65)
    conn.close()

def search_events(query=None, disaster_type=None, limit=10):
    conn = get_connection()
    sql = "SELECT event_id, channel, disaster_type, primary_location, event_date, impact_json, summary, native_quote FROM disaster_events WHERE 1=1"
    params = []
    
    if query:
        sql += " AND (primary_location LIKE ? OR summary LIKE ? OR native_quote LIKE ?)"
        params.extend([f"%{query}%", f"%{query}%", f"%{query}%"])
    if disaster_type:
        sql += " AND disaster_type LIKE ?"
        params.append(f"%{disaster_type}%")
        
    sql += f" ORDER BY extracted_at DESC LIMIT {limit}"
    
    cur = conn.cursor()
    cur.execute(sql, params)
    rows = cur.fetchall()
    conn.close()
    
    if not rows:
        print("\nNo matching disaster events found.")
        return
        
    print(f"\n🔍 Showing {len(rows)} matching verified disaster events:\n" + "-"*65)
    for r in rows:
        event_id, channel, dtype, loc, date, impact_str, summary, quote = r
        try:
            impact = json.loads(impact_str)
        except Exception:
            impact = {}
            
        print(f"▶ [{channel}] {dtype.upper()} in {loc.upper()} ({date})")
        if impact:
            metrics = []
            if impact.get("casualties"): metrics.append(f"🔴 Dead: {impact['casualties']}")
            if impact.get("injured"): metrics.append(f"🟠 Injured: {impact['injured']}")
            if impact.get("rainfall_mm"): metrics.append(f"🌧 Rain: {impact['rainfall_mm']}mm")
            if impact.get("infrastructure_damage"): metrics.append(f"🏚 Damage: {impact['infrastructure_damage']}")
            if metrics:
                print("  IMPACT  : " + " | ".join(metrics))
        print(f"  SUMMARY : {summary}")
        print(f"  NATIVE  : \"{quote[:180]}...\"")
        print("-" * 65)

def export_to_csv():
    os.makedirs(EXPORTS_DIR, exist_ok=True)
    conn = get_connection()
    print("[EXPORTing] Converting SQLite tables to CSV files in kg_pipeline/exports/...")
    
    df_events = pd.read_sql_query("SELECT * FROM disaster_events", conn)
    f1 = os.path.join(EXPORTS_DIR, "disaster_events.csv")
    df_events.to_csv(f1, index=False)
    
    df_locs = pd.read_sql_query("SELECT * FROM disaster_locations", conn)
    f2 = os.path.join(EXPORTS_DIR, "disaster_locations.csv")
    df_locs.to_csv(f2, index=False)
    
    df_kg = pd.read_sql_query("SELECT * FROM kg_relationships", conn)
    f3 = os.path.join(EXPORTS_DIR, "kg_relationships.csv")
    df_kg.to_csv(f3, index=False)
    
    conn.close()
    print("✅ Successfully exported to kg_pipeline/exports/:")
    print(f"   1. {f1}      ({len(df_events):,} events)")
    print(f"   2. {f2}   ({len(df_locs):,} locations)")
    print(f"   3. {f3}     ({len(df_kg):,} KG triplets)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Read, Search, and Export Multi-Key LLM Disaster Data")
    parser.add_argument("--summary", action="store_true", help="Show total statistics and breakdowns")
    parser.add_argument("--search", type=str, help="Search events by city name, river, or keyword")
    parser.add_argument("--type", type=str, help="Filter by disaster category")
    parser.add_argument("--limit", type=int, default=5, help="Number of search results to display")
    parser.add_argument("--export", action="store_true", help="Export all tables to clean CSV files")
    
    args = parser.parse_args()
    
    if args.export:
        export_to_csv()
    elif args.search or args.type:
        search_events(query=args.search, disaster_type=args.type, limit=args.limit)
    else:
        show_summary()
