# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["tensorflow", "safetensors", "numpy>=2"]
# ///
"""One-shot conversion of the old TF checkpoint to safetensors.

This script reads the TensorFlow 1.15 checkpoint of the handwriting model
``handwriting/checkpoints/model-17900`` and writes a PyTorch state dict to
``src/jingle_scribble/handwriting/assets/model.safetensors``. It also packs the
style primitives into ``styles.npz`` and ``styles.json``.

Weight mapping for the TF ``contrib.rnn.LSTMCell`` with ``forget_bias=1.0``:

    kernel: [input + hidden, 4 * hidden], gate order i, j, f, o
    bias:   [4 * hidden], with 1.0 added to the forget gate slice by TF

The PyTorch ``nn.LSTMCell`` uses gate order i, f, g, o, so each zero-axis
block is reordered from (i, j, f, o) to (i, f, j, o). The forget bias is
already inside the TF bias tensor, so the PyTorch ``bias_ih`` keeps it and
``bias_hh`` stays zero.

Run it in a throwaway environment:

    uv run --script scripts/convert_checkpoint.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import tensorflow as tf
from safetensors.numpy import save_file

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECKPOINT = REPO_ROOT / "handwriting" / "checkpoints" / "model-17900"
STYLES_DIR = REPO_ROOT / "handwriting" / "styles"
ASSETS_DIR = REPO_ROOT / "src" / "jingle_scribble" / "handwriting" / "assets"

LSTM_SIZE = 400

# TF cell variable prefix -> (PyTorch LSTM module name, input size)
LSTM_CELLS = [
    ("rnn/LSTMAttentionCell/lstm_cell", "lstm1", 76),
    ("rnn/LSTMAttentionCell/lstm_cell_1", "lstm2", 476),
    ("rnn/LSTMAttentionCell/lstm_cell_2", "lstm3", 476),
]

# TF dense variable prefix -> PyTorch linear module name
DENSE_LAYERS = [
    ("rnn/LSTMAttentionCell/attention", "attention"),
    ("rnn/gmm", "gmm"),
]


def load_tensors() -> dict[str, np.ndarray]:
    """Read every non-slot tensor from the checkpoint."""
    reader = tf.train.load_checkpoint(str(CHECKPOINT))
    tensors: dict[str, np.ndarray] = {}
    for name in sorted(reader.get_variable_to_shape_map()):
        if "/RMSProp" in name or name.startswith("Variable"):
            continue
        tensors[name] = reader.get_tensor(name)
    return tensors


def reorder_gates(block: np.ndarray) -> np.ndarray:
    """Reorder the trailing gate axis from (i, j, f, o) to (i, f, j, o)."""
    i, j, f, o = np.split(block, 4, axis=-1)
    return np.concatenate([i, f, j, o], axis=-1)


def convert_lstm(tensors: dict[str, np.ndarray], prefix: str, module: str, input_size: int) -> dict[str, np.ndarray]:
    """Convert one TF LSTMCell to PyTorch weight_ih/weight_hh/bias params.

    TF adds ``forget_bias=1.0`` to the forget gate at runtime, so the
    checkpoint bias does not contain it. The PyTorch ``bias_ih`` must add it
    on the forget slice, which is the second quarter in gate order i, f, g, o.
    """
    kernel = tensors[f"{prefix}/kernel"]
    bias = tensors[f"{prefix}/bias"]
    hidden = LSTM_SIZE
    if kernel.shape != (input_size + hidden, 4 * hidden):
        raise ValueError(f"unexpected kernel shape {kernel.shape} for {prefix}")
    if bias.shape != (4 * hidden,):
        raise ValueError(f"unexpected bias shape {bias.shape} for {prefix}")

    weight = reorder_gates(kernel)
    weight_ih = np.ascontiguousarray(weight[:input_size, :].T)
    weight_hh = np.ascontiguousarray(weight[input_size:, :].T)
    bias_ih = reorder_gates(bias)
    bias_ih[hidden : 2 * hidden] += 1.0
    bias_ih = np.ascontiguousarray(bias_ih)
    bias_hh = np.zeros_like(bias_ih)
    return {
        f"{module}.weight_ih": weight_ih,
        f"{module}.weight_hh": weight_hh,
        f"{module}.bias_ih": bias_ih,
        f"{module}.bias_hh": bias_hh,
    }


def convert_dense(tensors: dict[str, np.ndarray], prefix: str, module: str) -> dict[str, np.ndarray]:
    """Convert one TF dense layer to PyTorch weight/bias params."""
    weights = tensors[f"{prefix}/weights"]
    biases = tensors[f"{prefix}/biases"]
    return {
        f"{module}.weight": np.ascontiguousarray(weights.T),
        f"{module}.bias": np.ascontiguousarray(biases),
    }


def convert_model(tensors: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Build the full PyTorch state dict from the TF tensors."""
    state: dict[str, np.ndarray] = {}
    for prefix, module, input_size in LSTM_CELLS:
        state.update(convert_lstm(tensors, prefix, module, input_size))
    for prefix, module in DENSE_LAYERS:
        state.update(convert_dense(tensors, prefix, module))
    return state


def pack_styles() -> tuple[dict[str, np.ndarray], dict[str, str]]:
    """Pack the style strokes and chars into arrays and a JSON mapping."""
    strokes: dict[str, np.ndarray] = {}
    chars: dict[str, str] = {}
    for index in range(13):
        strokes_path = STYLES_DIR / f"style-{index}-strokes.npy"
        chars_path = STYLES_DIR / f"style-{index}-chars.npy"
        if not strokes_path.exists() or not chars_path.exists():
            continue
        strokes[str(index)] = np.load(strokes_path, allow_pickle=False)
        raw = np.load(chars_path, allow_pickle=False).tobytes()
        chars[str(index)] = raw.decode("utf-8")
    return strokes, chars


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    tensors = load_tensors()
    expected = {
        f"{prefix}/{suffix}" for prefix, _, _ in LSTM_CELLS for suffix in ("kernel", "bias")
    } | {f"{prefix}/{suffix}" for prefix, _ in DENSE_LAYERS for suffix in ("weights", "biases")}
    missing = expected - tensors.keys()
    unmapped = tensors.keys() - expected
    if missing:
        raise SystemExit(f"missing variables: {sorted(missing)}")
    if unmapped:
        raise SystemExit(f"unmapped variables: {sorted(unmapped)}")

    state = convert_model(tensors)
    save_file(state, str(ASSETS_DIR / "model.safetensors"))
    print(f"wrote {ASSETS_DIR / 'model.safetensors'} with {len(state)} tensors")

    strokes, chars = pack_styles()
    np.savez(ASSETS_DIR / "styles.npz", **strokes)
    (ASSETS_DIR / "styles.json").write_text(json.dumps(chars, indent=2), encoding="utf-8")
    print(f"wrote styles for {len(strokes)} handwriting styles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
