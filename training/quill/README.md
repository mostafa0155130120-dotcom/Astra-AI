# Quill — RAG Engineering Specialist

Quill is Astra's specialist for designing, evaluating, and improving Retrieval-Augmented Generation systems.

This directory contains an isolated, reproducible fine-tuning workspace. It does **not** change Astra's production inference path and does not download a model during CI.

## Training strategy

We will use a pretrained open-weight instruction model and adapt it with QLoRA (4-bit NF4 base weights + trainable LoRA adapters), then pair the adapter with a versioned RAG knowledge base.

- **RAG supplies changing facts and technical references.**
- **SFT/QLoRA teaches repeatable specialist behavior**: diagnosing retrieval failures, choosing retrieval strategies, designing evaluations, and explaining trade-offs.
- We are not pretraining a foundation model from scratch.
- We will not train until the base model, its license, the dataset, and the baseline benchmark have been reviewed.

## Scope

Quill's first specialization covers:

1. Retrieval design: chunking, metadata, dense/sparse/hybrid retrieval, query rewriting and decomposition, multi-query, reranking, contextual retrieval, and filtering.
2. RAG architectures: corrective, adaptive, agentic, graph, multi-hop, and modular RAG.
3. Evaluation: retrieval precision/recall, context relevance, faithfulness, answer relevance, citation correctness, and end-to-end task success.
4. Production engineering: ingestion, embedding/version compatibility, vector stores, latency/cost, observability, and failure handling.

## Repository layout

- `dataset.schema.json`: contract for reviewed SFT examples.
- `src/validate_dataset.py`: validates JSONL data and prevents exact cross-split leakage.
- `tests/`: deterministic tests for the dataset validator.
- `eval/benchmark.jsonl`: task-based benchmark specification; expected criteria are not training targets.
- `data/{train,validation,test}.jsonl`: add only reviewed examples; raw source material must remain separately attributed.

## Dataset format

Each JSONL row must contain:

```json
{
  "id": "quill-0001",
  "split": "train",
  "topic": "hybrid-retrieval",
  "quality_reviewed": true,
  "source_refs": ["https://..."],
  "messages": [
    {"role": "user", "content": "A concrete RAG engineering question"},
    {"role": "assistant", "content": "A technically correct, actionable answer"}
  ]
}
```

Use `system` only when an example genuinely needs a task-specific system instruction. Keep evaluation prompts out of the training splits. Do not include API keys, private user data, proprietary documents, or unlicensed copied material.

## Gate before the first training run

- [ ] Select a base model after checking current quality, context length, Arabic/English performance, hardware fit, and license.
- [ ] Run the unmodified base model on the benchmark and record the results.
- [ ] Build a reviewed dataset with source provenance and balanced coverage.
- [ ] Validate train/validation/test separation and remove duplicates.
- [ ] Confirm training environment and GPU memory before downloading model weights.
- [ ] Run a small pilot; compare against the baseline before accepting an adapter.

## Current status

**Stage 0 — Foundation:** dataset contract, validator, and benchmark definition.

**Not started:** model selection, dataset population, baseline inference, and GPU training. No model has been trained and no adapter is currently used by Astra.

## Local validation

From the repository root:

```bash
python training/quill/src/validate_dataset.py --input-dir training/quill/data
pytest -q training/quill/tests
```

The validator accepts an empty data directory during initial setup. It fails on malformed rows, unreviewed examples, duplicate IDs, or identical conversations appearing in multiple splits.

