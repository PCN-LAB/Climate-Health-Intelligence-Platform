#!/usr/bin/env python3
import sqlite3
import os
import re
import json
import time
import argparse
import uuid
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional

from pydantic import BaseModel, Field
from key_manager import key_pool

# Path resolution to keep root workspace clean while pointing to geonews.db cleanly
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_DB = os.path.join(ROOT_DIR, "geonews.db")
DISASTER_DB = os.path.join(ROOT_DIR, "natural_disasters_llm.db")

# Fast English Trigger Lexicon (<1ms Pre-Screening)
TRIGGER_REGEX = r"\b(?:flood|floods|flooding|inundated|inundation|monsoon|cloudburst|torrential rain|heavy rain|rainfall|spillway|river overflow|flash flood|deluge|water level|urban flooding|earthquake|earthquakes|tremor|tremors|seismic|aftershock|richter scale|epicenter|landslide|landslides|mudslide|mudslides|roof collaps|building collaps|shed collaps|glacier burst|glof|heatwave|heat wave|scorching heat|sunstroke|drought|water shortage|famine|cyclone|typhoon|hurricane|tornado|windstorm|smog|dense fog|aqi|wildfire)\b"

# Pydantic Schemas for Strict JSON Output
class KGTriplet(BaseModel):
    subject: str = Field(description="Subject entity name e.g. Karachi or Urban Flooding")
    relation: str = Field(description="Relation predicate e.g. EXPERIENCED_DISASTER, LOCATED_IN, REPORTED_ON, CAUSED_CASUALTIES")
    object: str = Field(description="Object entity name e.g. Urban Flooding, Sindh, 2026-06-30, 14")

class DisasterEventInfo(BaseModel):
    disaster_type: str = Field(description="Normalized type e.g. Flood / Heavy Rain, Heatwave / Drought, Earthquake / Seismic, Landslide / Structure Collapse, Storm / Cyclone, Smog / Wildfire")
    event_date: str = Field(description="Exact or approximate date of the disaster event YYYY-MM-DD")
    primary_location: str = Field(description="Primary city, river, dam, or province e.g. Karachi, Lahore, Ravi River, Swat")
    locations_mentioned: List[str] = Field(description="All locations/entities mentioned in the event")
    casualties: int = Field(default=0, description="Number of fatalities if reported")
    injured: int = Field(default=0, description="Number of injured people if reported")
    rainfall_mm: int = Field(default=0, description="Rainfall amount in mm if reported")
    infrastructure_damage: str = Field(default="", description="Summary of property/road/building damage")
    summary: str = Field(description="Concise 2-3 sentence English summary of what happened")
    exact_native_quote: str = Field(description="Exact phrase or sentence from the original Hindi/Urdu transcript proving the event")
    kg_triplets: List[KGTriplet] = Field(description="Knowledge graph triplets representing the event")

class DisasterExtractionResponse(BaseModel):
    events: List[DisasterEventInfo] = Field(default_factory=list, description="List of actual disaster events or emergencies extracted from the transcript")

