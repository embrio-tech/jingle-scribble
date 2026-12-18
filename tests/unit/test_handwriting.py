from __future__ import annotations

import numpy as np
import pytest
import torch

from jingle_scribble.handwriting.alphabet import ALPHABET_SIZE, SymbolError
from jingle_scribble.handwriting.model import (
    LSTMAttentionCell,
    numpy_state_dict_to_torch,
    zero_state,
)
from jingle_scribble.handwriting.sampler import SampleRequest, sample
from jingle_scribble.handwriting.styles import get_style
from jingle_scribble.handwriting.synthesizer import (
    HandwritingSpec,
    HandwritingSynthesizer,
    resolve_device,
)
from jingle_scribble.handwriting.weights import load_model


@pytest.fixture(scope="module")
def model() -> LSTMAttentionCell:
    return load_model()


@pytest.fixture(scope="module")
def synth() -> HandwritingSynthesizer:
    return HandwritingSynthesizer(device=torch.device("cpu"))


def test_resolve_device_unknown_falls_back() -> None:
    assert resolve_device("auto") in {
        torch.device("cpu"),
        torch.device("mps"),
        torch.device("cuda"),
    }


def test_model_state_dict_roundtrip(model: LSTMAttentionCell) -> None:
    state = {k: v.numpy() for k, v in model.state_dict().items()}
    converted = numpy_state_dict_to_torch(state)
    assert set(converted) == set(state)
    assert all(isinstance(value, torch.Tensor) for value in converted.values())


def test_sample_shapes_and_finiteness(model: LSTMAttentionCell) -> None:
    requests = [SampleRequest(text="hello", bias=0.6)]
    result = sample(model, requests, prime=False)
    assert len(result) == 1
    assert result[0].ndim == 2
    assert result[0].shape[1] == 3
    assert np.isfinite(result[0]).all()


def test_sample_seed_is_deterministic(model: LSTMAttentionCell) -> None:
    requests = [SampleRequest(text="hello", bias=0.6)]
    gen_a = torch.Generator().manual_seed(7)
    gen_b = torch.Generator().manual_seed(7)
    first = sample(model, requests, prime=False, generator=gen_a)[0]
    second = sample(model, requests, prime=False, generator=gen_b)[0]
    np.testing.assert_allclose(first, second)


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_bias_reduces_variance(model: LSTMAttentionCell, seed: int) -> None:
    style = get_style(5)
    low = sample(
        model,
        [SampleRequest(text="sample text", style=style, bias=0.0)],
        prime=True,
        generator=torch.Generator().manual_seed(seed),
    )[0]
    high = sample(
        model,
        [SampleRequest(text="sample text", style=style, bias=2.0)],
        prime=True,
        generator=torch.Generator().manual_seed(seed),
    )[0]
    low_std = float(np.abs(np.diff(low[:, :2], axis=0)).mean())
    high_std = float(np.abs(np.diff(high[:, :2], axis=0)).mean())
    assert high_std <= low_std


def test_synthesize_with_empty_line(synth: HandwritingSynthesizer) -> None:
    lines = ["hello", "", "world"]
    strokes = synth.synthesize(lines, HandwritingSpec(style=5, bias=0.6, seed=1))
    assert len(strokes) == 3
    assert strokes[1].coords.shape[0] == 0
    assert strokes[0].coords.shape[1] == 3


def test_synthesize_rejects_unknown_char(synth: HandwritingSynthesizer) -> None:
    with pytest.raises(SymbolError):
        synth.synthesize(["café"], HandwritingSpec(style=5))


def test_termination_condition_shape(model: LSTMAttentionCell) -> None:
    state = zero_state(2, 5, device=torch.device("cpu"))
    lengths = torch.tensor([5, 5])
    bias = torch.tensor([0.5, 0.5])
    mask = model.termination_condition(state, lengths, bias, None)
    assert mask.shape == (2,)
    assert mask.dtype == torch.bool
    assert not bool(mask.any())


def test_termination_condition_past_final_char(model: LSTMAttentionCell) -> None:
    state = zero_state(2, 5, device=torch.device("cpu"))
    state.phi[:, 4] = 10.0
    lengths = torch.tensor([3, 3])
    bias = torch.tensor([0.5, 0.5])
    mask = model.termination_condition(state, lengths, bias, None)
    assert bool(mask.all())


def test_zero_state_char_len() -> None:
    state = zero_state(3, 7, device=torch.device("cpu"))
    assert state.phi.shape == (3, 7)
    assert state.w.shape == (3, ALPHABET_SIZE)
