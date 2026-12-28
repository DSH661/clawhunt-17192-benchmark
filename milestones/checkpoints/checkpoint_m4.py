#!/usr/bin/env python
"""M4 checkpoint — PII three-layer masking (D01-D05) + hash-chained audit (U01-U04)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

if __name__ == "__main__":
    ids = ["D%02d" % i for i in range(1, 6)] + ["U%02d" % i for i in range(1, 5)]
    sys.exit(run_subset("solution/reference", ids, expect_pass=ids, title="M4 PII/audit"))