def get_disaster_db_connection():
    conn = sqlite3.connect(DISASTER_DB, timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_disaster_db():
    conn = get_disaster_db_connection()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS disaster_events (
            event_id TEXT PRIMARY KEY,
            video_id TEXT,
            channel TEXT,
            title TEXT,
            upload_date TEXT,
            disaster_type TEXT,
            event_date TEXT,
            primary_location TEXT,
            impact_json TEXT,
            summary TEXT,
            native_quote TEXT,
            extracted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS disaster_locations (
            location_id TEXT PRIMARY KEY,
            location_name TEXT UNIQUE,
            location_type TEXT
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS kg_relationships (
            rel_id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT,
            source_entity TEXT,
            relation_type TEXT,
            target_entity TEXT,
            FOREIGN KEY(event_id) REFERENCES disaster_events(event_id)
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS processed_tracking (
            video_id TEXT PRIMARY KEY,
            status TEXT,
            processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def get_processed_ids() -> set:
    conn = get_disaster_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT video_id FROM processed_tracking")
    ids = {row[0] for row in cur.fetchall()}
    conn.close()
    return ids

def mark_processed(video_id: str, status: str):
    conn = get_disaster_db_connection()
    cur = conn.cursor()
    try:
        cur.execute("INSERT OR REPLACE INTO processed_tracking (video_id, status) VALUES (?, ?)", (video_id, status))
        conn.commit()
    finally:
        conn.close()

def save_disaster_extraction(video_id: str, channel: str, title: str, upload_date: str, events: List[DisasterEventInfo]):
    if not events:
        return
    conn = get_disaster_db_connection()
    cur = conn.cursor()
    try:
        for ev in events:
            event_id = f"{video_id}_{uuid.uuid4().hex[:6]}"
            impact_dict = {
                "casualties": ev.casualties,
                "injured": ev.injured,
                "rainfall_mm": ev.rainfall_mm,
                "infrastructure_damage": ev.infrastructure_damage
            }
            cur.execute('''
                INSERT OR REPLACE INTO disaster_events (
                    event_id, video_id, channel, title, upload_date, disaster_type,
                    event_date, primary_location, impact_json, summary, native_quote
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                event_id, video_id, channel, title, upload_date, ev.disaster_type,
                ev.event_date, ev.primary_location, json.dumps(impact_dict), ev.summary, ev.exact_native_quote
            ))
            
            for loc_name in ev.locations_mentioned:
                if not loc_name or len(loc_name.strip()) < 2:
                    continue
                clean_loc = loc_name.strip()
                loc_id = f"LOC_{clean_loc.upper().replace(' ', '_')}"
                cur.execute("INSERT OR IGNORE INTO disaster_locations (location_id, location_name, location_type) VALUES (?, ?, 'Location')", (loc_id, clean_loc))
                
            for trip in ev.kg_triplets:
                cur.execute("INSERT INTO kg_relationships (event_id, source_entity, relation_type, target_entity) VALUES (?, ?, ?, ?)",
                            (event_id, trip.subject, trip.relation, trip.object))
        conn.commit()
    except Exception as e:
        print(f"[DB ERROR] Saving LLM results failed for {video_id}: {e}")
    finally:
        conn.close()

SYSTEM_PROMPT = """You are an expert bilingual disaster intelligence analyst and Knowledge Graph architect.
You will be given the original news transcript in Hindi/Devanagari or Urdu/Nastaliq (`original_transcript`) from a news bulletin, along with the video upload date and title.

Your task is to carefully analyze the native Hindi/Urdu text to identify if any ACTUAL natural disasters or weather-related accidents occurred (or were reported as happening/having happened).
IMPORTANT RULES:
1. Distinguish between general future weather forecasts (e.g. 'rain expected tomorrow' or 'temperature will touch 44°C') vs ACTUAL disaster incidents or weather-induced accidents (e.g. 'heavy rain in Kahna caused tuition center roof to collapse killing 14 children', 'urban flooding in Lyari leaves 3 dead', 'earthquake shook Quetta').
2. ONLY extract actual disaster events, ongoing weather emergencies, or weather-induced accidents (floods, earthquakes, landslides, roof/building collapses from rain, severe heatwaves causing casualties, cyclones, smog emergencies).
3. If the transcript is just a normal weather forecast or does not describe an actual disaster event/accident, return an empty list of events (`"events": []`).
4. For every verified event, return exact numbers, normalized location names, clean 2-3 sentence English summary, the exact phrase in Hindi/Urdu (`exact_native_quote`) proving the event, and Knowledge Graph triplets (`Subject -> Predicate -> Object`).
5. Always return valid JSON matching the schema with an `events` list."""

def _normalize_event(raw: dict, upload_date: str) -> Optional[DisasterEventInfo]:
    """Flexibly maps any field name variant that Gemini or Groq returns into our standard DisasterEventInfo schema."""
    try:
        def pick(d, *keys, default=""):
            for k in keys:
                if k in d and d[k]:
                    return str(d[k])
            return default

        disaster_type = pick(raw, "disaster_type", "type", "disaster", "category", "event_type", default="Unknown")
        primary_location = pick(raw, "primary_location", "location", "place", "area", "city", "region", default="Unknown")
        event_date = pick(raw, "event_date", "date", "incident_date", "occurred_on", default=upload_date)
        summary = pick(raw, "summary", "description", "details", "what_happened", "event_description", default="")
        native_quote = pick(raw, "exact_native_quote", "native_quote", "quote", "original_text", "source_text", default="")
        locations = raw.get("locations_mentioned", raw.get("locations", raw.get("affected_areas", [primary_location])))
        if isinstance(locations, str):
            locations = [locations]

        casualties = int(raw.get("casualties", raw.get("deaths", raw.get("dead", raw.get("fatalities", 0)))) or 0)
        injured = int(raw.get("injured", raw.get("injuries", raw.get("wounded", 0))) or 0)
        rainfall_mm = int(raw.get("rainfall_mm", raw.get("rainfall", raw.get("rain_mm", 0))) or 0)
        infra_damage = pick(raw, "infrastructure_damage", "damage", "property_damage", "damages", default="")

        raw_triplets = raw.get("kg_triplets", raw.get("triplets", raw.get("relationships", raw.get("knowledge_graph", []))))
        triplets = []
        for t in raw_triplets:
            if isinstance(t, dict):
                subj = pick(t, "subject", "from", "source", "entity1", default=primary_location)
                rel = pick(t, "relation", "predicate", "relationship", "type", default="RELATED_TO")
                obj = pick(t, "object", "to", "target", "entity2", default=disaster_type)
                triplets.append(KGTriplet(subject=subj, relation=rel, object=obj))

        # Always add at minimum 2 base triplets so no event is KG-empty
        if not triplets:
            triplets = [
                KGTriplet(subject=primary_location, relation="EXPERIENCED_DISASTER", object=disaster_type),
                KGTriplet(subject=disaster_type, relation="REPORTED_ON", object=event_date),
            ]

        return DisasterEventInfo(
            disaster_type=disaster_type,
            event_date=event_date,
            primary_location=primary_location,
            locations_mentioned=locations if locations else [primary_location],
            casualties=casualties,
            injured=injured,
            rainfall_mm=rainfall_mm,
            infrastructure_damage=infra_damage,
            summary=summary,
            exact_native_quote=native_quote,
            kg_triplets=triplets
        )
    except Exception as e:
        print(f"[NORMALIZE ERROR] Could not parse event dict: {e} | Raw: {str(raw)[:200]}")
        return None

def call_llm_with_rotation(video_id: str, title: str, upload_date: str, original_transcript: str) -> List[DisasterEventInfo]:
    user_prompt = f"""Video ID: {video_id}
Upload Date: {upload_date}
Title: {title}
Original Transcript (Hindi / Urdu):
{original_transcript[:4500]}

Extract all actual natural disaster occurrences, weather emergencies, or structural accidents caused by weather from the transcript above.
Return your answer as valid JSON with an `events` list."""

    for attempt in range(6):
        provider, key, client = key_pool.get_client()
        if not client:
            print(f"[KEY POOL EXHAUSTED] All API keys on temporary cooldown! Waiting 5s...")
            time.sleep(5)
            continue
            
        try:
            raw_json = None
            if provider == "gemini":
                from google.genai import types
                response = client.models.generate_content(
                    model='gemini-2.5-flash',
                    contents=[SYSTEM_PROMPT, user_prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=DisasterExtractionResponse,
                        temperature=0.1
                    )
                )
                raw_json = json.loads(response.text)
                
            elif provider in ("groq", "openai"):
                model_name = "llama-3.3-70b-versatile" if provider == "groq" else "gpt-4o-mini"
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt}
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.1
                )
                raw_json = json.loads(response.choices[0].message.content)

            if raw_json is not None:
                raw_events = raw_json.get("events", raw_json.get("disasters", raw_json.get("disaster_events", [])))
                results = []
                for raw_ev in raw_events:
                    ev = _normalize_event(raw_ev, upload_date)
                    if ev:
                        results.append(ev)
                return results

        except Exception as e:
            key_pool.report_error(provider, key, str(e))
            time.sleep(2.0)
            
    return []

def process_single_row(row) -> tuple:
    video_id, channel, title, upload_date, english_translation, original_transcript = row
    
    # Fast Trigger Check on English Translation (<1ms pre-screen)
    if not re.search(TRIGGER_REGEX, english_translation, re.IGNORECASE):
        return (video_id, [], "skipped_no_trigger")
        
    if not original_transcript or not original_transcript.strip():
        return (video_id, [], "skipped_no_native_text")
        
    # Trigger matched! Pass native Hindi/Urdu text to auto-rotating multi-key LLM pool
    try:
        events = call_llm_with_rotation(video_id, title, upload_date, original_transcript)
        return (video_id, events, "processed")
    except Exception as e:
        print(f"[PROCESS ERROR] {video_id}: {e}")
        return (video_id, [], "error")

def run_pipeline(monitor=False, poll_interval=5, workers=6):
    init_disaster_db()
    print(f"\n[MULTI-KEY LLM PIPELINE] Started with Automatic Pool Rotation & Cooldown Failover | Target DB: {DISASTER_DB}")
    print(f"[ACTIVE KEYS] Loaded keys from kg_pipeline/api_keys.json across Gemini, Groq & OpenAI pools.")
    
    while True:
        processed_ids = get_processed_ids()
        conn = sqlite3.connect(SOURCE_DB, timeout=30.0)
        cur = conn.cursor()
        cur.execute("SELECT video_id, channel, title, upload_date, english_translation, original_transcript FROM headlines WHERE english_translation != ''")
        rows = cur.fetchall()
        conn.close()
        
        to_process = [r for r in rows if r[0] not in processed_ids]
        if not to_process:
            if not monitor:
                print("[BATCH PIPELINE] All records are up to date!")
                break
        else:
            print(f"\n[PIPELINE] Found {len(to_process)} unprocessed videos across all channels. Screening & extracting across {workers} parallel threads...")
            disaster_count = 0
            start_time = time.time()
            
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [executor.submit(process_single_row, row) for row in to_process]
                for future in as_completed(futures):
                    video_id, events, status = future.result()
                    if events:
                        row = next(r for r in to_process if r[0] == video_id)
                        save_disaster_extraction(video_id, row[1], row[2], row[3], events)
                        disaster_count += len(events)
                        print(f"  🚨 [NEW DISASTER EVENT via LLM] -> {len(events)} event(s) extracted from video {video_id} ('{row[2][:45]}...')")
                    mark_processed(video_id, status)
                    
            elapsed = time.time() - start_time
            print(f"[BATCH DONE] Processed {len(to_process)} videos in {elapsed:.2f}s | Discovered {disaster_count} verified disaster events!")
            
        if not monitor:
            break
        time.sleep(poll_interval)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-Key Auto-Rotating Disaster Knowledge Graph Pipeline")
    parser.add_argument("--monitor", action="store_true", help="Run continuously in parallel with live scrapers across all channels")
    parser.add_argument("--workers", type=int, default=6, help="Number of concurrent worker threads (default: 6)")
    args = parser.parse_args()
    
    run_pipeline(monitor=args.monitor, workers=args.workers)
