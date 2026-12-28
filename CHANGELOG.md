# Changelog

## 0.1.0 - 2026-12-27

Initial public release (real hardware
and real libgpiod environment unverified, gpiod checked via mock
only).

- Moved the Phase 9 prototype (`prototypes/PinstreamPython`) into a
  src-layout Python package without semantic changes:
  `src/pinstream/` (core, MockGpioBackend, opt-in gpiod backend).
- Added `pyproject.toml`. PyPI distribution name and import name
  are both `pinstream`.
- Version unified to 0.1.0 (`pyproject.toml`, README ja/en,
  `pinstream.__version__`).
- No `library.properties`: this is a Python package, not an Arduino
  library.
- License: Low Copyright Custom License v2.4, name-only replacement
  from Pinstream.
