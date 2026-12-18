from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

SPLITS = ("train", "validation", "test")
ALLOWED_ROLES = {"system", "user", "assistant"}


def canonical_conversation(messages: list[dict[str, str]]) -> str:
    normalized = [
        {"role": item["role"], "content": re.sub(r"\s+", " ", item["content"]).strip()}
        for item in messages
    ]
    return json.dumps(normalized, ensure_ascii=False, sort_keys=True)


def validate_row(row: Any, path: Path, line_number: int) -> tuple[str, str]:
    location = f"{path}:{line_number}"
    if not isinstance(row, dict):
        raise ValueError(f"{location}: each JSONL row must be an object")

    required = {"id", "split", "topic", "quality_reviewed", "source_refs", "messages"}
    missing = required - row.keys()
    if missing:
        raise ValueError(f"{location}: missing fields: {', '.join(sorted(missing))}")

    if not isinstance(row["id"], str) or not re.fullmatch(r"quill-[A-Za-z0-9._-]+", row["id"]):
        raise ValueError(f"{location}: id must match quill-<unique-id>")
    if row["split"] not in SPLITS:
        raise ValueError(f"{location}: split must be one of {SPLITS}")
    if not isinstance(row["topic"], str) or len(row["topic"].strip()) < 2:
        raise ValueError(f"{location}: topic must contain at least 2 characters")
    if row["quality_reviewed"] is not True:
        raise ValueError(f"{location}: examples must be explicitly quality_reviewed=true")
    if not isinstance(row["source_refs"], list) or any(not isinstance(ref, str) or not ref.strip() for ref in row["source_refs"]):
        raise ValueError(f"{location}: source_refs must be a list of non-empty strings")
    if len(set(row["source_refs"])) != len(row["source_refs"]):
        raise ValueError(f"{location}: source_refs contains duplicates")

    messages = row["messages"]
    if not isinstance(messages, list) or len(messages) < 2:
        raise ValueError(f"{location}: messages must contain at least a user and assistant turn")

    roles: list[str] = []
    for message in messages:
        if not isinstance(message, dict) or set(message) != {"role", "content"}:
            raise ValueError(f"{location}: each message must contain only role and content")
        if message["role"] not in ALLOWED_ROLES:
            raise ValueError(f"{location}: unsupported message role {message['role']!r}")
        if not isinstance(message["content"], str) or not message["content"].strip():
            raise ValueError(f"{location}: message content cannot be empty")
        roles.append(message["role"])

    if "user" not in roles or roles[-1] != "assistant":
        raise ValueError(f"{location}: conversation must include a user turn and end with assistant")
    if not row["source_refs"]:
        raise ValueError(f"{location}: at least one provenance reference is required")

    digest = hashlib.sha256(canonical_conversation(messages).encode("utf-8")).hexdigest()
    return row["id"], digest


def validate_directory(input_dir: Path) -> int:
    seen_ids: dict[str, str] = {}
    seen_conversations: dict[str, str] = {}
    total = 0

    for split in SPLITS:
        path = input_dir / f"{split}.jsonl"
        if not path.exists():
            continue
        with path.open("r", encoding="utf-8") as handle:
            for line_number, raw in enumerate(handle, start=1):
                if not raw.strip():
                    continue
                try:
                    row = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{path}:{line_number}: invalid JSON: {exc.msg}") from exc
                if not isinstance(row, dict) or row.get("split") != split:
                    raise ValueError(f"{path}:{line_number}: row split must match file name '{split}'")
                example_id, digest = validate_row(row, path, line_number)
                if example_id in seen_ids:
                    raise ValueError(f"{path}:{line_number}: duplicate id {example_id!r} (also in {seen_ids[example_id]})")
                if digest in seen_conversations:
                    raise ValueError(f"{path}:{line_number}: exact conversation leakage across splits/files (also in {seen_conversations[digest]})")
                seen_ids[example_id] = str(path)
                seen_conversations[digest] = str(path)
                total += 1

    print(f"Validated {total} reviewed Quill examples across {len(SPLITS)} splits.")
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate Quill supervised fine-tuning JSONL files.")
    parser.add_argument("--input-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data")
    args = parser.parse_args()
    validate_directory(args.input_dir)


if __name__ == "__main__":
    main()

