# ckeletin-py

![ckeletin-py](logo/ckeletin-py-banner.png)

The Python implementation of the ckeletin spec. It is the frame for a bespoke Python CLI: the same requirements Go and Rust meet, with Python tools. Each requirement's enforcement rung is recorded in `ENFORCEMENT.md` and `conformance-report.json`. A lower rung is a recorded fact. It is not a smaller requirement.

The spec pin is 0.13.1. This tree has not been checked against spec 0.14.0.

## Run

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m app check
```

`python -m app` prints the configured message.

## Layout

- `app/__main__.py` is the entry.
- `app/commands/` is the only layer that imports argparse.
- `app/logic/` is business logic.
- `app/public/` is the public surface.
- `framework/` is replaced by `python -m app update --upstream PATH`.

The 2026-11-09 four-check probe is recorded in [RESULTS.md](RESULTS.md). `lint-imports` still has to be run with its working directory at the package root.

## Built with ckeletin-py? Show it

[![Built with ckeletin-py](https://raw.githubusercontent.com/peiman/ckeletin-py/main/logo/built-with-ckeletin-py.svg)](https://github.com/peiman/ckeletin-py)

This credit can be removed.

The image means this project is built on ckeletin-py. It does not mean ckeletin-py endorsed or reviewed the project. Use the image unchanged and link it to the repository above. The badge is a credit, not the licence notice.

Markdown:

```markdown
[![Built with ckeletin-py](https://raw.githubusercontent.com/peiman/ckeletin-py/main/logo/built-with-ckeletin-py.svg)](https://github.com/peiman/ckeletin-py)
```

HTML:

```html
<a href="https://github.com/peiman/ckeletin-py">
  <img src="https://raw.githubusercontent.com/peiman/ckeletin-py/main/logo/built-with-ckeletin-py.svg" alt="Built with ckeletin-py" height="20">
</a>
```

Plain text, for a file nobody renders:

```text
Built with ckeletin-py · https://github.com/peiman/ckeletin-py
```

Projects that use it are listed in [SHOWCASE.md](SHOWCASE.md). The picture at the top is the logo. The large mark is [logo/ckeletin-py-logo-large.png](logo/ckeletin-py-logo-large.png).
