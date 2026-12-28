# Jingle Scribble

Jingle Scribble draws handwritten Christmas cards. You type the card text.
An optional language model improves the spelling and the flow. A handwriting
synthesis model draws the text, and the app exports SVG for preview and GCODE
for a pen plotter.

The handwriting model comes from
[sjvasquez/handwriting-synthesis](https://github.com/sjvasquez/handwriting-synthesis)
(MIT). See `NOTICE` for the license text.

## Requirements

- Python 3.12 or newer. Tk is needed only for the fallback preview window.
- [uv](https://docs.astral.sh/uv/).
- An OpenRouter API key (optional). Without a key, every action works except
  Improve.
- A CNC.js server or a UGS web pendant for a pen plotter (optional).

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
- `embellishments/` holds your own drawing SVGs.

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
| `openrouter.sketch_model` | model id for `sketch`; empty uses `openrouter.model` | empty |
| `openrouter.sketch_max_tokens` | sketch response token cap | `4000` |
| `openrouter.temperature` | sampling temperature | `0.7` |
| `openrouter.max_words` | maximum card words | `160` |
| `sender` | plotter service: `cncjs` or `ugs` | `cncjs` |
| `cnc.url` | CNC.js base URL | `http://cnc.iot.local:8000` |
| `cnc.token` | CNC.js bearer token | empty |
| `cnc.port` | plotter serial port | `/dev/ttyACM0` |
| `ugs.url` | UGS web pendant base URL | `http://ugs.iot.local:8080` |
| `paper.width` | paper width in mm | `105.0` |
| `paper.height` | paper height in mm | `140.0` |
| `paper.margin` | paper margin in mm | `16.0` |
| `paper.chars_per_line` | line width, maximum 75 | `50` |
| `handwriting.style` | style index, 0 to 12 | `5` |
| `handwriting.bias` | sampling bias, 0 to 5 | `0.6` |
| `handwriting.device` | `auto`, `cpu`, `mps`, or `cuda` | `cpu` |
| `handwriting.seed` | optional seed for repeatable output | unset |
| `layout.align` | default line alignment for unmarked lines, `left`, `center`, or `right` | `left` |
| `layout.v_align` | vertical placement of the content block, `top`, `center`, or `bottom` | `center` |
| `layout.scale` | scale policy, `fit_box` fits the height too, `fit_width` ignores it | `fit_box` |
| `layout.max_line_height_mm` | cap on the body line height in mm, `0` is off | `0.0` |
| `layout.line_spacing` | line spacing multiplier | `1.0` |
| `layout.par_spacing` | paragraph spacing multiplier | `0.5` |
| `layout.embellishment_height` | drawing height in mm | `12.0` |
| `layout.heading_scale` | size multiplier for a `# ` heading line, `0.25` to `4.0` | `1.5` |
| `plotter.feed_scale` | feed rate scale in model steps per minute | `1584.0` |
| `plotter.min_feed_rate` | minimum draw feed rate in mm/min | `100` |
| `plotter.max_feed_rate` | maximum draw feed rate in mm/min | `2000` |
| `plotter.pen_up` | pen-up Z coordinate | `0.0` |
| `plotter.pen_down` | pen-down Z coordinate; higher is more pen pressure | `5.0` |
| `output_dir` | output folder | `~/.jingle-scribble/output` |

## Send the GCODE

The **Transfer GCODE** action (`ctrl+t`) sends the drawn card to the plotter.
Set `sender` to choose the service:

- `cncjs` posts the GCODE to a CNC.js server at `cnc.url` with the CNC.js port
  `cnc.port`. A `cnc.token` adds a bearer token.
- `ugs` posts the GCODE to the UGS web pendant at `ugs.url`. Enable the web
  pendant in UGS, or run UGS in daemon mode. The pendant API uses no token.

Both services use the same GCODE file that the app writes.

## Card syntax

Two token types extend the card:

- `{name}` draws an embellishment. Bundled names are `heart`, `star`,
  `snowflake`, `tree`, `bell`, and `divider`.
- `[N<unit>]` adds a vertical gap.

A drawing token at the start or the end of a source line attaches to that
line. Use one leading and one trailing token at most.

```
{cat} a cat is before the text
draw a balloon at the end {balloon}
{cat} hello {balloon}
```

An alignment marker at the very start of a source line sets the alignment of
that line:

| Marker | Alignment |
|---|---|
| `<` | left |
| `<>` | center |
| `>` | right |

```
> right aligned line
<> centered line
< left aligned line
<> {star} a marked line with a drawing {star}
```

The marker applies to the whole source line, including its wrapped lines and
any drawing at its edges. A marker after another character is not a marker.
An unmarked line uses `layout.align`. With `layout.scale = "fit_box"` the card
shrinks when it is taller than the paper, so a tall card fits.

A size marker at the very start of a source line sets the size of that line:

| Marker | Meaning |
|---|---|
| `^N^` | size multiplier, from `0.25` to `4.0` |
| `# ` | heading preset, uses `layout.heading_scale` |

```
^1.4^ a larger line
# a heading line
<> ^1.4^ a marked line in either order
^1.4^ <> the same line in the other order
```

A line draws at the card scale times the multiplier. Because the card shrinks
to fit every line, a wide heading can shrink the whole card. A marked line
wraps sooner, so the wrap width is `min(75, chars_per_line / size)`. Use one
size marker on a line. When more than one appears, the first one wins. A value
outside the range is clamped and the marker is used. `#` without a following
space stays text, so `#1 fan` is unchanged. A marker alone on a line becomes a
blank line. A drawing and a gap do not use the size marker.

A drawing token between two pieces of text stays a block item. It splits the
line, like the legacy `[name]` placeholder. A gap token is always block level.
The text shrinks when an inline drawing would push the line past the content
box.

| Unit | Meaning | Millimeters per unit |
|---|---|---|
| `mm` | millimeter | `1` |
| `cm` | centimeter | `10` |
| `in` | inch | `25.4` |
| `pt` | point (1/72 inch) | `25.4 / 72` |
| `pc` | pica (12 point) | `25.4 / 6` |
| `px` | CSS pixel (1/96 inch) | `25.4 / 96` |
| `%` | percent of the content box height | resolved at layout |
| `ln` | one text line pitch | resolved at layout |

The content box height is `paper.height - paper.margin`. A gap is a physical
paper length and is never scaled with the text. `[100%]` is one full content
box and overflows when text is also present. When the card has no text lines,
`ln` resolves to 0. An invalid token, such as
`[2 cms]`, falls back to the legacy newline behavior.

A drawing is `layout.embellishment_height` tall and follows the line marker,
else `layout.align`.
The library checks the user folder `~/.jingle-scribble/embellishments/` first,
then the bundled folder. When a name is missing and an API key is configured,
`Draw card` generates the sketch, writes `NAME.svg` to the user folder, and
then draws the card. Without a key, `Draw card` raises an error and prints the
`sketch` command.

## Run

```bash
uv run jingle-scribble-tui            # start the text interface
uv run jingle-scribble                # same as above, no subcommand
uv run jingle-scribble card --text "Merry Christmas" --out out
uv run jingle-scribble card --file card.txt --improve --out out
cat card.txt | uv run jingle-scribble card --file -
uv run jingle-scribble sketch star     # generate one embellishment (needs an API key)
uv run jingle-scribble sketch holly --prompt "holly sprig" --force
uv run jingle-scribble doctor         # check the config and the assets
```

The `card` command renders the text you give and writes `card.svg` and
`card.gcode`. Use `--text`, `--file PATH`, or `--file -` for standard input.
Add `--improve` to improve the text first; this needs an API key.

The `sketch` command writes `~/.jingle-scribble/embellishments/NAME.svg`. A
card draw also creates a missing file, but `sketch` uses an optional prompt.
The command refuses to overwrite the file without `--force`. Use `--out DIR` for another
folder. The command needs an API key. Preview the result with
`python -m jingle_scribble.preview PATH`. The default `sketch_model` is empty,
so the command uses `openrouter.model`. Spatial drawing needs a strong model;
set `openrouter.sketch_model` to a model that is good at drawing.

The preview writes `preview.html` next to the first SVG and opens it in the
browser. The browser renders the real SVG file, so the preview matches the
export at full display quality. Give more than one SVG for a contact sheet
with one card per file. Use `--window` to force the tkinter fallback window,
`--smooth` to round the strokes for a presentation view, and `--no-open` to
write the file and print its path only. `ctrl+p` in the app uses the same
command.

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
| `ctrl+p` | Open the SVG in the browser, with a window fallback (needs a drawn card) |
| `ctrl+t` | Transfer the GCODE to the plotter (needs a drawn card) |
| `ctrl+s` | Save the draft now |
| `escape` | Save the draft and return to the menu |

The draft saves automatically about one second after each change. When you
quit and start again, the draft returns.

The **Settings** screen edits every parameter on six tabs: Language model,
Paper, Handwriting, Layout, Plotter, and Storage. Save with `ctrl+s`, `enter` in an
input, or the **Save settings** button. Leave with `escape` or the **Cancel**
button. The settings take effect at once, without a restart. When an
environment override is active, the screen shows a banner and the value you
save to the file is still overridden by the environment.

## Architecture

```
cli / tui  ->  runtime     (AppRuntime: settings, pipeline, cnc)
runtime    ->  pipeline
pipeline   ->  text        (prompt, llm, sanitize, wrap, tokens, lengths)
pipeline   ->  embellish   (library, svgpath, resample, humanize, sketch)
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
- Sketch technique: yael-vinker/SketchAgent (Apache-2.0). See `NOTICE`.

## License

This project is licensed under the GPL 3. See `LICENSE`.
