# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["tensorflow"]
# ///
"""Print every variable in the old TF checkpoint, with shape and dtype."""

from __future__ import annotations

import sys

import tensorflow as tf


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "handwriting/checkpoints/model-17900"
    reader = tf.train.load_checkpoint(path)
    for name, shape in sorted(reader.get_variable_to_shape_map().items()):
        tensor = reader.get_tensor(name)
        print(f"{name}\t{shape}\t{tensor.dtype}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
