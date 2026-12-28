"""Pinstream for Python ホストテスト (unittest、依存なし)。

実行: PYTHONPATH=src python3 -m unittest discover -s tests -v
"""

import enum
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pinstream  # noqa: E402
from pinstream import (  # noqa: E402
    HIGH,
    LOW,
    BackendError,
    MockGpioBackend,
    PinStream,
    Sink,
    angle_to_pulse_us,
)
from pinstream.backends.gpiod_backend import GpiodBackend  # noqa: E402


class DigitalTest(unittest.TestCase):
    def setUp(self):
        self.backend = MockGpioBackend()
        self.board = PinStream(self.backend)

    def test_output_high_low(self):
        pin = self.board.pin.d13 << HIGH
        self.assertTrue(pin.good())
        self.assertEqual(self.backend.outputs[13], HIGH)
        self.board.output.d13 << LOW
        self.assertEqual(self.backend.outputs[13], LOW)

    def test_output_bool_and_chain(self):
        self.board.pin.d13 << True << False
        self.assertEqual(self.backend.outputs[13], LOW)

    def test_output_invalid_value_fails(self):
        pin = self.board.pin.d13 << 2
        self.assertTrue(pin.fail())
        self.assertNotIn(13, self.backend.outputs)

    def test_input_sink_list_callable_read(self):
        self.backend.digital_inputs[2] = HIGH
        sink = Sink()
        self.board.input.d2 >> sink
        self.assertEqual(sink.value, HIGH)
        values = []
        self.board.dinput.d2 >> values
        self.assertEqual(values, [HIGH])
        seen = []
        self.board.input.d2 >> seen.append
        self.assertEqual(seen, [HIGH])
        self.assertEqual(self.board.input.d2.read(), HIGH)

    def test_input_low_and_pullup_mode(self):
        self.backend.digital_inputs[3] = LOW
        self.assertEqual(self.board.pullup.d3.read(), LOW)
        self.assertEqual(self.backend.modes[3], "pullup")

    def test_input_no_data_is_eof_fail(self):
        self.backend.digital_inputs[2] = None
        pin = self.board.input.d2
        self.assertIsNone(pin.read())
        self.assertTrue(pin.eof())
        self.assertTrue(pin.fail())


class PwmAnalogTest(unittest.TestCase):
    def setUp(self):
        self.backend = MockGpioBackend()
        self.board = PinStream(self.backend)

    def test_pwm_int_0_255(self):
        self.board.pwm.d9 << 0
        self.assertEqual(self.backend.pwm_duties[9], 0.0)
        self.board.pwm.d9 << 255
        self.assertEqual(self.backend.pwm_duties[9], 1.0)
        self.board.pwm.d9 << 128
        self.assertAlmostEqual(self.backend.pwm_duties[9], 128 / 255)

    def test_pwm_float_duty(self):
        self.board.pwm.d9 << 0.5
        self.assertEqual(self.backend.pwm_duties[9], 0.5)

    def test_pwm_out_of_range_fails_not_clamped(self):
        for bad in (256, -1, 1.5, -0.1):
            board = PinStream(MockGpioBackend())
            pin = board.pwm.d9 << bad
            self.assertTrue(pin.fail(), bad)
            self.assertNotIn(9, board.backend.pwm_duties)

    def test_analog_input_scaled_to_adc_bits(self):
        self.backend.analog_inputs[0] = 0.5
        self.assertEqual(self.board.analog.a0.read(), 512)  # 10bit 中央
        self.backend.analog_inputs[0] = 1.0
        self.assertEqual(self.board.analog.a0.read(), 1023)
        self.backend.analog_inputs[0] = 0.0
        self.assertEqual(self.board.analog.a0.read(), 0)


