"""Collect model-created cover files from the exact selected DSH working directory."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MEDIA = {'.png','.jpg','.jpeg','.gif','.webp','.svg','.avif','.tif','.tiff','.bmp','.emf','.wmf'}
EXTRA = {'assets','candidates','sources'}

def safe(path, base):
    resolved = path.resolve()
    return (resolved == base or base in resolved.parents) and not path.is_symlink()

def artifacts(work):
    files = []
    for path in sorted(work.rglob('*')):
        if (not path.is_file() or not safe(path,work) or any(s.startswith('.') for s in path.relative_to(work).parts)):
            continue
        rel = path.relative_to(work)
        if path.suffix.lower() in MEDIA | {'.pptx'} or path.name.endswith('.commands.json'):
            files.append(rel)
        elif (rel.parts[0] in EXTRA or len(rel.parts)==1) and path.suffix.lower() in {'.md','.tsv','.csv','.json','.txt'} and path.stat().st_size<500000:
            if not any(x in path.name.lower() for x in ('paper','page', 'raw','pdf','text','full')):
                files.append(rel)
    return files

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('id',type=int)
    ap.add_argument('--attempt')
    args=ap.parse_args()
    sid=f'{args.id:03d}'
    case=ROOT/'cases'/sid
    attempt=(case/'attempts'/args.attempt) if args.attempt else max((case/'attempts').glob('[0-9][0-9]'))
    record=json.loads((attempt/'run.json').read_text())
    if not record.get('finished'):
        raise SystemExit('Attempt still running')
    work=Path(record['working_directory']).resolve()
    files=artifacts(work)
    for rel in files:
        dst=case/rel
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(work/rel,dst)
    def name(suffix):
        candidates=[p for p in files if p.name.endswith(suffix)]
        if not candidates:
            return None
        return str(min(candidates,key=lambda p:(p.name!='cover'+suffix,len(p.parts),len(p.name),str(p))))
    deck=name('.pptx')
    picks={'pptx':deck,'preview':name('_preview.png'),'commands':name('.commands.json')}
    meta={'id':sid,'chosen_attempt':attempt.name,'working_directory':str(work),'paper_sha256':record['paper_sha256'],'session_id':record.get('session_id'),'artifacts':picks,'files':[str(x) for x in files]}
    path=case/'case.json'
    path.write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
    print(sid,picks,len(files))
if __name__=='__main__':
    main()
