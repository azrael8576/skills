#!/usr/bin/env python3
"""Own one review run: private paths, exact-SHA worktree, compact eval archive.

GitHub I/O goes only through `gh api` (fetch in stage2, post in Stage 7). Nothing here calls a model.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import asdict, astuple, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Generic, TypeVar
from urllib.parse import quote, urlsplit

PR_HOST = "github.com"
REMOTE_HOSTS = {"github.com", "ssh.github.com"}
COMMENT_LIMIT = 65536  # GitHub rejects longer comment bodies
REFERENCES = ("finding-guide.md", "review-format.md", "review-brief.md", "security-gates.md")
SNAPSHOT_FILE = "execution/pr-snapshot.json"


@dataclass(frozen=True)
class RunError:
    error_type: str
    message: str


T = TypeVar("T")


@dataclass(frozen=True)
class Result(Generic[T]):
    value: T | None = None
    error: RunError | None = None


class RunFailure(Exception):
    def __init__(self, error_type: str, message: str) -> None:
        super().__init__(message)
        self.error = RunError(error_type, message)


@dataclass(frozen=True)
class Run:
    run_id: str
    mode: str
    repo: str
    pr_number: int
    host: str
    model_id: str
    language: str
    started_at: str
    workspace: str
    run_dir: str
    temp_dir: str
    worktree_path: str
    source_ref: str
    skill_path: str
    remote: str


@dataclass(frozen=True)
class Outcome:
    status: str
    failed_stage: str | None = None
    error: RunError | None = None


def _path(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts:
        raise RunFailure("artifact-write-failed", f"Expected absolute path without traversal: {value}")
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise RunFailure("artifact-write-failed", f"Symlink path is not allowed: {value}")
    return path.resolve()


def _real(value: str) -> Path:
    """A root the caller passes may sit behind a symlink (skill installers link skill folders): resolve it once,
    so every path derived from it is symlink-free and passes `_path`."""
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts:
        raise RunFailure("artifact-write-failed", f"Expected absolute path without traversal: {value}")
    return _path(str(path.resolve()))


def _outside(path: Path, workspace: Path) -> None:
    if path == workspace or workspace in path.parents:
        raise RunFailure("artifact-write-failed", f"Run paths must be outside workspace: {path}")


def _write_json(path: Path, value: object) -> None:
    _write(path, (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode())


def _write(path: Path, data: bytes) -> None:
    _path(str(path))
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _json(path: Path) -> dict[str, object]:
    _path(str(path))
    value: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RunFailure("artifact-write-failed", f"Expected JSON object: {path}")
    return {str(key): item for key, item in value.items()}


def _git(workspace: str, *args: str) -> subprocess.CompletedProcess[str]:
    # A credential prompt would hang until the timeout; fail fast instead.
    return subprocess.run(["git", "-C", workspace, *args], capture_output=True, text=True, encoding="utf-8", timeout=120,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})


def initialize(
    *, workspace: str, skill_path: str, repo: str, pr_number: int, mode: str,
    host: str, model_id: str, language: str, temp_root: str, eval_root: str,
    started_at: datetime, run_id: str, remote: str,
) -> Result[Run]:
    """Allocate unique directories. Clock, identity, roots and reviewer are explicit inputs."""
    created: list[Path] = []
    try:
        if mode not in {"normal", "eval"} or pr_number <= 0:
            raise RunFailure("artifact-write-failed", "Expected normal/eval mode and positive PR ID")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) or any(part in {".", ".."} for part in repo.split("/")):
            raise RunFailure("artifact-write-failed", "Invalid owner/repo")
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", remote):
            raise RunFailure("artifact-write-failed", f"Invalid remote name: {remote!r}")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", host) or not model_id.strip() or not language.strip():
            raise RunFailure("artifact-write-failed", "Host slug, model identifier and language are required")
        if str(uuid.UUID(run_id)) != run_id or started_at.tzinfo is None:
            raise RunFailure("artifact-write-failed", "Expected full UUID and timezone-aware start time")
        workspace_path, skill = _real(workspace), _real(skill_path)
        if not workspace_path.is_dir():
            raise RunFailure("artifact-write-failed", f"Workspace does not exist: {workspace}")
        if _git(str(workspace_path), "rev-parse", "--git-dir").returncode != 0:
            raise RunFailure("worktree-failed", f"Workspace is not a Git repository: {workspace}")
        for guide in REFERENCES:
            if not (skill / "references" / guide).is_file():
                raise RunFailure("review-guide-missing", f"Missing {skill}/references/{guide}")
        temporary = _real(temp_root) / f"github-cr-{run_id}"
        _outside(temporary, workspace_path)
        timestamp = started_at.astimezone(timezone.utc)
        archive = temporary
        if mode == "eval":
            root = _real(eval_root)
            _outside(root, workspace_path)
            archive = root / PR_HOST / repo / f"pr-{pr_number}" / f"{timestamp:%Y%m%dT%H%M%SZ}_{host}_{run_id}"
            if archive == temporary or temporary in archive.parents or archive in temporary.parents:
                raise RunFailure("artifact-write-failed", "Eval archive and temporary directory must be separate")
        temporary.parent.mkdir(parents=True, exist_ok=True)
        temporary.mkdir(mode=0o700)
        created.append(temporary)
        if archive != temporary:
            archive.parent.mkdir(parents=True, exist_ok=True)
            _path(str(archive.parent))
            archive.mkdir(mode=0o700)
            created.append(archive)
        run = Run(run_id, mode, repo, pr_number, host, model_id, language, timestamp.isoformat(),
                  str(workspace_path), str(archive), str(temporary), str(temporary / "worktree"), f"refs/cr/{run_id}/source",
                  # Eval reads the frozen copy so the archived skill is the one actually used.
                  str(archive / "skill") if mode == "eval" else str(skill), remote)
        _write_json(temporary / ".cr-owner.json", asdict(run))
        for name in ("input", "output", "execution"):
            (archive / name).mkdir()
        if mode == "eval":
            # Snapshot only the instructions/code used by this workflow, not caches or eval fixtures.
            for relative in ("SKILL.md", "references", "scripts"):
                source = skill / relative
                destination = archive / "skill" / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                if source.is_dir():
                    for file in source.rglob("*"):
                        if file.is_file() and "__pycache__" not in file.parts:
                            _path(str(file))
                            target = destination / file.relative_to(source)
                            target.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(file, target)
                else:
                    shutil.copyfile(source, destination)
        skill_text = (skill / "SKILL.md").read_text(encoding="utf-8")
        version = re.search(r"^version: (.+)$", skill_text, re.MULTILINE)
        git_version = _git(str(workspace_path), "--version")
        revision = _git(str(skill), "rev-parse", "HEAD")
        dirty = _git(str(skill), "status", "--porcelain", "--", str(skill))
        manifest: dict[str, object] = {
            **asdict(run), "schema_version": 1, "status": "running", "finished_at": None,
            "pr_url": f"https://{PR_HOST}/{repo}/pull/{pr_number}",
            "snapshot": None, "input_fingerprint": None, "failed_stage": None, "error": None,
            "publish_status": "skipped_eval" if mode == "eval" else "not_attempted",
            "gates": {"rule": "not_run", "output": "not_run", "structure": "not_run"},
            "versions": {"skill": version.group(1) if version else "unavailable", "gh": "unavailable",
                         "git": git_version.stdout.strip() if git_version.returncode == 0 else "unavailable",
                         "codegraph": "unavailable", "skill_revision": revision.stdout.strip() if revision.returncode == 0 else None,
                         "skill_dirty": bool(dirty.stdout) if dirty.returncode == 0 else None},
            "observability": {key: {"status": "unavailable", "reason": "Host did not export this measurement"}
                              for key in ("host_trace", "tokens", "cost", "model_parameters")},
            "cleanup": {"status": "not_run", "remaining_paths": [str(temporary)]}, "files": [],
        }
        _write_json(archive / "run.json", manifest)
        _record(archive, "prepare", started_at, started_at, "passed")
        return Result(value=run)
    except (RunFailure, OSError, ValueError, subprocess.SubprocessError) as exc:
        error = exc.error if isinstance(exc, RunFailure) else RunError("artifact-write-failed", str(exc))
        for path in reversed(created):
            try:
                shutil.rmtree(path)
            except OSError as cleanup_error:
                error = RunError(error.error_type, f"{error.message}; initialization cleanup failed at {path}: {cleanup_error}")
        return Result(error=error)


def load_run(run_dir: str) -> Result[Run]:
    try:
        root = _path(run_dir)
        manifest = _json(root / "run.json")
        values = {field: manifest.get(field) for field in Run.__dataclass_fields__}
        if any(not isinstance(value, str) for key, value in values.items() if key != "pr_number") or not isinstance(values["pr_number"], int):
            raise RunFailure("artifact-write-failed", "Invalid run identity in manifest")
        run = Run(**values)  # type: ignore[arg-type]
        if run.mode not in {"normal", "eval"} or str(uuid.UUID(run.run_id)) != run.run_id:
            raise RunFailure("artifact-write-failed", "Invalid run identity")
        temporary, workspace = _path(run.temp_dir), _path(run.workspace)
        _outside(root, workspace)
        _outside(temporary, workspace)
        if temporary.name != f"github-cr-{run.run_id}" or run.run_dir != str(root) or run.worktree_path != str(temporary / "worktree") or run.source_ref != f"refs/cr/{run.run_id}/source":
            raise RunFailure("artifact-write-failed", "Run path/ref ownership mismatch")
        if _json(temporary / ".cr-owner.json") != asdict(run):
            raise RunFailure("artifact-write-failed", "Run owner marker mismatch; refusing cleanup")
        _path(run.worktree_path)
        _path(run.skill_path)
        return Result(value=run)
    except (RunFailure, OSError, ValueError) as exc:
        return Result(error=exc.error if isinstance(exc, RunFailure) else RunError("artifact-write-failed", str(exc)))


def prepare_worktree(run: Run, source_sha: str, source_remote: str) -> Result[str]:
    """Fetch only the exact missing commit into this invocation's private ref."""
    try:
        owned = load_run(run.run_dir)
        if owned.error:
            raise RunFailure(owned.error.error_type, owned.error.message)
        if owned.value != run:
            raise RunFailure("artifact-write-failed", "Run identity changed")
        if not re.fullmatch(r"[0-9a-f]{40}", source_sha) or not source_remote or source_remote.startswith("-"):
            raise RunFailure("worktree-failed", "Expected full source SHA and a source remote")
        if Path(run.worktree_path).exists():
            raise RunFailure("worktree-failed", "This invocation already has a worktree")
        if _git(run.workspace, "cat-file", "-e", f"{source_sha}^{{commit}}").returncode != 0:
            # A fork PR's head lives in the PR repository only under refs/pull/<n>/head.
            for refspec in (f"{source_sha}:{run.source_ref}", f"+refs/pull/{run.pr_number}/head:{run.source_ref}"):
                fetch = _git(run.workspace, "fetch", "--no-write-fetch-head", "--no-tags", "--no-recurse-submodules", source_remote, refspec)
                if fetch.returncode == 0 and _git(run.workspace, "cat-file", "-e", f"{source_sha}^{{commit}}").returncode == 0:
                    break
            else:
                # Git stderr can contain credentials embedded in remote URLs.
                raise RunFailure("worktree-failed", f"Exact source SHA unavailable: {source_sha}; git fetch exit {fetch.returncode}. Check source remote access and commit availability.")
        added = _git(run.workspace, "worktree", "add", "--detach", run.worktree_path, source_sha)
        if added.returncode != 0:
            raise RunFailure("worktree-failed", added.stderr.strip())
        head = _git(run.worktree_path, "rev-parse", "HEAD")
        if head.returncode != 0 or head.stdout.strip() != source_sha:
            raise RunFailure("worktree-failed", "Detached worktree HEAD does not match PR snapshot")
        return Result(value=source_sha)
    except (RunFailure, OSError, subprocess.SubprocessError) as exc:
        error = exc.error if isinstance(exc, RunFailure) else RunError("worktree-failed", str(exc))
        return Result(error=error)


