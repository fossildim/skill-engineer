#!/usr/bin/env python3
"""Render a self-contained static eval review page from a behavior-evaluation workspace.

Scans the workspace for run directories (any directory containing an ``outputs/``
child), embeds every output plus grading and benchmark data into a single
standalone HTML file, and writes it to disk. Open the generated file in any
browser; reviewers leave comments and click "Submit All Reviews" to download
``feedback.json`` for the next iteration.

Static-only renderer: starts no HTTP server, opens no browser, and spawns no
subprocesses. Python 3.9+ standard library only.

Usage:
    python render_eval_viewer.py <workspace-dir> --output <html-path> [options]
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import re
import sys
from pathlib import Path

METADATA_FILES = {"transcript.md", "user_notes.md", "metrics.json"}

TEXT_EXTENSIONS = {
    ".txt", ".md", ".json", ".csv", ".py", ".js", ".ts", ".tsx", ".jsx",
    ".yaml", ".yml", ".xml", ".html", ".css", ".sh", ".rb", ".go", ".rs",
    ".java", ".c", ".cpp", ".h", ".hpp", ".sql", ".r", ".toml",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}

MIME_OVERRIDES = {
    ".svg": "image/svg+xml",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}

SKIP_DIRS = {"node_modules", ".git", "__pycache__", "skill", "inputs"}


def get_mime_type(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in MIME_OVERRIDES:
        return MIME_OVERRIDES[ext]
    mime, _ = mimetypes.guess_type(str(path))
    return mime or "application/octet-stream"


def find_runs(workspace: Path) -> list[dict]:
    """Return every run directory (one holding an outputs/ child), sorted."""
    runs: list[dict] = []
    _find_runs_recursive(workspace, workspace, runs)
    runs.sort(key=lambda run: (run.get("eval_id") if run.get("eval_id") is not None else float("inf"), run["id"]))
    return runs


def _find_runs_recursive(root: Path, current: Path, runs: list[dict]) -> None:
    if not current.is_dir():
        return
    if (current / "outputs").is_dir():
        run = build_run(root, current)
        if run:
            runs.append(run)
        return
    for child in sorted(current.iterdir()):
        if child.is_dir() and child.name not in SKIP_DIRS:
            _find_runs_recursive(root, child, runs)


def build_run(root: Path, run_dir: Path) -> dict | None:
    """Collect prompt, outputs, and grading data for a single run."""
    prompt = ""
    eval_id = None
    for candidate in (run_dir / "eval_metadata.json", run_dir.parent / "eval_metadata.json"):
        if candidate.exists():
            try:
                metadata = json.loads(candidate.read_text(encoding="utf-8-sig"))
                prompt = metadata.get("prompt", "")
                eval_id = metadata.get("eval_id")
            except (UnicodeError, json.JSONDecodeError, OSError):
                pass
            if prompt:
                break

    if not prompt:
        for candidate in (run_dir / "transcript.md", run_dir / "outputs" / "transcript.md"):
            if candidate.exists():
                try:
                    content = candidate.read_text(encoding="utf-8", errors="replace")
                    match = re.search(r"## Eval Prompt\n\n([\s\S]*?)(?=\n##|$)", content)
                    if match:
                        prompt = match.group(1).strip()
                except OSError:
                    pass
                if prompt:
                    break

    if not prompt:
        prompt = "(No prompt found)"

    run_id = str(run_dir.relative_to(root)).replace("/", "-").replace("\\", "-")

    output_files: list[dict] = []
    outputs_dir = run_dir / "outputs"
    if outputs_dir.is_dir():
        for path in sorted(outputs_dir.iterdir()):
            if path.is_file() and path.name not in METADATA_FILES:
                output_files.append(embed_file(path))

    grading = None
    for candidate in (run_dir / "grading.json", run_dir.parent / "grading.json"):
        if candidate.exists():
            try:
                grading = json.loads(candidate.read_text(encoding="utf-8-sig"))
            except (UnicodeError, json.JSONDecodeError, OSError):
                pass
            if grading:
                break

    return {
        "id": run_id,
        "prompt": prompt,
        "eval_id": eval_id,
        "outputs": output_files,
        "grading": grading,
    }


def embed_file(path: Path) -> dict:
    """Read one output file into the representation expected by viewer.html."""
    ext = path.suffix.lower()
    mime = get_mime_type(path)

    def read_b64() -> str | None:
        try:
            return base64.b64encode(path.read_bytes()).decode("ascii")
        except OSError:
            return None

    if ext in TEXT_EXTENSIONS:
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            content = "(Error reading file)"
        return {"name": path.name, "type": "text", "content": content}

    encoded = read_b64()
    if encoded is None:
        return {"name": path.name, "type": "error", "content": "(Error reading file)"}

    if ext in IMAGE_EXTENSIONS:
        return {
            "name": path.name,
            "type": "image",
            "mime": mime,
            "data_uri": f"data:{mime};base64,{encoded}",
        }
    if ext == ".pdf":
        return {"name": path.name, "type": "pdf", "data_uri": f"data:{mime};base64,{encoded}"}
    if ext == ".xlsx":
        return {"name": path.name, "type": "xlsx", "data_b64": encoded}
    return {
        "name": path.name,
        "type": "binary",
        "mime": mime,
        "data_uri": f"data:{mime};base64,{encoded}",
    }


def load_previous_iteration(workspace: Path) -> dict[str, dict]:
    """Map run_id -> {"feedback": str, "outputs": list[dict]} for a prior iteration."""
    result: dict[str, dict] = {}
    feedback_map: dict[str, str] = {}
    feedback_path = workspace / "feedback.json"
    if feedback_path.exists():
        try:
            data = json.loads(feedback_path.read_text(encoding="utf-8-sig"))
            feedback_map = {
                review["run_id"]: review["feedback"]
                for review in data.get("reviews", [])
                if review.get("feedback", "").strip()
            }
        except (UnicodeError, json.JSONDecodeError, OSError, KeyError):
            pass

    for run in find_runs(workspace):
        result[run["id"]] = {
            "feedback": feedback_map.get(run["id"], ""),
            "outputs": run.get("outputs", []),
        }
    for run_id, feedback in feedback_map.items():
        result.setdefault(run_id, {"feedback": feedback, "outputs": []})
    return result


def template_path() -> Path:
    """Locate the viewer template next to this script inside the skill package."""
    return Path(__file__).resolve().parents[1] / "assets" / "eval-viewer" / "viewer.html"


def generate_html(
    runs: list[dict],
    skill_name: str,
    previous: dict[str, dict] | None = None,
    benchmark: dict | None = None,
) -> str:
    """Inject run data into viewer.html and return standalone HTML."""
    template = template_path().read_text(encoding="utf-8")

    previous_feedback: dict[str, str] = {}
    previous_outputs: dict[str, list[dict]] = {}
    for run_id, data in (previous or {}).items():
        if data.get("feedback"):
            previous_feedback[run_id] = data["feedback"]
        if data.get("outputs"):
            previous_outputs[run_id] = data["outputs"]

    embedded = {
        "skill_name": skill_name,
        "runs": runs,
        "previous_feedback": previous_feedback,
        "previous_outputs": previous_outputs,
    }
    if benchmark:
        embedded["benchmark"] = benchmark

    # Escape `</` so evaluated outputs containing `</script>` cannot break out of the script tag.
    data_json = json.dumps(embedded, ensure_ascii=False).replace("</", "<\\/")
    return template.replace("/*__EMBEDDED_DATA__*/", f"const EMBEDDED_DATA = {data_json};")


def load_benchmark(path: Path | None) -> dict | None:
    if not path or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError, OSError):
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render a static eval review page")
    parser.add_argument("workspace", type=Path, help="Workspace holding iteration run directories")
    parser.add_argument("--output", "-o", type=Path, required=True, help="HTML file to write")
    parser.add_argument("--skill-name", "-n", type=str, default=None, help="Skill name for the header")
    parser.add_argument("--benchmark", type=Path, default=None, help="benchmark.json for the Benchmark tab")
    parser.add_argument(
        "--previous-workspace",
        type=Path,
        default=None,
        help="Previous iteration workspace, shown as context",
    )
    args = parser.parse_args(argv)

    workspace = args.workspace.expanduser().resolve()
    if not workspace.is_dir():
        print(f"Error: {workspace} is not a directory", file=sys.stderr)
        return 2

    runs = find_runs(workspace)
    if not runs:
        print(f"No runs found in {workspace}", file=sys.stderr)
        return 2

    skill_name = args.skill_name or workspace.name.replace("-workspace", "")
    previous = load_previous_iteration(args.previous_workspace.expanduser().resolve()) if args.previous_workspace else {}
    benchmark = load_benchmark(args.benchmark)

    html = generate_html(runs, skill_name, previous, benchmark)
    output = args.output.expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(html)

    print(
        json.dumps(
            {
                "ok": True,
                "output": str(output),
                "skill_name": skill_name,
                "run_count": len(runs),
                "benchmark_embedded": benchmark is not None,
                "previous_iteration_embedded": bool(previous),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
