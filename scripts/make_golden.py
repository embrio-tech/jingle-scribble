# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["tensorflow>=2.15,<2.17", "numpy<2", "tf_keras>=2.15,<2.17"]
# ///
"""Generate golden parity data from the old TF graph.

This script rebuilds the ``LSTMAttentionCell`` with ``tf.compat.v1`` (three
substitutions versus the old ``tf.contrib`` code), restores the old
checkpoint, feeds fixed inputs, and saves the teacher-forced outputs to
``tests/golden/teacher_forced.npz``.

The PyTorch port asserts that its outputs match with ``atol=1e-4``, which
proves the weights, gate order, and attention are correct.

Inputs are seeded, so the file is reproducible:

    uv run --script scripts/make_golden.py
"""

from __future__ import annotations

import os
import sys
from collections import namedtuple
from pathlib import Path

os.environ.setdefault("TF_USE_LEGACY_KERAS", "1")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np
import tensorflow as tf

REPO_ROOT = Path(__file__).resolve().parent.parent
CHECKPOINT = REPO_ROOT / "handwriting" / "checkpoints" / "model-17900"
GOLDEN_PATH = REPO_ROOT / "tests" / "golden" / "teacher_forced.npz"

LSTM_SIZE = 400
OUTPUT_MIXTURE_COMPONENTS = 20
ATTENTION_MIXTURE_COMPONENTS = 10
ALPHABET_SIZE = 73
WINDOW_SIZE = ALPHABET_SIZE

BATCH = 2
TIME = 8
CHAR_LEN = 12
BIAS = np.array([0.6, 0.2], dtype=np.float32)
SEED = 20271218

tf.compat.v1.disable_eager_execution()

LSTMAttentionCellState = namedtuple(
    "LSTMAttentionCellState",
    ["h1", "c1", "h2", "c2", "h3", "c3", "alpha", "beta", "kappa", "w", "phi"],
)


