from dataflow import *
import tempfile
from PIL import ImageChops
def equal(p,q):
    with Image.open(p) as a,Image.open(q) as b:return a.size==b.size and ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox() is None
def directory(k):
    return case(k) if k in ALL else REPO/('spliced-001-030' if int(k)<=30 else 'pure-pdf-abc')/'cases'/k
def replay(k):
    d=directory(k);ppt=d/'cover.pptx';exe=str(Path.home()/'.dsh/bin/officecli')
    log=ROOT/'reports/replay'/f'{k}.json'
    current=sha(ppt)
    if log.exists() and read(log)['pptx_sha256']==current and read(log)['preview_sha256']==sha(d/'cover_preview.png') and read(log)['passed']:return
    with tempfile.TemporaryDirectory(prefix='resilience-replay-') as td:
        target=Path(td)/'preview.png'
        results=[]
        for args in [['validate',str(ppt)],['view',str(ppt),'screenshot','-o',str(target)]]:
            proc=subprocess.run([exe,*args],capture_output=True,text=True,timeout=110)
            results.append(dict(code=proc.returncode,output=(proc.stdout+proc.stderr).replace(str(d),'case').replace(td,'replay')))
        match=target.exists() and equal(target,d/'cover_preview.png')
        valid=all(x['code']==0 for x in results) and 'no errors' in results[0]['output'].lower()
        save(log,dict(pptx_sha256=current,preview_sha256=sha(d/'cover_preview.png'),rendered_sha256=sha(target) if target.exists() else None,matched_pixels=match,passed=valid and match,calls=results))
        if not valid or not match:raise ValueError(str(results)[:500]+' pixels '+str(match))
if __name__=='__main__':
    keys=sorted(set(common.M)|{f'{i:03}' for i in range(1,31)}) if '--prior' in sys.argv else ALL
    raise SystemExit(bool(batch(replay,keys,5)))

