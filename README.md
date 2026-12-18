# Jingle Scribble

Jingle Scribble generates handwritten Christmas cards. It writes the card
text with a language model, draws the text with a handwriting synthesis
model, and exports SVG for preview and GCODE for a pen plotter.

The handwriting model comes from
[sjvasquez/handwriting-synthesis](https://github.com/sjvasquez/handwriting-synthesis)
(MIT). See `NOTICE` for the license text.

## Requirements

- Python 3.12 or newer.
- [uv](https://docs.astral.sh/uv/).
- An OpenRouter API key.
- A Google Cloud OAuth client for the Sheets mode (optional).
- A CNC.js server for a pen plotter (optional).

## Install

```bash
git clone https://github.com/embrio-tech/jingle-scribble.git
cd jingle-scribble
uv sync
```

## Configure

Copy `config.example.toml` to `config.toml` and fill in the values. Every
value can also come from an environment variable. The environment uses the
`JINGLE_` prefix and a double underscore for nested keys. For example
`JINGLE_PAPER__CHARS_PER_LINE=50` and `JINGLE_OPENROUTER__API_KEY=sk-...`.
The bare name `OPENROUTER_API_KEY` also sets the OpenRouter key when the
key is not set elsewhere. A `.env` file in the working directory is loaded
too. See `.env.example`.

The settings source order is: explicit arguments, environment variables,
`.env`, `config.toml`, then defaults. The `card` command loads only the
file you pass with `--config`, if any.

| Key | Meaning | Default |
|---|---|---|
| `openrouter.api_key` | OpenRouter API key | empty |
| `openrouter.model` | primary model id | `deepseek/deepseek-v4.1-flash` |
| `openrouter.fallback_models` | fallback model id list | `mistral-small-2603`, `gemini-3.1-flash-lite` |
| `openrouter.max_tokens` | response token cap | `600` |
| `openrouter.temperature` | sampling temperature | `0.7` |
| `openrouter.max_words` | maximum card words | `160` |
| `google.client_id` | Google OAuth client id | empty |
| `google.client_secret` | Google OAuth client secret | empty |
| `google.spreadsheet_id` | recipient list spreadsheet id | empty |
| `google.callback_port` | local OAuth callback port | `10530` |
| `cnc.url` | CNC.js base URL | `http://cnc.iot.local:8000` |
| `cnc.token` | CNC.js bearer token | empty |
| `cnc.port` | plotter serial port | `/dev/ttyACM0` |
| `paper.width` | paper width in mm | `105.0` |
| `paper.height` | paper height in mm | `140.0` |
| `paper.margin` | paper margin in mm | `16.0` |
| `paper.chars_per_line` | line width, maximum 75 | `50` |
| `handwriting.style` | style index, 0 to 12 | `5` |
| `handwriting.bias` | sampling bias, 0 to 5 | `0.6` |
| `handwriting.line_spacing` | line spacing multiplier | `1.0` |
| `handwriting.par_spacing` | paragraph spacing multiplier | `0.5` |
| `handwriting.device` | `auto`, `cpu`, `mps`, or `cuda` | `cpu` |
| `handwriting.seed` | optional seed for repeatable output | unset |

## Migration from the old configuration

The old `config.toml` was INI, parsed by `configparser`. The new file is a
real TOML file. Change each old key as in this table.

| Old section and key | New key |
|---|---|
| `OAUTH.CLIENT_ID` | `google.client_id` |
| `OAUTH.CLIENT_SECRET` | `google.client_secret` |
| `OAUTH.CALLBACK_PORT` | `google.callback_port` |
| `OAUTH.AUTH_URI` | removed (fixed default) |
| `OAUTH.TOKEN_URI` | removed (fixed default) |
| `OPENAI.API_TOKEN` | `openrouter.api_key` |
| `TMP.DIR` | `output_dir` |
| `TMP.FILENAME` | removed (fixed names) |
| `PAPER.CHARS_PER_LINE` | `paper.chars_per_line` |
| `PAPER.MARGIN` | `paper.margin` |
| `PAPER.WIDTH` | `paper.width` |
| `PAPER.HEIGHT` | `paper.height` |
| `HANDWRITING.STYLE` | `handwriting.style` |
| `HANDWRITING.BIAS` | `handwriting.bias` |
| `HANDWRITING.LINE_SPACING` | `handwriting.line_spacing` |
| `HANDWRITING.PAR_SPACING` | `handwriting.par_spacing` |
| `SPREADSHEET.ID` | `google.spreadsheet_id` |
| `CNC.URL` | `cnc.url` |
| `CNC.TOKEN` | `cnc.token` |

## Run

```bash
uv run jingle-scribble-tui      # start the text interface
uv run jingle-scribble          # same as above, no subcommand
uv run jingle-scribble card --recipient "Anna" --context "A friend" --out out
uv run jingle-scribble doctor   # check the config and the assets
```

The `card` command writes `card.svg` and `card.gcode`. When `output_dir` is
unset, the command writes to a per-run temporary directory.

## Google Sheets mode

1. Create a Google Cloud project and an OAuth client of type "Desktop app".
2. Put the client id and the client secret in the settings.
3. Put the recipient spreadsheet id in the settings.
4. In the app, open the Sheets menu and sign in. The token is stored in the
   user data directory with mode 0600 and refreshes automatically.

The sheet has a header row in range `A:C`. A data row is read from
`A{row}:G{row}`. The columns are: first name, last name, unused, context,
language, tone, and saved text. The saved text is written to column `G`.

## Architecture

```
cli / tui  ->  pipeline
pipeline   ->  text      (prompt, llm, sanitize, wrap)
pipeline   ->  handwriting (model, sampler, strokes, synthesizer)
pipeline   ->  render    (layout, svg, gcode)
tui        ->  integrations (google_auth, sheets, cnc)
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
other OpenRouter model ids. The request excludes reasoning tokens, so
choose a model that answers directly.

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
