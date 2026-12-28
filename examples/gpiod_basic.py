"""Real-hardware example via libgpiod (opt-in, NOT verified on
real hardware or in a real libgpiod environment yet).

Requires: pip install gpiod (v2 bindings) and a GPIO chip device.
"""
from pinstream import HIGH, PinStream
from pinstream.backends.gpiod_backend import GpiodBackend

board = PinStream(GpiodBackend("/dev/gpiochip0"))
board.pin.d17 << HIGH