class ProtectionStateTest(unittest.TestCase):
    def test_protected_pin_refused_without_backend_call(self):
        backend = MockGpioBackend()
        board = PinStream(backend, protected_pins={23, 24})
        pin = board.pin.d23 << HIGH
        self.assertTrue(pin.fail())
        self.assertEqual(backend.calls, [])

    def test_allow_pin_and_allow_all(self):
        backend = MockGpioBackend()
        board = PinStream(backend, protected_pins={23})
        board.allow_pin(23)
        self.assertTrue((board.pin.d23 << HIGH).good())
        board2 = PinStream(MockGpioBackend(), protected_pins={23},
                           allow_protected=True)
        self.assertTrue((board2.pin.d23 << HIGH).good())

    def test_sticky_fail_until_clear(self):
        backend = MockGpioBackend()
        board = PinStream(backend)
        pin = board.pin.d13 << 99  # 範囲外で fail
        self.assertTrue(pin.fail())
        calls = len(backend.calls)
        pin << HIGH  # sticky 中は操作しない
        self.assertEqual(len(backend.calls), calls)
        pin.clear()
        self.assertTrue(pin.good())
        pin << HIGH
        self.assertEqual(backend.outputs[13], HIGH)

    def test_clear_keeps_output_state(self):
        backend = MockGpioBackend()
        board = PinStream(backend)
        pin = board.pin.d13 << HIGH
        pin.clear()
        self.assertEqual(backend.outputs[13], HIGH)

    def test_backend_error_propagates_as_fail(self):
        backend = MockGpioBackend()
        board = PinStream(backend)
        backend.fail_next(RuntimeError("bus error"))
        pin = board.pin.d13 << HIGH
        self.assertTrue(pin.fail())
        self.assertIsInstance(pin.last_error, RuntimeError)
        pin.clear()
        self.assertTrue((pin << HIGH).good())

    def test_pin_number_validation(self):
        board = PinStream(MockGpioBackend())
        for bad in (-1, 28, 1.5, "13", True):
            with self.assertRaises(ValueError, msg=repr(bad)):
                board.pin[bad]
        self.assertEqual(board.pin[27].number, 27)
        board40 = PinStream(MockGpioBackend(), max_pin=40)
        self.assertEqual(board40.pin[40].number, 40)


class ServoTest(unittest.TestCase):
    def test_angle_to_pulse_boundaries(self):
        self.assertEqual(angle_to_pulse_us(0), 544)
        self.assertEqual(angle_to_pulse_us(90), 1472)
        self.assertEqual(angle_to_pulse_us(180), 2400)
        with self.assertRaises(ValueError):
            angle_to_pulse_us(-1)
        with self.assertRaises(ValueError):
            angle_to_pulse_us(181)

    def test_servo_pin_output_and_range_fail(self):
        backend = MockGpioBackend()
        board = PinStream(backend)
        self.assertTrue((board.servo.d6 << 90).good())
        self.assertEqual(backend.servo_pulses[6], 1472)
        pin = board.servo.d6 << 270
        self.assertTrue(pin.fail())
        self.assertEqual(backend.servo_pulses[6], 1472)  # 上書きされない


def make_fake_gpiod():
    """gpiod v2 API のモックモジュール。"""
    fake = types.SimpleNamespace()
    line = types.SimpleNamespace()
    line.Direction = enum.Enum("Direction", ["INPUT", "OUTPUT"])
    line.Value = enum.Enum("Value", ["INACTIVE", "ACTIVE"])
    line.Bias = enum.Enum("Bias", ["PULL_UP"])
    fake.line = line
    fake.LineSettings = lambda **kw: kw
    fake.requests = []

    class FakeRequest:
        def __init__(self, config):
            self.config = config
            self.values = {}

        def set_value(self, pin, value):
            self.values[pin] = value

        def get_value(self, pin):
            return self.values.get(pin, line.Value.INACTIVE)

        def release(self):
            self.values.clear()

    def request_lines(chip, consumer=None, config=None):
        req = FakeRequest(config)
        fake.requests.append((chip, consumer, config, req))
        return req

    fake.request_lines = request_lines
    return fake


class GpiodBackendTest(unittest.TestCase):
    def test_mock_module_calls(self):
        fake = make_fake_gpiod()
        backend = GpiodBackend(gpiod_module=fake)
        board = PinStream(backend)
        self.assertTrue((board.pin.d17 << HIGH).good())
        chip, consumer, config, req = fake.requests[0]
        self.assertEqual(chip, "/dev/gpiochip0")
        self.assertIn(17, config)
        self.assertEqual(req.values[17], fake.line.Value.ACTIVE)
        # 入力は別リクエストで読める
        self.assertEqual(board.input.d17.read(), LOW)

    def test_unsupported_operations_fail(self):
        backend = GpiodBackend(gpiod_module=make_fake_gpiod())
        board = PinStream(backend)
        self.assertTrue((board.pwm.d9 << 128).fail())
        self.assertTrue((board.servo.d6 << 90).fail())
        with self.assertRaises(BackendError):
            backend.read_analog(0)

    def test_invalid_module_rejected(self):
        with self.assertRaises(TypeError):
            GpiodBackend(gpiod_module=types.SimpleNamespace())


class VersionTest(unittest.TestCase):
    def test_version(self):
        self.assertEqual(pinstream.__version__, "0.1.0")


if __name__ == "__main__":
    unittest.main()
