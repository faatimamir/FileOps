import json, zipfile
import pytest
from fileops.security import inspect_upload
from fileops.streaming import ProcessingCancelled, iter_csv, iter_jsonl, write_jsonl
from fileops.pipelines import ProcessingPipeline

def test_upload_size_limit(tmp_path):
    p=tmp_path/"data.txt"; p.write_text("too large")
    r=inspect_upload(p,max_size_bytes=2)
    assert not r["valid"] and any("size limit" in x for x in r["problems"])
def test_upload_extension_mismatch(tmp_path):
    p=tmp_path/"fake.pdf"; p.write_text("plain text")
    r=inspect_upload(p)
    assert not r["valid"] and r["checks"]["extension_match"] is False
def test_upload_zip_traversal(tmp_path):
    p=tmp_path/"archive.zip"
    with zipfile.ZipFile(p,"w") as z: z.writestr("../outside.txt","bad")
    r=inspect_upload(p)
    assert not r["valid"] and any("path traversal" in x for x in r["problems"])
def test_iter_csv_chunks(tmp_path):
    p=tmp_path/"rows.csv"; p.write_text("name,n\nAda,1\nLin,2\n")
    assert list(iter_csv(p,chunk_size=1))==[[{"name":"Ada","n":"1"}],[{"name":"Lin","n":"2"}]]
def test_jsonl_stream_roundtrip(tmp_path):
    p=tmp_path/"in.jsonl"; p.write_text('{"x":1}\n{"x":2}\n')
    rows=[x for chunk in iter_jsonl(p,chunk_size=2) for x in chunk]
    out=write_jsonl(rows,tmp_path/"out.jsonl")
    assert [json.loads(x) for x in out.read_text().splitlines()]==rows
def test_stream_cancel(tmp_path):
    p=tmp_path/"rows.csv"; p.write_text("x\n1\n")
    with pytest.raises(ProcessingCancelled): list(iter_csv(p,chunk_size=1,progress=lambda n:False))
def test_pipeline(tmp_path):
    src=tmp_path/"in.txt"; src.write_text("hello"); dest=tmp_path/"out.txt"
    def upper(a,b): b.write_text(a.read_text().upper()); return b
    result=ProcessingPipeline([upper]).run(src,dest)
    assert result.succeeded and dest.read_text()=="HELLO"
