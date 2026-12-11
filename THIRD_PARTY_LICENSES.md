# Third-Party Licenses

WinNet Doctor itself is released under the [MIT License](LICENSE).
The optional hardware-sensor modules bundled in `src/winnet/assets/pawnio/` are redistributed from an upstream open-source project under their original license:

## PawnIO.Modules (`IntelMSR.bin`, `AMDFamily17.bin`)

- **Upstream project**: [namazso/PawnIO.Modules](https://github.com/namazso/PawnIO.Modules) (release `0.2.12`)
- **Copyright**: Copyright (C) 2025 namazso
- **License**: GNU Lesser General Public License v2.1 or later (`LGPL-2.1-or-later`)
- **Usage**: Loaded dynamically at runtime only when the user has installed the official Microsoft-signed [PawnIO](https://pawnio.eu/) kernel driver and runs WinNet Doctor elevated, to read Intel (`MSR_IA32_TEMPERATURE_TARGET` / `MSR_IA32_PACKAGE_THERM_STATUS` / `MSR_IA32_THERM_STATUS`) and AMD Zen (`SMN 0x00059800`) CPU die temperatures without requiring a third-party monitoring application to stay open.
- **Source code**: Complete corresponding Pawn source code (`IntelMSR.p`, `AMDFamily17.p`) is publicly available at <https://github.com/namazso/PawnIO.Modules>.

## PySide6 / Qt for Python

- **Upstream project**: [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/)
- **Copyright**: The Qt Company Ltd.
- **License**: GNU Lesser General Public License v3.0 (`LGPL-3.0-only`)
- **Usage**: Desktop UI framework used dynamically via `PySide6` (`QtCore`, `QtGui`, `QtWidgets`, `QtSvg`) and bundled as standard shared libraries in standalone Windows releases.
- **Source code**: Complete Qt and PySide6 source code is available at <https://code.qt.io/cgit/pyside/pyside-setup.git/>.
