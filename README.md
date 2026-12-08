# DICOM Research Toolkit

A local-first desktop and command-line toolkit for working with medical imaging (DICOM) research datasets: import, inspect, view, profile, validate, de-duplicate, convert, and anonymize, without writing scripts.

> **Status: early development (v0.1).** The engine and the first desktop UI are working on the author's machine, but the project has not been validated on real clinical datasets, has no security audit, and is **not a certified de-identification tool**. See [Limitations](#limitations).

## What it does

| Module | What you get |
|---|---|
| **Import** | Scan folders, individual files, and ZIP archives. Detects DICOM by content (not file extension), reports unreadable/non-DICOM files, never modifies sources. |
| **Metadata inspector** | Searchable tag tree with nested sequences, tag numbers and VRs. Identifying tags are highlighted and masked by default. Export chosen tags to CSV/Excel/JSON. |
| **Image viewer** | View single and multi-frame images with window/level and zoom. |
| **Profiler** | Dataset statistics: patients, studies, series, modalities, manufacturers, dimensions, spacing, missing-metadata rates, with charts. |
| **Validator** | Findings classed as critical / warning / info, and separated into *standards conformance* vs *research-data quality*. |
| **Duplicate detector** | Candidate groups from exact hash, SOP Instance UID, pixel data, and metadata. Never deletes or moves anything. |
| **Converter** | PNG / JPEG / TIFF with explicit *display* (windowed 8-bit) vs *raw* (stored values preserved) modes. A NIfTI series converter exists in the engine (no UI or CLI yet). |
| **Anonymizer** | Writes de-identified **copies** using a configurable profile informed by DICOM PS3.15: consistent pseudonyms, UID remapping that preserves study/series/instance relationships (including inside sequences), date shifting, private-tag policy, preview, and an audit report. Flags images that may contain burned-in text. |

Everything runs offline. There is no account, no telemetry, and no network code in the toolkit itself.

## Who it is for

- Medical imaging researchers and PhD students preparing data for a study
- Medical AI developers checking dataset consistency before training
- Lab managers and research data coordinators preparing de-identified exports
- Biomedical engineers who need a quick look at what is inside a DICOM dataset

## Important: anonymization limits

De-identifying metadata **does not** guarantee that all identifying information is gone. Text burned into pixels, overlays, structured reports and free-text fields can still identify a person. This tool flags such files for human review but does **not** detect or remove burned-in text, and its default rule table is a practical subset, not the full PS3.15 profile. Running locally does not by itself make a workflow compliant with HIPAA, GDPR or your institution's rules. Always review output and follow your ethics/governance process.

## Install and run

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/<your-username>/dicom-research-toolkit.git
cd dicom-research-toolkit
uv sync --extra dev --extra ui
uv run pytest -q          # run the tests
uv run dicomtk-gui        # launch the desktop app
```

Command line (no UI dependencies needed):

```bash
uv run dicomtk scan /path/to/folder_or_zip
uv run dicomtk inspect file.dcm --search modality
uv run dicomtk profile /path/to/folder --out ./profile_out
uv run dicomtk validate /path/to/folder --out ./validation.csv
uv run dicomtk dupes /path/to/folder --out ./duplicates.csv
uv run dicomtk convert /path/to/folder --out ./png_out --format png --mode display
uv run dicomtk anonymize /path/to/folder --out ./anon_copy --report-dir ./anon_reports
```

More detail: [docs/USAGE.md](docs/USAGE.md). Design and dependency notes: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Docker notes: [docs/DOCKER.md](docs/DOCKER.md).

## Project layout

```
src/dicomtk/
  core/ dicom/ metadata/        import, reading, tag extraction
  anonymization/ validation/    de-identification engine, validator
  profiling/ duplicate_detection/ conversion/ reporting/
  storage/ batch_processing/    SQLite settings and job history, job queue
  ui/                           PySide6 desktop app (no DICOM logic)
  cli.py                        command-line interface
tests/                          synthetic-data tests (no patient data)
docs/
```

## Limitations

- Tested only on synthetic data and a few small local files; compressed transfer syntaxes, color and signed-pixel images, and large datasets (1,000 to 10,000+ files) are not yet tested. **No performance figures exist yet.**
- Batch Processing and Reports pages, PDF reports, thumbnails, a NIfTI UI page, installers for macOS/Windows, and signing/notarization are not done.
- Dependency licences (notably PySide6/LGPL) still need verification before any commercial distribution.
- The anonymizer has not been independently validated.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). **Never upload real patient data** (files, screenshots, logs) to issues or pull requests.

## License

MIT. The software is provided "as is", without warranty. It is not a certified or validated de-identification or clinical product; you are responsible for verifying its output before relying on it.
