"""Behavioral controls for count validity and unadjudicated citations."""
import copy
from pathlib import Path
import tempfile
import unittest

from test_harness import fixture
from india_finance_bench.core import Dataset, write_jsonl
from india_finance_bench.grading import Grader, value_matches


class V2GradingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.fx = fixture(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_counts_require_integral_values_without_changing_estimates(self):
        check = {'kind': 'number', 'expected': 907, 'unit': 'stores', 'abs_tol': .005,
                 'integer_required': True}
        self.assertTrue(value_matches({'value': 907.0, 'unit': 'stores'}, check))
        self.assertFalse(value_matches({'value': 907.001, 'unit': 'stores'}, check))
        self.assertFalse(value_matches({'value': True, 'unit': 'stores'}, check))
        estimate = {**check, 'expected': 76.26, 'integer_required': False}
        self.assertTrue(value_matches({'value': 76.26, 'unit': 'stores'}, estimate))

    def test_integer_constraint_cannot_be_attached_to_text(self):
        gold = self.fx['gold']
        gold['checks'][1]['integer_required'] = True
        write_jsonl(self.root / 'data/gold/dev.jsonl', [gold])
        report = Dataset.inspect(self.root).report
        self.assertTrue(any('integer_required' in error for error in report.errors))

    def test_fractional_expected_rejected_when_integer_required(self):
        gold = self.fx['gold']
        gold['checks'][0].update(integer_required=True, expected=20.01)
        write_jsonl(self.root / 'data/gold/dev.jsonl', [gold])
        report = Dataset.inspect(self.root).report
        self.assertTrue(any('expected value must be integral' in error for error in report.errors))

    def test_extra_unlisted_page_is_unadjudicated_not_proven_wrong(self):
        data = Dataset.load(self.root)
        answer = copy.deepcopy(self.fx['answer'])
        answer['answers']['growth']['citations'].append({'doc_id': 'report', 'page': 2})
        result = Grader(data).grade([answer], ['fixture_growth'])
        field = result['tasks'][0]['checks'][0]
        self.assertTrue(field['value_correct'])
        self.assertFalse(field['citation_location_correct'])
        self.assertEqual(field['citation_diagnostics']['status'], 'needs_evidence_adjudication')
        self.assertTrue(field['citation_diagnostics']['reviewed_evidence_set_covered'])
        self.assertTrue(result['evaluation_review_required'])
        self.assertEqual(result['semantic_judge_status'], 'not_run')

    def test_nonexistent_page_is_invalid_not_a_semantic_review_case(self):
        data = Dataset.load(self.root)
        answer = copy.deepcopy(self.fx['answer'])
        answer['answers']['growth']['citations'] = [{'doc_id': 'report', 'page': 99}]
        result = Grader(data).grade([answer], ['fixture_growth'])
        self.assertEqual(result['tasks'][0]['checks'][0]['citation_diagnostics']['status'],
                         'invalid_citation_format_or_location')
        self.assertFalse(result['evaluation_review_required'])

    def test_known_complete_evidence_remains_a_location_pass(self):
        result = Grader(Dataset.load(self.root)).grade([self.fx['answer']], ['fixture_growth'])
        self.assertTrue(result['all_required_pass'])
        self.assertFalse(result['evaluation_review_required'])
        self.assertFalse(result['tasks'][0]['checks'][0]['citation_diagnostics']['semantic_entailment_evaluated'])

    def test_unrecognized_wording_is_pending_semantic_review(self):
        answer = copy.deepcopy(self.fx['answer'])
        answer['answers']['basis']['value'] = 'consolidated accounts'
        result = Grader(Dataset.load(self.root)).grade([answer], ['fixture_growth'])
        field = result['tasks'][0]['checks'][1]
        self.assertFalse(field['value_correct'])
        self.assertEqual(field['answer_diagnostics']['status'], 'unrecognized_label_needs_adjudication')
        self.assertEqual(result['score_status'], 'provisional_review_required')

    def test_wrong_unit_is_a_contract_error_not_an_unknown_label(self):
        answer = copy.deepcopy(self.fx['answer'])
        answer['answers']['basis']['unit'] = 'crore'
        result = Grader(Dataset.load(self.root)).grade([answer], ['fixture_growth'])
        field = result['tasks'][0]['checks'][1]
        self.assertFalse(field['value_correct'])
        self.assertIn('unit mismatch', field['errors'])
        self.assertFalse(field['answer_diagnostics']['review_required'])


if __name__ == '__main__':
    unittest.main()
