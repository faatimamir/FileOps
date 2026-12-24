"""Memory-conscious CSV and JSONL readers and writers."""
from __future__ import annotations
import csv, json
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping

class ProcessingCancelled(RuntimeError):
    """Raised when a progress callback requests cancellation."""
ProgressCallback=Callable[[int],bool|None]
def _tick(callback: ProgressCallback|None,count:int)->None:
    if callback is not None and callback(count) is False:
        raise ProcessingCancelled(f"Processing cancelled after {count} records.")

def iter_csv(path:str|Path,*,encoding:str="utf-8",delimiter:str=",",chunk_size:int=1000,
             progress:ProgressCallback|None=None)->Iterator[list[dict[str,str]]]:
    """Yield CSV rows in bounded chunks."""
    if chunk_size<1: raise ValueError("chunk_size must be at least 1.")
    count=0
    with Path(path).open("r",encoding=encoding,newline="") as f:
        reader=csv.DictReader(f,delimiter=delimiter); chunk=[]
        for row in reader:
            chunk.append(dict(row)); count+=1
            if len(chunk)>=chunk_size: _tick(progress,count); yield chunk; chunk=[]
        if chunk: _tick(progress,count); yield chunk

def iter_jsonl(path:str|Path,*,encoding:str="utf-8",chunk_size:int=1000,
               progress:ProgressCallback|None=None)->Iterator[list[Any]]:
    """Yield parsed JSONL records in bounded chunks."""
    if chunk_size<1: raise ValueError("chunk_size must be at least 1.")
    count=0
    with Path(path).open("r",encoding=encoding) as f:
        chunk=[]
        for line_no,line in enumerate(f,1):
            if not line.strip(): continue
            try: chunk.append(json.loads(line))
            except json.JSONDecodeError as exc: raise ValueError(f"Invalid JSONL at line {line_no}: {exc.msg}") from exc
            count+=1
            if len(chunk)>=chunk_size: _tick(progress,count); yield chunk; chunk=[]
        if chunk: _tick(progress,count); yield chunk

def write_jsonl(records:Iterable[Any],destination:str|Path,*,encoding:str="utf-8",
                progress:ProgressCallback|None=None)->Path:
    """Write records incrementally as JSONL."""
    target=Path(destination); target.parent.mkdir(parents=True,exist_ok=True); count=0
    with target.open("w",encoding=encoding) as f:
        for record in records:
            f.write(json.dumps(record,ensure_ascii=False,default=str)+"\n"); count+=1; _tick(progress,count)
    return target

def write_csv(records:Iterable[Mapping[str,Any]],destination:str|Path,*,fieldnames:list[str]|None=None,
              encoding:str="utf-8",progress:ProgressCallback|None=None)->Path:
    """Write mapping records incrementally, inferring columns from the first row."""
    target=Path(destination); target.parent.mkdir(parents=True,exist_ok=True)
    iterator=iter(records); first=next(iterator,None)
    if first is None: target.write_text("",encoding=encoding); return target
    columns=fieldnames or list(first.keys()); count=0
    with target.open("w",encoding=encoding,newline="") as f:
        writer=csv.DictWriter(f,fieldnames=columns,extrasaction="ignore"); writer.writeheader()
        writer.writerow(dict(first)); count+=1; _tick(progress,count)
        for row in iterator:
            writer.writerow(dict(row)); count+=1; _tick(progress,count)
    return target