class LSTMAttentionCell(tf.compat.v1.nn.rnn_cell.RNNCell):
    """TF port of the original cell, using tf.compat.v1 in place of tf.contrib."""

    def __init__(
        self,
        attention_values: tf.Tensor,
        attention_values_lengths: tf.Tensor,
        bias: tf.Tensor,
    ) -> None:
        self.lstm_size = LSTM_SIZE
        self.num_attn_mixture_components = ATTENTION_MIXTURE_COMPONENTS
        self.attention_values = attention_values
        self.attention_values_lengths = attention_values_lengths
        self.window_size = WINDOW_SIZE
        self.char_len = CHAR_LEN
        self.batch_size = BATCH
        self.num_output_mixture_components = OUTPUT_MIXTURE_COMPONENTS
        self.output_units = 6 * self.num_output_mixture_components + 1
        self.bias = bias

    @property
    def state_size(self) -> LSTMAttentionCellState:
        return LSTMAttentionCellState(
            self.lstm_size,
            self.lstm_size,
            self.lstm_size,
            self.lstm_size,
            self.lstm_size,
            self.lstm_size,
            self.num_attn_mixture_components,
            self.num_attn_mixture_components,
            self.num_attn_mixture_components,
            self.window_size,
            self.char_len,
        )

    @property
    def output_size(self) -> int:
        return self.lstm_size

    def zero_state(self, batch_size: int, dtype: object) -> LSTMAttentionCellState:
        del dtype
        zeros_lstm = [tf.zeros([batch_size, self.lstm_size]) for _ in range(6)]
        return LSTMAttentionCellState(
            *zeros_lstm,
            tf.zeros([batch_size, self.num_attn_mixture_components]),
            tf.zeros([batch_size, self.num_attn_mixture_components]),
            tf.zeros([batch_size, self.num_attn_mixture_components]),
            tf.zeros([batch_size, self.window_size]),
            tf.zeros([batch_size, self.char_len]),
        )

    def __call__(
        self,
        inputs: tf.Tensor,
        state: LSTMAttentionCellState,
        scope: str | None = None,
    ) -> tuple[tf.Tensor, LSTMAttentionCellState]:
        with tf.compat.v1.variable_scope(
            scope or type(self).__name__, reuse=tf.compat.v1.AUTO_REUSE
        ):
            s1_in = tf.concat([state.w, inputs], axis=1)
            cell1 = tf.compat.v1.nn.rnn_cell.LSTMCell(self.lstm_size)
            s1_out, s1_state = cell1(s1_in, state=(state.c1, state.h1))

            attention_inputs = tf.concat([state.w, inputs, s1_out], axis=1)
            attention_params = _dense(attention_inputs, 3 * self.num_attn_mixture_components, "attention")
            alpha, beta, kappa = tf.split(tf.nn.softplus(attention_params), 3, axis=1)
            kappa = state.kappa + kappa / 25.0
            beta = tf.clip_by_value(beta, 0.01, np.inf)

            kappa_flat, alpha_flat, beta_flat = kappa, alpha, beta
            kappa = tf.expand_dims(kappa, 2)
            alpha = tf.expand_dims(alpha, 2)
            beta = tf.expand_dims(beta, 2)

            enum = tf.reshape(tf.range(self.char_len), (1, 1, self.char_len))
            u = tf.cast(
                tf.tile(enum, (self.batch_size, self.num_attn_mixture_components, 1)),
                tf.float32,
            )
            phi_flat = tf.reduce_sum(alpha * tf.exp(-tf.square(kappa - u) / beta), axis=1)

            phi = tf.expand_dims(phi_flat, 2)
            sequence_mask = tf.cast(
                tf.sequence_mask(self.attention_values_lengths, maxlen=self.char_len),
                tf.float32,
            )
            sequence_mask = tf.expand_dims(sequence_mask, 2)
            w = tf.reduce_sum(phi * self.attention_values * sequence_mask, axis=1)

            s2_in = tf.concat([inputs, s1_out, w], axis=1)
            cell2 = tf.compat.v1.nn.rnn_cell.LSTMCell(self.lstm_size)
            s2_out, s2_state = cell2(s2_in, state=(state.c2, state.h2))

            s3_in = tf.concat([inputs, s2_out, w], axis=1)
            cell3 = tf.compat.v1.nn.rnn_cell.LSTMCell(self.lstm_size)
            s3_out, s3_state = cell3(s3_in, state=(state.c3, state.h3))

            new_state = LSTMAttentionCellState(
                s1_state.h,
                s1_state.c,
                s2_state.h,
                s2_state.c,
                s3_state.h,
                s3_state.c,
                alpha_flat,
                beta_flat,
                kappa_flat,
                w,
                phi_flat,
            )
            return s3_out, new_state

    def output_params(self, state: LSTMAttentionCellState) -> tf.Tensor:
        params = _dense(state.h3, self.output_units, "rnn/gmm", reuse=tf.compat.v1.AUTO_REUSE)
        return self._parse_parameters(params)

    def _parse_parameters(self, gmm_params: tf.Tensor, eps: float = 1e-8, sigma_eps: float = 1e-4) -> tf.Tensor:
        pis, sigmas, rhos, mus, es = tf.split(
            gmm_params,
            [
                1 * self.num_output_mixture_components,
                2 * self.num_output_mixture_components,
                1 * self.num_output_mixture_components,
                2 * self.num_output_mixture_components,
                1,
            ],
            axis=-1,
        )
        pis = pis * (1 + tf.expand_dims(self.bias, 1))
        sigmas = sigmas - tf.expand_dims(self.bias, 1)
        pis = tf.nn.softmax(pis, axis=-1)
        pis = tf.where(pis < 0.01, tf.zeros_like(pis), pis)
        sigmas = tf.clip_by_value(tf.exp(sigmas), sigma_eps, np.inf)
        rhos = tf.clip_by_value(tf.tanh(rhos), eps - 1.0, 1.0 - eps)
        es = tf.clip_by_value(tf.nn.sigmoid(es), eps, 1.0 - eps)
        es = tf.where(es < 0.01, tf.zeros_like(es), es)
        return [pis, mus, sigmas, rhos, es]


