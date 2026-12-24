"""Pytest configuration.

Unit tests must not depend on whichever PRISM checkpoint happens to exist on
the machine, so the real model is disabled by default. Tests that exercise
PRISM inject a deterministic fake scorer; ``test_prism_integration.py`` uses
the real checkpoint and is skipped when it is missing.
"""

import os

os.environ.setdefault("PRISM_ENABLED", "0")
