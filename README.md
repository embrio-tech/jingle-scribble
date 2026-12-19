# Jingle Scribble

Jingle Scribble draws handwritten Christmas cards. You type the card text.
An optional language model improves the spelling and the flow. A handwriting
synthesis model draws the text, and the app exports SVG for preview and GCODE
for a pen plotter.

The handwriting model comes from
[sjvasquez/handwriting-synthesis](https://github.com/sjvasquez/handwriting-synthesis)
(MIT). See `NOTICE` for the license text.

## Requirements

- Python 3.12 or newer, built with Tk for the `ctrl+p` preview window.
- [uv](https://docs.astral.sh/uv/).
- An OpenRouter API key (optional). Without a key, every action works except
  Improve.
- A CNC.js server for a pen plotter (optional).

## Install

```bash
git clone https://github.com/embrio-tech/jingle-scribble.git
cd jingle-scribble
uv sync
```

## Configure

All state and configuration live under `~/.jingle-scribble/`:

- `config.toml` holds the settings.
- `draft.txt` holds the editor text.
- `output/` holds `card.svg` and `card.gcode`.

Set the environment variable `JINGLE_HOME` to use a different folder.

Edit the settings in the app on the **Settings** screen, or copy
`~/.jingle-scribble/config.toml` from `config.example.toml` and fill in the
values. Every value can also come from an environment variable. The
environment uses the `JINGLE_` prefix and a double underscore for nested keys.
For example `JINGLE_PAPER__CHARS_PER_LINE=50` and
`JINGLE_OPENROUTER__API_KEY=sk-...`. The bare name `OPENROUTER_API_KEY` also
sets the OpenRouter key when the key is not set elsewhere.

The settings source order is: explicit arguments, environment variables,
`~/.jingle-scribble/config.toml`, then defaults. The environment wins over the
file. When an environment variable is set, the Settings screen shows a banner
with the active names, and `doctor` prints them.

A `config.toml` in the working directory and a `.env` file are no longer read.
Move them under `~/.jingle-scribble/`. The Settings screen rewrites the TOML
file and keeps unknown keys, but it does not keep comments.

| Key | Meaning | Default |
|---|---|---|
| `openrouter.api_key` | OpenRouter API key | empty |
| `openrouter.model` | primary model id | `deepseek/deepseek-v4.1-flash` |
| `openrouter.fallback_models` | fallback model id list | `mistral-small-2603`, `gemini-3.1-flash-lite` |
| `openrouter.max_tokens` | response token cap | `600` |
| `openrouter.temperature` | sampling temperature | `0.7` |
| `openrouter.max_words` | maximum card words | `160` |
| `cnc.url` | CNC.js base URL | `http://cnc.iot.local:8000` |
| `cnc.token` | CNC.js bearer token | empty |
| `cnc.port` | plotter serial port | `/dev/ttyACM0` |
| `paper.width` | paper width in mm | `105.0` |
| `paper.height` | paper height in mm | `140.0` |
| `paper.margin` | paper margin in mm | `16.0` |
| `paper.chars_per_line` | line width, maximum 75 | `50` |
| `handwriting.style` | style index, 0 to 12 | `5` |
| `handwriting.bias` | sampling bias, 0 to 5 | `0.6` |
| `handwriting.device` | `auto`, `cpu`, `mps`, or `cuda` | `cpu` |
| `handwriting.seed` | optional seed for repeatable output | unset |
| `layout.align` | line alignment, `left`, `center`, or `right` | `left` |
| `layout.line_spacing` | line spacing multiplier | `1.0` |
| `layout.par_spacing` | paragraph spacing multiplier | `0.5` |
| `plotter.draw_speed` | draw move feed rate | `2000` |
| `plotter.pen_up` | pen-up command | `G0 Z0;` |
| `plotter.pen_down` | pen-down command | `G0 Z5;` |
| `output_dir` | output folder | `~/.jingle-scribble/output` |

## Run

```bash
uv run jingle-scribble-tui            # start the text interface
uv run jingle-scribble                # same as above, no subcommand
uv run jingle-scribble card --text "Merry Christmas" --out out
uv run jingle-scribble card --file card.txt --improve --out out
cat card.txt | uv run jingle-scribble card --file -
uv run jingle-scribble doctor         # check the config and the assets
```

The `card` command renders the text you give and writes `card.svg` and
`card.gcode`. Use `--text`, `--file PATH`, or `--file -` for standard input.
Add `--improve` to improve the text first; this needs an API key.

## Use the text interface

The app opens a splash, then a menu with **Write a card**, **Settings**, and
**Quit**. Press `enter` on the splash to reach the menu. Every action has a
button and a key, and both do the same thing. Move between buttons with `tab`
and `shift+tab`, or with the arrow keys while a button has focus. Press
`enter` on a focused button to activate it.

On the splash and the menu, the keys are:

| Key | Action |
|---|---|
| `enter` | Start, from the splash |
| `w` | Write a card, from the menu |
| `s` | Settings, from the menu |
| `q` | Quit |
| `ctrl+q` | Quit, on every screen |

On the editor, the keys are:

| Key | Action |
|---|---|
| `ctrl+r` | Improve the text (needs an API key) |
| `ctrl+g` | Draw the card (needs text) |
| `ctrl+p` | Open the SVG in a plain preview window (needs a drawn card) |
| `ctrl+t` | Transfer the GCODE to the plotter (needs a drawn card) |
| `ctrl+s` | Save the draft now |
| `escape` | Save the draft and return to the menu |

The draft saves automatically about one second after each change. When you
quit and start again, the draft returns.

The **Settings** screen edits every parameter on five tabs: Language model,
Paper, Handwriting, Plotter, and Storage. Save with `ctrl+s`, `enter` in an
input, or the **Save settings** button. Leave with `escape` or the **Cancel**
button. The settings take effect at once, without a restart. When an
environment override is active, the screen shows a banner and the value you
save to the file is still overridden by the environment.

## Architecture

```
cli / tui  ->  runtime     (AppRuntime: settings, pipeline, cnc)
runtime    ->  pipeline
pipeline   ->  text        (prompt, llm, sanitize, wrap)
pipeline   ->  handwriting (model, sampler, strokes, synthesizer)
pipeline   ->  render      (layout, svg, gcode)
tui        ->  state       (draft store, config store)
```

The handwriting model is a PyTorch port of the TF 1.15 `LSTMAttentionCell`.
The weights are converted once and committed as `safetensors` under the
package `handwriting/assets` directory.

The committed weights match the upstream checkpoint `model-17900` from
`sjvasquez/handwriting-synthesis`. See `NOTICE` for the source URL and the
checkpoint data sha256.

## Convert the weights

The conversion scripts use `uv` script dependencies. Download the upstream
`checkpoints/model-17900.*` files into `handwriting/checkpoints` first.

```bash
uv run --script scripts/convert_checkpoint.py   # TF checkpoint to safetensors
uv run --script scripts/make_golden.py          # parity fixtures from TF
```

## Change the model

The text model is called with the official OpenRouter Python SDK
(`openrouter`). Set `openrouter.model` and `openrouter.fallback_models` to
other OpenRouter model ids. The request excludes reasoning tokens, so choose a
model that answers directly.

## Performance

The handwriting sampler runs on the CPU by default. Set
`handwriting.device` to `mps` or `cuda` to use a GPU. Measure the cold start
on your machine before you change the default.

## Credits

- Handwriting synthesis model: sjvasquez/handwriting-synthesis (MIT).
- Generative handwriting model: Graves, A. (2013), "Generating Sequences
  With Recurrent Neural Networks".
- Text interface: Textualize/textual.

## License

This project is licensed under the GPL 3. See `LICENSE`.
