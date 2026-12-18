#!/usr/bin/env python3
"""Small deterministic helpers for the bounded rebuild stages."""
import argparse
import json
import os
import tempfile
from pathlib import Path


def stage_slice(entries, index, count):
    """Return one balanced, deterministic slice of entries, partitioning all entries."""
    if type(count) is not int or count < 1:
        raise ValueError("stage count must be a positive integer")
    if type(index) is not int or not 1 <= index <= count:
        raise ValueError("stage index must be between 1 and stage count")
    if not isinstance(entries, list):
        raise ValueError("queue entries must be a list")
    ordered = sorted(entries, key=lambda item: str(item.get("id", "")))
    return [entry for position, entry in enumerate(ordered) if position % count == index - 1]


def slice_queue(queue_path, index, count, write=True):
    path = Path(queue_path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("queue file must be a regular file")
    queue = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(queue, dict) or not isinstance(queue.get("entries"), list):
        raise ValueError("queue format invalid")
    selected = stage_slice(queue["entries"], index, count)
    if write:
        queue["entries"] = selected
        payload = json.dumps(queue, sort_keys=True, separators=(",", ":")) + "\n"
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".queue-stage-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.chmod(tmp, path.stat().st_mode & 0o777)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    return [entry.get("id") for entry in selected]


def queue_count(queue_path):
    path = Path(queue_path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("queue file must be a regular file")
    queue = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(queue, dict) or not isinstance(queue.get("entries"), list):
        raise ValueError("queue format invalid")
    return len(queue["entries"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    slice_cmd = sub.add_parser("slice")
    slice_cmd.add_argument("--queue", required=True)
    slice_cmd.add_argument("--index", type=int, required=True)
    slice_cmd.add_argument("--count", type=int, required=True)
    count_cmd = sub.add_parser("count")
    count_cmd.add_argument("--queue", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "slice":
            ids = slice_queue(args.queue, args.index, args.count)
            print(json.dumps({"stage_index": args.index, "stage_count": args.count,
                              "entries": len(ids), "entry_ids": ids}, sort_keys=True))
        else:
            print(queue_count(args.queue))
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        print("REBUILD_SUPPORT_REFUSED:", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
