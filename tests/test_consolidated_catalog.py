from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_consolidated_catalog as catalog


class ConsolidatedCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outputs = catalog.build(ROOT)
        cls.rows = catalog.records(cls.outputs['tasks.jsonl'], 'task_id')
        cls.profiles = json.loads((ROOT / catalog.PROFILES).read_text())

    def copy_build_inputs(self, root):
        paths = set(json.loads(self.outputs['CONSOLIDATION.json'])['inputs'])
        paths.update('datasets/catalog/' + name for name in self.outputs)
        for relative in paths:
            target = root/relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/relative, target)

    def test_membership_counts_and_public_reference_partition(self):
        result = catalog.verify(ROOT)
        self.assertEqual(result['catalog_tasks'], 3000)
        self.assertEqual(result['answer_fields'], 10463)
        self.assertEqual(result['tracks'], {'frozen_corpus': 2480, 'raw_page_visual': 520})
        consolidation = json.loads(self.outputs['CONSOLIDATION.json'])
        packages = consolidation['public_reference_coverage']['packages']
        covered = {i for p in packages for i in p['task_ids']}
        self.assertEqual(len(covered), 191)
        self.assertEqual(sum(p['answer_field_count'] for p in packages), 645)
        self.assertEqual({r['task_id'] for r in self.rows if r['catalog_metadata']['public_reference_package']}, covered)
        self.assertEqual(sum(r['catalog_metadata']['public_reference_package'] is None for r in self.rows), 2809)
        self.assertFalse(result['model_evaluation_performed'])

    def test_all_baseline_fields_and_order_are_preserved(self):
        baseline = catalog.records((ROOT / catalog.BASELINE).read_bytes(), 'task_id')
        actual = [{k: v for k, v in row.items() if k != 'catalog_metadata'} for row in self.rows[:2295]]
        self.assertEqual(actual, baseline)
        self.assertEqual(hashlib.sha256((ROOT/catalog.BASELINE).read_bytes()).hexdigest(), catalog.PINNED_INPUTS[catalog.BASELINE])

    def test_professional_fields_and_source_identity_are_preserved_without_key_hints(self):
        original = catalog.records((ROOT/catalog.PRO_TASKS).read_bytes(), 'task_id')
        sources = {s['doc_id']: s for s in json.loads((ROOT/catalog.PRO_SOURCES).read_text())['sources']}
        for before, after in zip(original, self.rows[2295:2326], strict=True):
            self.assertEqual({k: after[k] for k in before}, before)
            self.assertEqual(after['batch_id'], 'professional31')
            self.assertEqual(after['catalog_metadata']['execution_profile'], 'finance_workbench_text_v0_1')
            self.assertEqual(after['catalog_metadata']['required_deliverables'], ['structured_answer','calculation_workpaper','decision_memo'])
            self.assertEqual([s['id'] for s in after['sources']], before['source_ids'])
            for source in after['sources']:
                self.assertEqual(source['sha256'], sources[source['id']]['sha256'])
                self.assertEqual(source['url'], sources[source['id']]['url'])
                self.assertEqual(source['pages'], [])
        prohibited = {'expected', 'derivation', 'checks', 'evidence_sets', 'reference_answer', 'rubric', 'calculator_expression'}
        def walk(value):
            if isinstance(value, dict):
                self.assertFalse(prohibited.intersection(value))
                for child in value.values(): walk(child)
            elif isinstance(value, list):
                for child in value: walk(child)
        walk(self.rows[2295:])

    def test_previews_exclude_answers_and_schedules(self):
        rows = deepcopy(self.rows[2326:2426])
        self.assertEqual(len(rows), 100)
        self.assertEqual(sum(len(t['answer_schema']) for t in rows), 498)
        catalog.validate_previews(rows)
        for row in rows:
            self.assertIsNone(row['catalog_metadata']['public_reference_package'])
        rows[0]['answer_schema'][0]['expected'] = 1
        with self.assertRaisesRegex(ValueError, 'preview schema'):
            catalog.validate_previews(rows)
        del rows[0]['answer_schema'][0]['expected']
        rows[0]['sources'][0]['url'] = 'https://desk.invalid/schedule.csv'
        with self.assertRaisesRegex(ValueError, 'preview filing'):
            catalog.validate_previews(rows)

    def test_practice_preview_boundaries(self):
        rows = deepcopy(self.rows[2426:2526])
        self.assertEqual(len(rows), 100)
        self.assertEqual(sum(len(t['answer_schema']) for t in rows), 497)
        catalog.validate_previews(rows, 'practice_100')
        self.assertTrue(all(len(t['sources']) == 2 and t['catalog_metadata']['public_reference_package'] is None for t in rows))
        rows[0]['source_ids'][0] = rows[0]['sources'][0]['id'] = 'desk_private'
        with self.assertRaisesRegex(ValueError, 'Private schedule'):
            catalog.validate_previews(rows, 'practice_100')

    def test_finance_preview_boundaries(self):
        batches = [
            ('operations_100', 2526, 'ops', 58, {'close': 150, 'planning': 162, 'capital': 145, 'resilience': 140}),
            ('mandates_100', 2626, 'mnd', 64, {'credit': 135, 'deals': 138, 'claims': 141, 'valuation': 154}),
            ('assignments_100', 2726, 'asn', 50, {'capital': 158, 'people': 166, 'sourcing': 154, 'tax': 149}),
        ]
        for batch, start, prefix, documents, lanes in batches:
            with self.subTest(batch=batch):
                rows = self.rows[start:start + 100]
                catalog.validate_previews(rows, batch)
                for area, fields in lanes.items():
                    group = [r for r in rows if r['task_id'].startswith(f'{prefix}_{area}_')]
                    self.assertEqual(len(group), 25)
                    self.assertEqual(sum(len(r['answer_schema']) for r in group), fields)
                known = {(s['id'], s['url'], s['sha256']) for r in self.rows[:start] for s in r['sources'] if 'sha256' in s}
                reused = {(s['id'], s['url'], s['sha256']) for r in rows for s in r['sources']}
                self.assertEqual(len(reused), documents)
                self.assertTrue(reused <= known)
                self.assert_preview_rejections(rows, batch)

    def assert_preview_rejections(self, rows, batch):
        for mutate, message in [
            (lambda r: r['source_ids'].append('desk_private'), 'Private schedule'),
            (lambda r: r['answer_schema'][0].update(expected=1), 'Invalid preview schema'),
            (lambda r: r['sources'][0].update(pages=[3]), 'Invalid preview filing'),
            (lambda r: r['catalog_metadata'].update(public_reference_package='private'), 'Invalid preview status'),
            (lambda r: r.update(group_id='other'), 'Unknown primary filing'),
        ]:
            changed = deepcopy(rows)
            mutate(changed[0])
            with self.assertRaisesRegex(ValueError, message):
                catalog.validate_previews(changed, batch)

    def test_frontier_preview_boundaries(self):
        rows = self.rows[2826:]
        catalog.validate_previews(rows, 'frontier_174')
        self.assertTrue(all(t['catalog_metadata']['review_status']=='draft' for t in rows))
        mislabelled = deepcopy(rows)
        mislabelled[0]['catalog_metadata']['review_status'] = 'ai_reviewed_adjudication_pending'
        with self.assertRaisesRegex(ValueError, 'Invalid preview status'):
            catalog.validate_previews(mislabelled, 'frontier_174')
        self.assert_preview_rejections(rows, 'frontier_174')
        for area, count, fields in [('planning', 24, 143), ('treasury', 50, 318), ('assurance', 50, 321), ('transition', 50, 318)]:
            group = [r for r in rows if r['task_id'].startswith('fnt_' + area + '_')]
            self.assertEqual(len(group), count)
            self.assertEqual(sum(len(r['answer_schema']) for r in group), fields)
        known = {(s['id'], s['url'], s.get('sha256')) for r in self.rows[:2826] for s in r['sources']}
        used = {(s['id'], s['url'], s['sha256']) for r in rows for s in r['sources']}
        self.assertEqual(len(used), 55)
        self.assertTrue(used <= known)

    def test_frontier_publication_and_previous_catalog_digest(self):
        consolidation = json.loads(self.outputs['CONSOLIDATION.json'])
        update = consolidation['investigation_addition']
        self.assertEqual(update['batches'], {'frontier_174': 174})
        self.assertEqual(update['tasks'], 174)
        self.assertFalse(update['keys_included'] or update['schedules_included'])
        self.assertEqual(json.loads(self.outputs['MANIFEST.json'])['unscored_investigation_previews'], 674)
        previous = consolidation['previous_catalog']
        self.assertEqual(previous['tasks'], 2826)
        self.assertEqual(previous['release'], '2.6.0')
        rows = deepcopy(self.rows[:previous['tasks']])
        for row in rows:
            row['catalog_metadata']['collection_release'] = previous['release']
        self.assertEqual(hashlib.sha256(catalog.jsonl_bytes(rows)).hexdigest(), previous['sha256'])

    def test_generated_catalog_drift_rejected_even_with_updated_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.copy_build_inputs(root)
            rows = deepcopy(self.rows)
            rows[-1]['question'] += ' Altered prompt.'
            raw = catalog.jsonl_bytes(rows)
            (root/'datasets/catalog/tasks.jsonl').write_bytes(raw)
            manifest_path = root/'datasets/catalog/MANIFEST.json'
            manifest = json.loads(manifest_path.read_text())
            manifest['sha256'] = hashlib.sha256(raw).hexdigest()
            manifest_path.write_bytes(catalog.json_bytes(manifest))
            with self.assertRaisesRegex(ValueError, 'reproducible build'):
                catalog.verify(root)

    def test_frozen_baseline_input_drift_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root/catalog.BASELINE
            target.parent.mkdir(parents=True)
            target.write_bytes((ROOT/catalog.BASELINE).read_bytes() + b'\n')
            with self.assertRaisesRegex(ValueError, 'Frozen input differs'):
                catalog.build(root)

    def test_clean_input_copy_reproduces_without_git_or_installed_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.copy_build_inputs(root)
            self.assertFalse((root/'.git').exists())
            self.assertFalse((root/'benchmark/india_finance_bench').exists())
            self.assertEqual(catalog.build(root), self.outputs)

    def test_reference_membership_and_schema_drift_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.copy_build_inputs(root)
            path = root/'datasets/professional-31/evaluator/references.jsonl'
            original = path.read_bytes()
            records = catalog.records(original, 'task_id')
            path.write_bytes(catalog.jsonl_bytes(records[:-1]))
            with self.assertRaisesRegex(ValueError, 'Reference membership differs'):
                catalog.build(root)
            records = catalog.records(original, 'task_id')
            records[0]['checks'][0]['unit'] = 'USD million'
            path.write_bytes(catalog.jsonl_bytes(records))
            with self.assertRaisesRegex(ValueError, 'Reference/schema mismatch'):
                catalog.build(root)

    def test_numeric_unit_source_and_tool_profile_contracts(self):
        for mutate, message in [
            (lambda row: row['answer_schema'][0].update(unit=None), 'Missing numeric unit'),
            (lambda row: row['sources'][0].update(url='javascript:alert(1)'), 'Invalid source URL'),
            (lambda row: row['catalog_metadata'].update(model_selected_tools=False), 'Model tool-choice'),
            (lambda row: row['catalog_metadata'].update(execution_profile='core_raw_page_visual'), 'profile/modality'),
        ]:
            row = deepcopy(self.rows[2295])
            mutate(row)
            with self.assertRaisesRegex(ValueError, message):
                catalog.validate_rows([row], self.profiles)

    def test_duplicate_membership_and_json_boundary(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate/empty task'):
            catalog.validate_rows([self.rows[0], self.rows[0]], self.profiles)
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON key'):
            catalog.strict_json('{"task_id":"a","task_id":"b"}')
        with self.assertRaisesRegex(ValueError, 'Non-finite'):
            catalog.strict_json('{"n": NaN}')
        raw = catalog.jsonl_bytes([{'task_id':'one','text':'inside\u2028one record'}])
        self.assertEqual(len(catalog.records(raw, 'task_id')), 1)


if __name__ == '__main__':
    unittest.main()
