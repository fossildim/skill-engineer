#!/usr/bin/env python3
"""Render a self-contained offline HTML trigger-query review page.

Populates ``assets/eval-review.html`` with a candidate trigger query set
(JSON array or ``{"queries": [...]}`` object), optionally reading ``name`` and
``description`` from ``<skill-dir>/SKILL.md``. Reviewers edit queries, toggle
``should_trigger``, and export ``eval_set.json`` completely offline.

Usage:
    python3 -B render_trigger_review.py <queries.json> --output <html-path>
        [--skill-dir <dir>] [--skill-name <name>] [--description <text>]
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path
from typing import Any


def fail(message: str, code: int = 2) -> int:
    print(json.dumps({"ok": False, "error": message}, ensure_ascii=False, indent=2), file=sys.stderr)
    return code


def template_path() -> Path:
    return Path(__file__).resolve().parents[1] / "assets" / "eval-review.html"


def _load_frontmatter_defaults(skill_dir: Path) -> tuple[str, str]:
    """Read name and description from <skill-dir>/SKILL.md using skill_ops when available."""
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        raise ValueError(f"Missing SKILL.md in --skill-dir: {skill_dir}")
    text = skill_md.read_text(encoding="utf-8-sig")
    try:
        script_dir = str(Path(__file__).resolve().parent)
        if script_dir not in sys.path:
            sys.path.insert(0, script_dir)
        from skill_ops import parse_frontmatter  # type: ignore

        metadata, _body, issues = parse_frontmatter(text)
        if issues:
            raise ValueError(f"Invalid frontmatter in {skill_md}: {issues[0].message}")
        return str(metadata.get("name", "")).strip(), str(metadata.get("description", "")).strip()
    except ImportError:
        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            return "", ""
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if end is None:
            return "", ""
        name = ""
        desc = ""
        for line in lines[1:end]:
            if line.startswith("name:"):
                name = line.split(":", 1)[1].strip().strip('"').strip("'")
            elif line.startswith("description:"):
                desc = line.split(":", 1)[1].strip().strip('"').strip("'")
        return name, desc


def load_queries(queries_path: Path) -> list[dict[str, Any]]:
    """Load and validate trigger query entries from JSON."""
    if not queries_path.is_file():
        raise ValueError(f"Queries file not found: {queries_path}")
    raw = json.loads(queries_path.read_text(encoding="utf-8-sig"))
    items = raw.get("queries") if isinstance(raw, dict) else raw
    if not isinstance(items, list) or not items:
        raise ValueError("Queries JSON must be a non-empty array or an object with a non-empty 'queries' array")
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"queries[{idx}] must be an object with 'query' and 'should_trigger'")
        query = item.get("query")
        should_trigger = item.get("should_trigger")
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"queries[{idx}].query must be a non-empty string")
        if not isinstance(should_trigger, bool):
            raise ValueError(f"queries[{idx}].should_trigger must be a boolean")
        normalized.append({"query": query.strip(), "should_trigger": should_trigger})
    return normalized


def generate_html(skill_name: str, description: str, queries: list[dict[str, Any]]) -> str:
    """Inject escaped metadata and query data into eval-review.html."""
    tpl = template_path().read_text(encoding="utf-8")
    safe_name = html.escape(skill_name, quote=True)
    safe_desc = html.escape(description, quote=True)
    # Escape `</` so queries containing `</script>` cannot break out of the script element.
    data_json = json.dumps(queries, ensure_ascii=False).replace("</", "<\\/")
    return (
        tpl.replace("__SKILL_NAME_PLACEHOLDER__", safe_name)
        .replace("__SKILL_DESCRIPTION_PLACEHOLDER__", safe_desc)
        .replace("__EVAL_DATA_PLACEHOLDER__", data_json)
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render an offline HTML trigger-query review page")
    parser.add_argument("queries_json", type=Path, help="Path to trigger queries JSON file")
    parser.add_argument("--output", "-o", type=Path, required=True, help="Output HTML file path")
    parser.add_argument("--skill-dir", type=Path, default=None, help="Optional Skill dir to read name/description from SKILL.md")
    parser.add_argument("--skill-name", "-n", type=str, default=None, help="Override Skill name shown in page header")
    parser.add_argument("--description", "-d", type=str, default=None, help="Override Skill description shown in page header")
    args = parser.parse_args(argv)

    try:
        queries = load_queries(args.queries_json.expanduser())
        default_name, default_desc = "", ""
        if args.skill_dir is not None:
            default_name, default_desc = _load_frontmatter_defaults(args.skill_dir.expanduser())
        skill_name = (args.skill_name if args.skill_name is not None else default_name) or "unnamed-skill"
        description = (args.description if args.description is not None else default_desc) or ""
        rendered = generate_html(skill_name, description, queries)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return fail(str(exc), 2)

    output = args.output.expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(rendered)

    should_trigger_count = sum(1 for item in queries if item["should_trigger"])
    print(
        json.dumps(
            {
                "ok": True,
                "output": str(output),
                "skill_name": skill_name,
                "query_count": len(queries),
                "should_trigger_count": should_trigger_count,
                "should_not_trigger_count": len(queries) - should_trigger_count,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
