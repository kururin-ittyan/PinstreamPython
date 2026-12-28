"""libgpiod Python バインディング (gpiod モジュール, v2 API) 向け薄いアダプタ。

opt-in: このモジュールを import しただけでは gpiod を読み込まない。
GpiodBackend() 生成時に import し、無ければ分かりやすい ImportError を出す。

検証範囲: モック gpiod モジュールに対する構文・呼び出し確認まで (層①)。
Raspberry Pi 実機での動作確認 (層③) は未実施。

PWM / アナログ入力 / サーボパルスは libgpiod 単体では提供できないため
BackendError を投げる (Pin 側で fail 状態になる)。必要なら pigpio 等の
別バックエンドを同じ概念で追加する。
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from ..core import BackendError


class GpiodBackend:
    """gpiod v2 の request_lines をピンごとに保持する最小アダプタ。"""

    def __init__(
        self,
        chip_path: str = "/dev/gpiochip0",
        consumer: str = "pinstream",
        gpiod_module: Any = None,
    ) -> None:
        if gpiod_module is None:
            try:
                import gpiod as gpiod_module  # type: ignore[no-redef]
            except ImportError as error:
                raise ImportError(
                    "gpiod module not found. Install libgpiod Python bindings "
                    "(e.g. `pip install gpiod` or apt `python3-libgpiod`) "
                    "on the target board, or use MockGpioBackend for tests."
                ) from error
        if not hasattr(gpiod_module, "request_lines"):
            raise TypeError(
                "gpiod module has no request_lines (libgpiod v2 API required)"
            )
        self._gpiod = gpiod_module
        self._chip_path = chip_path
        self._consumer = consumer
        self._requests: Dict[Tuple[int, str], Any] = {}

    # --- 内部 ---
    def _request(self, pin: int, direction: str, pull_up: bool = False) -> Any:
        key = (pin, direction)
        if key in self._requests:
            return self._requests[key]
        gpiod = self._gpiod
        line = gpiod.line
        settings_kwargs: Dict[str, Any] = {
            "direction": (
                line.Direction.OUTPUT
                if direction == "output"
                else line.Direction.INPUT
            )
        }
        if direction == "input" and pull_up and hasattr(line, "Bias"):
            settings_kwargs["bias"] = line.Bias.PULL_UP
        request = gpiod.request_lines(
            self._chip_path,
            consumer=self._consumer,
            config={pin: gpiod.LineSettings(**settings_kwargs)},
        )
        self._requests[key] = request
        return request

    # --- GpioBackend 概念 ---
    def setup_output(self, pin: int) -> None:
        self._request(pin, "output")

    def setup_input(self, pin: int, pull_up: bool = False) -> None:
        self._request(pin, "input", pull_up)

    def write_digital(self, pin: int, value: int) -> None:
        request = self._request(pin, "output")
        active = self._gpiod.line.Value.ACTIVE
        inactive = self._gpiod.line.Value.INACTIVE
        request.set_value(pin, active if value else inactive)

    def read_digital(self, pin: int) -> Optional[int]:
        request = self._request(pin, "input")
        return 1 if request.get_value(pin) == self._gpiod.line.Value.ACTIVE else 0

    def write_pwm(self, pin: int, duty: float) -> None:
        raise BackendError("PWM is not supported by libgpiod backend")

    def read_analog(self, pin: int) -> Optional[float]:
        raise BackendError("analog input is not supported by libgpiod backend")

    def write_servo_pulse(self, pin: int, pulse_us: int) -> None:
        raise BackendError("servo pulse is not supported by libgpiod backend")

    def close(self) -> None:
        for request in self._requests.values():
            release = getattr(request, "release", None)
            if callable(release):
                release()
        self._requests.clear()
