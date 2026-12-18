"""Sampling loop that turns text lines into stroke offsets.

This is the PyTorch port of ``Hand._sample`` plus the ``rnn_ops.rnn_free_run``
and ``primed_sample`` semantics. Each batch row is one line. A primed row is
teacher-forced over the style strokes first, then freed to run.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import torch

from .alphabet import ALPHABET_SIZE, encode_ascii
from .model import CellState, LSTMAttentionCell, select_state, zero_state

if TYPE_CHECKING:
    from .styles import Style

MAX_PRIME_STROKE_LEN = 1200
MAX_PRIME_CHAR_LEN = 120
STEPS_PER_CHAR = 40
DEFAULT_BIAS = 0.5


@dataclass
class SampleRequest:
    """One line to sample, with its optional style priming."""

    text: str
    style: Style | None = None
    bias: float = DEFAULT_BIAS


def _prepare_inputs(
    requests: list[SampleRequest],
    device: torch.device,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
    """Build the char tensor, char lengths, and style stroke tensor."""
    batch = len(requests)
    x_prime = torch.zeros(batch, MAX_PRIME_STROKE_LEN, 3, device=device)
    x_prime_len = torch.zeros(batch, dtype=torch.long, device=device)
    chars = torch.zeros(batch, MAX_PRIME_CHAR_LEN, dtype=torch.long, device=device)
    chars_len = torch.zeros(batch, dtype=torch.long, device=device)
    for row, request in enumerate(requests):
        if request.style is not None:
            style_chars = request.style.chars + " " + request.text
            encoded = encode_ascii(style_chars)
            strokes = request.style.strokes
            length = min(len(strokes), MAX_PRIME_STROKE_LEN)
            x_prime[row, :length, :] = torch.from_numpy(strokes[:length]).float().to(device)
            x_prime_len[row] = length
        else:
            encoded = encode_ascii(request.text)
        length = min(len(encoded), MAX_PRIME_CHAR_LEN)
        chars[row, :length] = torch.tensor(encoded[:length], dtype=torch.long, device=device)
        chars_len[row] = length
    return chars, chars_len, x_prime, x_prime_len


def _prime(  # noqa: PLR0913, PLR0917
    model: LSTMAttentionCell,
    x_prime: torch.Tensor,
    x_prime_len: torch.Tensor,
    attention_values: torch.Tensor,
    chars_len: torch.Tensor,
    bias: torch.Tensor,
) -> CellState:
    """Teacher-force a batch over the style strokes and return the last state."""
    batch, steps, _ = x_prime.shape
    state = zero_state(batch, attention_values.shape[1], device=x_prime.device)
    with torch.inference_mode():
        for step in range(steps):
            valid = (step < x_prime_len).unsqueeze(1).to(x_prime.dtype)
            if not bool(valid.any()):
                break
            _, new_state, _ = model(x_prime[:, step], state, attention_values, chars_len, bias)
            state = select_state(state, new_state, valid)
    return state


def _free_run(  # noqa: PLR0913, PLR0917
    model: LSTMAttentionCell,
    state: CellState,
    attention_values: torch.Tensor,
    chars_len: torch.Tensor,
    bias: torch.Tensor,
    max_steps: int,
    generator: torch.Generator | None,
) -> torch.Tensor:
    """Run the model free, feeding each output back as the next input.

    This mirrors ``rnn_ops.rnn_free_run``. The first cell input is
    ``output_function(initial_state)``. At each step the cell advances the
    state, the emitted value is ``output_function(new_state)``, and the next
    step uses that emitted value as its input. A finished row emits zeros and
    keeps its state frozen.
    """
    batch = attention_values.shape[0]
    device = attention_values.device

    with torch.inference_mode():
        offsets, eos, _ = model.parse_attributes(state, bias, generator)
        current_input = torch.cat([offsets, eos], dim=1)
        outputs: list[torch.Tensor] = []
        finished = torch.zeros(batch, dtype=torch.bool, device=device)
        for _ in range(max_steps):
            _, new_state, _ = model(current_input, state, attention_values, chars_len, bias)
            offsets, eos, _ = model.parse_attributes(new_state, bias, generator)
            emit = torch.cat([offsets, eos], dim=1)
            emit = torch.where(finished.unsqueeze(1), torch.zeros_like(emit), emit)
            outputs.append(emit)

            terminated = model.termination_condition(new_state, chars_len, bias, generator)
            finished = finished | terminated
            if bool(finished.all()):
                break

            state = select_state(state, new_state, (~finished).float())
            current_input = emit

    if not outputs:
        return torch.zeros(batch, 0, 3, device=device)
    return torch.stack(outputs, dim=1)


def sample(
    model: LSTMAttentionCell,
    requests: list[SampleRequest],
    *,
    prime: bool,
    generator: torch.Generator | None = None,
    device: torch.device | None = None,
) -> list[np.ndarray]:
    """Sample stroke offsets for each request.

    Args:
        model: The handwriting model, in eval mode.
        requests: One request per line.
        prime: When True, teacher-force the style strokes before free running.
        generator: Optional torch generator for reproducible output.
        device: Device of the model. Defaults to CPU.

    Returns:
        One ``[time, 3]`` float array per request, with all-zero rows removed.
    """
    if not requests:
        return []
    target = device or torch.device("cpu")
    chars, chars_len, x_prime, x_prime_len = _prepare_inputs(requests, target)
    attention_values = torch.nn.functional.one_hot(chars, ALPHABET_SIZE).float()
    bias = torch.tensor([request.bias for request in requests], dtype=torch.float32, device=target)

    max_steps = STEPS_PER_CHAR * max(len(request.text) for request in requests)

    if prime:
        state = _prime(model, x_prime, x_prime_len, attention_values, chars_len, bias)
    else:
        state = zero_state(len(requests), chars.shape[1], device=target)

    samples = _free_run(model, state, attention_values, chars_len, bias, max_steps, generator)
    result: list[np.ndarray] = []
    array = samples.cpu().numpy()
    for row in range(array.shape[0]):
        sample = array[row]
        result.append(sample[~np.all(sample == 0.0, axis=1)])
    return result
