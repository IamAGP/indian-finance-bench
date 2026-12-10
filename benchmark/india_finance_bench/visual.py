"""Local image-only export and task-scoped tools for visual financial research."""
import base64
import hashlib
import io
import shutil
import tempfile
from pathlib import Path

from .core import BenchError, Dataset, identifier, read_json, safe_path, sha256, write_json
from .grading import answer_errors
from .runtime import Calculator


def export_visual(dataset: Dataset, destination: Path, task_id=None):
    import pypdfium2 as pdfium

    tasks = [task for task in dataset.tasks.values()
             if task["track"] == "raw_page_visual" and (task_id is None or task["task_id"] == task_id)]
    if not tasks or dataset.public or not dataset.report.valid:
        raise BenchError("export requires validated private visual tasks")
    destination = destination.resolve()
    if destination.exists() or dataset.root.is_relative_to(destination):
        raise BenchError("choose a new export directory outside the dataset's ancestors")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".visual-", dir=destination.parent))
    try:
        sources = {}
        for doc in sorted({d for task in tasks for d in task["source_ids"]}):
            src = dataset.sources[doc]
            folder = staging / "images" / doc
            folder.mkdir(parents=True)
            hashes = []
            with pdfium.PdfDocument(safe_path(dataset.root, src["original_path"])) as pdf:
                if len(pdf) != src["page_count"]:
                    raise BenchError(f"original PDF page count mismatch for {doc}")
                for n in range(len(pdf)):
                    page = pdf[n]
                    bitmap = page.render(scale=2400/max(page.get_size()), draw_annots=True)
                    path = folder / f"{n+1}.png"
                    bitmap.to_pil().convert("RGB").save(path, compress_level=2)
                    bitmap.close()
                    page.close()
                    hashes.append(sha256(path))
            sources[doc] = {"title": src["title"], "issuer": src["issuer"], "page_count": len(hashes),
                            "original_sha256": src["sha256"], "page_sha256": hashes}
        for task in tasks:
            public = {k: task[k] for k in ("task_id", "question", "source_ids", "answer_schema")}
            write_json(staging / "tasks" / (task["task_id"] + ".json"), public)
        write_json(staging/"manifest.json", {"format": "ifb-page-images-v1", "sources": sources})
        staging.rename(destination)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return {"path": str(destination), "tasks": len(tasks), "documents": len(sources),
            "pages": sum(s["page_count"] for s in sources.values())}


TOOL_GUIDE = {
    "overview": "doc_id, start_page (1-based). Returns an image contact sheet of up to six consecutive pages, in original order.",
    "view_page": "doc_id, page (1-based). Returns the entire selected physical page as an image.",
    "calculate": "expression (string). Arithmetic with parentheses and + - * / % **. Exponents are integers from -12 to 12.",
    "finish": "answers (object). Supply each schema field with value, unit, citations. Each citation contains doc_id and physical page."
}


class VisualSession:
    """A trusted host holds this instance. Only briefing() and call() outputs reach the agent."""

    def __init__(self, root: Path, task_id: str):
        self.root = root.resolve()
        if not identifier(task_id):
            raise BenchError("invalid task ID")
        self.task = read_json(safe_path(self.root, f"tasks/{task_id}.json"))
        manifest = read_json(safe_path(self.root, "manifest.json"))
        if manifest.get("format") != "ifb-page-images-v1" or self.task["task_id"] != task_id:
            raise BenchError("invalid image export or task identity")
        ids = self.task["source_ids"]
        if not ids or not all(identifier(d) and d in manifest["sources"] for d in ids):
            raise BenchError("invalid task source scope")
        self.sources = {d: manifest["sources"][d] for d in ids}
        self.pages = {(d,n) for d,doc in self.sources.items() for n in range(1,doc["page_count"]+1)}
        self.calls = 0
        self.finished = False
        self.submission = None
        self.max_calls = 64

    def briefing(self):
        return {"task": self.task, "documents": {d: {k: s[k] for k in ("title","issuer","page_count")}
                for d,s in self.sources.items()}, "tools": TOOL_GUIDE, "max_calls": self.max_calls}

    def _page(self, doc, n):
        if not identifier(doc) or type(n) is not int or (doc,n) not in self.pages:
            raise BenchError("page outside task scope")
        data = safe_path(self.root, f"images/{doc}/{n}.png").read_bytes()
        if hashlib.sha256(data).hexdigest() != self.sources[doc]["page_sha256"][n-1]:
            raise BenchError("page image checksum mismatch")
        return data

    def _overview(self, doc, start):
        from PIL import Image, ImageDraw
        if not identifier(doc) or doc not in self.sources or type(start) is not int or (doc,start) not in self.pages:
            raise BenchError("start page outside task scope")
        numbers = range(start, min(start+6, self.sources[doc]["page_count"]+1))
        sheet = Image.new("RGB",(1080, ((len(numbers)+1)//2)*380),"#eeeeee")
        draw = ImageDraw.Draw(sheet)
        for i,n in enumerate(numbers):
            with Image.open(io.BytesIO(self._page(doc,n))) as image:
                image.thumbnail((524,344),Image.Resampling.LANCZOS)
                x,y=(i%2)*540,(i//2)*380
                sheet.paste(image,(x+(540-image.width)//2,y+25))
                draw.text((x+12,y+5),f"PDF page {n}",fill="black")
        buf=io.BytesIO()
        sheet.save(buf,format="PNG",compress_level=2)
        return buf.getvalue()

    def call(self, request):
        if self.finished or self.calls >= self.max_calls:
            return {"ok":False,"error":"session closed"}
        self.calls += 1
        try:
            if not isinstance(request,dict) or set(request)!={"tool","arguments"}:
                raise BenchError("expected tool and arguments")
            tool,args=request["tool"],request["arguments"]
            if not isinstance(args,dict) or not isinstance(tool,str) or tool not in TOOL_GUIDE:
                raise BenchError("unknown tool or invalid arguments")
            required={"view_page":{"doc_id","page"},"overview":{"doc_id","start_page"},
                      "calculate":{"expression"},"finish":{"answers"}}[tool]
            if set(args)!=required:
                raise BenchError(f"expected arguments {sorted(required)}")
            if tool in ("view_page","overview"):
                data=(self._page(args["doc_id"],args["page"]) if tool=="view_page"
                      else self._overview(args["doc_id"],args["start_page"]))
                return {"ok":True,"type":"image","mime_type":"image/png","data":base64.b64encode(data).decode("ascii")}
            if tool=="calculate":
                return {"ok":True,"result":Calculator().calculate(args["expression"])}
            answers=args["answers"]
            fields=self.task["answer_schema"]
            if not isinstance(answers,dict) or set(answers)!={f["field"] for f in fields}:
                raise BenchError("finish requires all requested fields")
            for schema in fields:
                errors=answer_errors(answers[schema["field"]],schema,self,self.task)
                if errors:
                    raise BenchError(f"{schema['field']}: {', '.join(errors)}")
            self.submission={"task_id":self.task["task_id"],"answers":answers}
            self.finished=True
            return {"ok":True,"submission":self.submission}
        except (OSError,BenchError) as exc:
            return {"ok":False,"error":str(exc)}
