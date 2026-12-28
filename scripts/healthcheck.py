#!/usr/bin/env python3
"""Container health probe using only the standard library (no curl in the slim image).

    python scripts/healthcheck.py --live    # GET /api/v1/health        (process serves)
    python scripts/healthcheck.py --ready   # GET /api/v1/health/ready  (engines ready; 503 -> unhealthy)
"""
import os
import sys
import urllib.request

path = "/api/v1/health/ready" if "--ready" in sys.argv else "/api/v1/health"
url = f"http://127.0.0.1:{os.getenv('PORT', '8000')}{path}"
try:
    with urllib.request.urlopen(url, timeout=4) as response:
        sys.exit(0 if response.status == 200 else 1)
except Exception:
    sys.exit(1)
