"""Replay each final OfficeCLI command file in an empty directory and compare PNG pixels and slide objects."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from PIL import Image,ImageChops

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,os.environ.get('OFFICECLI_MCP_ROOT',str(Path.home()/'AI/pptsft')))
from officecli_ppt_mcp import server

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def semantic(p):
    ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
    with ZipFile(p) as z:
        if z.testzip():raise ValueError('Damaged PPTX')
        slide=ET.fromstring(z.read('ppt/slides/slide1.xml'))
        shapes=[]
        for shape in slide.find('.//p:spTree',ns):
            kind=shape.tag.split('}')[-1]
            if kind not in ('sp','pic','graphicFrame','grpSp','cxnSp'):continue
            tag=shape.find('.//p:cNvPr',ns)
            xy=shape.find('.//a:xfrm/a:off',ns);ext=shape.find('.//a:xfrm/a:ext',ns)
            shapes.append((kind,tag.get('name','') if tag is not None else '',[t.text for t in shape.findall('.//a:t',ns)],
                dict(xy.attrib) if xy is not None else {},dict(ext.attrib) if ext is not None else {}))
        media=sorted(hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist() if n.startswith('ppt/media/') and not n.endswith('/'))
        return shapes,media

def one(key):
    case=ROOT/'cases'/key;cmd_file=case/'cover.commands.json';commands=json.loads(cmd_file.read_text())
    with tempfile.TemporaryDirectory(prefix='officecli-final-'+key+'-') as t:
        work=Path(t)
        names=set()
        for c in commands:
            p=c.get('props',{})
            if c.get('type')!='picture' or 'src' not in p:continue
            name=Path(p['src'])
            if name.is_absolute() or '..' in name.parts:raise ValueError('Nonportable picture path '+str(name))
            names.add(name)
        for name in names:
            dst=work/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(case/name,dst)
        result=server.render_slide('cover.pptx',commands,str(work))
        if not result.get('ok'):raise ValueError(str(result)[:1000])
        a=case/'cover_preview.png';b=work/'cover_preview.png'
        with Image.open(a) as x,Image.open(b) as y:
            equal=x.size==y.size and ImageChops.difference(x.convert('RGBA'),y.convert('RGBA')).convert('RGB').getbbox() is None and ImageChops.difference(x.convert('RGBA').getchannel('A'),y.convert('RGBA').getchannel('A')).getbbox() is None
        sx,sy=semantic(case/'cover.pptx'),semantic(work/'cover.pptx')
        return dict(id=key,passed=bool(equal and sx==sy),command_sha256=sha(cmd_file),original_png_sha256=sha(a),replayed_png_sha256=sha(b),pixel_equal=equal,
                     slide_objects_and_media_equal=sx==sy,objects=len(sx[0]),images=len(sx[1]),picture_inputs=sorted(str(x) for x in names),commands_failed=result['commands_failed'])

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ids',nargs='*',type=int);ap.add_argument('--workers',type=int,default=3)
    ap.add_argument('--report',type=Path,default=ROOT/'reports/replay.json')
    a=ap.parse_args();ids=[f'{k:03d}' for k in a.ids or range(1,31)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as e:results=list(e.map(one,ids))
    report={'count':len(results),'passed':all(x['passed'] for x in results),'cases':results}
    a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print('replay',len(results),'passed',sum(x['passed'] for x in results));return 0 if report['passed'] else 1
if __name__=='__main__':sys.exit(main())
