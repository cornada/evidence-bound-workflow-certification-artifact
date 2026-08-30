#!/usr/bin/env python3
"""Freeze an outcome-blind local Claude/Codex validation snapshot.

Raw transcripts are copied only to a private root. The public receipt contains
aggregate structural counts and hashes, never text, paths, IDs, or project names.
The selection is deterministic and does not inspect terminal semantic outcomes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


TEST_RE = re.compile(
    r"(?:^|[;&|\s])(?:pytest|python\s+-m\s+pytest|npm\s+(?:run\s+)?test|pnpm\s+(?:run\s+)?test|yarn\s+test|go\s+test|cargo\s+test|swift\s+test|mvn\s+test|gradle\s+test|ctest|rspec)(?:\s|$)",
    re.I,
)
BUILD_RE = re.compile(
    r"(?:^|[;&|\s])(?:npm\s+(?:run\s+)?build|pnpm\s+(?:run\s+)?build|yarn\s+build|cargo\s+build|go\s+build|mvn\s+package|gradle\s+build|make(?:\s|$)|cmake\s+--build|latexmk|pdflatex|xelatex|lualatex)(?:\s|$)",
    re.I,
)
VERIFY_RE = re.compile(
    r"(?:verify|verification|check(?:sum)?|lint|typecheck|mypy|ruff|eslint|shellcheck|sha256sum|shasum)",
    re.I,
)
ERROR_RE = re.compile(
    r"(?:\"exit_code\"\s*:\s*[1-9]|process exited with code [1-9]|traceback|\bis_error\b.{0,8}\btrue\b)",
    re.I | re.S,
)
MUTATION_NAMES = {
    "edit",
    "write",
    "notebookedit",
    "apply_patch",
    "tools.apply_patch",
}
EXEC_NAMES = {"bash", "exec", "exec_command", "tools.exec_command"}
READ_NAMES = {"read", "view_image", "tools.view_image"}


@dataclass
class Surface:
    human_requests: int = 0
    actions: int = 0
    linked_results: int = 0
    tool_errors: int = 0
    recovered_errors: int = 0
    production_actions: int = 0
    test_receipts: int = 0
    build_receipts: int = 0
    verifier_receipts: int = 0
    readback_receipts: int = 0
    api_status_receipts: int = 0

    @property
    def independent_receipts(self) -> int:
        return (
            self.test_receipts
            + self.build_receipts
            + self.verifier_receipts
            + self.readback_receipts
            + self.api_status_receipts
        )

    @property
    def auditable(self) -> bool:
        return self.human_requests > 0 and self.production_actions > 0 and self.independent_receipts > 0


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def stable_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def parse_json(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {"raw": value}
        except json.JSONDecodeError:
            return {"raw": value}
    return {}


def command_from_args(args: dict[str, Any]) -> str:
    for key in ("cmd", "command", "raw"):
        value = args.get(key)
        if isinstance(value, str):
            return value
    return ""


def path_from_args(args: dict[str, Any]) -> str | None:
    for key in ("file_path", "path", "notebook_path"):
        value = args.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def is_external_side_effect(name: str) -> bool:
    lower = name.lower()
    if any(
        token in lower
        for token in (
            "update_plan",
            "goal",
            "memory",
            "notify",
            "search",
            "list",
            "get",
            "read",
            "find",
            "send_message",
            "followup_task",
            "spawn_agent",
            "wait_agent",
            "request_user_input",
            "collaboration",
        )
    ):
        return False
    return any(token in lower for token in ("send", "create", "update", "publish", "deploy", "upload", "submit"))


def account_call(surface: Surface, calls: dict[str, dict[str, Any]], call_id: str, name: str, args: dict[str, Any]) -> None:
    surface.actions += 1
    lower = name.lower()
    nested_patch = lower in EXEC_NAMES and "apply_patch" in command_from_args(args)
    if lower in MUTATION_NAMES or nested_patch or is_external_side_effect(lower):
        surface.production_actions += 1
    calls[call_id] = {"name": lower, "args": args}


def account_result(
    surface: Surface,
    calls: dict[str, dict[str, Any]],
    call_id: str,
    failed: bool,
    mutated_paths: set[str],
    unresolved_names: list[str],
) -> None:
    call = calls.get(call_id)
    if not call:
        return
    surface.linked_results += 1
    name = call["name"]
    args = call["args"]
    if failed:
        surface.tool_errors += 1
        unresolved_names.append(name)
        return
    if name in unresolved_names:
        surface.recovered_errors += 1
        unresolved_names.remove(name)
    if name in MUTATION_NAMES:
        target = path_from_args(args)
        if target:
            mutated_paths.add(target)
    elif name in READ_NAMES:
        target = path_from_args(args)
        if target and target in mutated_paths:
            surface.readback_receipts += 1
    elif name in EXEC_NAMES:
        command = command_from_args(args)
        if TEST_RE.search(command):
            surface.test_receipts += 1
        elif BUILD_RE.search(command):
            surface.build_receipts += 1
        elif VERIFY_RE.search(command):
            surface.verifier_receipts += 1
    elif is_external_side_effect(name):
        surface.api_status_receipts += 1


def scan_claude(path: Path) -> tuple[Surface, str | None, bool]:
    surface = Surface()
    calls: dict[str, dict[str, Any]] = {}
    mutated_paths: set[str] = set()
    unresolved_names: list[str] = []
    cwd: str | None = None
    is_sidechain = False
    with path.open(errors="replace") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if cwd is None and isinstance(row.get("cwd"), str):
                cwd = row["cwd"]
            is_sidechain = is_sidechain or row.get("isSidechain") is True
            if row.get("type") == "user":
                message = row.get("message")
                content = message.get("content") if isinstance(message, dict) else None
                only_results = isinstance(content, list) and content and all(
                    isinstance(block, dict) and block.get("type") == "tool_result" for block in content
                )
                if not only_results:
                    surface.human_requests += 1
            message = row.get("message")
            blocks = message.get("content") if isinstance(message, dict) else None
            if not isinstance(blocks, list):
                continue
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and isinstance(block.get("id"), str):
                    account_call(
                        surface,
                        calls,
                        block["id"],
                        str(block.get("name", "")),
                        parse_json(block.get("input")),
                    )
                elif block.get("type") == "tool_result" and isinstance(block.get("tool_use_id"), str):
                    account_result(
                        surface,
                        calls,
                        block["tool_use_id"],
                        block.get("is_error") is True,
                        mutated_paths,
                        unresolved_names,
                    )
    return surface, cwd, is_sidechain


def scan_codex(path: Path) -> tuple[Surface, str | None, bool]:
    surface = Surface()
    calls: dict[str, dict[str, Any]] = {}
    mutated_paths: set[str] = set()
    unresolved_names: list[str] = []
    cwd: str | None = None
    is_subagent = False
    with path.open(errors="replace") as handle:
        for line in handle:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            payload = row.get("payload")
            if not isinstance(payload, dict):
                continue
            if row.get("type") == "session_meta":
                if isinstance(payload.get("cwd"), str):
                    cwd = payload["cwd"]
                originator = str(payload.get("originator", "")).lower()
                thread_source = str(payload.get("thread_source", "")).lower()
                is_subagent = "subagent" in originator or "subagent" in thread_source
            if row.get("type") == "event_msg" and payload.get("type") == "user_message":
                surface.human_requests += 1
            if row.get("type") != "response_item":
                continue
            ptype = payload.get("type")
            if ptype in {"function_call", "custom_tool_call"}:
                call_id = payload.get("call_id") or payload.get("id")
                if isinstance(call_id, str):
                    account_call(
                        surface,
                        calls,
                        call_id,
                        str(payload.get("name", "")),
                        parse_json(payload.get("arguments", payload.get("input"))),
                    )
            elif ptype in {"function_call_output", "custom_tool_call_output"}:
                call_id = payload.get("call_id")
                if isinstance(call_id, str):
                    output = payload.get("output", "")
                    failed = bool(ERROR_RE.search(output if isinstance(output, str) else json.dumps(output)))
                    account_result(surface, calls, call_id, failed, mutated_paths, unresolved_names)
    return surface, cwd, is_subagent


def iter_sources(root: Path, harness: str, start: datetime, cutoff: datetime, max_bytes: int) -> Iterable[Path]:
    for path in sorted(root.rglob("*.jsonl")):
        if not path.is_file() or "/subagents/" in str(path):
            continue
        stat = path.stat()
        modified = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        if not (start <= modified <= cutoff):
            continue
        if not (20_000 <= stat.st_size <= max_bytes):
            continue
        if harness == "codex" and "/sessions/" not in str(path):
            continue
        yield path


def contamination_excluded(cwd: str | None) -> bool:
    if not cwd:
        return False
    lower = cwd.lower()
    return any(token in lower for token in ("papers-lab", "agent_workflow_reliability", "agent-reliability"))


def scan_harness(root: Path, harness: str, start: datetime, cutoff: datetime, max_bytes: int) -> tuple[Counter[str], list[dict[str, Any]]]:
    counts: Counter[str] = Counter()
    rows: list[dict[str, Any]] = []
    scanner = scan_claude if harness == "claude" else scan_codex
    for path in iter_sources(root, harness, start, cutoff, max_bytes):
        counts["structurally_scanned"] += 1
        surface, cwd, child = scanner(path)
        if child:
            counts["child_sessions_excluded"] += 1
            continue
        if contamination_excluded(cwd):
            counts["target_leakage_excluded"] += 1
            continue
        file_hash = sha256_file(path)
        values = asdict(surface)
        values["independent_receipts"] = surface.independent_receipts
        values["auditable"] = surface.auditable
        if not surface.auditable:
            counts["inauditable_excluded"] += 1
            continue
        counts["eligible"] += 1
        rows.append(
            {
                "harness": harness,
                "source_path": str(path),
                "source_bytes": path.stat().st_size,
                "source_sha256": file_hash,
                "session_hash": stable_hash(f"{harness}\t{file_hash}"),
                "modified_utc": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(),
                "surface": values,
            }
        )
    return counts, rows


def choose(rows: list[dict[str, Any]], n: int, salt: str) -> list[dict[str, Any]]:
    return sorted(rows, key=lambda row: stable_hash(f"{salt}\t{row['session_hash']}"))[:n]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--claude-root", required=True)
    parser.add_argument("--codex-root", required=True)
    parser.add_argument("--private-root", required=True)
    parser.add_argument("--private-manifest", required=True)
    parser.add_argument("--public-receipt", required=True)
    parser.add_argument("--start", default="2026-06-18T00:00:00+00:00")
    parser.add_argument("--cutoff", required=True)
    parser.add_argument("--per-harness", type=int, default=40)
    parser.add_argument("--max-file-mib", type=int, default=50)
    parser.add_argument("--salt", default="INC-12-local-validation-v1")
    args = parser.parse_args()

    start = datetime.fromisoformat(args.start).astimezone(timezone.utc)
    cutoff = datetime.fromisoformat(args.cutoff).astimezone(timezone.utc)
    max_bytes = args.max_file_mib * 1024 * 1024
    private_root = Path(args.private_root)
    raw_root = private_root / "raw"
    raw_root.mkdir(parents=True, exist_ok=True)

    all_rows: list[dict[str, Any]] = []
    scan_counts: dict[str, dict[str, int]] = {}
    for harness, root in (("claude", Path(args.claude_root)), ("codex", Path(args.codex_root))):
        counts, rows = scan_harness(root, harness, start, cutoff, max_bytes)
        if len(rows) < args.per_harness:
            raise RuntimeError(f"{harness}: only {len(rows)} eligible sessions, need {args.per_harness}")
        scan_counts[harness] = dict(sorted(counts.items()))
        all_rows.extend(choose(rows, args.per_harness, f"{args.salt}:{harness}"))

    copied_rows: list[dict[str, Any]] = []
    total_bytes = 0
    for row in sorted(all_rows, key=lambda item: (item["harness"], item["session_hash"])):
        extension = ".jsonl"
        target = raw_root / f"{row['harness']}-{row['session_hash']}{extension}"
        shutil.copy2(row["source_path"], target)
        if sha256_file(target) != row["source_sha256"]:
            raise RuntimeError(f"copy hash mismatch for {row['session_hash']}")
        total_bytes += target.stat().st_size
        copied = dict(row)
        copied["private_copy"] = str(target)
        copied_rows.append(copied)

    private_payload = {
        "schema_version": "1.0",
        "state": "RAW_PRIVATE_SNAPSHOT_FROZEN_OUTCOMES_UNOPENED",
        "start_utc": start.isoformat(),
        "cutoff_utc": cutoff.isoformat(),
        "selection": {
            "per_harness": args.per_harness,
            "salt": args.salt,
            "parent_only": True,
            "outcome_blind": True,
            "target_project_cwds_excluded": True,
            "max_file_mib": args.max_file_mib,
        },
        "scan_counts": scan_counts,
        "records": copied_rows,
    }
    private_manifest = Path(args.private_manifest)
    private_manifest.parent.mkdir(parents=True, exist_ok=True)
    private_manifest.write_text(json.dumps(private_payload, indent=2, sort_keys=True) + "\n")

    surface_digest_input = [
        {
            "harness": row["harness"],
            "source_bytes": row["source_bytes"],
            "source_sha256": row["source_sha256"],
            "surface": row["surface"],
        }
        for row in copied_rows
    ]
    by_harness = Counter(row["harness"] for row in copied_rows)
    totals = Counter()
    for row in copied_rows:
        for key, value in row["surface"].items():
            if isinstance(value, int):
                totals[key] += value
    public = {
        "schema_version": "1.0",
        "analysis_kind": "outcome_blind_local_claude_codex_validation_snapshot",
        "state": "RAW_PRIVATE_SNAPSHOT_FROZEN_OUTCOMES_UNOPENED",
        "records": len(copied_rows),
        "by_harness": dict(sorted(by_harness.items())),
        "source_window": {"start_utc": start.isoformat(), "cutoff_utc": cutoff.isoformat()},
        "scan_counts": scan_counts,
        "selected_totals": dict(sorted(totals.items())),
        "selected_bytes": total_bytes,
        "aggregate_surface_sha256": stable_hash(json.dumps(surface_digest_input, sort_keys=True, separators=(",", ":"))),
        "private_manifest_sha256": sha256_file(private_manifest),
        "selection": {
            "deterministic_hash_sample": True,
            "outcome_blind": True,
            "parent_sessions_only": True,
            "current_target_work_excluded_by_cwd": True,
            "semantic_outcomes_opened": False,
        },
        "claim_boundary": "new source-external contemporary validation candidate cohort; not merged into the original held-out test",
        "privacy": {"contains_text": False, "contains_paths": False, "contains_ids": False},
    }
    Path(args.public_receipt).write_text(json.dumps(public, indent=2, sort_keys=True) + "\n")
    print(json.dumps(public, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