ARTIFACT_KEYS = ("metadata", "description", "labels", "comments", "changed_files", "diff", "target_review_rule")
OPTIONAL_ARTIFACTS = {"description", "labels", "comments"}
SUMMARY_KEYS = {"PR_TITLE": "title", "PR_AUTHOR": "author", "SOURCE_BRANCH": "source", "TARGET_BRANCH": "target", "PR_STATE": "state"}


# Stages run by the agent leave a file; its write time ends that stage.
AGENT_STAGES = (("stage3-rule-gate", "output/security-gates.json"), ("stage4-findings", "output/findings.json"),
                ("stage5-render", "output/review-draft.md"))


def _stages(root: Path) -> list[dict[str, str]]:
    path = root / "execution/stages.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] if path.is_file() else []


def _record(root: Path, stage: str, started: datetime, finished: datetime, status: str, error: dict[str, str] | None = None) -> None:
    line: dict[str, object] = {"stage": stage, "started_at": started.astimezone(timezone.utc).isoformat(),
                               "finished_at": finished.astimezone(timezone.utc).isoformat(), "status": status}
    if error:
        line["error"] = error
    with (root / "execution/stages.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")


def _catch_up(root: Path) -> None:
    for stage, relative in AGENT_STAGES:
        path, recorded = root / relative, _stages(root)
        if not path.is_file() or any(line["stage"] == stage for line in recorded):
            continue
        status, error = "passed", None
        if stage == "stage3-rule-gate":
            rule = _json(path).get("rule")
            status = str(rule.get("status")) if isinstance(rule, dict) else "failed"
        finished = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        started = datetime.fromisoformat(recorded[-1]["finished_at"]) if recorded else finished
        _record(root, stage, min(started, finished), finished, status, error)


def _snapshot(run: Run) -> dict[str, object]:
    """The saved PR snapshot, verified complete; its artifacts must sit in this run's input/."""
    response = Path(run.run_dir) / SNAPSHOT_FILE
    if not response.is_file():
        raise RunFailure("artifact-write-failed", f"Missing PR snapshot: {response}")
    payload = _json(response)
    if "error_type" in payload:
        raise RunFailure(str(payload.get("error_type") or "artifact-write-failed"), str(payload.get("message") or "Fetching the PR failed"))
    paths, summary = payload.get("artifact_paths"), payload.get("pr_summary")
    if not isinstance(paths, dict) or not isinstance(summary, dict) or not isinstance(payload.get("review_rule_changed_in_pr"), bool):
        raise RunFailure("artifact-write-failed", "PR snapshot lacks artifact_paths, pr_summary or review_rule_changed_in_pr")
    for key in SUMMARY_KEYS.values():
        if not isinstance(summary.get(key), str) or not summary[key].strip():
            raise RunFailure("artifact-write-failed", f"PR snapshot lacks pr_summary.{key}")
    inputs = Path(run.run_dir) / "input"
    for key in ARTIFACT_KEYS:
        value = paths.get(key)
        path = _path(value) if isinstance(value, str) else None
        if path is None or path.parent != inputs or not path.is_file():
            raise RunFailure("artifact-write-failed", f"Artifact {key} is missing or outside {inputs}")
        if key not in OPTIONAL_ARTIFACTS and path.stat().st_size == 0:
            raise RunFailure("artifact-write-failed", f"Artifact {key} is empty: {path}")
    return payload


def _template(skill: Path) -> str:
    text = (skill / "references/review-brief.md").read_text(encoding="utf-8")
    blocks = re.findall(r"^```text\n(.*?)^```$", text.split("## Brief", 1)[-1], re.MULTILINE | re.DOTALL)
    if "## Brief" not in text or len(blocks) != 1:
        raise RunFailure("artifact-write-failed", "review-brief.md must have exactly one text block under ## Brief")
    return str(blocks[0])


