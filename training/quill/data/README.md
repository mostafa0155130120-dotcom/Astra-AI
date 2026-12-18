# Quill dataset staging

Keep one JSONL file per split:

- `train.jsonl`
- `validation.jsonl`
- `test.jsonl`

Only reviewed examples belong here. Every example must include at least one source reference that supports the technical content. Preserve license and attribution details for every source in the dataset curation notes.

Do not place raw documents, private user content, credentials, or copied proprietary datasets in this directory. Keep benchmark prompts in `../eval/`; never include them in training data.

The first dataset should be deliberately small and manually reviewed. Quality, coverage, and provenance matter more than row count.

