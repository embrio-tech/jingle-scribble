from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import torch
from safetensors.numpy import load_file

from jingle_scribble.handwriting.alphabet import ALPHABET_SIZE
from jingle_scribble.handwriting.model import (
    LSTMAttentionCell,
    load_state_dict,
    numpy_state_dict_to_torch,
    select_state,
    zero_state,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLDEN = REPO_ROOT / "tests" / "golden" / "teacher_forced.npz"
WEIGHTS = REPO_ROOT / "src" / "jingle_scribble" / "handwriting" / "assets" / "model.safetensors"

pytestmark = pytest.mark.golden


@pytest.fixture(scope="module")
def golden() -> dict[str, np.ndarray]:
    assert GOLDEN.exists(), "run scripts/make_golden.py first"
    return dict(np.load(GOLDEN))


@pytest.fixture(scope="module")
def model() -> LSTMAttentionCell:
    assert WEIGHTS.exists(), "run scripts/convert_checkpoint.py first"
    net = LSTMAttentionCell()
    load_state_dict(numpy_state_dict_to_torch(load_file(str(WEIGHTS))), net)
    net.eval()
    return net


def test_teacher_forced_matches_tf(model: LSTMAttentionCell, golden: dict[str, np.ndarray]) -> None:
    x = torch.from_numpy(golden["x"])
    c = torch.from_numpy(golden["c"]).long()
    c_len = torch.from_numpy(golden["c_len"]).long()
    x_len = torch.from_numpy(golden["x_len"]).long()
    bias = torch.from_numpy(golden["bias"])

    attention_values = torch.nn.functional.one_hot(c, ALPHABET_SIZE).float()
    state = zero_state(x.shape[0], c.shape[1], device=torch.device("cpu"))

    outputs = []
    for step in range(x.shape[1]):
        valid = (step < x_len).unsqueeze(1).to(x.dtype)
        hidden, new_state, _ = model(x[:, step], state, attention_values, c_len, bias)
        state = select_state(state, new_state, valid)
        outputs.append(hidden * valid)

    result = torch.stack(outputs, dim=1).detach().numpy()
    np.testing.assert_allclose(result, golden["outputs"], atol=1e-4)


def test_parse_parameters_matches_tf(
    model: LSTMAttentionCell, golden: dict[str, np.ndarray]
) -> None:
    x = torch.from_numpy(golden["x"])
    c = torch.from_numpy(golden["c"]).long()
    c_len = torch.from_numpy(golden["c_len"]).long()
    bias = torch.from_numpy(golden["bias"])
    attention_values = torch.nn.functional.one_hot(c, ALPHABET_SIZE).float()
    state = zero_state(x.shape[0], c.shape[1], device=torch.device("cpu"))
    for step in range(x.shape[1]):
        _, state, _ = model(x[:, step], state, attention_values, c_len, bias)

    pis, mus, sigmas, rhos, es = model.parse_parameters(state.h3, bias)
    np.testing.assert_allclose(pis.detach().numpy(), golden["pis"], atol=1e-4)
    np.testing.assert_allclose(mus.detach().numpy(), golden["mus"], atol=1e-4)
    np.testing.assert_allclose(sigmas.detach().numpy(), golden["sigmas"], atol=1e-4)
    np.testing.assert_allclose(rhos.detach().numpy(), golden["rhos"], atol=1e-4)
    np.testing.assert_allclose(es.detach().numpy(), golden["es"], atol=1e-4)
    np.testing.assert_allclose(state.h3.detach().numpy(), golden["final_h3"], atol=1e-4)
