"""Pinstream for Python 0.1.0 - core.

C++ 版 Pinstream の書き心地 (``pin::d13 << HIGH`` / ``pin::a0 >> val``) を
CPython で再現する最小プロトタイプ。依存は標準ライブラリのみ。

対応関係 (C++ 版 -> Python 版):
    pin::d13 << HIGH      -> board.pin.d13 << HIGH
    output::d13 << HIGH   -> board.output.d13 << HIGH
    input::a0 >> val      -> board.input.a0 >> sink   (sink.value に入る)
    pwm::d9 << 128        -> board.pwm.d9 << 128      (0..255) / << 0.5 (duty)
    servo::d6 << 90       -> board.servo.d6 << 90     (角度)

Python には変数への参照代入が無いため、入力は Sink / list / callable を
受け取る。直接値が欲しい場合は ``pin.read()`` を使う。

状態語彙は他 Stream と統一: good / fail / eof、sticky (明示 clear まで保持)。
clear() は状態のみリセットし、ピンの出力状態やバックエンドには触らない。
保護ピンへの操作は例外ではなく fail 状態になる (C++ 版の保護ピン拒否に相当。
明示許可でのみ解除)。バックエンド例外も fail に変換して last_error に残す。
"""

from __future__ import annotations

import enum
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol, Set, Union

HIGH = 1
LOW = 0


class State(enum.Flag):
    """ストリーム状態。他 Stream の good/fail/eof 語彙に対応する。"""

    GOOD = 0
    FAIL = enum.auto()
    EOF = enum.auto()


class BackendError(Exception):
    """バックエンドが操作を拒否・失敗したときに使う例外。"""


class GpioBackend(Protocol):
    """バックエンド概念 (薄い抽象)。実装は必要なメソッドだけ持てばよい。

    メソッドが無い・例外を投げた場合は Pin 側で fail 状態になる。
    """

    def setup_output(self, pin: int) -> None: ...
    def setup_input(self, pin: int, pull_up: bool = False) -> None: ...
    def write_digital(self, pin: int, value: int) -> None: ...
    def read_digital(self, pin: int) -> Optional[int]: ...
    def write_pwm(self, pin: int, duty: float) -> None: ...
    def read_analog(self, pin: int) -> Optional[float]: ...
    def write_servo_pulse(self, pin: int, pulse_us: int) -> None: ...


class MockGpioBackend:
    """ホストテスト用モック。状態記録と入力注入ができる。"""

    def __init__(self) -> None:
        self.calls: List[tuple] = []
        self.outputs: Dict[int, int] = {}
        self.pwm_duties: Dict[int, float] = {}
        self.servo_pulses: Dict[int, int] = {}
        self.digital_inputs: Dict[int, Optional[int]] = {}
        self.analog_inputs: Dict[int, Optional[float]] = {}
        self.modes: Dict[int, str] = {}
        self._fail_next: Optional[Exception] = None

    def fail_next(self, error: Optional[Exception] = None) -> None:
        """次のバックエンド呼び出しを失敗させる (エラー伝播テスト用)。"""
        self._fail_next = error or BackendError("injected failure")

    def _check(self, call: tuple) -> None:
        self.calls.append(call)
        if self._fail_next is not None:
            error, self._fail_next = self._fail_next, None
            raise error

    def setup_output(self, pin: int) -> None:
        self._check(("setup_output", pin))
        self.modes[pin] = "output"

    def setup_input(self, pin: int, pull_up: bool = False) -> None:
        self._check(("setup_input", pin, pull_up))
        self.modes[pin] = "pullup" if pull_up else "input"

    def write_digital(self, pin: int, value: int) -> None:
        self._check(("write_digital", pin, value))
        self.outputs[pin] = value

    def read_digital(self, pin: int) -> Optional[int]:
        self._check(("read_digital", pin))
        return self.digital_inputs.get(pin, LOW)

    def write_pwm(self, pin: int, duty: float) -> None:
        self._check(("write_pwm", pin, duty))
        self.pwm_duties[pin] = duty

    def read_analog(self, pin: int) -> Optional[float]:
        self._check(("read_analog", pin))
        return self.analog_inputs.get(pin, 0.0)

    def write_servo_pulse(self, pin: int, pulse_us: int) -> None:
        self._check(("write_servo_pulse", pin, pulse_us))
        self.servo_pulses[pin] = pulse_us


