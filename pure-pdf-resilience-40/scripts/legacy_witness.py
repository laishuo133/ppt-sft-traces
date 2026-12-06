"""Recover the original, image-bearing review call associated with legacy final speech."""
from dataflow import *
import io
import numpy as np
def records(path):
    shots=[];calls=[];model=''
    for line in path.open():
        r=json.loads(line);o=r.get('payload',{});t=o.get('type')
        if r['type']=='turn_context':model=o.get('model',model)
        if t in ('custom_tool_call','function_call'):
            calls.append((r['timestamp'],o.get('call_id'),str(o.get('input',o.get('arguments','')))))
        if t not in ('custom_tool_call_output','function_call_output') or not isinstance(o.get('output'),list):continue
        for b in o['output']:
            if b.get('type')!='input_image':continue
            raw=base64.b64decode(b['image_url'].split(',',1)[1])
            shots.append((r['timestamp'],o['call_id'],raw))
    return model,shots,calls
def collect():
    src=Path.home()/'.codex/sessions/2026/12/03';logs=[next(src.glob('*01a239fc-2d33-79f0-8eae-c7c70f801a00*')),next(src.glob('*01a23a13-46b8-7051-97d4-8e3ecf6c6daa*'))]
    rows=[json.loads(l) for l in (REPO/'dataset/train-pure-pdf.jsonl').open()][:30]
    media=[]
    for path in logs:
        model,shots,calls=records(path)
        for stamp,cid,raw in shots:
            im=Image.open(io.BytesIO(raw)).convert('RGB');w,h=im.size
            tiles=[]
            if w==1140 and h%344==0:
                for y in range(0,h,344):
                    for x in (0,570):tiles.append(im.crop((x,y+24,x+568,y+24+320)))
            if w==1560 and h%465==0:
                for y in range(0,h,465):
                    for x in (0,780):tiles.append(im.crop((x,y+26,x+778,y+26+438)))
            if abs(w/h-16/9)<.02:tiles.append(im)
            for i,tile in enumerate(tiles):
                media.append((stamp,cid,hashlib.sha256(raw).hexdigest(),i,np.asarray(tile.resize((120,68))).astype(float),model,calls,path.name))
    for i,row in enumerate(rows,1):
        k=f'{i:03}';p=REPO/'spliced-001-030/cases'/k/'cover_preview.png'
        tt=row['messages'][-1]['content'].split('[下载')[0].strip()
        expected=np.asarray(Image.open(p).convert('RGB').resize((120,68))).astype(float)
        hits=[]
        for viewed,cid,h,tile,a,model,calls,source in media:
            for wrote,aid,cmd in calls:
                if wrote<=viewed or tt[:16] not in cmd:continue
                hits.append((float(np.abs(a-expected).mean()),viewed,cid,h,tile,model,wrote,aid,source))
        assert hits,k
        err,viewed,cid,h,tile,model,wrote,aid,source=min(hits)
        out=dict(model=model,source_session=source,review_call=cid,review_time=viewed,review_image_sha256=h,tile=tile,mean_rgb_delta_0_255=err,case_preview_sha256=sha(p),assistant_call=aid,assistant_time=wrote,utterance=tt)
        if err>=7:print(k,err)
        save(ROOT/'reports/legacy-visual'/f'{k}.json',out)
if __name__=='__main__':collect()

