from decisions import *
from clean_queries import clean as clean_history,stats
from PIL import ImageDraw
from collections import Counter

OPEN=['请根据 paper.pdf 做一页适合组会展示的英文封面，交付可编辑的 cover.pptx。',
      '下周读书会要讲 paper.pdf，帮我做一页英文开场，保存为 cover.pptx。',
      '用 paper.pdf 给报告做一张英文标题页，我需要可编辑的 cover.pptx。',
      '把 paper.pdf 做成英文单页封面吧，交付 cover.pptx。',
      '我想用一张幻灯片开启这篇论文的讨论，请读 paper.pdf，给我英文版 cover.pptx。',
      '给 paper.pdf 做一页适合投影的英文封面，文件名用 cover.pptx。',
      '请把 paper.pdf 变成读书会开场的一张英文幻灯片，给我 cover.pptx。',
      '麻烦用 paper.pdf 做份单页英文报告封面，最后交付可编辑的 cover.pptx。']
def user(k):
    if k in PAPERS:
        i=PAPERS.index(k)
        if i<8:return OPEN[i]
        first=['我要讲这篇文章。','请为下一场组会准备开场页。','我想在报告开始时先展示论文的做法。','麻烦准备一张投影用的英文标题页。'][i%4]
        return first+['以 paper.pdf 为准保留英文题名和署名，选一幅能说明研究内容的原文图，交付 cover.pptx。','请从 paper.pdf 做一页英文封面，把论文作者、机构和一张核心图排清楚，交付可编辑的 cover.pptx。','请读取 paper.pdf，用完整英文题名、作者与论文自己的插图组成一页，最后给我 cover.pptx。'][i%3]
    i=LOGOS.index(k)
    return ['请根据 paper.pdf 做一页英文组会封面，','我要讲 paper.pdf，请做一页英文开场，','把 paper.pdf 做成投影用的英文标题页，','读书会需要一页介绍 paper.pdf 的英文封面，'][i%4]+['保留核心图和署名。会议或机构标识能核实就放，找不到直接用文字，交付 cover.pptx。','希望有一张原文方法示意图，标识有可靠来源才排入，否则用机构和会议名称，交付可编辑的 cover.pptx。','请选能说明论文的原图，再找一下会议或机构标志。没有可信文件就写全称即可，请给我 cover.pptx。'][i%3]
def assemble(k,ref):
    e=real(k);events=[read(e/'header.json')]
    if k in PAPERS:
        events+=[read(e/'paper-query-1.json')]
        if (e/'paper-query-2.json').exists():events.append(read(e/'paper-query-2.json'))
        if (e/'timeout.json').exists():events.append(read(e/'timeout.json')['event'])
    else:events+=read(e/'paper-verified.json')
    scan_ev=read(e/'scan.json')
    if k in PAPERS:scan_ev['speech']=PAPER_STOPS[k]
    events.extend([scan_ev,read(e/'page-render.json')['event'],read(e/'read-page.json'),read(e/'crop-curated.json')])
    if k in LOGOS:
        events.append(read(e/'logo-query.json'))
        if (e/'logo-query-2.json').exists():events.append(read(e/'logo-query-2.json'))
    events.append(read(e/'render.json'))
    if k in PATCH:events.extend([read(e/'read-draft.json'),read(e/'patch.json')])
    events+=read(e/'final.json')
    ms=[ref['messages'][0],dict(role='user',content=user(k))];images=[];guide=[f'# {k} · {title(k)}',user(k)];trace=guide.copy()
    for i,z in enumerate(events,1):
        n=z['name'];s=z['speech'];a=z['args'];o=z['out'];cid=f'call_{i:02}_1'
        if n=='delivery':ms.append(dict(role='assistant',content=s,loss=True));trace.append(s);guide.append(s);continue
        ms.append(dict(role='assistant',content=s,loss=z['loss'],tool_calls=[dict(id=cid,type='function',function=dict(name=n,arguments=json.dumps(a,ensure_ascii=False,separators=(',',':'))))]))
        ms.append(dict(role='tool',tool_call_id=cid,content=o))
        trace.extend([f'## {i}. {n}',s,'```json\n'+json.dumps(a,ensure_ascii=False,indent=2)+'\n```','```text\n'+o+'\n```'])
        guide.extend([f'## {i}. {a.get("description") or n}',s or a.get('file_path') or a.get('url') or ' '.join(a.get('queries',[]))])
        if z.get('image'):
            images.append(z['image']);ms.append(dict(role='user',content='Attached image(s) from tool result:<image>'))
            pic='![观察图]('+str((REPO/z['image']).relative_to(case(k)))+')';guide.append(pic);trace.append(pic)
    for name,content in [('轨迹.md',trace),('逐步讲解.md',guide)]: (case(k)/name).write_text('\n\n'.join(v for v in content if v)+'\n')
    return dict(tools=ref['tools'],messages=ms,images=images)
def montage():
    for kind,f in [('crops','assets/fig_main.png'),('covers','cover_preview.png')]:
        for offset in (0,20):
            subset=ALL[offset:offset+20];canvas=Image.new('RGB',(4*496,5*310),'#EDF1F2');draw=ImageDraw.Draw(canvas)
            for i,k in enumerate(subset):
                x=i%4*496;y=i//4*310
                draw.text((x+12,y+7),f'{k}   {meta(k)["title"][:49]}',fill='#152C38',font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf',13))
                p=case(k)/f
                if not p.exists():continue
                im=Image.open(p).convert('RGB');im.thumbnail((472,270),Image.Resampling.LANCZOS);canvas.paste(im,(x+(496-im.width)//2,y+28+(270-im.height)//2))
            canvas.save(ROOT/'reports'/f'{kind}-{"paper" if offset==0 else "logo"}.jpg',quality=91,subsampling=0)
def write_rows(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp')
    with tmp.open('w') as out:
        for row in rows:out.write(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n')
    tmp.replace(p)
if __name__=='__main__':
    if '--sheets' in sys.argv:montage();sys.exit()
    legacy,audit=clean_history();rows=[assemble(k,legacy[0]) for k in ALL]
    save(ROOT/'reports/query-edits.json',audit)
    write_rows(ROOT/'dataset/resilience-40.jsonl',rows)
    write_rows(REPO/'dataset/train-pure-pdf-v2.jsonl',legacy+rows)
    montage()

