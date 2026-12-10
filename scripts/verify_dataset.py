#!/usr/bin/env python3
"""Standalone dataset and link integrity verifier for ppt-sft-traces.

Runs with Python 3 standard library only. Verifies dataset schema, image
alignment, supervision ratios, search/query hygiene, URL grounding, non-blind
cropping, and repository Markdown links.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

EXPECTED_TOOLS = {
    "bash",
    "read_image",
    "web_search",
    "web_fetch",
    "mcp__officecli_ppt__render_slide",
    "mcp__officecli_ppt__patch_commands",
}
FORBIDDEN_TOKENS = ("source.json", "candidates.jpg", "reference.png", "/Users/")
URL_RE = re.compile(r"https?://[^\s\"'<>)\]]+")
PRIV_SEARCH_RE = re.compile(r"[\ue200-\ue2ff]|wordlim:|Crawled:")
IMG_OPEN_RE = re.compile(r"Image\.open\(\s*['\"]([^'\"]+)['\"]\s*\)")


def _load_expected_tools(repo_root: Path, schema: str) -> set[str]:
    if schema == "v2-6tools":
        return set(EXPECTED_TOOLS)
    contract_path = repo_root / "pure-pdf-slide1-50-dsh38/contract-38tools-v1.json"
    obj = json.loads(contract_path.read_text(encoding="utf-8"))
    tools_list = obj["tools"] if isinstance(obj, dict) and "tools" in obj else obj
    return {t["function"]["name"] for t in tools_list}


def _extract_case_tag(images: list[str], fallback_idx: int) -> str:
    for im in images:
        m = re.search(r"pure-pdf-slide1-50-dsh38/images/[^/]+/(\d+)/", im)
        if m:
            return f"slide1-50:{m.group(1)}"
        m = re.search(r"cases/(\d+)/", im)
        if m:
            if "spliced-001-030" in im:
                return f"001-030:{m.group(1)}"
            if "pure-pdf-resilience-40" in im:
                return f"resilience-40:{m.group(1)}"
            if "pure-pdf-abc" in im:
                return f"abc:{m.group(1)}"
            return m.group(1)
    return f"row:{fallback_idx + 1}"


def verify_dataset(repo_root: Path, dataset_rel: str, schema: str = "auto") -> dict:
    dataset_path = (repo_root / dataset_rel).resolve()
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Dataset file not found: {dataset_path}")

    rows = [
        json.loads(line)
        for line in dataset_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    if schema == "auto":
        first_tools = len(rows[0].get("tools", [])) if rows else 6
        resolved_schema = "dsh38-v1" if first_tools == 38 else "v2-6tools"
    else:
        resolved_schema = schema
    expected_tools = _load_expected_tools(repo_root, resolved_schema)

    failures: dict[str, list] = {
        "system_prompt_mismatch": [],
        "tool_schema_mismatch": [],
        "image_placeholder_mismatch": [],
        "missing_or_empty_image": [],
        "forbidden_leak": [],
        "search_hygiene": [],
        "raw_json_search": [],
        "url_in_search_query": [],
        "consecutive_duplicate_search": [],
        "ungrounded_fetch_or_download": [],
        "blind_crop": [],
        "blind_pdf_page_crop": [],
        "text_runs_dual_field": [],
        "supervised_tool_error": [],
        "zero_diff_patch": [],
    }

    cohort_sys_prompts: dict[str, str] = {}
    total_images = 0
    total_queries = 0
    site_queries = 0
    render_supervised_rows = 0
    patch_rows = 0
    recrop_rows = 0
    final_texts: Counter[str] = Counter()

    for idx, row in enumerate(rows):
        msgs = row["messages"]
        imgs = row["images"]
        tag = _extract_case_tag(imgs, idx)
        is_legacy_anchor = any("spliced-001-030" in im for im in imgs)
        is_slide1_cohort = any("pure-pdf-slide1-50-dsh38/" in im for im in imgs)
        cohort = "slide1-50" if (resolved_schema == "dsh38-v1" and is_slide1_cohort) else "v2"

        if cohort not in cohort_sys_prompts:
            cohort_sys_prompts[cohort] = msgs[0]["content"]
        elif msgs[0]["content"] != cohort_sys_prompts[cohort]:
            failures["system_prompt_mismatch"].append(tag)

        tool_names = {t["function"]["name"] for t in row.get("tools", [])}
        if tool_names != expected_tools:
            failures["tool_schema_mismatch"].append((tag, len(tool_names)))

        img_tags = sum((m.get("content") or "").count("<image>") for m in msgs)
        if img_tags != len(imgs):
            failures["image_placeholder_mismatch"].append((tag, img_tags, len(imgs)))

        for rel in imgs:
            p = repo_root / rel
            if not p.is_file() or p.stat().st_size == 0:
                failures["missing_or_empty_image"].append((tag, rel))
            else:
                total_images += 1

        seen_urls: set[str] = set()
        read_imgs: set[str] = set()
        scanned_figs = False
        prev_ws_queries = None
        has_render_t = False
        has_patch = False
        crop_count = 0

        for mi, m in enumerate(msgs):
            role = m["role"]
            loss = m.get("loss")
            content = m.get("content") or ""
            tcs = m.get("tool_calls", [])

            full_payload = content + " " + " ".join(tc["function"]["arguments"] for tc in tcs)
            for tok in FORBIDDEN_TOKENS:
                if tok in full_payload:
                    failures["forbidden_leak"].append((tag, mi, tok))

            if role == "tool":
                for u in URL_RE.findall(content):
                    seen_urls.add(u.rstrip(".,;:"))
                prev_tcs = msgs[mi - 1].get("tool_calls", []) if mi > 0 else []
                prev_names = {tc["function"]["name"] for tc in prev_tcs}
                if prev_names & {"web_search", "web_fetch"} and PRIV_SEARCH_RE.search(content):
                    failures["search_hygiene"].append((tag, mi))
                if "web_search" in prev_names and content.lstrip().startswith("[["):
                    failures["raw_json_search"].append((tag, mi))
                if (
                    "Tool error" in content
                    or '"ok":false' in content
                    or '"ok": false' in content
                ) and mi > 0 and msgs[mi - 1].get("loss"):
                    failures["supervised_tool_error"].append((tag, mi, content[:80]))

            elif role == "assistant":
                if not tcs and content.strip():
                    final_texts[content.strip()] += 1
                for tc in tcs:
                    fn = tc["function"]["name"]
                    args = json.loads(tc["function"]["arguments"])
                    if fn == "web_search":
                        qs = args.get("queries", [])
                        if qs == prev_ws_queries:
                            failures["consecutive_duplicate_search"].append((tag, mi, qs))
                        prev_ws_queries = qs
                        for q in qs:
                            total_queries += 1
                            if "http://" in q or "https://" in q:
                                failures["url_in_search_query"].append((tag, mi, q[:80]))
                            if "site:" in q:
                                site_queries += 1
                    else:
                        prev_ws_queries = None

                    if fn == "web_fetch":
                        u = args["url"].rstrip(".,;:")
                        if not any(u == su or u in su or su in u for su in seen_urls):
                            failures["ungrounded_fetch_or_download"].append((tag, mi, u))
                    elif fn == "read_image":
                        read_imgs.add(args["file_path"])
                    elif fn == "bash":
                        cmd = args["command"]
                        if "Figure" in cmd or "Fig" in cmd or "pdf-inspect" in cmd:
                            scanned_figs = True
                        if "curl" in cmd or "urllib" in cmd or "requests.get" in cmd or "fetch-asset" in cmd:
                            for u in URL_RE.findall(cmd):
                                u = u.rstrip(".,;:")
                                if "w3.org/2000/svg" in u:
                                    continue
                                if not any(u == su or u in su or su in u for su in seen_urls):
                                    failures["ungrounded_fetch_or_download"].append((tag, mi, u))
                        if ".crop(" in cmd:
                            crop_count += 1
                            opened = IMG_OPEN_RE.findall(cmd)
                            if opened and not any(src in read_imgs for src in opened):
                                failures["blind_crop"].append((tag, mi, opened))
                            if (
                                not is_legacy_anchor
                                and opened
                                and any("page" in src for src in opened)
                                and not scanned_figs
                            ):
                                failures["blind_pdf_page_crop"].append((tag, mi, opened))
                    elif fn == "mcp__officecli_ppt__render_slide":
                        if loss:
                            has_render_t = True
                        for cmd_obj in args.get("commands", []):
                            props = cmd_obj.get("props", {})
                            if "text" in props and "runs" in props:
                                failures["text_runs_dual_field"].append((tag, mi))
                    elif fn == "mcp__officecli_ppt__patch_commands":
                        has_patch = True

        if has_patch and len(imgs) >= 2:
            p_prev = repo_root / imgs[-2]
            p_last = repo_root / imgs[-1]
            if p_prev.is_file() and p_last.is_file() and p_prev.read_bytes() == p_last.read_bytes():
                failures["zero_diff_patch"].append(tag)

        render_supervised_rows += int(has_render_t)
        patch_rows += int(has_patch)
        recrop_rows += int(crop_count >= 2)

    broken_links = verify_markdown_links(repo_root)
    failures["broken_markdown_links"] = broken_links

    failure_counts = {k: len(v) for k, v in failures.items()}
    passed = all(cnt == 0 for cnt in failure_counts.values())

    return {
        "passed": passed,
        "dataset": dataset_rel,
        "schema": resolved_schema,
        "expected_tools": len(expected_tools),
        "rows": len(rows),
        "images": total_images,
        "system_prompt_chars": len(next(iter(cohort_sys_prompts.values()), "")),
        "cohort_system_prompts": {k: len(v) for k, v in cohort_sys_prompts.items()},
        "render_slide_loss_true_rows": render_supervised_rows,
        "render_slide_loss_true_pct": round(render_supervised_rows / len(rows) * 100, 1) if rows else 0.0,
        "patch_commands_rows": patch_rows,
        "recrop_rows": recrop_rows,
        "unique_final_texts": len(final_texts),
        "web_search_queries": total_queries,
        "site_query_pct": round(site_queries / total_queries * 100, 1) if total_queries else 0.0,
        "failure_counts": failure_counts,
        "failure_samples": {k: v[:5] for k, v in failures.items() if v},
    }


def verify_markdown_links(repo_root: Path) -> list[tuple[str, str]]:
    broken: list[tuple[str, str]] = []
    md_files = (
        [repo_root / "README.md"]
        + sorted((repo_root / "docs").glob("*.md"))
        + sorted(repo_root.glob("*/README.md"))
        + sorted((repo_root / "pure-pdf-slide1-50-dsh38/audit").glob("*.md"))
    )
    for mf in md_files:
        if not mf.is_file():
            continue
        txt = mf.read_text(encoding="utf-8")
        for target in re.findall(r"!?\[[^\]]*\]\(([^)]+)\)", txt):
            if target.startswith(("http://", "https://", "#")):
                continue
            clean = target.split("#")[0]
            if not clean:
                continue
            if not (mf.parent / clean).resolve().exists():
                broken.append((str(mf.relative_to(repo_root)), target))
    return broken


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset",
        default="dataset/train-pure-pdf-v2.jsonl",
        help="Dataset JSONL path relative to repository root",
    )
    parser.add_argument(
        "--schema",
        default="auto",
        choices=("auto", "v2-6tools", "dsh38-v1"),
        help="Tool schema contract to verify against (default: auto)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print full machine-readable JSON report",
    )
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parents[1]
    report = verify_dataset(repo_root, args.dataset, schema=args.schema)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Dataset: {report['dataset']}")
        print(
            f"Rows: {report['rows']} | Images: {report['images']} | "
            f"System Prompt: {report['system_prompt_chars']} chars"
        )
        print(
            f"Supervision: render_slide(loss=True)={report['render_slide_loss_true_rows']}/{report['rows']} "
            f"({report['render_slide_loss_true_pct']}%), "
            f"patch={report['patch_commands_rows']}, re-crop={report['recrop_rows']}, "
            f"unique_final={report['unique_final_texts']}/{report['rows']}"
        )
        print(
            f"Search Hygiene: total_queries={report['web_search_queries']}, "
            f"site:_pct={report['site_query_pct']}%"
        )
        print("Gate Failure Counts:")
        for k, v in report["failure_counts"].items():
            print(f"  {k}: {v}")
        if report["failure_samples"]:
            print("Failure Samples:", json.dumps(report["failure_samples"], ensure_ascii=False, indent=2))
        print("STATUS:", "PASSED" if report["passed"] else "FAILED")

    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
