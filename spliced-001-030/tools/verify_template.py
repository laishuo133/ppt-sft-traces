"""Verify multimodal SFT rows with the installed ms-swift training template on CPU."""
from __future__ import annotations

import argparse
import copy
import json
import hashlib
import platform
import time
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_DATASETS_OFFLINE", "1")


def ranges(labels):
    starts = [i for i, x in enumerate(labels) if x != -100 and (not i or labels[i - 1] == -100)]
    ends = [i + 1 for i, x in enumerate(labels) if x != -100 and (i + 1 == len(labels) or labels[i + 1] == -100)]
    return list(zip(starts, ends))


def inspect(row, args, processor, template):
    from PIL import Image

    files = [args.image_root / p for p in row["images"]]
    if not files or not all(path.is_file() for path in files):
        raise ValueError("Missing multimodal attachments: " + str(files))
    markers = sum((m.get("content") or "").count("<image>") for m in row["messages"] if m["role"] == "user")
    if markers != len(files):
        raise ValueError(f"{markers} image markers for {len(files)} attachments")
    for path in files:
        with Image.open(path) as im:
            im.verify()
    row["images"] = [str(p.resolve()) for p in files]
    assistant = [m for m in row["messages"] if m["role"] == "assistant"]
    encoded = template.encode(copy.deepcopy(row))
    tokens, labels = list(encoded["input_ids"]), list(encoded["labels"])
    if len(tokens) != len(labels):
        raise ValueError("input_ids and labels differ in length")
    # Use the same training template with all assistant turns enabled to recover each
    # assistant's exact token indices, even when several turns repeat a tool name.
    if all(m.get("loss", True) for m in assistant):
        all_labels = labels
    else:
        full = copy.deepcopy(row)
        for m in full["messages"]:
            if m["role"] == "assistant":
                m["loss"] = True
        reference = template.encode(full)
        if tokens != list(reference["input_ids"]):
            raise ValueError("Enabling loss changed model inputs")
        all_labels = list(reference["labels"])

    full_spans = ranges(all_labels)
    if len(full_spans) != len(assistant):
        raise ValueError(f"{len(assistant)} assistant messages expanded to {len(full_spans)} supervised spans")
    leaked, missing, omitted_calls = [], [], []
    tokenizer = processor.tokenizer
    for idx, ((start, end), m) in enumerate(zip(full_spans, assistant), 1):
        if m.get("loss", True):
            if labels[start:end] != all_labels[start:end]:
                missing.append(idx)
            span_text = tokenizer.decode(tokens[start:end], skip_special_tokens=False)
            for call in m.get("tool_calls", []):
                name = call["function"]["name"]
                if name not in span_text:
                    omitted_calls.append({"assistant": idx, "tool": name})
        elif any(label != -100 for label in labels[start:end]):
            leaked.append(idx)
    if any(actual != -100 and ref == -100 for actual, ref in zip(labels, all_labels)):
        raise ValueError("Supervision leaked outside the template's assistant turn spans")
    image_id = tokenizer.get_vocab()["<|image_pad|>"]
    image_indices = [i for i, tok in enumerate(tokens) if tok == image_id]
    image_runs = [i for i in image_indices if i == 0 or tokens[i - 1] != image_id]
    grids = encoded["image_grid_thw"].tolist()
    pixels = encoded["pixel_values"]
    merge = int(processor.image_processor.merge_size)
    patches = [t * h * w for t, h, w in grids]
    expected_image_tokens = sum(n // (merge * merge) for n in patches)
    observed_shape = list(pixels.shape)
    if len(grids) != len(files) or len(image_runs) != len(files):
        raise ValueError("Image/grid/run counts differ")
    if observed_shape[0] != sum(patches) or not pixels.numel():
        raise ValueError(f"Unexpected pixel_values shape {observed_shape} for grids {grids}")
    expected = sum(bool(m.get("loss", True)) for m in assistant)
    report = {
        "total_tokens": len(tokens), "fits_max_length": {str(args.max_length): len(tokens) <= args.max_length},
        "supervised_tokens": sum(l != -100 for l in labels),
        "supervised_spans": len(ranges(labels)), "expected_true": expected,
        "leaked_masked": leaked, "missing_supervised": missing, "missing_supervised_calls": omitted_calls, "images": len(files),
        "pixel_values_shape": observed_shape, "image_grid_thw": grids,
        "image_pad_tokens": len(image_indices), "expected_image_tokens": expected_image_tokens,
        "ALL_IMAGE_TOKENS_MASKED": bool(image_indices) and all(labels[i] == -100 for i in image_indices),
    }
    report["verdict"] = "PASS" if all((
        len(tokens) <= args.max_length, not leaked, not missing, not omitted_calls, report["supervised_spans"] == expected,
        expected > 0, len(image_indices) == expected_image_tokens, report["ALL_IMAGE_TOKENS_MASKED"],
    )) else "FAIL"
    return report



def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def run(args):
    from importlib.metadata import version
    from swift.model import get_model_processor
    from swift.template import get_template
    import torch
    torch.set_num_threads(args.cpu_threads)
    args.image_root = args.root
    model_config = Path(args.model)
    config_sha = {f.name: sha_bytes(f.read_bytes()) for f in sorted(model_config.glob("*"))
                  if f.name in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja",
                                "preprocessor_config.json", "config.json", "video_preprocessor_config.json")}
    runinfo = {"model": model_config.name, "processor_sha256": config_sha, "platform": platform.system(),
               "torch": version("torch"), "model_type": args.model_type, "template": args.template,
               "loss_scale": args.loss_scale, "max_length": args.max_length,
               "swift": version("ms-swift"), "transformers": version("transformers"),
               "verifier_sha256": sha_bytes(Path(__file__).read_bytes())}
    processor = template = None
    checkpoint = args.checkpoints or args.root / ".template-cache"
    result = []
    combined = hashlib.sha256()
    rows = sorted((args.root / "dataset" / "rows").glob("[0-9][0-9][0-9].json"))
    if args.ids:
        requested = args.ids.split(",")
        rows = [p for p in rows if p.stem in requested]
        if len(rows) != len(requested):
            raise ValueError("Requested rows not present")
    for p in rows:
        row = json.loads(p.read_text())
        rowbytes = canonical(row)
        combined.update(p.stem.encode() + b"\0" + rowbytes + b"\n")
        evidence = {rel: sha_bytes((args.root / rel).read_bytes()) for rel in row["images"]}
        identity = {"id": p.stem, "row_sha256": sha_bytes(rowbytes), "image_sha256": evidence}
        digest = sha_bytes(canonical([runinfo, identity]))
        saved = checkpoint / (p.stem + ".json")
        if saved.exists():
            cached = json.loads(saved.read_text())
            if cached.get("fingerprint") == digest and cached.get("verdict") == "PASS":
                result.append(cached)
                continue
        if template is None:
            _, processor = get_model_processor(args.model, model_type=args.model_type, load_model=False)
            template = get_template(processor, template_type=args.template, max_length=None,
                                    truncation_strategy="raise", loss_scale=args.loss_scale)
            template.set_mode("train")
        before = time.monotonic()
        item = dict(identity, fingerprint=digest)
        try:
            item.update(inspect(row, args, processor, template))
        except Exception as exc:
            item.update(verdict="FAIL", error=f"{type(exc).__name__}: {exc}")
        item["encoding_seconds"] = round(time.monotonic()-before, 3)
        write_json(saved, item)
        result.append(item)
        print(item["id"], item["verdict"], item.get("total_tokens"), item["encoding_seconds"], flush=True)
    ids = [r["id"] for r in result]
    complete = ids == [f"{n:03d}" for n in range(1,31)]
    report = dict(runinfo, row_count=len(ids), canonical_rows_sha256=combined.hexdigest(),
                  complete_30=complete, rows=result)
    report["passed"] = bool(rows) and all(r["verdict"]=="PASS" for r in result) and (complete or not args.require_all)
    if args.check_exports:
        if not complete:
            raise ValueError("Export verification requires all 30 canonical rows")
        row_by_digest = {r["row_sha256"]: r["id"] for r in result}
        if len(row_by_digest) != len(result):
            raise ValueError("Duplicate canonical rows")
        exports = {}
        for name in ("all", "train", "test_blind"):
            file = args.root / "dataset" / (name + ".jsonl")
            content = file.read_bytes()
            observed = [row_by_digest[sha_bytes(canonical(json.loads(line)))]
                        for line in content.splitlines() if line.strip()]
            if observed != sorted(set(observed)):
                raise ValueError(f"{name} is not ordered, or contains duplicates")
            exports[name] = {"file": str(file.relative_to(args.root)), "sha256": sha_bytes(content),
                             "count": len(observed), "ids": observed}
        if exports["all"]["ids"] != ids:
            raise ValueError("Merged file does not match verified samples")
        train, blind = set(exports["train"]["ids"]), set(exports["test_blind"]["ids"])
        if len(train) != 28 or len(blind) != 2 or train & blind or train | blind != set(ids):
            raise ValueError("Invalid training/evaluation split")
        report["verified_exports"] = exports
    write_json(args.report, report)
    print("Validated", len(result), "rows; complete_30 =",complete,"; pass =",report["passed"])
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--checkpoints", type=Path)
    parser.add_argument("--require-all", action="store_true")
    parser.add_argument("--ids")
    parser.add_argument("--check-exports", action="store_true")
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-type", default="qwen3_5")
    parser.add_argument("--template", default="qwen3_8")
    parser.add_argument("--loss-scale", default="default+ignore_empty_think")
    parser.add_argument("--max-length", type=int, default=32768)
    parser.add_argument("--cpu-threads", type=int, default=2)
    return run(parser.parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
