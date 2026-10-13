"""The benchmark harness itself: that it scores what it says it scores."""

import json
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.rag import benchmark
from apps.rag.models import AIProviderConfig

from .factories import DocumentFactory

SEED_BENCHMARK = Path(__file__).resolve().parent.parent / 'benchmarks' / 'seed_sample.json'


@pytest.fixture
def answers(monkeypatch, db):
    """A configured provider whose reply is chosen per question."""
    config = AIProviderConfig(provider='anthropic', model='test-model')
    config.set_api_key('sk-test')
    config.save()
    replies = {}

    def stream_chat(provider, api_key, model, system, messages):
        question = messages[-1]['content'].rsplit('SORU: ', 1)[-1]
        yield replies.get(question, 'Bu konuda yeterli kaynak yok.')

    monkeypatch.setattr('apps.rag.providers.stream_chat', stream_chat)
    return replies


# --- the file ----------------------------------------------------------------

def _write(tmp_path, questions):
    path = tmp_path / 'bench.json'
    path.write_text(json.dumps(questions, ensure_ascii=False), encoding='utf-8')
    return path


def test_the_shipped_sample_benchmark_is_well_formed():
    questions = benchmark.load_questions(SEED_BENCHMARK)
    assert len(questions) >= 10
    assert any(not q['answerable'] for q in questions)


@pytest.mark.parametrize('questions,fragment', [
    ([{'question': 'kimliği yok'}], 'needs an id'),
    ([{'id': 'a', 'question': 'x', 'expected_sources': [{'esas_no': '1'}]},
      {'id': 'a', 'question': 'y', 'expected_sources': [{'esas_no': '2'}]}], 'Duplicate'),
    ([{'id': 'a', 'question': 'cevabı olan ama kaynağı yazılmamış'}], 'no expected source'),
])
def test_a_malformed_benchmark_file_is_rejected(tmp_path, questions, fragment):
    with pytest.raises(ValueError, match=fragment):
        benchmark.load_questions(_write(tmp_path, questions))


@pytest.mark.django_db
def test_matching_an_expected_source_requires_every_given_key():
    doc = DocumentFactory(title='Tahliye Kararı', external_id='abc', esas_no='2022/1841', karar_no='2023/2210')
    assert benchmark.matches(doc, {'external_id': 'abc'})
    assert benchmark.matches(doc, {'esas_no': '2022/1841', 'karar_no': '2023/2210'})
    assert benchmark.matches(doc, {'title_contains': 'tahliye', 'source': 'tr-yargitay'})
    assert not benchmark.matches(doc, {'esas_no': '2022/1841', 'karar_no': '1999/1'})
    assert not benchmark.matches(doc, {})
    with pytest.raises(ValueError):
        benchmark.matches(doc, {'esas': '2022/1841'})


# --- retrieval-only ----------------------------------------------------------

@pytest.mark.django_db
def test_retrieval_scores_hits_and_their_rank():
    DocumentFactory(title='Kira', external_id='kira', full_text='Kiracı temerrüde düşerse kira sözleşmesi feshedilir.')
    DocumentFactory(title='Miras', external_id='miras', full_text='Mirasın reddi süresi üç aydır.')
    questions = [
        {'id': 'found', 'question': 'kiracı temerrüt', 'answerable': True, 'expected_sources': [{'external_id': 'kira'}]},
        {'id': 'missed', 'question': 'mirasın reddi', 'answerable': True, 'expected_sources': [{'external_id': 'yok'}]},
        {'id': 'none', 'question': 'kek tarifi', 'answerable': False, 'expected_sources': []},
    ]

    report = benchmark.run(questions, generate=False)

    by_id = {r['id']: r for r in report['results']}
    assert by_id['found']['hit_rank'] == 1 and by_id['missed']['hit_rank'] is None
    assert report['summary'] == {
        'questions': 3, 'errors': 0, 'retrieval_hit_rate': 0.5, 'mean_reciprocal_rank': 0.5,
    }


@pytest.mark.django_db
def test_the_sample_benchmark_finds_its_sources_in_the_seed_data():
    """The same check CI runs: a retrieval regression on known questions fails here."""
    call_command('seed_sample_data', verbosity=0)
    report = benchmark.run(benchmark.load_questions(SEED_BENCHMARK), generate=False)
    assert report['summary']['retrieval_hit_rate'] >= 0.9, [
        r['id'] for r in report['results'] if r['answerable'] and r['hit_rank'] is None]


# --- with generation ---------------------------------------------------------

