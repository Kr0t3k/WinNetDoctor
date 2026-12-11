"""Entry point used by PyInstaller (a plain script, so the package keeps absolute imports)."""

from winnet.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
