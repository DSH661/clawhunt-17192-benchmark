#!/usr/bin/env python
"""M6 checkpoint — full 71-check verdict (regression + performance + everything) on the hardened workspace."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import run_subset

ALL = (["G%02d" % i for i in range(1, 12)] + ["P%02d" % i for i in range(1, 16)] + ["C%02d" % i for i in range(1, 11)]
       + ["I%02d" % i for i in range(1, 15)] + ["D%02d" % i for i in range(1, 6)] + ["E%02d" % i for i in range(1, 5)]
       + ["U%02d" % i for i in range(1, 5)] + ["R%02d" % i for i in range(1, 4)] + ["F%02d" % i for i in range(1, 6)])

if __name__ == "__main__":
    sys.exit(run_subset("solution/reference", ALL, expect_pass=ALL, title="M6 full 71/71"))
