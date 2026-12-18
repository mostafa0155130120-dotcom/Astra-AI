import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from validate_dataset import validate_directory


def example(example_id="quill-001", split="train", prompt="Explain hybrid retrieval"):
    return {
        "id": example_id,
        "split": split,
        "topic": "retrieval",
        "quality_reviewed": True,
        "source_refs": ["https://example.org/reference"],
        "messages": [
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": "Combine lexical and dense retrieval, then evaluate the fusion."},
        ],
    }


def write_rows(folder: Path, split: str, rows: list[dict]):
    path = folder / f"{split}.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_empty_directory_is_valid(tmp_path):
    assert validate_directory(tmp_path) == 0


def test_valid_reviewed_example_passes(tmp_path):
    write_rows(tmp_path, "train", [example()])
    assert validate_directory(tmp_path) == 1


def test_unreviewed_example_fails(tmp_path):
    row = example()
    row["quality_reviewed"] = False
    write_rows(tmp_path, "train", [row])
    with pytest.raises(ValueError, match="quality_reviewed"):
        validate_directory(tmp_path)


def test_split_mismatch_fails(tmp_path):
    write_rows(tmp_path, "validation", [example(split="train")])
    with pytest.raises(ValueError, match="split must match"):
        validate_directory(tmp_path)


def test_duplicate_conversation_across_splits_fails(tmp_path):
    train = example(split="train")
    validation = example(example_id="quill-002", split="validation")
    write_rows(tmp_path, "train", [train])
    write_rows(tmp_path, "validation", [validation])
    with pytest.raises(ValueError, match="leakage"):
        validate_directory(tmp_path)


def test_duplicate_ids_fail(tmp_path):
    write_rows(tmp_path, "train", [example(), example(prompt="A different question")])
    with pytest.raises(ValueError, match="duplicate id"):
        validate_directory(tmp_path)

