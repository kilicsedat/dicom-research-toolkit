"""Command-line interface: `dicomtk <command> ...` (or `python -m dicomtk`)."""
from __future__ import annotations

import argparse
import os
import secrets
import sys
import tempfile
from pathlib import Path

from .core.importer import import_paths

BURN_IN_WARNING = (
    "WARNING: metadata de-identification alone does NOT guarantee that all identifying information "
    "is removed. Burned-in text in pixels, overlays, reports and free text may remain. "
    "Review flagged files before sharing data."
)


def _candidates(inputs: list[str], stage: Path) -> tuple[list[Path], object]:
    summary = import_paths([Path(i) for i in inputs], stage)
    return summary.candidate_paths, summary


def _print_import_summary(s) -> None:
    print(f"discovered: {s.discovered}  dicom candidates: {s.valid_candidates} "
          f"(part10 {s.part10}, no-preamble {s.likely_raw})  not dicom: {s.not_dicom}  "
          f"unreadable: {s.unreadable}  repeated paths skipped: {s.skipped_duplicates}  "
          f"bytes: {s.total_bytes}")
    for path, why in s.problems:
        print(f"  problem: {path.name}: {why}")


def cmd_scan(a) -> int:
    with tempfile.TemporaryDirectory() as stage:
        _, summary = _candidates(a.inputs, Path(stage))
        _print_import_summary(summary)
    return 0


def cmd_inspect(a) -> int:
    from .dicom.reader import ReadError, read_dicom
    from .metadata.extract import flatten, search
    try:
        ds = read_dicom(Path(a.file), "skip")
    except ReadError as exc:
        print(f"error: {exc.reason}", file=sys.stderr)
        return 1
    rows = search(flatten(ds), a.search or "")
    for r in rows:
        value = "<hidden>" if (a.mask_sensitive and r.sensitive) else r.value
        print(f"{'  ' * r.depth}{r.tag} {r.keyword} [{r.vr}] {'*' if r.sensitive else ' '} {value}")
    print("\n* = potentially identifying (sensitive) element")
    return 0


def _records(a, with_errors: bool = True):
    from .dicom.index import collect_records
    with tempfile.TemporaryDirectory() as stage:
        paths, summary = _candidates(a.inputs, Path(stage))
        _print_import_summary(summary)
        records, errors = collect_records(paths)
    for p, why in errors:
        print(f"  unreadable: {p.name}: {why}")
    return records, errors


def cmd_profile(a) -> int:
    from .profiling.profiler import apply_filters, build_frame, profile, render_charts
    from .reporting.export import write_json, write_table
    # records must be collected while staging dir exists only for paths; profiling uses records only
    records, _ = _records(a)
    df = apply_filters(build_frame(records), a.modality, a.manufacturer, a.date_from, a.date_to)
    out = Path(a.out)
    write_table(df, out / "records.csv")
    stats = profile(df)
    write_json(stats, out / "profile.json")
    charts = render_charts(df, out / "charts")
    print(f"totals: {stats['totals']}")
    print(f"wrote records.csv, profile.json and {len(charts)} chart(s) to {out}")
    return 0


def cmd_validate(a) -> int:
    from .reporting.export import write_table
    from .validation.validator import validate_paths
    with tempfile.TemporaryDirectory() as stage:
        paths, summary = _candidates(a.inputs, Path(stage))
        _print_import_summary(summary)
        findings, _ = validate_paths(paths)
    write_table([f.as_dict() for f in findings], Path(a.out))
    counts = {s: sum(f.severity == s for f in findings) for s in ("critical", "warning", "info")}
    print(f"findings: {counts}; report: {a.out}")
    return 2 if counts["critical"] else 0