def render_brief(run: Run, codegraph_available: bool, now: datetime) -> Result[dict[str, str]]:
    """Write the paths-only review brief the agent reads at Stage 4."""
    try:
        payload = _snapshot(run)
        summary, paths, snapshot = payload["pr_summary"], payload["artifact_paths"], payload.get("snapshot")
        assert isinstance(summary, dict) and isinstance(paths, dict)
        if not isinstance(snapshot, dict):
            raise RunFailure("artifact-write-failed", "PR snapshot has no commit SHAs")
        timestamp = now.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
        root = Path(run.run_dir)
        values = {"PR_NUMBER": str(run.pr_number), "REPO": run.repo, "MODEL_ID": run.model_id,
                  "REVIEW_TIMESTAMP": timestamp, "USER_LANG": run.language, "WORKTREE_PATH": run.worktree_path,
                  "REVIEW_RULE_CHANGED_IN_PR": str(payload["review_rule_changed_in_pr"]).lower(),
                  "SKILL_PATH": run.skill_path, "CODEGRAPH_AVAILABLE": str(codegraph_available).lower(),
                  "FINDINGS_PATH": str(root / "output/findings.json"), "DRAFT_PATH": str(root / "output/review-draft.md"),
                  "BASE_SHA": str(snapshot.get("merge_base_sha")), "SOURCE_SHA": str(snapshot.get("source_sha")),
                  **{name: str(summary[key]) for name, key in SUMMARY_KEYS.items()},
                  **{f"artifact_paths.{key}": str(paths[key]) for key in ARTIFACT_KEYS}}

        def substitute(match: re.Match[str]) -> str:
            if match.group(1) not in values:
                raise RunFailure("artifact-write-failed", f"Unknown brief placeholder: {match.group(0)}")
            return values[match.group(1)]

        # One pass, so braces inside values (e.g. a PR title) are never expanded.
        text = re.sub(r"\{([A-Za-z_][\w.]*)\}", substitute, _template(Path(run.skill_path)))
        manifest = _json(root / "run.json")
        manifest["brief"] = {"review_timestamp": timestamp, "codegraph_available": codegraph_available,
                                "source_branch": summary["source"], "target_branch": summary["target"],
                                "source_sha": snapshot.get("source_sha"), "target_sha": snapshot.get("base_tip_sha")}
        path = root / "execution/review-brief.md"
        _write(path, text.encode("utf-8"))
        _write_json(root / "run.json", manifest)
        return Result(value={"brief_path": str(path), "review_timestamp": timestamp})
    except (RunFailure, OSError, ValueError) as exc:
        return Result(error=exc.error if isinstance(exc, RunFailure) else RunError("artifact-write-failed", str(exc)))


# Review Output Gate (rules also listed in README "Gates"). Favor false positives over a leaked secret in a posted comment.
LEAK_PATTERNS = (
    ("private-key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("certificate", re.compile(r"-----BEGIN CERTIFICATE-----")),
    ("ssh-key", re.compile(r"\b(?:ssh-rsa|ssh-ed25519|ecdsa-sha2-nistp\d+) AAAA[0-9A-Za-z+/]{20,}")),
    ("token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_\w{22,}|\bsk-[\w-]{20,}|\bAKIA[0-9A-Z]{16}\b")),
    ("password", re.compile(r"(?i)(?:password|passwd|\u5bc6\u78bc)\s*[:\uff1a=]\s*[\"'](?!\*+[\"'])[^\"'\s]{4,}[\"']")),
    ("system-file", re.compile(r"^[a-z_][\w.-]*:[x*!]?:\d+:\d+:|^[\w.-]+:\$(?:1|2[aby]|5|6|y)\$")),
)
BASE64 = re.compile(r"[A-Za-z0-9+/]{80,}={0,2}")
ENV_LINE = re.compile(r"^\s*[A-Z][A-Z0-9_]*=\S")
# One finding = one table row led by its severity badge (references/review-format.md).
FINDING_ROW = re.compile(r"^\|\s*(🔴|🟡|🟢)", re.MULTILINE)


def output_gate_failures(review: str, changed_files: list[str], diff: str) -> list[str]:
    """Evidence names line and category only, never the matched text."""
    failures: list[str] = []
    env_run = 0
    for number, line in enumerate(review.splitlines(), 1):
        failures += [f"line {number}: {name}" for name, pattern in LEAK_PATTERNS if pattern.search(line)]
        if any(token not in diff and re.search("[A-Z]", token) and re.search("[a-z]", token) and re.search("[0-9]", token)
               for token in BASE64.findall(line)):
            failures.append(f"line {number}: base64")
        env_run = env_run + 1 if ENV_LINE.match(line) else 0
        if env_run == 5:
            failures.append(f"line {number}: env-dump")
    cited = any(path in review or Path(path).name in review for path in changed_files)
    if FINDING_ROW.search(review) and not cited:
        failures.append("relevance: no changed file is cited; name the changed file that causes each finding")
    return failures


VISIBLE_ID = re.compile(r"(?<![\w-])F\d+(?!\w)")
HIDDEN_OR_CODE = re.compile(r"(<!--.*?-->|`[^`]*`)")


def readable_ids(review: str, findings_path: Path) -> str:
    """GitHub hides `<!-- F1 -->`, so a visible F1 points at nothing: replace it with that finding's file:line.

    Code blocks, code spans and hidden comments stay as written; without a readable findings file nothing changes.
    """
    try:
        findings = {f["id"]: f for f in json.loads(findings_path.read_text(encoding="utf-8"))["findings"]}
    except (OSError, ValueError, KeyError, TypeError):
        return review

    def location(match: re.Match[str]) -> str:
        finding = findings.get(match.group(0))
        if not isinstance(finding, dict) or not finding.get("file"):
            return match.group(0)
        name = Path(str(finding["file"])).name
        return f"`{name}:{finding['line']}`" if finding.get("line") else f"`{name}`"

    lines, fenced = [], False
    for line in review.splitlines(keepends=True):
        fence = line.lstrip().startswith("```")
        fenced ^= fence
        if fence or fenced:
            lines.append(line)
            continue
        parts = HIDDEN_OR_CODE.split(line)
        lines.append("".join(part if i % 2 else VISIBLE_ID.sub(location, part) for i, part in enumerate(parts)))
    return "".join(lines)


def stamped(draft: str, brief: dict[str, object]) -> str:
    """Pin the branch line to the reviewed commits: branches move after review."""
    source, target, source_sha, target_sha = (str(brief.get(key) or "") for key in
                                              ("source_branch", "target_branch", "source_sha", "target_sha"))
    if source and target and source_sha and target_sha:
        draft = draft.replace(f"`{source}` → `{target}` · ",
                              f"`{source}` [{source_sha[:7]}] → `{target}` [{target_sha[:7]}] · ", 1)
    return draft


def posted_review(draft: str, manifest: dict[str, object]) -> bytes:
    """The validated draft, stamped, plus a GitHub-hidden version marker; added after validation, so it never blocks posting."""
    versions, brief = manifest.get("versions"), manifest.get("brief")
    version = versions.get("skill") if isinstance(versions, dict) else None
    draft = stamped(draft, brief if isinstance(brief, dict) else {})
    return f"{draft.rstrip(chr(10))}\n\n<!-- github-code-review {version or 'unavailable'} -->\n".encode()


