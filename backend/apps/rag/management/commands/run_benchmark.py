import json
import sys
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.rag import benchmark


class Command(BaseCommand):
    help = (
        'Run a question benchmark against the assistant and report retrieval and citation accuracy. '
        'See apps/rag/benchmark.py for the file format and what each number means.'
    )

    def add_arguments(self, parser):
        parser.add_argument('path', help='Benchmark file (JSON).')
        parser.add_argument('--retrieval-only', action='store_true',
                            help='Measure retrieval only; make no model calls. Free and fast, suitable for CI.')
        parser.add_argument('--output', help='Write the full results (every question) to this JSON file.')
        parser.add_argument('--min-hit-rate', type=float,
                            help='Exit with an error if the retrieval hit rate is below this (0-1).')
        parser.add_argument('--min-citation-validity', type=float,
                            help='Exit with an error if citation validity is below this (0-1).')

    def handle(self, *args, **options):
        try:
            questions = benchmark.load_questions(options['path'])
        except (OSError, ValueError) as exc:
            raise CommandError(str(exc))

        generate = not options['retrieval_only']
        if generate:
            self.stderr.write(f'Running {len(questions)} questions with model calls — this costs money.')
        report = benchmark.run(questions, generate=generate)

        if options['output']:
            Path(options['output']).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

        summary = report['summary']
        for key, value in summary.items():
            self.stdout.write(f'{key:26} {"n/a" if value is None else value}')
        for row in report['results']:
            if row['error']:
                self.stdout.write(self.style.ERROR(f"  error  {row['id']}: {row['error']}"))
            elif row['answerable'] and row['hit_rank'] is None:
                self.stdout.write(self.style.WARNING(f"  missed {row['id']}: expected source not retrieved"))
            elif row['issues']:
                self.stdout.write(self.style.WARNING(f"  flagged {row['id']}: {'; '.join(row['issues'])}"))

        failures = []
        for option, metric in (('min_hit_rate', 'retrieval_hit_rate'), ('min_citation_validity', 'citation_validity')):
            threshold = options[option]
            if threshold is not None and (summary.get(metric) is None or summary[metric] < threshold):
                failures.append(f'{metric} {summary.get(metric)} is below the required {threshold}')
        if failures:
            self.stderr.write(self.style.ERROR('; '.join(failures)))
            sys.exit(1)
