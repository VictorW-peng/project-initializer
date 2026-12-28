"""Offline platform project initializer."""

import sys

if sys.version_info[:2] != (3, 13):
    print("Python 3.13.x required (running %s.%s). Use py -3.13 or python3.13." % sys.version_info[:2],
          file=sys.stderr)
    raise SystemExit(2)

__version__ = "0.2.0"
