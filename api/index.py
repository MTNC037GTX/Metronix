import os
import sys

# Ensure flask_app modules (routes, services, db, jobs) are importable on Vercel
FLASK_APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'flask_app'))
if FLASK_APP_DIR not in sys.path:
    sys.path.insert(0, FLASK_APP_DIR)

from app import create_app

app = create_app(start_scheduler=False)
