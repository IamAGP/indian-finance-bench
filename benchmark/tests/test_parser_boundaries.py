"""Regression coverage independently derived from parser boundary failures."""
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
import json, os, sys, tempfile, unittest

from india_finance_bench import core
from india_finance_bench.core import BenchError,Dataset,read_jsonl,write_jsonl
from india_finance_bench.grading import Grader
from test_harness import fixture

class BoundaryReview(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        fx=fixture(self.root/'data');self.answer=fx['answer'];self.grader=Grader(Dataset.load(self.root/'data'))
    def tearDown(self):self.temp.cleanup()
    def put(self,content):
        p=self.root/'rows.jsonl';p.write_bytes(content.encode() if isinstance(content,str) else content);return p
    def test_unicode_keys_and_values_are_preserved(self):
        values=[{'k\u2028\u2029\u0085':'x\u2028\u2029\u0085\U0001f4b9\n\r\t\b\f'}, {'next':True}]
        path=self.put('');write_jsonl(path,values)
        self.assertEqual(read_jsonl(path),values)
        for cp in ('\u2028','\u2029','\u0085'):
            answer=deepcopy(self.answer);answer['answers']['basis']['value']+=cp
            out=self.grader.grade_file(self.put(json.dumps(answer,ensure_ascii=False)+'\n'),['fixture_growth'])
            self.assertTrue(out['valid_submission'],out['issues']);self.assertTrue(out['all_required_pass'])
    def test_non_json_record_delimiters_are_rejected_by_both_paths(self):
        for char in ('\v','\f','\x1c','\x1d','\x1e','\u0085','\u2028','\u2029'):
            with self.subTest(char=repr(char)):
                p=self.put(json.dumps(self.answer)+char+'{"a":1}\n')
                with self.assertRaises(BenchError):read_jsonl(p)
                out=self.grader.grade_file(p,['fixture_growth'])
                self.assertFalse(out['valid_submission']);self.assertEqual(out['submitted_task_count'],0)
                self.assertEqual([i['line'] for i in out['issues'] if 'line' in i],[1])
    def test_strict_invalid_records_remain_invalid(self):
        cases=['{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', '{"a":-Infinity}', '{"a":1e400}', '{"a":"raw\x00control"}', '{"a":"truncated}', '\ufeff{"a":1}', '{"a":1} garbage']
        prefix=json.dumps({'valid':'unicode\u2028inside'},ensure_ascii=False)+'\n'
        for case in cases:
            with self.subTest(case=repr(case)):
                p=self.put(prefix+case+'\n')
                with self.assertRaisesRegex(BenchError,':2: invalid JSON:'):read_jsonl(p)
                out=self.grader.grade_file(p,['fixture_growth'])
                self.assertIn(2,[i['line'] for i in out['issues'] if 'line' in i]);self.assertFalse(out['valid_submission'])
    def test_invalid_utf8_is_clean_read_error(self):
        p=self.put(b'{"a":"\xff"}\n')
        with self.assertRaisesRegex(BenchError,'cannot read'):read_jsonl(p)
        with self.assertRaisesRegex(BenchError,'cannot read'):self.grader.grade_file(p,['fixture_growth'])
    def test_error_numbers_follow_normalized_physical_lines(self):
        answer=deepcopy(self.answer);answer['answers']['basis']['value']+='\u2028\u2029\u0085'
        p=self.put(json.dumps(answer,ensure_ascii=False)+'\r\n\r\n{bad}\r\n')
        with self.assertRaisesRegex(BenchError,':3: invalid JSON:'):read_jsonl(p)
        out=self.grader.grade_file(p,['fixture_growth'])
        self.assertEqual([i['line'] for i in out['issues'] if 'line' in i],[3]);self.assertEqual(out['submitted_task_count'],1)
    def test_actual_record_byte_limit_is_preserved(self):
        # Valid multi-byte Unicode content must not evade or prematurely trip the byte limit.
        overhead=len(json.dumps({'text':''},ensure_ascii=False).encode());capacity=core.MAX_LINE_BYTES-overhead
        body='\u2028'*(capacity//3)+'x'*(capacity%3)
        exact=json.dumps({'text':body},ensure_ascii=False)
        self.assertEqual(len(exact.encode()),core.MAX_LINE_BYTES)
        self.assertEqual(read_jsonl(self.put(exact+'\n')),[{'text':body}])
        over=exact[:-2]+'x'+exact[-2:]
        self.assertEqual(len(over.encode()),core.MAX_LINE_BYTES+1)
        with self.assertRaisesRegex(BenchError,':2: line too large'):read_jsonl(self.put('{}\n'+over+'\n'))
        # The grading path must apply the same exact boundary to a real answer record.
        raw=json.dumps(self.answer,ensure_ascii=False,separators=(',',':'));delta=core.MAX_LINE_BYTES-len(raw.encode())
        answer=deepcopy(self.answer);answer['answers']['basis']['value']+='\u2028'*(delta//3)+' '*(delta%3)
        exact=json.dumps(answer,ensure_ascii=False,separators=(',',':'))
        self.assertEqual(len(exact.encode()),core.MAX_LINE_BYTES)
        out=self.grader.grade_file(self.put(exact+'\n'),['fixture_growth']);self.assertTrue(out['all_required_pass'])
        over=exact+' '
        out=self.grader.grade_file(self.put(over+'\n'),['fixture_growth'])
        self.assertFalse(out['valid_submission']);self.assertEqual(out['issues'][0]['line'],1);self.assertIn('too large',out['issues'][0]['error'])
    def test_file_limit_unchanged_without_large_allocation(self):
        p=self.put(' '*129)
        with patch.object(core,'MAX_FILE_BYTES',128):
            with self.assertRaisesRegex(BenchError,'file exceeds'):read_jsonl(p)
            with self.assertRaisesRegex(BenchError,'file exceeds'):self.grader.grade_file(p,['fixture_growth'])
    def test_universal_cr_and_blank_behavior_is_explicit(self):
        # Existing read_text policy normalizes bare CR too; patch intentionally retains it.
        self.assertEqual(read_jsonl(self.put('{"a":1}\r{"b":2}\r')),[{'a':1},{'b':2}])
        # Existing permissive blank handling is not strict JSONL conformance.
        self.assertEqual(read_jsonl(self.put('\u2028\n \t\n{"a":1}\n')),[{'a':1}])

if __name__=='__main__':unittest.main(verbosity=2)
