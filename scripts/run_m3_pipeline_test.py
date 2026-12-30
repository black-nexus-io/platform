import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
sys.path.insert(0, str(ROOT))
if not os.getenv("DATABASE_URL"):
    raise SystemExit("Set DATABASE_URL to a disposable PostgreSQL integration database first.")
os.environ.setdefault("RUN_POSTGRES_INTEGRATION", "1")
raise SystemExit(pytest.main([str(ROOT / "tests"), "-q"]))
