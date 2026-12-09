# Test setup: put src/ on the path and give every test its own state folder, so tests never touch results/.
# AUTHORSHIP: drafted by Claude; reviewed by Connor.
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))


@pytest.fixture
def settings(tmp_path):
    from kit.core.config import load_settings
    return load_settings(env_file=tmp_path / "none.env", provider="mock", state_dir=tmp_path / "state",
                         results_dir=tmp_path / "results")
