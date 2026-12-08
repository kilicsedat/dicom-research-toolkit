# Contributing

Thanks for helping. This is early-stage software for medical-imaging research, so correctness and privacy come first.

## Setup
```bash
uv sync --extra dev --extra ui
uv run pytest -q
```

## Rules
- Processing code must not import Qt; the UI only calls engine packages.
- Source files are read-only. Writers must refuse to overwrite and refuse to write inside the source tree.
- No patient data anywhere: fixtures must be synthetic (`tests/synth.py`). Logs and error messages must not contain tag values.
- Add or update tests with every change; do not claim a feature works until a test or a real run shows it.
- Do not add network calls or telemetry.
- New dependencies need a note about their licence.

## Pull requests
Keep them small, describe what you ran, and mention any limitation you know about.
