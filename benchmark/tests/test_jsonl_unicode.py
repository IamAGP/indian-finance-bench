"""Unicode content is not a JSONL record delimiter."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from test_harness import fixture
from india_finance_bench.core import BenchError, Dataset, read_jsonl, sha256, write_json, write_jsonl
from india_finance_bench.export import export_agent
from india_finance_bench.grading import Grader


class JsonlUnicodeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_unicode_separators_survive_writer_reader_roundtrip(self):
        values = [{'text':'first\u2028second\u2029third\u0085fourth'}, {'text':'next record'}]
        path = self.root/'rows.jsonl'
        write_jsonl(path, values)
        self.assertEqual(read_jsonl(path), values)

    def test_unicode_separator_cannot_split_two_json_records(self):
        path = self.root/'invalid.jsonl'
        path.write_text('{"a":1}\u2028{"b":2}\n', encoding='utf-8')
        with self.assertRaises(BenchError):
            read_jsonl(path)

    def test_crlf_records_and_escaped_linefeed_still_work(self):
        path = self.root/'crlf.jsonl'
        values = [{'text':'embedded\nlinefeed'}, {'n':2}]
        path.write_bytes(('\r\n'.join(json.dumps(x) for x in values)+'\r\n').encode())
        self.assertEqual(read_jsonl(path), values)

    def test_private_source_and_public_export_preserve_unicode(self):
        private = self.root/'private'
        fx = fixture(private)
        pages = read_jsonl(fx['page_path'])
        pages[0]['text'] += ' Legal paragraph\u2028continued\u2029end.'
        write_jsonl(fx['page_path'], pages)
        manifest = copy.deepcopy(fx['manifest'])
        manifest['sources'][0]['pages_sha256'] = sha256(fx['page_path'])
        write_json(private/'data/sources/manifest.json', manifest)
        data = Dataset.load(private)
        target = self.root/'agent'
        export_agent(data,target)
        exported = Dataset.load(target,public=True)
        self.assertEqual(exported.pages['report',1]['text'],pages[0]['text'])

    def test_grader_accepts_valid_unicode_inside_answer(self):
        fx = fixture(self.root/'private')
        data = Dataset.load(self.root/'private')
        answer = copy.deepcopy(fx['answer'])
        answer['answers']['basis']['value'] += '\u2028'
        path = self.root/'submission.jsonl'
        write_jsonl(path,[answer])
        graded = Grader(data).grade_file(path,['fixture_growth'])
        self.assertTrue(graded['valid_submission'],graded['issues'])
        self.assertTrue(graded['all_required_pass'])

    def test_grader_reports_real_record_number_after_unicode_content(self):
        fx = fixture(self.root/'private')
        data = Dataset.load(self.root/'private')
        answer = copy.deepcopy(fx['answer'])
        answer['answers']['basis']['value'] += '\u2028'
        path = self.root/'submission.jsonl'
        path.write_text(json.dumps(answer,ensure_ascii=False)+'\n{invalid}\n',encoding='utf-8')
        graded = Grader(data).grade_file(path,['fixture_growth'])
        self.assertEqual([x['line'] for x in graded['issues'] if 'line' in x],[2])
        self.assertEqual(graded['submitted_task_count'],1)


if __name__ == '__main__': unittest.main()