class Sink:
    """入力の受け皿。``pin >> sink`` で sink.value に値が入る。"""

    def __init__(self) -> None:
        self.value: Any = None


def angle_to_pulse_us(
    angle: float,
    min_pulse_us: int = 544,
    max_pulse_us: int = 2400,
    min_angle: float = 0.0,
    max_angle: float = 180.0,
) -> int:
    """サーボ角度 -> パルス幅 (us) の純粋関数。範囲外は ValueError。

    既定値は Arduino Servo ライブラリの 544..2400us に対応する。
    実サーボ駆動のタイミング保証はバックエンド側の責務で、本関数は換算のみ。
    """
    if not (min_angle <= angle <= max_angle):
        raise ValueError(
            "angle %r out of range [%r, %r]" % (angle, min_angle, max_angle)
        )
    ratio = (angle - min_angle) / (max_angle - min_angle)
    return int(round(min_pulse_us + ratio * (max_pulse_us - min_pulse_us)))


class Pin:
    """モード付きピンオブジェクト。<< で出力、>> で入力。"""

    def __init__(self, board: "PinStream", number: int, mode: str) -> None:
        self._board = board
        self.number = number
        self.mode = mode
        self._state = State.GOOD
        self.last_error: Optional[Exception] = None

    # --- 状態 ---
    @property
    def state(self) -> State:
        return self._state

    def good(self) -> bool:
        return self._state is State.GOOD

    def fail(self) -> bool:
        return bool(self._state & State.FAIL)

    def eof(self) -> bool:
        return bool(self._state & State.EOF)

    def clear(self) -> "Pin":
        """状態のみリセットする (出力状態・バックエンドには触らない)。"""
        self._state = State.GOOD
        self.last_error = None
        return self

    def _set_fail(self, error: Optional[Exception] = None) -> None:
        self._state |= State.FAIL
        if error is not None:
            self.last_error = error

    def _operable(self) -> bool:
        """操作可能か。sticky fail 中・保護ピン未許可なら fail にして False。"""
        if self.fail():
            return False
        if self._board.is_protected(self.number):
            self._set_fail(
                BackendError("pin %d is protected" % self.number)
            )
            return False
        return True

    def _call(self, method: str, *args: Any) -> Any:
        fn = getattr(self._board.backend, method, None)
        if fn is None:
            raise BackendError("backend has no %s" % method)
        return fn(self.number, *args)

    # --- 出力 ---
    def __lshift__(self, value: Union[int, float, bool]) -> "Pin":
        if not self._operable():
            return self
        try:
            if self.mode in ("pin", "output"):
                if isinstance(value, bool):
                    value = int(value)
                if value not in (HIGH, LOW):
                    raise ValueError("digital value must be HIGH/LOW: %r" % (value,))
                self._call("setup_output")
                self._call("write_digital", int(value))
            elif self.mode == "pwm":
                duty = self._pwm_duty(value)
                self._call("setup_output")
                self._call("write_pwm", duty)
            elif self.mode == "servo":
                pulse = angle_to_pulse_us(float(value))
                self._call("setup_output")
                self._call("write_servo_pulse", pulse)
            else:
                raise BackendError("mode %r is not writable" % self.mode)
        except Exception as error:  # バックエンド例外・範囲外は fail に変換
            self._set_fail(error)
        return self

    @staticmethod
    def _pwm_duty(value: Union[int, float, bool]) -> float:
        """PWM 値の意味論: int は 0..255 (C++ analogWrite)、float は duty 0.0..1.0。

        範囲外はクランプせず ValueError (-> fail)。黙って丸めない。
        """
        if isinstance(value, bool):
            raise ValueError("pwm value must be int 0..255 or float 0.0..1.0")
        if isinstance(value, int):
            if not 0 <= value <= 255:
                raise ValueError("pwm int out of range 0..255: %r" % (value,))
            return value / 255.0
        duty = float(value)
        if not 0.0 <= duty <= 1.0:
            raise ValueError("pwm duty out of range 0.0..1.0: %r" % (value,))
        return duty

    # --- 入力 ---
    def read(self) -> Optional[Union[int, float]]:
        """直接読み取り。fail/eof 時は None。"""
        if not self._operable():
            return None
        try:
            if self.mode in ("pin", "input", "pullup", "dinput"):
                self._call("setup_input", self.mode == "pullup")
                raw = self._call("read_digital")
                if raw is None:
                    self._state |= State.EOF | State.FAIL
                    return None
                return HIGH if raw else LOW
            if self.mode == "analog":
                self._call("setup_input", False)
                level = self._call("read_analog")
                if level is None:
                    self._state |= State.EOF | State.FAIL
                    return None
                if not 0.0 <= float(level) <= 1.0:
                    raise ValueError("analog level out of range: %r" % (level,))
                max_code = (1 << self._board.adc_bits) - 1
                return int(round(float(level) * max_code))
            raise BackendError("mode %r is not readable" % self.mode)
        except Exception as error:
            self._set_fail(error)
            return None

    def __rshift__(
        self, target: Union[Sink, list, Callable[[Any], None]]
    ) -> "Pin":
        value = self.read()
        if value is not None:
            if isinstance(target, Sink):
                target.value = value
            elif isinstance(target, list):
                target.append(value)
            elif callable(target):
                target(value)
            else:
                self._set_fail(
                    TypeError(">> target must be Sink, list or callable")
                )
        return self

    def __repr__(self) -> str:
        return "<Pin %s.%d state=%s>" % (self.mode, self.number, self._state.name)


