"""Pytest bootstrap: make the skill root importable from any directory.

Test modules import ``scripts.lint_qmd`` and ``scripts.sandbox_verification``
relative to the skill root. Pytest only puts the *invocation* directory on
``sys.path``, so without this the suite passes from inside the skill folder
but fails from the repo root. Conftest files load before collection, making
the fix apply to every test module at once.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
