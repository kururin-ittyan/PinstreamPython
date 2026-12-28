"""Mock-backend example (runs anywhere; no real hardware)."""
from pinstream import HIGH, LOW, MockGpioBackend, PinStream, Sink

board = PinStream(MockGpioBackend(), protected_pins={23, 24})
board.pin.d13 << HIGH
board.output.d13 << LOW
board.pwm.d9 << 128
board.servo.d6 << 90
sink = Sink()
board.input.d2 >> sink
print("input d2:", sink.value)
print("analog a0:", board.analog.a0.read())