class _ModeNamespace:
    """board.pin.d13 のような C++ 版名前空間風アクセス。"""

    def __init__(self, board: "PinStream", mode: str) -> None:
        self._board = board
        self._mode = mode

    def __getattr__(self, name: str) -> Pin:
        if len(name) >= 2 and name[0] in "da" and name[1:].isdigit():
            return self._board._make_pin(int(name[1:]), self._mode)
        raise AttributeError(name)

    def __getitem__(self, number: int) -> Pin:
        return self._board._make_pin(number, self._mode)


class PinStream:
    """ボード (バックエンド＋保護ピン＋ピン番号範囲) の束。

    protected_pins: 操作を拒否するピン番号集合 (内部ピン保護)。
    allow_protected: True で全保護を解除 (C++ 版 PINSTREAM_ALLOW_* 相当)。
        個別解除は allow_pin()。
    max_pin: 妥当なピン番号の上限 (既定 27 = Raspberry Pi BCM GPIO)。
    adc_bits: アナログ入力の分解能 (既定 10 = C++ 版 analogRead 相当)。
    """

    def __init__(
        self,
        backend: GpioBackend,
        protected_pins: Iterable[int] = (),
        allow_protected: bool = False,
        max_pin: int = 27,
        adc_bits: int = 10,
    ) -> None:
        self.backend = backend
        self.max_pin = max_pin
        self.adc_bits = adc_bits
        self._protected: Set[int] = set(protected_pins)
        self._allowed: Set[int] = set()
        self._allow_all = allow_protected
        self._pins: Dict[tuple, Pin] = {}
        # C++ 版モード名前空間に対応
        self.pin = _ModeNamespace(self, "pin")
        self.output = _ModeNamespace(self, "output")
        self.input = _ModeNamespace(self, "input")
        self.pullup = _ModeNamespace(self, "pullup")
        self.dinput = _ModeNamespace(self, "dinput")
        self.pwm = _ModeNamespace(self, "pwm")
        self.servo = _ModeNamespace(self, "servo")
        self.analog = _ModeNamespace(self, "analog")

    def _validate(self, number: Any) -> int:
        if isinstance(number, bool) or not isinstance(number, int):
            raise ValueError("pin number must be int: %r" % (number,))
        if not 0 <= number <= self.max_pin:
            raise ValueError(
                "pin number out of range 0..%d: %r" % (self.max_pin, number)
            )
        return number

    def _make_pin(self, number: int, mode: str) -> Pin:
        number = self._validate(number)
        key = (number, mode)
        if key not in self._pins:
            self._pins[key] = Pin(self, number, mode)
        return self._pins[key]

    def is_protected(self, number: int) -> bool:
        if self._allow_all or number in self._allowed:
            return False
        return number in self._protected

    def allow_pin(self, number: int) -> None:
        """保護ピンを個別に明示許可する。"""
        self._allowed.add(self._validate(number))

    def protect_pin(self, number: int) -> None:
        self._protected.add(self._validate(number))
        self._allowed.discard(number)
