"""A separate professional track over an explicitly exported public dataset.

Source loading is supervisor-only. No private dataset, grader, model SDK or
arbitrary filesystem/network operation is available through tool arguments.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from .catalog import SOURCE_ID, catalog, obj
from .model import citations, fields, label
from .numeric import WorkbenchError, name, source_id
from .runtime import Workbench, canonical, digest

PUBLIC_TASK_FIELDS = {"task_id", "family", "issuer", "question", "split", "track",
                      "source_ids", "answer_schema", "group_id"}
SOURCE_BRIEF_FIELDS = {"doc_id", "issuer", "title", "url", "period", "document_type",
                       "sha256", "pages_sha256", "page_count"}
SOURCE_CONTEXT_FIELDS = {"publication_date", "retrieved_at", "event_date", "extraction",
                         "extraction_policy", "discovery_url", "rights_status",
                         "redistribution_allowed", "terms_url", "rights_notes"}
FINAL_ARTIFACT = "final_submission"


@dataclass(frozen=True, slots=True, init=False)
class SourceBundle:
    """Owned, immutable copy of a validated public task and its assigned pages."""
    _task_json: str
    _sources_json: str
    pages: Mapping
    known_pages: frozenset
    sha256: str

    def __init__(self, task, sources, pages):
        task = json.loads(canonical(task))
        fields(task, PUBLIC_TASK_FIELDS)
        source_id(task['task_id'])
        if task['track'] != 'frozen_corpus':
            raise WorkbenchError('this adapter requires a text source export; visual tasks need a visual adapter')
        if not isinstance(task['source_ids'], list) or not task['source_ids'] or any(not isinstance(x, str) for x in task['source_ids']) or len(task['source_ids']) != len(set(task['source_ids'])):
            raise WorkbenchError('task source IDs must be a nonempty unique list')
        for doc_id in task['source_ids']:
            source_id(doc_id)
        label(task['question'], 100000)
        if not isinstance(task['answer_schema'], list) or not task['answer_schema']:
            raise WorkbenchError('answer_schema must be a nonempty list')
        seen = set()
        for schema in task['answer_schema']:
            fields(schema, {'field', 'kind', 'unit', 'description'})
            source_id(schema['field'])
            if schema['field'] in seen or not isinstance(schema['kind'], str) or schema['kind'] not in {'number', 'string', 'set'}:
                raise WorkbenchError('invalid or duplicate answer field')
            seen.add(schema['field'])
            # Core public schemas permit null units. This professional track
            # requires explicit numeric units, while categorical answers can
            # preserve the core's unitless string/set representation.
            if schema['unit'] is not None or schema['kind'] == 'number':
                label(schema['unit'], 80)
            label(schema['description'], 10000)
        object.__setattr__(self, '_task_json', canonical(task))
        if not isinstance(sources, Mapping) or not isinstance(pages, Mapping):
            raise WorkbenchError('source metadata and pages must be mappings')
        selected_sources = {}
        for doc_id in task['source_ids']:
            if doc_id not in sources:
                raise WorkbenchError('missing assigned source metadata')
            row = sources[doc_id]
            if not isinstance(row, dict) or not SOURCE_BRIEF_FIELDS <= row.keys():
                raise WorkbenchError('assigned source metadata is incomplete')
            brief = {k: row[k] for k in SOURCE_BRIEF_FIELDS | SOURCE_CONTEXT_FIELDS if k in row}
            brief = json.loads(canonical(brief))
            for key in ['issuer', 'title', 'url', 'period', 'document_type']:
                label(brief[key], 10000)
            if brief['doc_id'] != doc_id or type(brief['page_count']) is not int or not 1 <= brief['page_count'] <= 10000:
                raise WorkbenchError('invalid source page count or identity')
            for key in ['sha256', 'pages_sha256']:
                if not isinstance(brief[key], str) or not re.fullmatch('[0-9a-f]{64}', brief[key]):
                    raise WorkbenchError('source hash must be a SHA256 hex digest')
            selected_sources[doc_id] = brief
        object.__setattr__(self, '_sources_json', canonical(selected_sources))
        content = {}
        total_bytes = 0
        for doc_id in task['source_ids']:
            for page in range(1, selected_sources[doc_id]['page_count'] + 1):
                if (doc_id, page) not in pages:
                    raise WorkbenchError('missing assigned source page')
                text = pages[doc_id, page]
                if not isinstance(text, str):
                    raise WorkbenchError('page text must be a string')
                try:
                    count = len(text.encode('utf-8'))
                except UnicodeError as exc:
                    raise WorkbenchError('page text contains invalid Unicode') from exc
                if count > 2 * 1024 * 1024:
                    raise WorkbenchError('page text exceeds 2 MiB')
                total_bytes += count
                if total_bytes > 64 * 1024 * 1024:
                    raise WorkbenchError('assigned source text exceeds 64 MiB')
                content[doc_id, page] = text
        object.__setattr__(self, 'pages', MappingProxyType(content))
        object.__setattr__(self, 'known_pages', frozenset(content))
        object.__setattr__(self, 'sha256', digest(canonical({'task': task, 'sources': selected_sources,
            'page_text_sha256': [[d, p, digest(t)] for (d, p), t in sorted(content.items())]})))

    @classmethod
    def from_public_export(cls, root, task_id):
        """Supervisor import validates extracted-page hashes and containment via core.

        The original-PDF hash is declared public metadata; this text export
        does not contain or reverify original PDF bytes. The published benchmark
        core is an optional integration dependency. It reads only public
        manifest/tasks/pages in this mode; no grading import.
        """
        from india_finance_bench.core import Dataset
        data = Dataset.load(Path(root), public=True)
        if not data.public or data.gold or task_id not in data.tasks:
            raise WorkbenchError('requires a public export containing the selected task')
        return cls(data.tasks[task_id], data.sources,
                   {k: v['text'] for k, v in data.pages.items() if k[0] in data.tasks[task_id]['source_ids']})

    @property
    def task(self):
        return json.loads(self._task_json)

    def briefing(self):
        return {'task': self.task, 'sources': list(json.loads(self._sources_json).values()),
                'source_snapshot_sha256': self.sha256,
                'deliverables': 'Create a JSON or Markdown workpaper and a separate Markdown memo, then finish with their artifact IDs and the structured answers. Tools validate shape and source locations, not answer correctness.'}


class SourceWorkbench(Workbench):
    VERSION = 'professional-source-workbench/0.1.0-dev'

    def __init__(self, known_pages=(), *, limits=None, bundle):
        if not isinstance(bundle, SourceBundle):
            raise WorkbenchError('supervisor must provide a SourceBundle')
        if known_pages and frozenset(known_pages) != bundle.known_pages:
            raise WorkbenchError('source registry differs from pinned bundle')
        self.bundle = bundle
        super().__init__(bundle.known_pages, limits=limits)

    def context_identity(self):
        return {'source_snapshot_sha256': self.bundle.sha256,
                'adapter_implementation_sha256': digest(Path(__file__).read_text())}

    def call(self, request):
        response = super().call(request)
        if response['ok'] and isinstance(request, dict) and request.get('tool') == 'finish':
            self.closed = True
        return response

    def _dispatch(self, tool, args):
        if tool in {'write_artifact', 'export_table_csv'} and args.get('artifact_id') == FINAL_ARTIFACT:
            raise WorkbenchError('final_submission is reserved for successful finish')
        if tool == 'search_sources':
            fields(args, {'query'}, {'doc_ids', 'limit'})
            query = label(args['query'], 256)
            ids = args.get('doc_ids', self.bundle.task['source_ids'])
            limit = args.get('limit', 5)
            if not isinstance(ids, list) or not ids or any(not isinstance(x, str) for x in ids) or len(ids) != len(set(ids)) or not set(ids) <= set(self.bundle.task['source_ids']):
                raise WorkbenchError('doc_ids must be unique assigned source IDs')
            if type(limit) is not int or not 1 <= limit <= 10:
                raise WorkbenchError('search limit must be 1..10')
            tokens = sorted(set(re.findall(r'\w+', query.casefold())))
            if not tokens:
                raise WorkbenchError('query requires a word or number')
            hits = []
            for (doc, page), text in self.bundle.pages.items():
                if doc not in ids:
                    continue
                folded = text.casefold()
                if all(token in folded for token in tokens):
                    folded_index = min(folded.index(token) for token in tokens)
                    # casefold may expand a character (e.g. ß -> ss). Locate
                    # the hit in original text before choosing its snippet.
                    folded_offset, original_index = 0, len(text)
                    for index, character in enumerate(text):
                        folded_offset += len(character.casefold())
                        if folded_offset > folded_index:
                            original_index = index
                            break
                    start = max(0, original_index - 100)
                    hits.append({'doc_id': doc, 'page': page, 'score': sum(folded.count(t) for t in tokens),
                                 'snippet': text[start:start + 900]})
            hits.sort(key=lambda x: (-x['score'], x['doc_id'], x['page']))
            return {'query': query, 'total_hits': len(hits), 'hits': hits[:limit],
                    'method': 'case-insensitive AND substring search; occurrence-count ranking'}
        if tool == 'read_document':
            fields(args, {'doc_id', 'page'}, {'offset', 'max_chars'})
            doc = source_id(args['doc_id'])
            page, offset, count = args['page'], args.get('offset', 0), args.get('max_chars', 6000)
            if type(page) is not int or (doc, page) not in self.bundle.pages:
                raise WorkbenchError('source page outside assigned evidence')
            text = self.bundle.pages[doc, page]
            if type(offset) is not int or not 0 <= offset <= len(text) or type(count) is not int or not 1 <= count <= 12000:
                raise WorkbenchError('invalid source offset or max_chars')
            part = text[offset:offset + count].encode('utf-8')[:12000].decode('utf-8', errors='ignore')
            end = offset + len(part)
            return {'doc_id': doc, 'page': page, 'text': part, 'offset': offset,
                    'next_offset': end if end < len(text) else None, 'full_text_chars': len(text),
                    'page_numbering': '1-based physical PDF page'}
        if tool == 'finish':
            fields(args, {'answers', 'workpaper_id', 'memo_id'})
            for key in ['workpaper_id', 'memo_id']:
                name(args[key])
                if args[key] not in self.artifacts or args[key] == FINAL_ARTIFACT:
                    raise WorkbenchError('deliverable must reference an existing user artifact')
            if args['workpaper_id'] == args['memo_id']:
                raise WorkbenchError('workpaper and memo must be separate artifacts')
            if self.artifacts[args['memo_id']]['media_type'] != 'text/markdown' or self.artifacts[args['workpaper_id']]['media_type'] not in {'application/json', 'text/markdown'}:
                raise WorkbenchError('workpaper must be JSON/Markdown; memo must be Markdown')
            for key in ['workpaper_id', 'memo_id']:
                item = self.artifacts[args[key]]
                if item['media_type'] == 'text/markdown' and not item['content'].strip():
                    raise WorkbenchError('Markdown deliverables must contain non-whitespace text')
            answers = args['answers']
            schemas = {x['field']: x for x in self.bundle.task['answer_schema']}
            fields(answers, schemas)
            for field, answer in answers.items():
                fields(answer, {'value', 'unit', 'citations'})
                schema, value = schemas[field], answer['value']
                if answer['unit'] != schema['unit']:
                    raise WorkbenchError('answer unit differs from task schema')
                kind = schema['kind']
                if kind == 'number':
                    if type(value) not in {int, float}:
                        raise WorkbenchError('numeric answer must be a finite JSON number')
                    try:
                        finite = math.isfinite(value)
                    except OverflowError:
                        finite = False
                    if not finite:
                        raise WorkbenchError('numeric answer must be finite')
                elif kind == 'string':
                    label(value, 10000)
                elif not isinstance(value, list) or any(not isinstance(v, str) for v in value) or len(value) != len(set(value)):
                    raise WorkbenchError('set answer must contain unique strings')
                citations(answer['citations'], self.known_pages)
                if not answer['citations']:
                    raise WorkbenchError('each answer requires a source citation')
            core = {'task_id': self.bundle.task['task_id'], 'answers': answers}
            receipt = {'submission': core, 'source_snapshot_sha256': self.bundle.sha256,
                       'deliverables': {key: {'artifact_id': args[key], 'sha256': self.artifacts[args[key]]['sha256']}
                                        for key in ['workpaper_id', 'memo_id']},
                       'grading_status': 'not_graded; schema and citation locations only'}
            artifact = self._artifact(FINAL_ARTIFACT, 'application/json', canonical(receipt))
            return {'accepted': True, 'submission_artifact': artifact,
                    'meaning': 'Deliverables accepted for later evaluation; correctness is not checked.'}
        return super()._dispatch(tool, args)

    def snapshot(self):
        return {**super().snapshot(), 'source_context': self.context_identity(),
                'briefing': self.bundle.briefing()}


def source_catalog():
    return catalog() + [
        {'name': 'search_sources', 'description': 'Search assigned frozen source pages. You choose the query and documents; this is lexical search, not a hidden LLM.',
         'input_schema': obj({'query': {'type': 'string', 'minLength': 1, 'maxLength': 256},
                              'doc_ids': {'type': 'array', 'items': SOURCE_ID, 'minItems': 1, 'uniqueItems': True},
                              'limit': {'type': 'integer', 'minimum': 1, 'maximum': 10}}, ['query'])},
        {'name': 'read_document', 'description': 'Read an assigned physical source page with character pagination. PDF images are not supplied by this text adapter.',
         'input_schema': obj({'doc_id': SOURCE_ID, 'page': {'type': 'integer', 'minimum': 1},
                              'offset': {'type': 'integer', 'minimum': 0},
                              'max_chars': {'type': 'integer', 'minimum': 1, 'maximum': 12000}}, ['doc_id', 'page'])},
        {'name': 'finish', 'description': 'Submit structured answers and two existing artifacts (JSON/Markdown workpaper and separate Markdown memo). This closes the session on successful validation. No answer key or semantic judge is consulted.',
         'input_schema': obj({'answers': {'type': 'object', 'description': 'Exactly the task answer fields; each contains value, unit, citations. Numeric values are JSON numbers.'},
                              'workpaper_id': {'type': 'string'}, 'memo_id': {'type': 'string'}})},
    ]
