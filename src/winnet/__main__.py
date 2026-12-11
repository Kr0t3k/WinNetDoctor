"""Package entry point allowing `python -m winnet` execution."""

from __future__ import annotations

import sys

from winnet.ui.app import main

__all__ = ["main"]

if __name__ == "__main__":
    sys.exit(main())
