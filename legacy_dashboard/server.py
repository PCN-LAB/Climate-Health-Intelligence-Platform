import http.server
import socketserver
import webbrowser
import os
import sys
import json
import time
import re

PORT = 8000
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

from urllib.parse import urlparse, parse_qs

cached_datasets = {}
cached_mtimes = {}

def get_dataset(source_name="nih"):
    global cached_datasets, cached_mtimes
    source_name = re.sub(r'[^a-z0-9_]', '', source_name.lower())
    if not source_name:
        source_name = "nih"
        
    db_path = os.path.join(BASE_DIR, 'CHIP_DB', 'chip_db.sqlite')
    if not os.path.exists(db_path):
        return {"error": "Database not found"}
    
    current_mtime = os.path.getmtime(db_path)
    if source_name not in cached_datasets or cached_mtimes.get(source_name) != current_mtime:
        sys.path.append(os.path.join(BASE_DIR, 'scripts'))
        try:
            import db_dataset_builder
            import importlib
            importlib.reload(db_dataset_builder)
            print(f"[SERVER] Rebuilding {source_name.upper()} dataset from SQLite...")
            t0 = time.time()
            cached_datasets[source_name] = db_dataset_builder.build_dataset_from_db(source_name)
            cached_mtimes[source_name] = current_mtime
            print(f"[SERVER] {source_name.upper()} dataset rebuilt in {time.time() - t0:.2f}s!")
        except Exception as e:
            print(f"[SERVER ERROR] Failed to build {source_name} dataset from SQLite:", e)
            return {"error": str(e)}
    return cached_datasets[source_name]

class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)
    
    def do_GET(self):
        parsed_url = urlparse(self.path)
        if parsed_url.path.endswith('/data/idsr_data.json'):
            # Parse query params
            params = parse_qs(parsed_url.query)
            source = params.get('source', ['nih'])[0]
            
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
            self.end_headers()
            
            dataset = get_dataset(source)
            self.wfile.write(json.dumps(dataset).encode('utf-8'))
            return
            
        super().do_GET()
    
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate')
        super().end_headers()

def main():
    os.chdir(BASE_DIR)
    port = PORT
    while True:
        try:
            with socketserver.TCPServer(("", port), Handler) as httpd:
                print("=" * 60)
                print(f"🏥 DYNAMIC SQLITE-POWERED PAKISTAN IDSR SURVEILLANCE DASHBOARD")
                print("=" * 60)
                print(f"👉 Local URL: http://localhost:{port}/")
                print("=" * 60)
                print("Press Ctrl+C to stop the server.")
                
                # Attempt to open browser automatically
                try:
                    webbrowser.open(f"http://localhost:{port}/")
                except:
                    pass
                
                httpd.serve_forever()
        except OSError as e:
            if e.errno == 98: # Address already in use
                port += 1
            else:
                raise

if __name__ == '__main__':
    main()
