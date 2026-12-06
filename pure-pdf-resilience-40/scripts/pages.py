from dataflow import *
import fitz
import numpy as np
from PIL import ImageDraw
from html import unescape
FAULT={'098','111','124','144'}
def fresh_fault(k):
    # Separate preselection probes from a clean PDF-only run.
    e=real(k)
    if (e/'timeout.json').exists():return
    assert sorted(x.name for x in case(k).iterdir())==['paper.pdf']
    t=paper_title(k);bing(k,'paper-query-1',t+' official paper')
    q={'098':'skeletal motion retargeting','111':'trilinear interpolation implicit surfaces'}.get(k,' '.join(t.replace(':',' ').split()[:7]))
    r=requests.get('https://api.crossref.org/works',params={'query.bibliographic':q,'rows':4,'select':'title,URL,publisher'},timeout=35);r.raise_for_status()
    (e/'paper-query-2-crossref.json').write_bytes(r.content)
    hits=[(v['title'][0],v['URL'],v.get('publisher','')) for v in r.json()['message']['items'] if v.get('title')]
    save(e/'paper-query-2.json',event('web_search',{'queries':[q]},sources(hits)))
    # Fixed latency budget for these four labelled network fault scenarios.
    assert all(norm(unescape(v[0]))!=norm(t) for v in hits), 'exact publication found'
    u=hits[0][1];start=time.monotonic()
    try:
        resp=requests.get(u,timeout=(0.30,0.30),stream=True);resp.raise_for_status()
        raise ValueError(f'fetch was successful ({resp.status_code}); cannot count as a failure')
    except (requests.Timeout, requests.HTTPError) as ex:
        if isinstance(ex,requests.HTTPError) and ex.response.status_code!=404:raise
        msg=str(ex)
    save(e/'timeout.json',dict(url=u,budget_seconds=.3,elapsed=time.monotonic()-start,exception=msg,event=event('web_fetch',dict(url=u),msg,'',False)))

def pages(k):
    e=real(k)
    if (e/'page-render.json').exists():return
    if k in FAULT:fresh_fault(k)
    if k in LOGOS:assert (e/'paper-verified.json').exists()
    else:assert (e/'paper-query-1.json').exists() and (PAPERS.index(k)<10 or (e/'paper-query-2.json').exists())
    ev=shell(k,scan,'扫描各页 Figure / Fig. 图注，选择原文主图')
    save(e/'scan.json',ev)
    caps=re.findall(r'^p\.(\d+) ((?:Figure|Fig\.)\s*\d+\s*[:.].*)',ev['out'],re.M|re.I)
    if not caps:raise ValueError('no numbered caption')
    def score(c):
        n,t=c;key=t.lower()
        return (sum(s in key for s in ('overview','architecture','pipeline','framework','illustration','schematic','workflow','overview of','our approach'))*3+int(bool(re.search(r'(?:figure|fig\.)\s*1[:.]',key)))*2-(int(n)>7)*10)
    selection=[c for c in caps if re.match(r'Figure 2[.:]',c[1],re.I)] if k in {'053','061'} else []
    n,cap=selection[0] if selection else max(caps,key=score);n=int(n);p=f'pages/p{n}.png'
    cmd=f"""mkdir -p pages
pdftoppm -r 144 -f {n} -l {n} -singlefile -png paper.pdf pages/p{n}
python3 -c "from PIL import Image; print('{p}', Image.open('{p}').size)" """
    save(e/'page-render.json',dict(page=n,path=p,caption=cap,event=shell(k,cmd,f'将图注所在的第 {n} 页完整渲染为 PNG')))
def sheet(ids,dest,page=True):
    canvas=Image.new('RGB',(4*330,((len(ids)+3)//4)*450),'#e4e9ec');draw=ImageDraw.Draw(canvas)
    for i,k in enumerate(ids):
        e=real(k)
        if not (e/'page-render.json').exists():continue
        z=read(e/'page-render.json')
        im=Image.open(case(k)/z['path']).convert('RGB');im.thumbnail((322,411))
        x=i%4*330;y=i//4*450;canvas.paste(im,(x,y+33));draw.text((x+4,y+3),k+' p'+str(z['page'])+' '+z['caption'][:34],fill='black')
    canvas.save(dest)
if __name__=='__main__':
    errors=batch(pages,ALL,6)
    for i in range(0,len(ALL),8):sheet(ALL[i:i+8],'/tmp/res40-pages-'+str(i)+'.jpg')
    raise SystemExit(bool(errors))