def _load_secret(path: Path) -> str:
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    value = secrets.token_hex(32)
    path.write_text(value, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    print(f"Created new secret file {path}. Keep it private and backed up: it reproduces the "
          "pseudonyms/UIDs/date shifts, and anyone holding it can recompute them.")
    return value


def cmd_anonymize(a) -> int:
    from .anonymization.profile import AnonymizationProfile
    from .anonymization.runner import anonymize_paths
    from .reporting.export import write_table
    secret = _load_secret(Path(a.secret_file))
    profile = (AnonymizationProfile.from_json(Path(a.profile), secret)
               if a.profile else AnonymizationProfile(secret=secret))
    print(BURN_IN_WARNING)
    with tempfile.TemporaryDirectory() as stage:
        paths, summary = _candidates(a.inputs, Path(stage))
        _print_import_summary(summary)
        result = anonymize_paths(paths, Path(a.out), profile, source_roots=[Path(i) for i in a.inputs])
    rep = Path(a.report_dir)
    write_table([o.__dict__ for o in result.outcomes], rep / "outcomes.csv")
    write_table(result.audit_rows, rep / "audit.csv")
    if a.key:
        write_table([{"original_patient_id": k, "pseudonym": v} for k, v in result.key_map.items()], Path(a.key))
        print(f"WARNING: {a.key} links pseudonyms to real patient IDs. Store it securely; never share it with the data.")
    flagged = [o for o in result.outcomes if o.burned_in_reasons]
    print(f"ok: {result.ok_count}  errors: {result.error_count}  flagged for burned-in/text review: {len(flagged)}")
    for o in result.outcomes:
        if o.status == "error":
            print(f"  error: {Path(o.source).name}: {o.message}")
    print(f"reports (outside the output folder): {rep}")
    return 1 if result.error_count else 0


def cmd_convert(a) -> int:
    from .conversion.images import convert_file
    from .reporting.export import write_table
    window = (a.window_center, a.window_width) if a.window_center is not None and a.window_width else None
    with tempfile.TemporaryDirectory() as stage:
        paths, summary = _candidates(a.inputs, Path(stage))
        _print_import_summary(summary)
        results = [convert_file(p, Path(a.out), a.format, a.mode, window) for p in paths]
    write_table([r.__dict__ for r in results], Path(a.out) / "conversion_summary.csv")
    errs = [r for r in results if r.status == "error"]
    print(f"converted: {len(results) - len(errs)}  errors: {len(errs)}")
    for r in errs:
        print(f"  error: {Path(r.source).name}: {r.message}")
    return 1 if errs else 0


def cmd_dupes(a) -> int:
    from .duplicate_detection.detect import duplicate_report
    from .reporting.export import write_table
    from .dicom.index import collect_records
    with tempfile.TemporaryDirectory() as stage:  # keep staged ZIP contents alive until reports are done
        paths, summary = _candidates(a.inputs, Path(stage))
        _print_import_summary(summary)
        records, _ = collect_records(paths)
        rows = duplicate_report(records)
    write_table(rows, Path(a.out))
    print(f"{len({r['group_id'] for r in rows})} candidate group(s); report: {a.out} (nothing was deleted)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dicomtk", description="DICOM Research Toolkit (local, offline)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="discover DICOM files in folders/ZIPs")
    s.add_argument("inputs", nargs="+")
    s.set_defaults(fn=cmd_scan)

    s = sub.add_parser("inspect", help="show metadata of one file")
    s.add_argument("file")
    s.add_argument("--search")
    s.add_argument("--mask-sensitive", action="store_true")
    s.set_defaults(fn=cmd_inspect)

    s = sub.add_parser("profile", help="dataset statistics and charts")
    s.add_argument("inputs", nargs="+")
    s.add_argument("--out", required=True)
    s.add_argument("--modality")
    s.add_argument("--manufacturer")
    s.add_argument("--date-from")
    s.add_argument("--date-to")
    s.set_defaults(fn=cmd_profile)

    s = sub.add_parser("validate", help="validation report (.csv/.json/.xlsx)")
    s.add_argument("inputs", nargs="+")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("anonymize", help="write anonymized COPIES to a new folder")
    s.add_argument("inputs", nargs="+")
    s.add_argument("--out", required=True)
    s.add_argument("--secret-file", default="anonymization_secret.txt")
    s.add_argument("--profile")
    s.add_argument("--report-dir", default="anonymization_reports")
    s.add_argument("--key", help="optional CSV mapping real patient IDs to pseudonyms (sensitive)")
    s.set_defaults(fn=cmd_anonymize)

    s = sub.add_parser("convert", help="convert to PNG/JPEG/TIFF")
    s.add_argument("inputs", nargs="+")
    s.add_argument("--out", required=True)
    s.add_argument("--format", default="png", choices=["png", "jpeg", "tiff"])
    s.add_argument("--mode", default="display", choices=["display", "raw"])
    s.add_argument("--window-center", type=float)
    s.add_argument("--window-width", type=float)
    s.set_defaults(fn=cmd_convert)

    s = sub.add_parser("dupes", help="duplicate candidates report")
    s.add_argument("inputs", nargs="+")
    s.add_argument("--out", required=True)
    s.set_defaults(fn=cmd_dupes)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
