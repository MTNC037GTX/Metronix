import importlib.util
import os
import sys

# Ensure flask_app modules (routes, services, db, jobs) are importable on Vercel
FLASK_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), 'flask_app'))
if FLASK_APP_DIR not in sys.path:
    sys.path.insert(0, FLASK_APP_DIR)

spec = importlib.util.spec_from_file_location('metronix_app', os.path.join(FLASK_APP_DIR, 'app.py'))
metronix_app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metronix_app)

app = metronix_app.create_app(start_scheduler=False)
