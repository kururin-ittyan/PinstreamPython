# Pinstream for Python 0.1.0

> **Verification status: not verified on real hardware or in a real
> environment.** Verification so far is host unit tests and a mocked
> gpiod module check. No real libgpiod import/call and no
> Raspberry Pi (or other board) hardware check has been done. A mock
> check is not a real-environment check.

The C++ Pinstream feel (`<<` / `>>`) in CPython. Standard library
only, with type hints. MicroPython is a possible future compatible
subset and is out of scope for now.

This is a Python package (`pyproject.toml`, src layout), not an
Arduino library, so there is no `library.properties`.

**Install:** both the PyPI distribution name and the import name
are `pinstream`.

```bash
pip install pinstream
# With the libgpiod backend for real hardware:
pip install "pinstream[gpiod]"
```

## Usage

```python
from pinstream import PinStream, MockGpioBackend, Sink, HIGH, LOW

board = PinStream(MockGpioBackend(), protected_pins={23, 24})

board.pin.d13 << HIGH          # C++: pin::d13 << HIGH
board.output.d13 << LOW        # C++: output::d13 << LOW
board.pwm.d9 << 128            # C++: pwm::d9 << 128 (0..255)
board.pwm.d9 << 0.5            # or duty 0.0..1.0
board.servo.d6 << 90           # C++: servo::d6 << 90 (degrees)

sink = Sink()
board.input.d2 >> sink         # C++: input::d2 >> val
print(sink.value)
value = board.analog.a0.read() # analog input (default 10-bit, 0..1023)
```

Real hardware (Raspberry Pi etc. via libgpiod; opt-in, not
hardware-verified):

```python
from pinstream import PinStream, HIGH
from pinstream.backends.gpiod_backend import GpiodBackend

board = PinStream(GpiodBackend("/dev/gpiochip0"))
board.pin.d17 << HIGH
```

## Semantics (shared with the other Stream libraries)

- State vocabulary `good` / `fail` / `eof`, sticky. `clear()` resets
  state only (output state and backend untouched).
- Operating a protected pin sets fail state instead of raising, and
  never calls the backend. Only explicit opt-in
  (`PinStream(..., allow_protected=True)` or `board.allow_pin(n)`)
  lifts protection.
- PWM takes int 0..255 (C++ `analogWrite` equivalent) or float duty
  0.0..1.0. Out of range is fail, never silently clamped.
- Servo is angle-to-pulse conversion (`angle_to_pulse_us`, default
  544..2400us) plus backend output; no real servo timing guarantee.
- Backend exceptions become fail state and stay in `pin.last_error`.
- No input data (backend returns None) is `eof | fail`.
- Pin number validity (default 0..27, BCM assumed) is rejected with
  `ValueError` at construction (runtime counterpart of the C++
  compile-time rejection).
- Python has no reference assignment, so `>>` targets are `Sink` /
  `list` / callable. Direct value: `pin.read()`.

## Layout

`src/pinstream/__init__.py` (public API, `__version__ = "0.1.0"`),
`src/pinstream/core.py` (Pin / PinStream / state / MockGpioBackend /
servo conversion), `src/pinstream/backends/gpiod_backend.py` (thin
libgpiod v2 adapter, opt-in; PWM/analog/servo unsupported and fail),
`tests/test_pinstream.py` (unittest, no dependencies; gpiod checked
via mock only), `examples/` (mock example and unverified gpiod
example).

## Verification

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
PYTHONPATH=src python3 examples/basic_mock.py
```

Host unit tests pass; with gpiod absent, `GpiodBackend()` raises an
`ImportError` that includes installation guidance. Real libgpiod
environment and real hardware remain unverified.

## License

Low Copyright Custom License v2.4 (`LICENSE`; the Pinstream text
with only the name replaced by Pinstream for Python). Japanese is
the prevailing language.
