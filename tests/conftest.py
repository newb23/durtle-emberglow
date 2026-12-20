import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
# The module-level `app = create_app()` in main.py opens the DB at import time.
os.environ.setdefault("DURTLE_DB_PATH", str(Path(tempfile.gettempdir()) / "emberglow-test.db"))
