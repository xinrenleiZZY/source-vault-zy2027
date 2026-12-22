from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from .bootstrap import bootstrap
from .exporter import FeishuTemplateExporter
from .json_repository import JsonRepository
from .reporter import (
    compare_against_reference,
    write_export_manifest,
    write_preview,
    write_run_manifest,
    write_validation_report,
    write_validation_summary,
)
from .rule_engine import ScheduleEngine
from .validator import has_errors, validate_assignments, validate_bundle


DEFAULT_DATA_ROOT = Path("data/private/prototype")
DEFAULT_MASTER = Path(
    "docs/全部同事对应部门以及班次和规则2026.11.27.xlsx"
)
DEFAULT_TEMPLATE_DIR = Path("docs/飞书12月多公司主体排班")


def _print_issue_summary(issues) -> None:
    counts = Counter(issue.severity for issue in issues)
    print(
        f"validation: errors={counts.get('ERROR', 0)} "
        f"warnings={counts.get('WARNING', 0)} info={counts.get('INFO', 0)}"
    )
    for issue in [item for item in issues if item.severity == "ERROR"][:30]:
        print(f"  {issue.code} {issue.entity_id or '-'}: {issue.message}")


def _load(args):
    data_root = Path(args.data_root)
    bundle = JsonRepository(data_root).load()
    project_root = Path(args.project_root).resolve()
    return bundle, project_root, data_root


def _generate(args):
    bundle, project_root, _ = _load(args)
    issues = validate_bundle(bundle, project_root)
    engine = ScheduleEngine(bundle)
    assignments, engine_issues = engine.generate(args.month)
    issues.extend(engine_issues)
    issues.extend(validate_assignments(bundle, assignments))
    output_root = project_root / bundle.config.output_root
    run_dir = output_root / args.month
    preview_csv, preview_json = write_preview(
        bundle,
        assignments,
        output_root,
        args.month,
    )
    reports_dir = run_dir / "reports"
    write_validation_report(reports_dir / "validation_report.json", issues)
    write_validation_summary(reports_dir / "validation_summary.md", issues)
    comparison = compare_against_reference(
        bundle,
        assignments,
        project_root,
        reports_dir / "compare_with_reference.csv",
    )
    write_run_manifest(
        run_dir / "manifests" / "run_manifest.json",
        bundle,
        args.month,
        assignments,
        issues,
        [preview_csv, preview_json],
        comparison=comparison,
    )
    _print_issue_summary(issues)
    print(f"preview: {preview_csv}")
    print(
        "reference comparison: "
        f"matched={comparison['total_matched_cells']} "
        f"mismatched={comparison['total_mismatched_cells']}"
    )
    if args.fail_on_error and has_errors(issues):
        return 2
    return 0


def _export(args):
    bundle, project_root, _ = _load(args)
    issues = validate_bundle(bundle, project_root)
    engine = ScheduleEngine(bundle)
    assignments, engine_issues = engine.generate(args.month)
    issues.extend(engine_issues)
    issues.extend(validate_assignments(bundle, assignments))
    output_root = project_root / bundle.config.output_root
    files = FeishuTemplateExporter(bundle, project_root).export_month(
        args.month,
        assignments,
        output_root,
        company_id=args.company_id,
        template_id=args.template_id,
        force=args.force,
    )
    write_export_manifest(
        output_root / args.month / "manifests" / "export_manifest.json",
        args.month,
        files,
    )
    _print_issue_summary(issues)
    for path in files:
        print(f"exported: {path}")
    if args.fail_on_error and has_errors(issues):
        return 2
    return 0


def _bootstrap(args):
    project_root = Path(args.project_root).resolve()
    manifest = bootstrap(
        master_path=(project_root / args.master).resolve(),
        template_dir=(project_root / args.templates).resolve(),
        output_root=(project_root / args.data_root).resolve(),
        project_root=project_root,
        force=args.force,
    )
    print(json.dumps(manifest["counts"], ensure_ascii=False, indent=2))
    return 0


def _validate(args):
    bundle, project_root, _ = _load(args)
    issues = validate_bundle(bundle, project_root)
    _print_issue_summary(issues)
    if args.fail_on_error and has_errors(issues):
        return 2
    return 0


def _run(args):
    status = _generate(args)
    if status and args.fail_on_error:
        return status
    if args.export:
        return _export(args)
    return status


def _compare(args):
    bundle, project_root, _ = _load(args)
    engine = ScheduleEngine(bundle)
    assignments, engine_issues = engine.generate(args.month)
    output_root = project_root / bundle.config.output_root
    comparison = compare_against_reference(
        bundle,
        assignments,
        project_root,
        output_root / args.month / "reports" / "compare_with_reference.csv",
    )
    if engine_issues:
        _print_issue_summary(engine_issues)
    print(
        "reference comparison: "
        f"matched={comparison['total_matched_cells']} "
        f"mismatched={comparison['total_mismatched_cells']}"
    )
    return 2 if args.fail_on_error and comparison["total_mismatched_cells"] else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="attendance_scheduler")
    parser.add_argument(
        "--project-root",
        default=".",
        help="project root; defaults to current directory",
    )
    parser.add_argument(
        "--data-root",
        default=str(DEFAULT_DATA_ROOT),
        help="JSON data directory",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    bootstrap_parser = subparsers.add_parser(
        "bootstrap",
        help="create JSON files from the 2026-11-27 workbook and templates",
    )
    bootstrap_parser.add_argument("--master", default=str(DEFAULT_MASTER))
    bootstrap_parser.add_argument("--templates", default=str(DEFAULT_TEMPLATE_DIR))
    bootstrap_parser.add_argument("--force", action="store_true")
    bootstrap_parser.set_defaults(handler=_bootstrap)

    validate_parser = subparsers.add_parser("validate")
    validate_parser.add_argument("--fail-on-error", action="store_true")
    validate_parser.set_defaults(handler=_validate)

    generate_parser = subparsers.add_parser("generate")
    generate_parser.add_argument("--month", required=True)
    generate_parser.add_argument("--fail-on-error", action="store_true")
    generate_parser.set_defaults(handler=_generate)

    export_parser = subparsers.add_parser("export")
    export_parser.add_argument("--month", required=True)
    export_parser.add_argument("--company-id")
    export_parser.add_argument("--template-id")
    export_parser.add_argument("--force", action="store_true")
    export_parser.add_argument("--fail-on-error", action="store_true")
    export_parser.set_defaults(handler=_export)

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("--month", required=True)
    run_parser.add_argument("--export", action="store_true")
    run_parser.add_argument("--company-id")
    run_parser.add_argument("--template-id")
    run_parser.add_argument("--force", action="store_true")
    run_parser.add_argument("--fail-on-error", action="store_true")
    run_parser.set_defaults(handler=_run)

    compare_parser = subparsers.add_parser("compare")
    compare_parser.add_argument("--month", required=True)
    compare_parser.add_argument("--fail-on-error", action="store_true")
    compare_parser.set_defaults(handler=_compare)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
