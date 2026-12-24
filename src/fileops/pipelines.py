"""Composable file-to-file processing pipelines."""
from __future__ import annotations
import tempfile, time
from dataclasses import dataclass,field
from pathlib import Path
from typing import Callable,Iterable

@dataclass
class PipelineStepResult:
    name:str
    duration_seconds:float
    output:str
@dataclass
class PipelineResult:
    source:str
    destination:str
    succeeded:bool
    steps:list[PipelineStepResult]=field(default_factory=list)
    error:str|None=None
PipelineFunction=Callable[[Path,Path],Path|str|None]

class ProcessingPipeline:
    """Run ordered custom transformations; intermediates are stored temporarily."""
    def __init__(self,steps:Iterable[PipelineFunction]=())->None: self.steps=list(steps)
    def add(self,step:PipelineFunction)->"ProcessingPipeline":
        if not callable(step): raise TypeError("Pipeline steps must be callable.")
        self.steps.append(step); return self
    def run(self,source:str|Path,destination:str|Path,*,overwrite:bool=False,
            raise_errors:bool=True)->PipelineResult:
        src,dest=Path(source),Path(destination); result=PipelineResult(str(src),str(dest),False)
        if not src.is_file(): raise FileNotFoundError(src)
        if dest.exists() and not overwrite: raise FileExistsError(dest)
        if not self.steps: raise ValueError("Pipeline has no steps.")
        dest.parent.mkdir(parents=True,exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(prefix="fileops-process-") as tmp:
                current=src
                for i,step in enumerate(self.steps):
                    final=i==len(self.steps)-1
                    output=dest if final else Path(tmp)/f"step-{i}{src.suffix}"
                    started=time.perf_counter(); returned=step(current,output)
                    if isinstance(returned,(str,Path)): output=Path(returned)
                    if not output.is_file(): raise RuntimeError(f"Step {i+1} did not produce an output file.")
                    result.steps.append(PipelineStepResult(getattr(step,"__name__",f"step_{i+1}"),
                        time.perf_counter()-started,str(output)))
                    current=output
            result.succeeded=True
        except Exception as exc:
            result.error=f"{type(exc).__name__}: {exc}"
            if raise_errors: raise
        return result