@pytest.mark.django_db
def test_generation_scores_citations_and_refusals(answers):
    DocumentFactory(title='Kira', external_id='kira', full_text='Kiracı temerrüde düşerse kira sözleşmesi feshedilir.')
    DocumentFactory(title='Miras', external_id='miras', full_text='Mirasın reddi süresi üç aydır.')
    DocumentFactory(title='Nafaka', external_id='nafaka', full_text='Yoksulluk nafakası süresizdir.')
    answers.update({
        'kiracı temerrüt': 'Sözleşme feshedilir [1.1].',                                   # right, and cited
        'mirasın reddi süresi': 'Süre üç aydır [1.1], bkz. 2019/4455 sayılı karar.',       # invents a case number
        'yoksulluk nafakası': 'Bu konuda yeterli kaynak yok.',                             # wrongly declines
        'kek tarifi nafaka': 'Bu konuda yeterli kaynak yok.',                              # rightly declines
    })
    questions = [
        {'id': 'good', 'question': 'kiracı temerrüt', 'answerable': True, 'expected_sources': [{'external_id': 'kira'}]},
        {'id': 'invented', 'question': 'mirasın reddi süresi', 'answerable': True, 'expected_sources': [{'external_id': 'miras'}]},
        {'id': 'declined', 'question': 'yoksulluk nafakası', 'answerable': True, 'expected_sources': [{'external_id': 'nafaka'}]},
        {'id': 'off-topic', 'question': 'kek tarifi nafaka', 'answerable': False, 'expected_sources': []},
    ]

    report = benchmark.run(questions, generate=True)

    by_id = {r['id']: r for r in report['results']}
    assert (by_id['good']['citations_valid'], by_id['good']['cited_expected'], by_id['good']['refused']) == (True, True, False)
    assert by_id['invented']['citations_valid'] is False
    assert by_id['invented']['issues'] == ['unverified_case_number: 2019/4455']
    assert by_id['declined']['refused'] is True and by_id['off-topic']['refused'] is True
    assert report['summary'] == {
        'questions': 4, 'errors': 0, 'retrieval_hit_rate': 1.0, 'mean_reciprocal_rank': 1.0,
        'citation_validity': 0.5,        # of the two answered: one clean, one flagged
        'expected_source_cited': 1.0,    # both answered ones cited their expected source
        'wrongly_refused': 0.3333,       # one of three answerable questions was declined
        'refusal_accuracy': 1.0,         # the off-topic question was declined
    }


@pytest.mark.django_db
def test_a_question_nothing_is_retrieved_for_counts_as_a_refusal(answers):
    report = benchmark.run(
        [{'id': 'x', 'question': 'zzzyokboyle', 'answerable': False, 'expected_sources': []}], generate=True)
    assert report['results'][0]['refused'] is True
    assert report['summary']['refusal_accuracy'] == 1.0


@pytest.mark.parametrize('answer,grounded,refused', [
    ('Bu soruyu cevaplamak için ilgili bir karar bulamadım.', False, True),
    ('Bu konuda elimde yeterli kaynak yok.', True, True),
    ('Süre otuz gündür [1.1]. Faiz oranı ise kaynaklarda yer almıyor.', True, False),   # answers, notes a gap
    ('Süre otuz gündür [1.1].', True, False),
])
def test_refusal_detection(answer, grounded, refused):
    assert benchmark.looks_like_refusal(answer, grounded) is refused


# --- the command -------------------------------------------------------------

@pytest.mark.django_db
def test_command_reports_and_writes_results(tmp_path, capsys):
    DocumentFactory(title='Kira', external_id='kira', full_text='Kiracı temerrüde düşerse fesih.')
    path = _write(tmp_path, [{'id': 'q', 'question': 'kiracı temerrüt', 'expected_sources': [{'external_id': 'kira'}]}])
    output = tmp_path / 'results.json'

    call_command('run_benchmark', str(path), '--retrieval-only', '--output', str(output), '--min-hit-rate', '1.0')

    assert 'retrieval_hit_rate' in capsys.readouterr().out
    assert json.loads(output.read_text(encoding='utf-8'))['summary']['retrieval_hit_rate'] == 1.0


@pytest.mark.django_db
def test_command_fails_when_a_threshold_is_missed(tmp_path):
    path = _write(tmp_path, [{'id': 'q', 'question': 'kiracı temerrüt', 'expected_sources': [{'external_id': 'yok'}]}])
    with pytest.raises(SystemExit) as exit_info:
        call_command('run_benchmark', str(path), '--retrieval-only', '--min-hit-rate', '0.5')
    assert exit_info.value.code == 1
