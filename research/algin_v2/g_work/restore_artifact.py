"""Restore an Actions checkpoint artifact without executing archive contents."""
import argparse
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
import zipfile
from . import inputs

FILES = {'events.jsonl','decisions.jsonl','state.json','summary.json','checkpoint.json'}


def restore_artifact(artifact, output):
    if not re.fullmatch(r'[1-9][0-9]*', artifact):
        raise ValueError('artifact ID')
    if output.exists() and any(output.iterdir()):
        raise ValueError('restore destination is not empty')
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        archive = Path(temp)/'checkpoint.zip'
        with archive.open('wb') as target:
            subprocess.run(['gh','api',f'repos/{inputs.REPO}/actions/artifacts/{artifact}/zip'],
                           stdout=target,check=True)
        with zipfile.ZipFile(archive) as z:
            seen=set()
            for member in z.infolist():
                if member.is_dir():
                    continue
                parts=PurePosixPath(member.filename).parts
                if not (len(parts)==1 and parts[0] in {'run.json','progress.json','result.json'}
                        or len(parts)==2 and parts[0] in inputs.MONTHS and parts[1] in FILES):
                    raise ValueError('unexpected checkpoint member')
                if member.filename in seen:
                    raise ValueError('duplicate checkpoint member')
                seen.add(member.filename)
                path=output.joinpath(*parts)
                path.parent.mkdir(parents=True,exist_ok=True)
                with z.open(member) as source,path.open('xb') as target:
                    shutil.copyfileobj(source,target)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('artifact')
    p.add_argument('output',type=Path)
    a=p.parse_args()
    restore_artifact(a.artifact,a.output)
