"""Pinstream for Python 0.1.0 (CPython 先行、実機未検証).

>>> backend = MockGpioBackend()
>>> board = PinStream(backend)
>>> board.pin.d13 << HIGH
<Pin pin.13 state=GOOD>
>>> sink = Sink()
>>> board.input.d2 >> sink
<Pin input.2 state=GOOD>

実ハードウェア向けバックエンドは opt-in:
    from pinstream.backends.gpiod_backend import GpiodBackend
"""

from .core import (
    HIGH,
    LOW,
    BackendError,
    GpioBackend,
    MockGpioBackend,
    Pin,
    PinStream,
    Sink,
    State,
    angle_to_pulse_us,
)

__all__ = [
    "HIGH",
    "LOW",
    "BackendError",
    "GpioBackend",
    "MockGpioBackend",
    "Pin",
    "PinStream",
    "Sink",
    "State",
    "angle_to_pulse_us",
]

__version__ = "0.1.0"