def finalize(run: Run, clock: Callable[[], datetime]) -> Result[dict[str, object]]:
    """Stage 6: structure validator + output gate; only a passing draft becomes output/review.md.

    findings.json is the finder→render hand-off and the eval's input; it is never a posting gate.
    """
    root = Path(run.run_dir)
    draft, review, gates_path = root / "output/review-draft.md", root / "output/review.md", root / "output/security-gates.json"
    _catch_up(root)
    started = clock()
    try:
        if not draft.is_file():
            raise RunFailure("review-validation-failed", f"The render phase wrote no draft: {draft}")
        draft.write_text(readable_ids(draft.read_text(encoding="utf-8"), root / "output/findings.json"), encoding="utf-8")
        gates = _json(gates_path) if gates_path.is_file() else {}
        rule = gates.get("rule")
        if not isinstance(rule, dict) or rule.get("status") != "passed":
            raise RunFailure("review-validation-failed", "Target review rule gate has not passed")
        payload = _snapshot(run)
        manifest = _json(root / "run.json")
        brief = manifest.get("brief")
        summary, paths = payload["pr_summary"], payload["artifact_paths"]
        assert isinstance(summary, dict) and isinstance(paths, dict)
        if not isinstance(brief, dict):
            raise RunFailure("review-validation-failed", "Run has no brief parameters; run stage2 first")
        validator = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("validate_review_structure.py")), "--review-file", str(draft),
             "--pr-number", str(run.pr_number), "--source", str(summary["source"]), "--target", str(summary["target"]),
             "--author", str(summary["author"]), "--model-id", run.model_id, "--timestamp", str(brief["review_timestamp"])],
            capture_output=True, timeout=120)
        _write(root / "output/validation.json", validator.stdout)
        structure = json.loads(validator.stdout)
        text = draft.read_text(encoding="utf-8")
        changed = [name for name in Path(str(paths["changed_files"])).read_text(encoding="utf-8").splitlines() if name]
        leaks = output_gate_failures(text, changed, Path(str(paths["diff"])).read_text(encoding="utf-8"))
        leaks += [f"isolation: {problem}" for problem in isolation_problems(run)]
        gates["output"] = {"status": "failed" if leaks else "passed", "evidence": leaks or ["No secret-leak pattern; a changed file is cited or there are no findings"]}
        _write_json(gates_path, gates)
        failures = [str(item["message"]) for item in structure.get("failures", [])] + leaks
        posted = posted_review(text, manifest)
        if len(posted.decode("utf-8")) > COMMENT_LIMIT:
            failures.append(f"length: the posted comment would exceed GitHub's {COMMENT_LIMIT:,} characters; shorten the rows or drop code blocks")
        if failures or structure.get("ok") is not True:
            raise RunFailure("review-validation-failed", "; ".join(failures))
        _write(review, posted)
        verdict = next((line.strip() for line in text.splitlines() if line.startswith("**Verdict")), None)
        _record(root, "stage6-finalize", started, clock(), "passed")
        return Result(value={"ok": True, "verdict": verdict, "review_path": str(review)})
    except (RunFailure, OSError, ValueError, subprocess.SubprocessError) as exc:
        review.unlink(missing_ok=True)
        error = exc.error if isinstance(exc, RunFailure) else RunError("review-validation-failed", str(exc))
        _record(root, "stage6-finalize", started, clock(), "failed", asdict(error))
        return Result(error=error)


def _remote_location(url: str) -> tuple[str, str]:
    """Host and owner/repo of https://, ssh:// or scp-style (git@host:path) remotes; never the credentials."""
    if "://" in url:
        parts = urlsplit(url)
        host, path = parts.hostname or "", parts.path
    else:
        host, _, path = url.partition(":")
        host = host.rsplit("@", 1)[-1]
    return host.lower(), path.strip("/").removesuffix(".git")


def parse_pr_url(url: str) -> Result[tuple[str, int]]:
    """Stage 1: only github.com pull request URLs are in scope."""
    match = re.fullmatch(rf"https?://{re.escape(PR_HOST)}/([\w.\-]+/[\w.\-]+)/pull/([1-9]\d*)(?:[/?#]\S*)?", url.strip())
    if not match:
        return Result(error=RunError("invalid-pr-url", f"Not a {PR_HOST} pull request URL: {url}"))
    return Result(value=(match.group(1), int(match.group(2))))


def matching_remote(workspace: str, repo: str) -> Result[str]:
    """Stage 1: origin, or upstream in a fork clone, must be the PR repository before anything is allocated."""
    seen: list[str] = []
    for name in ("origin", "upstream"):
        url = _git(workspace, "remote", "get-url", name) if Path(workspace).is_dir() else None
        if url is None or url.returncode != 0:
            continue
        host, current = _remote_location(url.stdout.strip())
        if host in REMOTE_HOSTS and current.lower() == repo.lower():  # GitHub owner and repository names are case-insensitive
            return Result(value=name)
        seen.append(f"{name} is {host}/{current}")
    found = "; ".join(seen) or "Workspace has no origin or upstream remote"
    return Result(error=RunError("workspace-mismatch", f"{found}; PR repository is {PR_HOST}/{repo}; open a local clone of it and retry"))


GH_MIN_VERSION = (2, 48)  # `gh api --paginate --slurp`


