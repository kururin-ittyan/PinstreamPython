# Pinstream for Python 0.1.0

> **検証状況（冒頭明記）: 実機・実環境未検証。** ホスト上の
> unittest と gpiod のモック確認までが検証範囲で、実 libgpiod
> 環境での import・呼び出し、Raspberry Pi 等の実機確認はいずれも
> 未実施。モック確認は実環境確認ではない。

C++ 版 Pinstream の書き心地（`<<` / `>>`）を CPython で再現する
ライブラリ。依存は標準ライブラリのみ、型ヒント付き。
MicroPython は互換サブセットとして将来検討（今回は対象外）。

Arduino ライブラリではないため `library.properties` は入れず、
Python パッケージ構成（`pyproject.toml`、src レイアウト）とした。

**インストール:** PyPI 配布名・import 名とも `pinstream`。

```bash
pip install pinstream
# 実ハードウェア用 libgpiod バックエンドを使う場合:
pip install "pinstream[gpiod]"
```

## 使い方

```python
from pinstream import PinStream, MockGpioBackend, Sink, HIGH, LOW

board = PinStream(MockGpioBackend(), protected_pins={23, 24})

board.pin.d13 << HIGH          # C++: pin::d13 << HIGH
board.output.d13 << LOW        # C++: output::d13 << LOW
board.pwm.d9 << 128            # C++: pwm::d9 << 128 (0..255)
board.pwm.d9 << 0.5            # duty 0.0..1.0 でも可
board.servo.d6 << 90           # C++: servo::d6 << 90 (角度)

sink = Sink()
board.input.d2 >> sink         # C++: input::d2 >> val
print(sink.value)
value = board.analog.a0.read() # アナログ入力 (既定 10bit、0..1023)
```

実ハードウェア（Raspberry Pi 等、libgpiod。opt-in、実機未検証）:

```python
from pinstream import PinStream, HIGH
from pinstream.backends.gpiod_backend import GpiodBackend

board = PinStream(GpiodBackend("/dev/gpiochip0"))
board.pin.d17 << HIGH
```

## 意味論（他 Stream と統一）

- 状態語彙は `good` / `fail` / `eof`、sticky。`clear()` は状態のみリセット
  （出力状態・バックエンドには触らない）。
- 保護ピンへの操作は例外ではなく fail 状態になり、バックエンドを呼ばない。
  解除は `PinStream(..., allow_protected=True)`（C++ 版 `PINSTREAM_ALLOW_*` 相当）
  または `board.allow_pin(n)` の明示許可のみ。
- PWM は int 0..255（C++ `analogWrite` 相当）または float duty 0.0..1.0。
  範囲外はクランプせず fail（黙って丸めない）。
- サーボは角度→パルス幅換算（`angle_to_pulse_us`、既定 544..2400us）の
  純粋関数＋バックエンド出力まで。実サーボ駆動のタイミング保証はしない。
- バックエンド例外は fail に変換し `pin.last_error` に残す。
- 入力でデータ無し（バックエンドが None）は `eof | fail`。
- ピン番号の妥当性（既定 0..27、BCM 想定）は生成時に `ValueError` で拒否
  （C++ 版のコンパイル時拒否に対応する実行時チェック）。
- Python には変数への参照代入が無いため `>>` の受け皿は `Sink` / `list` /
  callable。直接値は `pin.read()`。

## 構成

| パス | 内容 |
| :--- | :--- |
| `src/pinstream/__init__.py` | 公開 API（`__version__ = "0.1.0"`） |
| `src/pinstream/core.py` | Pin / PinStream / 状態 / MockGpioBackend / サーボ換算 |
| `src/pinstream/backends/gpiod_backend.py` | libgpiod (gpiod v2) 薄いアダプタ（opt-in）。PWM/アナログ/サーボは非対応で fail |
| `tests/test_pinstream.py` | unittest（依存なし、gpiod はモック確認まで） |
| `examples/basic_mock.py` | モックバックエンドの実行例 |
| `examples/gpiod_basic.py` | 実ハードウェア例（実機未検証） |

## 検証

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
PYTHONPATH=src python3 examples/basic_mock.py
```

- ①ホスト: unittest 全通過（デジタル入出力、PWM 範囲と fail
  意味論、保護ピン拒否と許可、sticky と clear、バックエンド
  エラー伝播、サーボ換算境界、ピン番号検証、gpiod モック
  モジュールへの呼び出し確認、バージョン整合）。
- ①ホスト（gpiod 不在時）: `GpiodBackend()` がインストール方法を
  含む `ImportError` を出すことを確認。
- ②実環境: **未実施**（実 libgpiod 環境での import・呼び出しは
  未確認）。
- ③実機: **未実施**（Raspberry Pi 実機確認なし）。

## ライセンス

Low Copyright Custom License v2.4（`LICENSE`、Pinstream 版の
名前のみ Pinstream for Python へ置換）。日本語が優先言語。
