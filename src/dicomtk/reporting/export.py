"""Write tabular reports. Format is chosen by file suffix: .csv, .json, .xlsx.

Exported reports can contain file paths and metadata. What leaves the app is the user's choice.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def write_table(rows, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(list(rows))
    suffix = path.suffix.lower()
    if suffix == ".csv":
        df.to_csv(path, index=False)
    elif suffix == ".json":
        path.write_text(json.dumps(df.to_dict(orient="records"), indent=2, default=str), encoding="utf-8")
    elif suffix == ".xlsx":
        df.to_excel(path, index=False)
    else:
        raise ValueError(f"unsupported report format {suffix!r} (use .csv, .json or .xlsx)")
    return path


def write_json(data: dict, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return path