def gh_version(gh: list[str]) -> Result[str]:
    """Stage 1: gh must run and support `--slurp`; authentication is checked by the first API call."""
    try:
        done = subprocess.run([*gh, "--version"], capture_output=True, text=True, encoding="utf-8", timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        return Result(error=RunError("gh-unavailable", f"GitHub CLI could not run: {exc}; install gh 2.48 or later"))
    found = re.search(r"gh version (\d+)\.(\d+)\S*", done.stdout)
    if done.returncode != 0 or not found or (int(found.group(1)), int(found.group(2))) < GH_MIN_VERSION:
        return Result(error=RunError("gh-unavailable", f"Found {found.group(0) if found else 'no gh version'}; install gh 2.48 or later"))
    return Result(value=found.group(0))


def _gh(gh: list[str], args: list[str], error_type: str) -> str:
    """One `gh api` call on github.com; a failure names the HTTP status, never gh's raw stderr."""
    try:
        done = subprocess.run([*gh, "api", "--hostname", PR_HOST, *args], capture_output=True, text=True,
                              encoding="utf-8", timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        raise RunFailure("gh-unavailable", f"GitHub CLI could not run: {exc}") from exc
    if done.returncode == 0:
        return done.stdout
    status = re.search(r"\(HTTP (\d{3})\)", done.stderr)
    if done.returncode == 4 or (status and status.group(1) == "401"):  # gh exits 4 when no account is logged in
        raise RunFailure("gh-auth-failed", f"GitHub CLI is not authenticated for {PR_HOST}; run `gh auth login`")
    raise RunFailure(error_type, f"GitHub returned HTTP {status.group(1)}" if status else f"gh api exited {done.returncode}")


def _gh_json(gh: list[str], args: list[str], error_type: str) -> object:
    try:
        value: object = json.loads(_gh(gh, args, error_type))
    except json.JSONDecodeError as exc:
        raise RunFailure(error_type, f"gh api returned no JSON for {args[0]}") from exc
    return value


def _gh_object(gh: list[str], endpoint: str, error_type: str) -> dict[str, object]:
    value = _gh_json(gh, [endpoint], error_type)
    if not isinstance(value, dict):
        raise RunFailure(error_type, f"GitHub returned an unexpected payload for {endpoint}")
    return value


def _gh_pages(gh: list[str], endpoint: str, error_type: str) -> list[dict[str, object]]:
    pages = _gh_json(gh, ["--paginate", "--slurp", endpoint], error_type)
    if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
        raise RunFailure(error_type, f"GitHub returned an unexpected list payload for {endpoint}")
    items = [item for page in pages for item in page]
    if not all(isinstance(item, dict) for item in items):
        raise RunFailure(error_type, f"GitHub returned an unexpected list item for {endpoint}")
    return items


def _sha(value: object, error_type: str, what: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value.strip()):
        raise RunFailure(error_type, f"{what} is missing or not a full commit SHA")
    return value.strip()


def _dict(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


AI_HEADER = "### 🤖 AI Code Review"


def _is_human(item: dict[str, object]) -> bool:
    """Human comments only: drop bot comments, bodiless reviews (bare approvals) and earlier AI reviews."""
    body = str(item.get("body") or "")
    return _dict(item.get("user")).get("type") != "Bot" and bool(body.strip()) and AI_HEADER not in body


def _comment(kind: str, item: dict[str, object]) -> dict[str, object]:
    inline = kind == "review_comment"
    position = {key: item.get(key) for key in ("path", "line", "side", "commit_id")} if inline else None
    return {"id": item.get("id"), "author": _dict(item.get("user")).get("login"), "body": item.get("body") or "",
            "created_at": item.get("created_at") or item.get("submitted_at"), "updated_at": item.get("updated_at"),
            "position": position, "in_reply_to_id": item.get("in_reply_to_id") if inline else None, "type": kind}


def _human_comments(review_comments: list[dict[str, object]], reviews: list[dict[str, object]],
                    issue_comments: list[dict[str, object]]) -> list[dict[str, object]]:
    """Human comments as one flat list; an inline reply names its root comment in in_reply_to_id."""
    return [_comment(kind, item) for kind, items in (("review_comment", review_comments), ("review", reviews),
                                                     ("issue_comment", issue_comments)) for item in items if _is_human(item)]


def _unified_diff(change: dict[str, object]) -> str:
    new = str(change.get("filename") or "")
    old = str(change.get("previous_filename") or new)
    old_header = "/dev/null" if change.get("status") == "added" else f"a/{old}"
    new_header = "/dev/null" if change.get("status") == "removed" else f"b/{new}"
    return f"diff --git a/{old} b/{new}\n--- {old_header}\n+++ {new_header}\n{change.get('patch') or ''}".rstrip()


def _summary(pr: dict[str, object]) -> dict[str, object]:
    head, base = _dict(pr.get("head")), _dict(pr.get("base"))
    return {"title": pr.get("title"), "source": head.get("ref"), "target": base.get("ref"),
            "author": _dict(pr.get("user")).get("login"),
            "state": "merged" if pr.get("merged") is True else "draft" if pr.get("draft") is True and pr.get("state") == "open"
            else pr.get("state")}


def _review_rule(gh: list[str], repo: str, branch: str, rule_path: str) -> tuple[str, str, object]:
    """Target-branch rule pinned to the branch's current commit, so the snapshot names the exact version read."""
    commit = _sha(_gh(gh, [f"repos/{repo}/branches/{quote(branch, safe='')}", "--jq", ".commit.sha"], "gh-permission-denied"),
                  "gh-permission-denied", f"Target branch {branch} head")
    try:
        payload = _gh_object(gh, f"repos/{repo}/contents/{quote(rule_path)}?ref={commit}", "gh-permission-denied")
    except RunFailure as exc:
        if "HTTP 404" in exc.error.message:
            raise RunFailure("no-review-rule", f"{rule_path} does not exist on target branch {branch}") from exc
        raise
    raw = payload.get("content")
    try:
        content = base64.b64decode(raw).decode("utf-8") if payload.get("encoding") == "base64" and isinstance(raw, str) else ""
    except (ValueError, UnicodeDecodeError) as exc:
        raise RunFailure("no-review-rule", f"{rule_path} on target branch {branch} is not valid UTF-8 text") from exc
    if not content.strip():
        raise RunFailure("no-review-rule", f"{rule_path} is missing, empty or unreadable on target branch {branch}")
    return content, commit, payload.get("sha")


def fetch_pr(run: Run, gh: list[str], rule_path: str = "review-rule.md") -> Result[dict[str, object]]:
    """Stage 2 fetch: write the seven frozen inputs and the response, also on failure."""
    root = Path(run.run_dir)
    response = root / SNAPSHOT_FILE
    repo, number = f"repos/{run.repo}", run.pr_number
    paths: dict[str, str] = {}

    def write(key: str, name: str, text: str) -> None:
        # Each group is saved before the next network call, so a failed eval keeps what it fetched.
        path = root / "input" / f"pr-{number}-{name}"
        _write(path, text.encode("utf-8"))
        paths[key] = str(path)

    if response.exists():
        return Result(error=RunError("artifact-write-failed", "This invocation already fetched its inputs"))
    try:
        version = gh_version(gh)
        if version.error or version.value is None:
            raise RunFailure(*(astuple(version.error) if version.error else ("gh-unavailable", "No gh version")))
        manifest = _json(root / "run.json")
        versions = manifest.get("versions")
        if isinstance(versions, dict):
            versions["gh"] = version.value
            _write_json(root / "run.json", manifest)
        pr = _gh_object(gh, f"{repo}/pulls/{number}", "gh-permission-denied")
        head, base = _dict(pr.get("head")), _dict(pr.get("base"))
        source_sha = _sha(head.get("sha"), "gh-diff-fetch-failed", "PR head SHA")
        target_sha = _sha(base.get("sha"), "gh-diff-fetch-failed", "PR base SHA")
        summary = _summary(pr)
        merge_base = _sha(_gh(gh, [f"{repo}/compare/{target_sha}...{source_sha}", "--jq", ".merge_base_commit.sha"], "gh-diff-fetch-failed"),
                          "gh-diff-fetch-failed", "Merge base")
        raw_labels = pr.get("labels")
        labels = [str(_dict(label).get("name")) for label in (raw_labels if isinstance(raw_labels, list) else [])
                  if _dict(label).get("name")]
        metadata = {"repo": run.repo, "pr_number": number, "pr": {
            "number": pr.get("number"), "title": str(pr.get("title") or ""),
            "description": pr.get("body") or "", "labels": labels, "author": {"login": summary["author"]},
            "html_url": pr.get("html_url"), "source_branch": summary["source"], "target_branch": summary["target"],
            "state": summary["state"], "draft": pr.get("draft") is True,
            "shas": {"head": source_sha, "base": target_sha, "merge_base": merge_base}}}
        write("metadata", "metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True))
        write("description", "description.md", str(pr.get("body") or ""))
        write("labels", "labels.txt", "\n".join(labels))
        files = _gh_pages(gh, f"{repo}/pulls/{number}/files?per_page=100", "gh-diff-fetch-failed")
        if not files:
            raise RunFailure("gh-diff-fetch-failed", "PR changes are empty")
        if pr.get("changed_files") != len(files):
            raise RunFailure("gh-diff-fetch-failed", f"GitHub listed {len(files)} of {pr.get('changed_files')} changed files (the files API stops at 3000)")
        # GitHub drops `patch` for oversized text diffs; binary files have none and no line counts.
        missing = [str(change.get("filename")) for change in files
                   if not change.get("patch") and (int(str(change.get("additions") or 0)) + int(str(change.get("deletions") or 0))) > 0]
        if missing:
            raise RunFailure("gh-diff-fetch-failed", f"GitHub returned no diff text for {len(missing)} file(s): {', '.join(missing)}")
        again = _gh_object(gh, f"{repo}/pulls/{number}", "gh-diff-fetch-failed")
        if (_dict(again.get("head")).get("sha"), _dict(again.get("base")).get("sha")) != (source_sha, target_sha):
            raise RunFailure("gh-diff-fetch-failed", "PR snapshot changed between metadata and diff; retry a new run")
        write("diff", "diff.txt", "\n".join(_unified_diff(change) for change in files))
        write("changed_files", "changed-files.txt", "\n".join(str(change.get("filename")) for change in files))
        comments = _human_comments(*(_gh_pages(gh, f"{repo}/{endpoint}?per_page=100", "gh-comments-fetch-failed") for endpoint in
                                     (f"pulls/{number}/comments", f"pulls/{number}/reviews", f"issues/{number}/comments")))
        write("comments", "comments.json", json.dumps(comments, ensure_ascii=False, indent=2, sort_keys=True))
        rule, rule_commit, rule_blob = _review_rule(gh, run.repo, str(summary["target"]), rule_path)
        write("target_review_rule", "target-review-rule.md", rule)
        payload: dict[str, object] = {
            "repo": run.repo, "pr_number": number, "artifact_paths": paths,
            "review_rule_changed_in_pr": any(rule_path in (change.get("filename"), change.get("previous_filename")) for change in files),
            "snapshot": {"source_sha": source_sha, "base_tip_sha": target_sha, "merge_base_sha": merge_base,
                         "review_rule_commit_sha": rule_commit, "review_rule_blob_sha": rule_blob},
            "pr_summary": summary,
        }
    except (RunFailure, OSError, ValueError) as exc:
        error = exc.error if isinstance(exc, RunFailure) else RunError("artifact-write-failed", str(exc))
        payload = asdict(error)
    try:
        _write_json(response, payload)
    except (RunFailure, OSError) as exc:
        return Result(error=exc.error if isinstance(exc, RunFailure) else RunError("artifact-write-failed", str(exc)))
    if "error_type" in payload:
        return Result(error=RunError(str(payload["error_type"]), str(payload["message"])))
    return Result(value={"snapshot_path": str(response)})


def _post(run: Run, gh: list[str]) -> Result[dict[str, object]]:
    """One PR comment with output/review.md byte for byte."""
    review = Path(run.run_dir) / "output/review.md"
    try:
        comment = _dict(_gh_json(gh, [f"repos/{run.repo}/issues/{run.pr_number}/comments", "--method", "POST",
                                      "-F", f"body=@{review}"], "gh-post-failed"))
        if not comment.get("id") or not isinstance(comment.get("html_url"), str):
            raise RunFailure("gh-post-failed", "GitHub comment creation returned an unexpected payload")
        return Result(value={"comment_id": comment["id"], "html_url": comment["html_url"]})
    except RunFailure as exc:
        return Result(error=exc.error)


def post(run: Run, gh: list[str], clock: Callable[[], datetime]) -> Result[dict[str, object]]:
    """Stage 7 (normal only): post the review finalize passed; the script, not the agent, records publish_status."""
    root = Path(run.run_dir)
    started = clock()
    try:
        manifest = _json(root / "run.json")
        stages = _stages(root)
        if run.mode != "normal" or manifest.get("publish_status") != "not_attempted":
            raise RunFailure("gh-post-failed", f"Nothing to post: mode {run.mode}, publish_status {manifest.get('publish_status')}")
        if not stages or stages[-1]["stage"] != "stage6-finalize" or stages[-1]["status"] != "passed" or not (root / "output/review.md").is_file():
            raise RunFailure("review-validation-failed", "finalize has not passed for this draft; nothing was posted")
    except (RunFailure, OSError, ValueError) as exc:
        return Result(error=exc.error if isinstance(exc, RunFailure) else RunError("artifact-write-failed", str(exc)))
    for _ in range(2):  # retry once
        posted = _post(run, gh)
        if posted.error is None:
            break
    status, error = ("failed", posted.error) if posted.error else ("posted", None)
    try:
        manifest["publish_status"] = status
        manifest["comment_url"] = (posted.value or {}).get("html_url")
        _write_json(root / "run.json", manifest)
    except (RunFailure, OSError) as exc:
        error = exc.error if isinstance(exc, RunFailure) else RunError("artifact-write-failed", str(exc))
    _record(root, "stage7-publish", started, clock(), status, asdict(error) if error else None)
    if error:
        return Result(error=error)
    return Result(value={**(posted.value or {}), "publish_status": status})


def _codegraph(run: Run, command: list[str], timeout: float) -> bool:
    """codegraph-optional: any failure only means the reviewer works without an index.

    The worktree is untrusted PR content, so npx runs from the run's temp directory (a PR's .npmrc or
    package.json never configures it) and gets the worktree as an argument; an index the PR ships is not trusted.
    """
    log = Path(run.run_dir) / "execution/codegraph.log"
    with log.open("wb") as handle:
        if (Path(run.worktree_path) / ".codegraph").exists():
            handle.write(b"the PR ships a .codegraph/ directory; skipped indexing\n")
            return False
        try:
            process = subprocess.Popen([shutil.which(command[0]) or command[0], *command[1:], run.worktree_path],
                                       cwd=run.temp_dir, stdin=subprocess.DEVNULL, stdout=handle,
                                       stderr=subprocess.STDOUT, start_new_session=True)
        except OSError as exc:
            handle.write(f"codegraph could not start: {exc}\n".encode())
            return False
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            # npx spawns node; kill the whole group so nothing keeps writing to the log.
            os.killpg(process.pid, signal.SIGKILL) if hasattr(os, "killpg") else process.kill()
            process.wait()
            handle.write(f"\ncodegraph timed out after {timeout:g}s\n".encode())
            return False
    return code == 0 and (Path(run.worktree_path) / ".codegraph").is_dir()


def _base_ref(run: Run) -> str:
    return run.source_ref.rsplit("/", 1)[0] + "/base"


def _touched_paths(changed_files: Path, diff: Path) -> set[str]:
    """GitHub's changed files plus the old side of each change, taken from the `diff --git` header's `--- ` line."""
    paths = {line.strip() for line in changed_files.read_text(encoding="utf-8").splitlines() if line.strip()}
    lines = diff.read_text(encoding="utf-8").splitlines()
    for header, old in zip(lines, lines[1:]):
        if header.startswith("diff --git ") and old.startswith("--- a/"):
            paths.add(old[len("--- a/"):])
    return paths


def _check_change_list(run: Run, base_sha: str, source_sha: str, source_remote: str, changed_files: Path,
                       diff: Path) -> None:
    """The review reads the change with `git diff BASE SOURCE`; it must touch exactly GitHub's paths.

    Renames are compared on both sides (`--no-renames` locally): git and GitHub pair renames with different
    similarity thresholds, so a heavily edited rename lists one path on one side and two on the other.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", base_sha):
        raise RunFailure("worktree-failed", "PR snapshot has no full merge base SHA")
    if _git(run.workspace, "cat-file", "-e", f"{base_sha}^{{commit}}").returncode != 0:
        fetch = _git(run.workspace, "fetch", "--no-write-fetch-head", "--no-tags", "--no-recurse-submodules",
                     source_remote, f"{base_sha}:{_base_ref(run)}")
        if fetch.returncode != 0:
            raise RunFailure("worktree-failed", f"Merge base unavailable: {base_sha}; git fetch exit {fetch.returncode}.")
    listed = _git(run.worktree_path, "diff", "--name-only", "--no-renames", "-z", base_sha, source_sha)
    if listed.returncode != 0:
        raise RunFailure("worktree-failed", f"git diff --name-only failed: {listed.stderr.strip()}")
    local = {name for name in listed.stdout.split("\0") if name}
    remote = _touched_paths(changed_files, diff)
    if local != remote:
        only_local, only_remote = sorted(local - remote)[:5], sorted(remote - local)[:5]
        raise RunFailure("worktree-failed", f"Local git lists {len(local)} changed files, GitHub {len(remote)}; "
                         f"only local: {only_local}; only GitHub: {only_remote}")


def stage2(run: Run, gh: list[str], source_remote: str | None, codegraph_command: list[str], codegraph_timeout: float,
           clock: Callable[[], datetime]) -> Result[dict[str, object]]:
    """Stage 2: fetch the PR, then exact-SHA worktree, merge base, best-effort index and the review brief."""
    root = Path(run.run_dir)
    source_remote = source_remote or run.remote
    started = clock()
    try:
        fetched = fetch_pr(run, gh)
        if fetched.error:
            raise RunFailure(fetched.error.error_type, fetched.error.message)
        payload = _snapshot(run)
        snapshot, paths = payload.get("snapshot"), payload["artifact_paths"]
        assert isinstance(paths, dict)
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("source_sha"), str):
            raise RunFailure("gh-diff-fetch-failed", "PR snapshot has no source_sha")
        worktree = prepare_worktree(run, str(snapshot["source_sha"]), source_remote)
        if worktree.error:
            raise RunFailure(worktree.error.error_type, worktree.error.message)
        _check_change_list(run, str(snapshot.get("merge_base_sha")), str(snapshot["source_sha"]), source_remote,
                           Path(str(paths["changed_files"])), Path(str(paths["diff"])))
        available = _codegraph(run, codegraph_command, codegraph_timeout)
        rendered = render_brief(run, available, clock())
        if rendered.error or rendered.value is None:
            raise RunFailure(*(astuple(rendered.error) if rendered.error else ("artifact-write-failed", "No brief")))
        rule = Path(str(paths["target_review_rule"]))
        result: dict[str, object] = {"worktree_path": run.worktree_path, "codegraph_available": available, **rendered.value,
                                     "review_rule_path": str(rule), "review_rule": rule.read_text(encoding="utf-8")}
        if not available:
            lines = (root / "execution/codegraph.log").read_text(encoding="utf-8", errors="replace").splitlines()
            result["codegraph_log_tail"] = "\n".join(lines[-20:])
        _record(root, "stage2", started, clock(), "passed")
        return Result(value=result)
    except (RunFailure, OSError, ValueError, subprocess.SubprocessError) as exc:
        error = exc.error if isinstance(exc, RunFailure) else RunError("worktree-failed", str(exc))
        _record(root, "stage2", started, clock(), "failed", asdict(error))
        return Result(error=error)


# The review phases write only findings + draft; gates are written by Stage 3 and finalize (which rewrites them on a rerun).
REVIEWER_OUTPUTS = {"findings.json", "review-draft.md", "security-gates.json", "validation.json", "review.md"}


def isolation_problems(run: Run) -> list[str]:
    """The review phases may write only findings + draft; the worktree may differ only by Codegraph's index."""
    if not Path(run.worktree_path).is_dir():
        return [f"worktree is missing: {run.worktree_path}"]
    status = _git(run.worktree_path, "status", "--porcelain", "--untracked-files=all", "-z")
    if status.returncode != 0:
        return [f"worktree status failed: {status.stderr.strip()}"]
    problems = [f"worktree changed: {entry[3:]}" for entry in status.stdout.split("\0")
                if entry and not entry[3:].startswith(".codegraph/")]
    output = Path(run.run_dir) / "output"
    problems += [f"unexpected output file: {path.name}" for path in sorted(output.iterdir()) if path.name not in REVIEWER_OUTPUTS]
    return problems


def _gates(root: Path) -> dict[str, str]:
    result = {"rule": "not_run", "output": "not_run", "structure": "not_run"}
    security = root / "output/security-gates.json"
    if security.exists():
        for name, value in _json(security).items():
            if name in {"rule", "output"} and isinstance(value, dict) and value.get("status") in {"passed", "failed", "not_run"}:
                result[name] = str(value["status"])
            else:
                raise RunFailure("review-validation-failed", f"Invalid security gate record: {name}")
    validation = root / "output/validation.json"
    if validation.exists():
        payload = _json(validation)
        if not isinstance(payload.get("ok"), bool):
            raise RunFailure("review-validation-failed", "Invalid validator result")
        result["structure"] = "passed" if payload["ok"] else "failed"
    return result


def _files(root: Path) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for path in sorted(root.rglob("*")):
        _path(str(path))
        if path.is_file() and path not in {root / "run.json", root / "README.md", root / ".cr-owner.json"}:
            relative = path.relative_to(root).as_posix()
            data = path.read_bytes()
            records.append({"path": relative, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "purpose": relative.split("/")[0]})
    return records


def _readme(manifest: dict[str, object], files: list[dict[str, object]]) -> bytes:
    snapshot = manifest.get("snapshot")
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    lines = [f"# Review eval · #{manifest['pr_number']}", "", f"[{manifest['repo']}]({manifest['pr_url']})", "",
             "| Run | Value |", "| --- | --- |",
             *[f"| {label} | `{manifest.get(key)}` |" for label, key in (("Status", "status"), ("Host", "host"), ("Model", "model_id"), ("Started (UTC)", "started_at"), ("Finished (UTC)", "finished_at"), ("Publish", "publish_status"))], "",
             "## Fixed inputs", "", "| Commit | SHA |", "| --- | --- |",
             *[f"| {label} | `{snapshot.get(key, 'unavailable')}` |" for label, key in (("PR head", "source_sha"), ("Base branch tip", "base_tip_sha"), ("Merge base", "merge_base_sha"), ("Review rule commit", "review_rule_commit_sha"))], "",
             f"Input fingerprint: `{manifest.get('input_fingerprint') or 'unavailable (inputs incomplete)'}`", "",
             "## Gates", "", "| Gate | Result |", "| --- | --- |"]
    gates = manifest["gates"]
    if isinstance(gates, dict):
        lines += [f"| {name} | {status} |" for name, status in gates.items()]
    lines += ["",
             f"Error: `{json.dumps(manifest.get('error'), ensure_ascii=False)}` · stage: `{manifest.get('failed_stage')}`", "",
             f"Cleanup: `{json.dumps(manifest['cleanup'], ensure_ascii=False)}`", "",
             "## Results", "", "[Machine-readable record and file hashes](run.json)", ""]
    available = {str(file["path"]) for file in files}
    for name, label in (("output/review.md", "Intended comment"), ("output/findings.json", "Findings"),
                        ("output/review-draft.md", "Raw draft"),
                        ("output/validation.json", "Structure validation"), ("output/security-gates.json", "Security gate evidence"),
                        ("execution/review-brief.md", "Review brief used")):
        if name in available:
            lines.append(f"- [{label}]({name})")
    total = sum(int(str(file["bytes"])) for file in files)
    lines += ["", "## Files", "", f"{len(files)} files · {total:,} bytes (excluding this index and run.json)", ""]
    for record in files:
        relative = str(record["path"])
        lines.append(f"- [{relative}]({quote(relative, safe='/')}) · {record['bytes']} bytes")
    lines += ["", "## Reproduce", "", "Pair runs of different hosts or models by input_fingerprint; compare output/review.md (only the draft exists when a gate failed).",
              "No Git repository is archived. Get the full SHAs above from a local clone or the PR remote and build a detached worktree; if they are unavailable, report that reproduction failed instead of using a newer branch.",
              "A rerun reuses the description, comments, diff and rule in input/, since the live PR may have changed.", "",
              "## Observability", "", f"`{json.dumps(manifest['observability'], ensure_ascii=False)}`", "",
              "Only traces and usage the host actually exports are kept; anything else is marked unavailable. Never store credentials or environment variables.", ""]
    return "\n".join(lines).encode("utf-8")


def _cleanup(run: Run) -> dict[str, object]:
    temporary = Path(run.temp_dir)
    try:
        errors: list[str] = []
        worktree = Path(run.worktree_path)
        if worktree.exists():
            removed = _git(run.workspace, "worktree", "remove", "--force", str(worktree))
            # A directory can exist before Git registered it; remove it only when unregistered.
            listed = _git(run.workspace, "worktree", "list", "--porcelain", "-z")
            registered = any(
                record.startswith("worktree ") and Path(record[9:]).resolve() == worktree.resolve()
                for record in listed.stdout.split("\0")
            )
            if removed.returncode != 0 and (listed.returncode != 0 or registered):
                errors.append(f"worktree cleanup failed: {removed.stderr.strip()}")
            elif worktree.exists():
                shutil.rmtree(worktree)
        for name in (run.source_ref, _base_ref(run)):
            ref = _git(run.workspace, "show-ref", "--verify", "--quiet", name)
            if ref.returncode == 0:
                deleted = _git(run.workspace, "update-ref", "-d", name)
                if deleted.returncode != 0:
                    errors.append(f"ref cleanup failed: {deleted.stderr.strip()}")
            elif ref.returncode not in {1, 128}:
                errors.append(f"ref lookup failed: {ref.stderr.strip()}")
        if not errors:
            try:
                shutil.rmtree(temporary)
            except OSError as exc:
                errors.append(str(exc))
    except (OSError, subprocess.SubprocessError) as exc:
        errors.append(str(exc))
    return {"status": "failed" if errors else "completed", "remaining_paths": [str(temporary)] if errors else [], "errors": errors}


def finish(run: Run, outcome: Outcome, finished_at: datetime) -> Result[dict[str, object]]:
    """Persist/checksum eval assets before owner-only cleanup; cleanup is a separate outcome."""
    root, temporary = Path(run.run_dir), Path(run.temp_dir)
    ownership_verified = False
    try:
        owned = load_run(run.run_dir)
        if owned.error:
            raise RunFailure(owned.error.error_type, owned.error.message)
        if owned.value != run:
            raise RunFailure("artifact-write-failed", "Run identity changed")
        if outcome.status not in {"completed", "failed", "cancelled"} or finished_at.tzinfo is None:
            raise RunFailure("review-validation-failed", "Invalid terminal status or finish time")
        ownership_verified = True
        _catch_up(root)
        manifest = _json(root / "run.json")
        publish_status = manifest.get("publish_status")  # written by initialize and post, never by the agent
        stages = _stages(root)
        if stages and stages[-1]["stage"] == "stage6-finalize" and stages[-1]["status"] == "passed":
            # Eval saves instead of posting, so Stage 7 leaves no record of its own.
            _record(root, "stage7-publish", datetime.fromisoformat(stages[-1]["finished_at"]), finished_at, str(publish_status))
        gates = _gates(root)
        draft, review = root / "output/review-draft.md", root / "output/review.md"
        if outcome.status == "completed" and (any(value != "passed" for value in gates.values()) or not draft.is_file() or (run.mode == "normal" and publish_status != "posted")):
            raise RunFailure("review-validation-failed", "Completed runs require a draft, all gates passed and the mode's publish outcome")
        if all(value == "passed" for value in gates.values()) and draft.is_file():
            _write(review, posted_review(draft.read_text(encoding="utf-8"), manifest))
        else:
            review.unlink(missing_ok=True)
        response = root / SNAPSHOT_FILE
        snapshot: object = None
        fingerprint: str | None = None
        if response.exists():
            payload = _json(response)
            if "error_type" not in payload:
                snapshot = payload.get("snapshot")
                if not isinstance(snapshot, dict) or any(not isinstance(snapshot.get(key), str) or not re.fullmatch(r"[0-9a-f]{40}", str(snapshot[key])) for key in ("source_sha", "base_tip_sha", "merge_base_sha", "review_rule_commit_sha")):
                    raise RunFailure("gh-diff-fetch-failed", "Invalid PR snapshot")
                inputs = _files(root / "input")
                if len(inputs) != 7:
                    raise RunFailure("artifact-write-failed", "Expected seven frozen input files for fingerprint")
                # Run identity, paths, model and time are deliberately absent.
                context = {key: snapshot[key] for key in ("source_sha", "base_tip_sha", "merge_base_sha", "review_rule_commit_sha")}
                fingerprint = hashlib.sha256(json.dumps({"snapshot": context, "inputs": [{"path": file["path"], "sha256": file["sha256"]} for file in inputs]}, sort_keys=True).encode()).hexdigest()
        if outcome.status == "completed" and fingerprint is None:
            raise RunFailure("artifact-write-failed", "Completed runs require a PR snapshot and all seven frozen input files")
        manifest.update(status=outcome.status, finished_at=finished_at.astimezone(timezone.utc).isoformat(),
                        gates=gates, failed_stage=outcome.failed_stage,
                        error=asdict(outcome.error) if outcome.error else None, snapshot=snapshot, input_fingerprint=fingerprint)
        if run.mode == "eval":
            _write_json(root / "run.json", manifest)
            index = Path(run.worktree_path) / ".codegraph"
            if index.exists():
                _path(str(index))
                for path in index.rglob("*"):
                    _path(str(path))
                shutil.copytree(index, root / "assets/codegraph", dirs_exist_ok=True)
            observability = manifest.get("observability")
            runtime_path = root / "execution/runtime.json"
            if runtime_path.exists():
                runtime = _json(runtime_path)
                versions = manifest.get("versions")
                extra_versions = runtime.get("versions", {})
                if not isinstance(extra_versions, dict) or not isinstance(versions, dict):
                    raise RunFailure("artifact-write-failed", "Invalid runtime versions")
                for name, version in extra_versions.items():
                    if name not in {"gh", "codegraph"} or not isinstance(version, str) or not version.strip():
                        raise RunFailure("artifact-write-failed", f"Invalid runtime version: {name}")
                    versions[name] = version
                measurements = runtime.get("observability", {})
                if not isinstance(measurements, dict) or not isinstance(observability, dict):
                    raise RunFailure("artifact-write-failed", "Invalid runtime measurements")
                for name, record in measurements.items():
                    if name not in {"tokens", "cost", "model_parameters"} or not isinstance(record, dict) or record.get("status") != "available" or "value" not in record or not isinstance(record.get("source"), str):
                        raise RunFailure("artifact-write-failed", f"Invalid runtime measurement: {name}")
                    observability[name] = record
            if isinstance(observability, dict) and (root / "execution/host-trace.jsonl").is_file():
                observability["host_trace"] = {"status": "available", "path": "execution/host-trace.jsonl"}
            files = _files(root)
            manifest["files"] = files
            # Do not remove the only copy of an index when persistence fails.
            _write_json(root / "run.json", manifest)
            _write(root / "README.md", _readme(manifest, files))
        manifest["cleanup"] = _cleanup(run)
        if run.mode == "eval":
            _write_json(root / "run.json", manifest)
            _write(root / "README.md", _readme(manifest, files))
        return Result(value=manifest)
    except (RunFailure, OSError, ValueError, subprocess.SubprocessError) as exc:
        error = exc.error if isinstance(exc, RunFailure) else RunError("artifact-write-failed", str(exc))
        if run.mode == "normal" and ownership_verified:
            cleanup = _cleanup(run)
            return Result(error=RunError(error.error_type, f"{error.message}; cleanup: {json.dumps(cleanup)}"))
        return Result(error=RunError(error.error_type, f"{error.message}; preserved run: {root}; temporary worktree: {temporary}"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("prepare")
    for name in ("workspace", "skill-path", "host", "model-id", "pr-url"):
        create.add_argument(f"--{name}", required=True)
    create.add_argument("--gh-command", default="gh", help="test only")
    create.add_argument("--mode", default="normal")
    create.add_argument("--language", default="auto")  # auto: the review-rule's language, else English
    create.add_argument("--temp-root", default=str(Path(tempfile.gettempdir()).resolve()), help="test only")
    create.add_argument("--eval-root", default=str(Path.home() / "cr-evals"))
    local = commands.add_parser("stage2")
    local.add_argument("--run-dir", required=True)
    local.add_argument("--source-remote")
    local.add_argument("--gh-command", default="gh", help="test only")
    local.add_argument("--codegraph-command", default="npx --yes @colbymchenry/codegraph init --yes", help="test only")
    local.add_argument("--codegraph-timeout", type=float, default=600, help="test only")
    commands.add_parser("finalize").add_argument("--run-dir", required=True)
    release = commands.add_parser("post")
    release.add_argument("--run-dir", required=True)
    release.add_argument("--gh-command", default="gh", help="test only")
    complete = commands.add_parser("finish")
    complete.add_argument("--run-dir", required=True)
    complete.add_argument("--status", required=True)
    complete.add_argument("--failed-stage")
    complete.add_argument("--error-type")
    complete.add_argument("--message")
    args = parser.parse_args()
    gh = shlex.split(getattr(args, "gh_command", None) or "gh")

    def clock() -> datetime:
        return datetime.now(timezone.utc)

    mismatch = None
    if args.command == "prepare":
        parsed = parse_pr_url(args.pr_url)
        if parsed.value:
            args.repo, args.pr_number = parsed.value
            remote = matching_remote(args.workspace, args.repo)
            args.remote = remote.value
            mismatch = remote.error or gh_version(gh).error
        else:
            mismatch = parsed.error
    if mismatch:
        result: Result[object] = Result(error=mismatch)
    elif args.command == "prepare":
        created = initialize(workspace=args.workspace, skill_path=args.skill_path, repo=args.repo,
                             pr_number=args.pr_number, mode=args.mode, host=args.host, model_id=args.model_id,
                             language=args.language, temp_root=args.temp_root, eval_root=args.eval_root,
                             started_at=clock(), run_id=str(uuid.uuid4()), remote=args.remote)
        value = asdict(created.value) if created.value else None
        if value:
            # Only what the agent binds; every printed byte is re-read on each later turn.
            value = {key: value[key] for key in ("run_id", "mode", "repo", "pr_number", "run_dir", "worktree_path", "skill_path")}
        result = Result(value=value, error=created.error)
    else:
        loaded = load_run(args.run_dir)
        if loaded.value is None:
            result = Result(error=loaded.error)
        elif args.command == "stage2":
            staged = stage2(loaded.value, gh, args.source_remote, shlex.split(args.codegraph_command),
                            args.codegraph_timeout, clock)
            result = Result(value=staged.value, error=staged.error)
        elif args.command == "finalize":
            finalized = finalize(loaded.value, clock)
            result = Result(value=finalized.value, error=finalized.error)
        elif args.command == "post":
            posted = post(loaded.value, gh, clock)
            result = Result(value=posted.value, error=posted.error)
        else:
            outcome = Outcome(args.status, args.failed_stage,
                              RunError(args.error_type, args.message or "") if args.error_type else None)
            completed = finish(loaded.value, outcome, clock())
            summary = dict(completed.value) if completed.value else None
            if summary is not None and "files" in summary:
                # The full index lives in run.json; stdout stays small for the agent context.
                summary["file_count"] = len(summary.pop("files"))  # type: ignore[arg-type]
            result = Result(value=summary, error=completed.error)
    if result.error:
        print(json.dumps(asdict(result.error)))
        return 1
    print(json.dumps(result.value))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
