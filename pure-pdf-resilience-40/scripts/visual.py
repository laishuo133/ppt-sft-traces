from dataflow import *
import threading
from PIL import ImageOps
# First-pass figure boundaries inspected on contact sheets of the FULL rendered pages.
# Coordinates are measured on each contact sheet; convert through the actual thumbnail size.
SHEET_BOXES=dict(zip(ALL,[
 (158,151,285,204),(354,69,615,159),(688,151,949,225),(1018,150,1280,303),
 (163,612,289,675),(360,517,617,672),(713,663,925,710),(1041,516,1243,608),
 (27,146,282,254),(356,67,482,149),(699,66,933,157),(1148,67,1271,161),
 (33,511,276,562),(366,518,604,628),(714,517,924,562),(1022,565,1267,654),
 (63,70,251,147),(383,72,595,169),(713,70,925,130),None,
 (32,517,276,641),(361,518,608,629),(687,517,950,637),(1038,519,1250,603),
 (162,155,277,230),(353,66,616,168),(685,66,807,130),(1013,67,1277,152),
 (24,516,286,616),(360,517,610,656),(819,584,947,642),(1017,519,1274,609),
 (23,121,150,185),(487,68,614,170),(819,138,941,224),(1015,133,1274,265),
 (23,518,285,641),(355,517,617,617),(829,589,933,654),(1148,518,1277,586)]))
def observe(k,path,stage,prompt):
    p=case(k)/path;digest=sha(p);obs=case(k)/'observations'/(digest+'.png')
    obs.parent.mkdir(exist_ok=True)
    if not obs.exists():shutil.copyfile(p,obs)
    w,h=Image.open(p).size
    ev=event('read_image',dict(file_path=path),f'<path>./{path}</path>\n<type>image</type>\n<content>\nimage/png image, {w}x{h} px, {p.stat().st_size} bytes\n</content>',image=str(obs.relative_to(REPO)))
    log=real(k)/(stage+'-vision.json')
    if log.exists():
        prev=read(log)
        if prev['sha256']==digest and prev['prompt']==prompt:return ev,prev['result']
    req=dict(model='qwen3.5:35b-a3b-q4_K_M',messages=[dict(role='user',content=prompt,images=[base64.b64encode(p.read_bytes()).decode()])],format='json',think=False,stream=False,keep_alive='1h',options=dict(num_ctx=8192,num_predict=360,temperature=.15,seed=42))
    resp=requests.post('http://127.0.0.1:11434/api/chat',json=req,timeout=540);resp.raise_for_status();raw=resp.json();o=json.loads(raw['message']['content'])
    save(log,dict(model=req['model'],options=req['options'],prompt=prompt,image=ev['image'],sha256=digest,response=raw,result=o))
    return ev,o

def figure_box(k,p):
    im=Image.open(case(k)/p);wh=im.size;im.thumbnail((322,411))
    extra={'053':(0,(26,68,280,235)), '061':(1,(353,67,616,168)), '144':(2,(731,73,909,178))}
    i,box=extra.get(k,(ALL.index(k)%8,SHEET_BOXES[k]))
    offsets=[(i%4)*330,(i//4)*450+33]*2
    return [round((v-o)*s/t) for v,o,s,t in zip(box,offsets,wh*2,im.size*2)]

def visual(k):
    e=real(k)
    if (e/'crop.json').exists():return
    z=read(e/'page-render.json');p=z['path'];box=figure_box(k,p)
    prompt=f"请看这张完整的论文原页。我准备裁取 {z['caption'][:130]} 对应的插图。以原图像素计拟保留 {box}（左上右下）。请从图中辨认实际面板、标注和周围正文，输出 JSON，speech 是一句自然的第一人称中文，说明你打算沿哪些可见边缘取图，avoid 是需要避开的图外内容。"
    ev,o=observe(k,p,'page',prompt)
    save(e/'read-page.json',ev)
    cmd=f"""mkdir -p assets
python3 - <<'PY'
from PIL import Image
image=Image.open('{p}')
figure=image.crop({tuple(box)})
figure.save('assets/fig_main.png')
print('assets/fig_main.png', *figure.size)
PY"""
    save(e/'crop.json',shell(k,cmd,'按整页观察裁出原文插图',o.get('speech') or o['answer']))
    save(e/'geometry.json',dict(page=p,box=box))
if __name__=='__main__':
    raise SystemExit(bool(batch(visual,sys.argv[1:] or ALL,2)))

