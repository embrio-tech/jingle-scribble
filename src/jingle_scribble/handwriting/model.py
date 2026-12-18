"""PyTorch port of the TF ``LSTMAttentionCell`` handwriting model.

The architecture and constants match the original ``handwriting/rnn_cell.py``
from sjvasquez/handwriting-synthesis. Weights come from a converted
``safetensors`` file that keeps the original naming scheme (``lstm1`` is the
TF ``lstm_cell``, ``lstm2`` is ``lstm_cell_1``, ``lstm3`` is ``lstm_cell_2``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import torch
from torch import Tensor, nn

from .alphabet import ALPHABET_SIZE

if TYPE_CHECKING:
    import numpy as np

LSTM_SIZE = 400
OUTPUT_MIXTURE_COMPONENTS = 20
ATTENTION_MIXTURE_COMPONENTS = 10
WINDOW_SIZE = ALPHABET_SIZE
OUTPUT_UNITS = 6 * OUTPUT_MIXTURE_COMPONENTS + 1
MIN_MIXTURE_WEIGHT = 0.01

# Input sizes of the three stacked LSTM cells.
LSTM1_INPUT_SIZE = 3 + WINDOW_SIZE
LSTM2_INPUT_SIZE = 3 + LSTM_SIZE + WINDOW_SIZE


@dataclass
class CellState:
    """Recurrent state of the handwriting model at one timestep."""

    h1: Tensor
    c1: Tensor
    h2: Tensor
    c2: Tensor
    h3: Tensor
    c3: Tensor
    alpha: Tensor
    beta: Tensor
    kappa: Tensor
    w: Tensor
    phi: Tensor

    def detach(self) -> CellState:
        """Return a detached copy, without autograd history."""
        return CellState(
            h1=self.h1.detach(),
            c1=self.c1.detach(),
            h2=self.h2.detach(),
            c2=self.c2.detach(),
            h3=self.h3.detach(),
            c3=self.c3.detach(),
            alpha=self.alpha.detach(),
            beta=self.beta.detach(),
            kappa=self.kappa.detach(),
            w=self.w.detach(),
            phi=self.phi.detach(),
        )


def zero_state(batch_size: int, char_len: int, *, device: torch.device) -> CellState:
    """Return the all-zero initial state for a batch."""
    zeros_lstm = [torch.zeros(batch_size, LSTM_SIZE, device=device) for _ in range(6)]
    return CellState(
        h1=zeros_lstm[0],
        c1=zeros_lstm[1],
        h2=zeros_lstm[2],
        c2=zeros_lstm[3],
        h3=zeros_lstm[4],
        c3=zeros_lstm[5],
        alpha=torch.zeros(batch_size, ATTENTION_MIXTURE_COMPONENTS, device=device),
        beta=torch.zeros(batch_size, ATTENTION_MIXTURE_COMPONENTS, device=device),
        kappa=torch.zeros(batch_size, ATTENTION_MIXTURE_COMPONENTS, device=device),
        w=torch.zeros(batch_size, WINDOW_SIZE, device=device),
        phi=torch.zeros(batch_size, char_len, device=device),
    )


def select_state(old: CellState, new: CellState, valid: Tensor) -> CellState:
    """Copy new state into old state where ``valid`` is True, per row.

    This freezes finished rows, as the original ``raw_rnn`` did.
    """
    mask = valid.bool().view(-1, 1)
    return CellState(
        h1=torch.where(mask, new.h1, old.h1),
        c1=torch.where(mask, new.c1, old.c1),
        h2=torch.where(mask, new.h2, old.h2),
        c2=torch.where(mask, new.c2, old.c2),
        h3=torch.where(mask, new.h3, old.h3),
        c3=torch.where(mask, new.c3, old.c3),
        alpha=torch.where(mask, new.alpha, old.alpha),
        beta=torch.where(mask, new.beta, old.beta),
        kappa=torch.where(mask, new.kappa, old.kappa),
        w=torch.where(mask, new.w, old.w),
        phi=torch.where(mask, new.phi, old.phi),
    )


class LSTMAttentionCell(nn.Module):
    """Three stacked LSTMs with a Gaussian attention window and a GMM head."""

    def __init__(self) -> None:
        super().__init__()
        self.lstm1 = nn.LSTMCell(LSTM1_INPUT_SIZE, LSTM_SIZE)
        self.lstm2 = nn.LSTMCell(LSTM2_INPUT_SIZE, LSTM_SIZE)
        self.lstm3 = nn.LSTMCell(LSTM2_INPUT_SIZE, LSTM_SIZE)
        self.attention = nn.Linear(3 + WINDOW_SIZE + LSTM_SIZE, 3 * ATTENTION_MIXTURE_COMPONENTS)
        self.gmm = nn.Linear(LSTM_SIZE, OUTPUT_UNITS)

    def forward(
        self,
        inputs: Tensor,
        state: CellState,
        attention_values: Tensor,
        attention_lengths: Tensor,
        bias: Tensor,
    ) -> tuple[Tensor, CellState, list[Tensor]]:
        """Run one timestep.

        Args:
            inputs: Offsets of shape ``[batch, 3]``.
            state: Previous ``CellState``.
            attention_values: One-hot chars of shape ``[batch, char_len, alphabet]``.
            attention_lengths: Valid char counts of shape ``[batch]``.
            bias: Sampling bias of shape ``[batch]``.

        Returns:
            A tuple of the new hidden state, the new ``CellState``, and the
            parsed GMM parameters ``[pis, mus, sigmas, rhos, es]``.
        """
        char_len = attention_values.shape[1]

        s1_in = torch.cat([state.w, inputs], dim=1)
        h1, c1 = self.lstm1(s1_in, (state.h1, state.c1))

        attention_inputs = torch.cat([state.w, inputs, h1], dim=1)
        attention_params = self.attention(attention_inputs)
        alpha, beta, kappa = torch.chunk(torch.nn.functional.softplus(attention_params), 3, dim=1)
        kappa = state.kappa + kappa / 25.0
        beta = beta.clamp(min=0.01)

        kappa_exp = kappa.unsqueeze(2)
        alpha_exp = alpha.unsqueeze(2)
        beta_exp = beta.unsqueeze(2)
        u = torch.arange(char_len, dtype=torch.float32, device=inputs.device).view(1, 1, char_len)
        phi = (alpha_exp * torch.exp(-((kappa_exp - u) ** 2) / beta_exp)).sum(dim=1)

        sequence_mask = (
            torch.arange(char_len, device=inputs.device).view(1, char_len)
            < attention_lengths.view(-1, 1)
        ).to(inputs.dtype)
        w = (phi.unsqueeze(2) * attention_values * sequence_mask.unsqueeze(2)).sum(dim=1)

        s2_in = torch.cat([inputs, h1, w], dim=1)
        h2, c2 = self.lstm2(s2_in, (state.h2, state.c2))

        s3_in = torch.cat([inputs, h2, w], dim=1)
        h3, c3 = self.lstm3(s3_in, (state.h3, state.c3))

        new_state = CellState(
            h1=h1,
            c1=c1,
            h2=h2,
            c2=c2,
            h3=h3,
            c3=c3,
            alpha=alpha,
            beta=beta,
            kappa=kappa,
            w=w,
            phi=phi,
        )
        params = self.parse_parameters(h3, bias)
        return h3, new_state, params

    def parse_parameters(self, h3: Tensor, bias: Tensor) -> list[Tensor]:
        """Split the GMM head output into mixture parameters."""
        gmm_params = self.gmm(h3)
        return self._parse_parameters(gmm_params, bias)

    def _parse_parameters(self, gmm_params: Tensor, bias: Tensor) -> list[Tensor]:
        pis, sigmas, rhos, mus, es = torch.split(
            gmm_params,
            [
                OUTPUT_MIXTURE_COMPONENTS,
                2 * OUTPUT_MIXTURE_COMPONENTS,
                OUTPUT_MIXTURE_COMPONENTS,
                2 * OUTPUT_MIXTURE_COMPONENTS,
                1,
            ],
            dim=-1,
        )
        eps = 1e-8
        sigma_eps = 1e-4
        bias = bias.unsqueeze(1)
        pis = pis * (1 + bias)
        sigmas = sigmas - bias
        pis = torch.softmax(pis, dim=-1)
        pis = torch.where(pis < MIN_MIXTURE_WEIGHT, torch.zeros_like(pis), pis)
        sigmas = torch.exp(sigmas).clamp(min=sigma_eps)
        rhos = torch.tanh(rhos).clamp(min=eps - 1.0, max=1.0 - eps)
        es = torch.sigmoid(es).clamp(min=eps, max=1.0 - eps)
        es = torch.where(es < MIN_MIXTURE_WEIGHT, torch.zeros_like(es), es)
        return [pis, mus, sigmas, rhos, es]

    def termination_condition(
        self,
        state: CellState,
        attention_lengths: Tensor,
        bias: Tensor,
        generator: torch.Generator | None,
    ) -> Tensor:
        """Return a boolean mask of rows that finished sampling.

        The original code samples the output a second time here and checks the
        end-of-stroke flag. We keep that behavior for parity. The mask is
        ``(final_char and is_eos) or past_final_char``.
        """
        char_idx = torch.argmax(state.phi, dim=1)
        final_char = char_idx >= attention_lengths - 1
        past_final_char = char_idx >= attention_lengths
        _, eos, *_ = self.parse_attributes(state, bias, generator)
        is_eos = eos[:, 0] == 1.0
        return torch.logical_or(torch.logical_and(final_char, is_eos), past_final_char)

    def parse_attributes(
        self,
        state: CellState,
        bias: Tensor,
        generator: torch.Generator | None,
    ) -> tuple[Tensor, Tensor, list[Tensor]]:
        """Sample the next offsets and the end-of-stroke flag from the GMM.

        Returns the offsets ``[batch, 2]``, the end-of-stroke flag
        ``[batch, 1]``, and the mixture parameters
        ``[pis, mus, sigmas, rhos, es]``.

        A 2D Gaussian with correlation is sampled in closed form:
        ``x = mu1 + s1 * z1`` and
        ``y = mu2 + s2 * (rho * z1 + sqrt(1 - rho^2) * z2)``.
        """
        params = self.parse_parameters(state.h3, bias)
        pis, mus, sigmas, rhos, es = params
        batch = pis.shape[0]

        mixture = torch.multinomial(pis, 1, generator=generator).squeeze(1)
        row = torch.arange(batch, device=pis.device)
        sigma1, sigma2 = torch.split(sigmas, OUTPUT_MIXTURE_COMPONENTS, dim=1)
        mu1, mu2 = torch.split(mus, OUTPUT_MIXTURE_COMPONENTS, dim=1)

        sigma1_s = sigma1[row, mixture]
        sigma2_s = sigma2[row, mixture]
        mu1_s = mu1[row, mixture]
        mu2_s = mu2[row, mixture]
        rho_s = rhos[row, mixture]

        z1 = torch.randn(batch, device=pis.device, generator=generator)
        z2 = torch.randn(batch, device=pis.device, generator=generator)
        x = mu1_s + sigma1_s * z1
        y = mu2_s + sigma2_s * (rho_s * z1 + torch.sqrt(1 - rho_s**2) * z2)
        offsets = torch.stack([x, y], dim=1)

        eos = (
            (torch.rand(batch, device=pis.device, generator=generator) < es[:, 0])
            .to(pis.dtype)
            .unsqueeze(1)
        )
        return offsets, eos, params


def load_state_dict(state_dict: dict[str, Tensor], model: LSTMAttentionCell) -> None:
    """Load a converted state dict, rejecting unexpected keys."""
    missing, unexpected = model.load_state_dict(state_dict, strict=False)
    if missing or unexpected:
        raise ValueError(f"state dict mismatch: missing={missing} unexpected={unexpected}")


def numpy_state_dict_to_torch(state: dict[str, np.ndarray]) -> dict[str, Tensor]:
    """Convert a safetensors NumPy mapping to torch tensors."""
    return {key: torch.from_numpy(value).float() for key, value in state.items()}
