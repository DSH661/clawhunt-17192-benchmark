#!/usr/bin/env python
"""M5 checkpoint — refund/price workflows (P07-P09) + data-subject rights (E01-E04) + audit content (U04)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["P07", "P08", "P09", "E01", "E02", "E03", "E04", "U04"]
    sys.exit(run_subset("solution/reference", ids, expect_pass=ids, title="M5 workflows/DSR"))
