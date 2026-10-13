# Benchmarks

Question sets for `manage.py run_benchmark` (see `apps/rag/benchmark.py`).

- `seed_sample.json` runs against the documents created by `manage.py seed_sample_data`. It exists to prove the harness works and to catch a retrieval regression in CI. Its "decisions" are labelled demo content, so its numbers say nothing about real-world accuracy.

The benchmark that product-v2.md §4 requires before launch, at least 200 questions written with a practising lawyer against the real corpus, does not exist yet.

```
python manage.py run_benchmark benchmarks/seed_sample.json --retrieval-only     # free, no model calls
python manage.py run_benchmark benchmarks/seed_sample.json --output results.json  # calls the configured model
```
