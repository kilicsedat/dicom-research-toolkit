"""Dataset statistics and charts, computed from compact per-file records."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

MISSING_COLUMNS = [
    "patient_key", "study_date", "modality", "manufacturer", "rows", "columns",
    "pixel_spacing", "slice_thickness", "transfer_syntax",
]
_UNCOMPRESSED_OK = {
    "1.2.840.10008.1.2", "1.2.840.10008.1.2.1", "1.2.840.10008.1.2.2",
}


def build_frame(records: list[dict]) -> pd.DataFrame:
    return pd.DataFrame.from_records(records)


def apply_filters(df: pd.DataFrame, modality: str | None = None, manufacturer: str | None = None,
                  date_from: str | None = None, date_to: str | None = None) -> pd.DataFrame:
    out = df
    if modality:
        out = out[out["modality"] == modality]
    if manufacturer:
        out = out[out["manufacturer"] == manufacturer]
    if date_from:
        out = out[out["study_date"] >= date_from]
    if date_to:
        out = out[(out["study_date"] != "") & (out["study_date"] <= date_to)]
    return out


def _missing(series: pd.Series) -> pd.Series:
    return series.isna() | (series.astype(str) == "")


def profile(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"totals": {"files": 0}}
    series_sizes = df[df["series_uid"] != ""].groupby("series_uid").size()
    missing = {c: round(float(_missing(df[c]).mean() * 100), 2) for c in MISSING_COLUMNS if c in df}
    studies = df[df["study_uid"] != ""].drop_duplicates("study_uid")
    months = studies[studies["study_date"].str.len() >= 6]["study_date"].str[:6].value_counts().sort_index()
    return {
        "totals": {
            "files": int(len(df)),
            "patients": int(df.loc[df["patient_key"] != "", "patient_key"].nunique()),
            "studies": int(df.loc[df["study_uid"] != "", "study_uid"].nunique()),
            "series": int(df.loc[df["series_uid"] != "", "series_uid"].nunique()),
            "images_incl_frames": int(df["number_of_frames"].fillna(1).sum()),
            "total_bytes": int(df["size"].sum()),
            "duplicate_sop_uid_candidates": int(df[df["sop_uid"] != ""]["sop_uid"].duplicated(keep=False).sum()),
            "compressed_or_unusual_transfer_syntax": int(
                (~df["transfer_syntax"].isin(_UNCOMPRESSED_OK) & (df["transfer_syntax"] != "")).sum()),
            "unknown_transfer_syntax": int((df["transfer_syntax"] == "").sum()),
        },
        "modality": df["modality"].replace("", "(missing)").value_counts().to_dict(),
        "manufacturer": df["manufacturer"].replace("", "(missing)").value_counts().to_dict(),
        "studies_per_month": months.to_dict(),
        "images_per_modality": df.groupby(df["modality"].replace("", "(missing)"))["number_of_frames"]
                                 .sum().astype(int).to_dict(),
        "dimensions": (df["rows"].astype("Int64").astype(str) + "x" + df["columns"].astype("Int64").astype(str))
                       .value_counts().head(20).to_dict(),
        "slice_counts_per_series": {
            "min": int(series_sizes.min()) if len(series_sizes) else 0,
            "median": float(series_sizes.median()) if len(series_sizes) else 0.0,
            "max": int(series_sizes.max()) if len(series_sizes) else 0,
        },
        "pixel_spacing": df["pixel_spacing"].replace("", "(missing)").value_counts().head(20).to_dict(),
        "slice_thickness": df["slice_thickness"].dropna().round(3).value_counts().head(20).to_dict(),
        "file_size_bytes": {k: float(v) for k, v in df["size"].describe().to_dict().items()},
        "missing_percent": missing,
        "transfer_syntax": df["transfer_syntax"].replace("", "(missing)").value_counts().to_dict(),
    }


def render_charts(df: pd.DataFrame, out_dir: Path) -> list[Path]:
    """Write PNG charts. Uses the non-interactive Agg backend (safe headless)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    made: list[Path] = []
    if df.empty:
        return made

    def save(fig, name: str) -> None:
        path = out_dir / name
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        made.append(path)

    def bar(series: pd.Series, title: str, name: str, horizontal: bool = False) -> None:
        fig, ax = plt.subplots(figsize=(7, 4))
        (series.sort_values().plot.barh if horizontal else series.plot.bar)(ax=ax, color="#4a6fa5")
        ax.set_title(title)
        save(fig, name)

    bar(df["modality"].replace("", "(missing)").value_counts(), "Files per modality", "modality.png")
    bar(df["manufacturer"].replace("", "(missing)").value_counts().head(15),
        "Files per manufacturer", "manufacturer.png", horizontal=True)

    studies = df[df["study_uid"] != ""].drop_duplicates("study_uid")
    months = studies[studies["study_date"].str.len() >= 6]["study_date"].str[:6].value_counts().sort_index()
    if len(months):
        bar(months, "Studies per month (YYYYMM)", "studies_over_time.png")

    dims = (df["rows"].astype("Int64").astype(str) + "x" + df["columns"].astype("Int64").astype(str))
    bar(dims.value_counts().head(15), "Image dimensions (rows x columns)", "dimensions.png", horizontal=True)

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(df["size"] / 1e6, bins=30, color="#4a6fa5")
    ax.set_xlabel("File size (MB)")
    ax.set_title("File size distribution")
    save(fig, "file_sizes.png")

    cols = [c for c in MISSING_COLUMNS if c in df]
    grid = df.assign(_m=df["modality"].replace("", "(missing)")).groupby("_m")[cols].apply(
        lambda g: _missing(g).mean() * 100)
    fig, ax = plt.subplots(figsize=(8, max(3, 0.5 * len(grid) + 2)))
    im = ax.imshow(grid.values, aspect="auto", cmap="Blues", vmin=0, vmax=100)
    ax.set_xticks(range(len(cols)), labels=cols, rotation=45, ha="right")
    ax.set_yticks(range(len(grid)), labels=list(grid.index))
    ax.set_title("Missing metadata (%) by modality")
    fig.colorbar(im, ax=ax)
    save(fig, "missing_metadata_heatmap.png")
    return made
