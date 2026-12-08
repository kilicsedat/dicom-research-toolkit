# Using and testing DICOM Research Toolkit (engine + CLI)

STATUS: everything below was written but has NOT been run. Expect to fix small
issues (library API details, version differences) on first run. Report failures and
they can be fixed one by one. The desktop UI is not written yet.

## 1. Setup (your own computer, Python 3.11+)
    cd dicom_toolkit
    python -m venv .venv
    source .venv/bin/activate            # Windows: .venv\Scripts\activate
    pip install -r requirements-dev.txt  # or: pip install -e ".[imaging,dev]"
    pip install -e .                     # makes the `dicomtk` command available

Minimal set to run most tests: pydicom numpy pandas Pillow openpyxl matplotlib pytest.
SimpleITK and PySide6 are not needed for the tests below.

## 2. Test it
    python -m pytest -q tests

- `tests/test_foundation.py` runs without pydicom (importer, SQLite, job queue).
- The other test files are skipped automatically if pydicom is not installed.
- Fixtures are generated synthetic DICOM files (`tests/synth.py`), no patient data.
- If something fails, run one file with `-x -vv`, e.g.
  `python -m pytest -x -vv tests/test_anonymizer.py`, and send me the output.

Or in Docker: `docker compose build && docker compose run --rm test`.

## 3. Use it on your own data
Always work on COPIES of data you care about; the tool never modifies sources, but
test on a small folder first.

    dicomtk scan  /path/to/folder_or_zip
    dicomtk inspect /path/to/file.dcm --search modality
    dicomtk inspect /path/to/file.dcm --mask-sensitive
    dicomtk profile  /path/to/folder --out ./profile_out
    dicomtk validate /path/to/folder --out ./validation.csv       # or .json / .xlsx
    dicomtk dupes    /path/to/folder --out ./duplicates.csv
    dicomtk convert  /path/to/folder --out ./png_out --format png --mode display
    dicomtk convert  /path/to/folder --out ./raw_out --format tiff --mode raw
    dicomtk anonymize /path/to/folder --out ./anon_copy --report-dir ./anon_reports

Anonymize notes:
- Creates `anonymization_secret.txt` on first use. Keep it private and backed up.
  Same secret = same pseudonyms/UIDs/date shifts on every run.
- Output is written to NEW files named from pseudonymous values only. Existing files are never overwritten.
- Reports (`outcomes.csv`, `audit.csv`) go to `--report-dir`, kept OUTSIDE the output folder.
  `outcomes.csv` lists source paths, so do not ship it with the data.
- `--key keymap.csv` optionally writes real-ID to pseudonym links. Highly sensitive.
- Files flagged for burned-in text / overlays / reports need manual review. This tool does
  not detect or remove burned-in text.
- A custom profile: copy settings from `AnonymizationProfile` into a JSON file and pass `--profile`.
  The secret is never stored in profile files.

## 4. What is implemented (all unrun)
importer (tested earlier), metadata flatten/search, profiler + charts, validator,
exact/SOP-UID/pixel/metadata duplicate candidates, anonymizer + runner, PNG/JPEG/TIFF converter
(display and raw modes), NIfTI series converter (no CLI command yet, no test), CSV/JSON/Excel export, CLI.

## 5. Not implemented
PySide6 UI, PDF reports, NIfTI CLI command and tests, job queue wiring into the CLI,
performance tests (so no performance numbers exist), packaging, screenshots,
full PS3.15 profile table (the default table is a documented subset).

## 6. Desktop UI (written, NOT run or tested)
Install the UI extra, then launch:

    uv sync --extra dev --extra ui
    uv run dicomtk-gui            # or: uv run python -m dicomtk.ui

Pages: Dashboard, Import Dataset, Metadata Inspector, Image Viewer, Anonymizer, Dataset Profiler,
Format Converter, Validator, Duplicate Detector, Settings. Batch Processing and Reports
pages are not built yet (no placeholders on purpose); each page exports its own tables.

First-time workflow: Import Dataset -> add folder/ZIP -> Scan -> Metadata Inspector ->
Dataset Profiler -> Compute -> Anonymizer (choose a NEW output folder and a separate report
folder; use "Preview on first file" first) -> export tables from any page.

App data (settings, job history) lives in ~/.dicomtk. ZIP contents and charts use temp
folders that are deleted when the window closes.

Known gaps in the UI: no thumbnails, no NIfTI page, no pagination
(tables sort/filter in memory, fine for thousands of rows, untested beyond that),
no screenshots yet, light/dark themes untested on high-DPI displays.