def _dense(
    inputs: tf.Tensor, output_units: int, scope: str, reuse: object = False
) -> tf.Tensor:
    with tf.compat.v1.variable_scope(scope, reuse=reuse):
        weight = tf.compat.v1.get_variable(
            name="weights",
            initializer=tf.compat.v1.truncated_normal_initializer(),
            shape=[inputs.shape[-1], output_units],
        )
        z = tf.matmul(inputs, weight)
        b = tf.compat.v1.get_variable(
            name="biases",
            initializer=tf.compat.v1.constant_initializer(),
            shape=[output_units],
        )
        return z + b


def main() -> int:
    np.random.seed(SEED)
    x = np.random.randn(BATCH, TIME, 3).astype(np.float32)
    c = np.zeros([BATCH, CHAR_LEN], dtype=np.int32)
    for row in range(BATCH):
        c[row] = np.random.randint(0, ALPHABET_SIZE, size=CHAR_LEN)
    c_len = np.array([CHAR_LEN, CHAR_LEN], dtype=np.int32)
    x_len = np.array([TIME, TIME], dtype=np.int32)

    tf.compat.v1.reset_default_graph()
    x_ph = tf.compat.v1.placeholder(tf.float32, [None, None, 3])
    c_ph = tf.compat.v1.placeholder(tf.int32, [None, None])
    c_len_ph = tf.compat.v1.placeholder(tf.int32, [None])
    x_len_ph = tf.compat.v1.placeholder(tf.int32, [None])
    bias_ph = tf.compat.v1.placeholder(tf.float32, [None])

    cell = LSTMAttentionCell(
        attention_values=tf.one_hot(c_ph, ALPHABET_SIZE),
        attention_values_lengths=c_len_ph,
        bias=bias_ph,
    )
    initial_state = cell.zero_state(BATCH, dtype=tf.float32)
    outputs, final_state = tf.compat.v1.nn.dynamic_rnn(
        inputs=x_ph,
        cell=cell,
        sequence_length=x_len_ph,
        dtype=tf.float32,
        initial_state=initial_state,
        scope="rnn",
    )
    params = cell.output_params(final_state)

    saver = tf.compat.v1.train.Saver()
    with tf.compat.v1.Session() as session:
        saver.restore(session, str(CHECKPOINT))
        feed = {
            x_ph: x,
            c_ph: c,
            c_len_ph: c_len,
            x_len_ph: x_len,
            bias_ph: BIAS,
        }
        out, pis, mus, sigmas, rhos, es, final = session.run(
            [outputs, *params, final_state.h3], feed_dict=feed
        )
        # One-step probe to localize any divergence.
        with tf.compat.v1.variable_scope("rnn", reuse=True):
            step0 = cell(x[:, 0], initial_state)
            step1 = cell(x[:, 1], step0[1])
        probe = session.run(
            [step0[0], step0[1].w, step0[1].phi, step0[1].kappa, step0[1].h1], feed_dict=feed
        )
        probe1 = session.run(
            [step1[0], step1[1].w, step1[1].phi, step1[1].kappa, step1[1].h1], feed_dict=feed
        )

    GOLDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        GOLDEN_PATH,
        x=x,
        c=c,
        c_len=c_len,
        x_len=x_len,
        bias=BIAS,
        outputs=out,
        final_h3=final,
        pis=pis,
        mus=mus,
        sigmas=sigmas,
        rhos=rhos,
        es=es,
        step0_h3=probe[0],
        step0_w=probe[1],
        step0_phi=probe[2],
        step0_kappa=probe[3],
        step0_h1=probe[4],
        step1_h3=probe1[0],
        step1_w=probe1[1],
        step1_phi=probe1[2],
        step1_kappa=probe1[3],
        step1_h1=probe1[4],
    )
    print(f"wrote {GOLDEN_PATH} with outputs {out.shape}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
