from visual import *
from PIL import ImageFont
import copy
from urllib.parse import urlsplit
sys.path.insert(0,str(REPO.parent/'pptsft'))
from officecli_ppt_mcp import server
CRED={k:(a,b) for k,a,b in (l.split('\t') for l in (ROOT/'scripts/credits.tsv').read_text().splitlines() if l)}
PATCH=set(PAPERS[::5]+LOGOS[2::5])
def venue(k):
    m=meta(k);v=m['venue'];y=str(m['year'])
    if k in LOGOS:return f'{v} {y}'
    text=read(real(k)/'header.json')['out']
    hit=re.search(re.escape(v)+r'\s+'+y,text,re.I)
    if hit:return v+' '+y
    if re.search(r'\b'+v+r'\b',text,re.I) or v=='ICML' and 'International Conference on Machine Learning' in ' '.join(text.split()):return v
    return ''
def title(k):return paper_title(k)
def logo(k):
    assert (real(k)/'crop.json').exists()
    group=CRED[k][1].split(' · ')[0];i=LOGOS.index(k)
    q=[f'{group} official visual identity wordmark download',
       f'{group} research presentation logo brand guidelines',
       f'{group} official logo vector media resources',
       f'{group} official institutional wordmark press kit'][i%4]
    if k=='066':q='CVPR 2023 official conference identity files for presentation slides'
    z=bing(k,'logo-query',q)
    if k in {'034','035','067','068'}:
        bing(k,'logo-query-2',f"CVPR {meta(k)['year']} conference identity files for presentation slides")
    return z
def wrap(text,width,size,bold):
    font=ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial'+(' Bold' if bold else '')+'.ttf',size=round(size*4))
    lines=[];line=''
    for word in text.split():
        new=(line+' '+word).strip()
        if line and font.getlength(new)/4>width:lines.append(line);line=word
        else:line=new
    if line:lines.append(line)
    return '\n'.join(lines)
def fit(p,txt,size,x,y,w,h):
    def within(s):
        text=wrap(txt,w*.90,s,p.get('bold')=='true')
        return text,(text.count('\n')+1)*s*1.22<=h
    while size>10:
        line,ok=within(size)
        if ok:break
        size-=1
    line,_=within(size);p.update(text=line,size=f'{size}pt',x=f'{x}pt',y=f'{y}pt',width=f'{w}pt',height=f'{h}pt')
def commands(k,draft):
    fig='assets/fig_main.png';im=Image.open(case(k)/fig);ratio=im.width/im.height
    # Wide figures retain the full canvas width. More compact ones share a two-column grid.
    split=ratio<2.04
    style='205' if split else '170'
    cmds=read(REPO/f'pure-pdf-abc/cases/{style}/cover.commands.json')
    props={z['props'].get('name'):z['props'] for z in cmds}
    a,aff=CRED[k];v=venue(k)
    if split:
        fit(props['title'],title(k),37,42,88,450,245)
        fit(props['authors'],a,18,42,350,454,80)
        fit(props['affiliations'],aff,14,42,443,450,70)
        props['figure_panel'].update(x='520pt',width='440pt',fill='#F2F5F5')
        frame=(530,22,420,496)
    else:
        fit(props['title'],title(k),25 if len(title(k))>115 else 29,42,31,877,76)
        fit(props['authors'],a,16,42,109,876,40)
        fit(props['affiliations'],aff,13,42,151,876,31)
        frame=(33,198,894,329)
    if v:props['venue']['text']=v
    else:cmds=[z for z in cmds if z['props'].get('name')!='venue']
    pic=next(z['props'] for z in cmds if z.get('type')=='picture')
    x,y,w,h=frame;scale=min(w/im.width,h/im.height);pw,ph=im.width*scale,im.height*scale
    pic.update(name='paper_figure',src=fig,x=f'{x+(w-pw)/2:.4f}pt',y=f'{y+(h-ph)/2:.4f}pt',width=f'{pw:.4f}pt',height=f'{ph:.4f}pt')
    if not split and ALL.index(k)%3==0:
        cmds[1]['props']['background']='#192D40';props['title']['color']='#FFFFFF';props['authors']['color']='#EEF5F8';props['affiliations']['color']='#C9D7DA';props['venue']['color']='#ABE0DF';props['top_rule']['fill']='#7FBFCA'
    if split and ALL.index(k)%3==1:
        cmds[1]['props']['background']='#FFFFFF';props['title']['color']='#192D40';props['authors']['color']='#344F61';props['affiliations']['color']='#49616F';props['venue']['color']='#174A75'
    author=props['authors'];finalcolor=author['color']
    if draft:
        dark=cmds[1]['props']['background']=='#192D40'
        if k in LOGOS:author['color']='#869BA8' if dark else '#697B85'
        else:author['color']='#42505E' if dark else '#C4CDD0'
    return cmds,[dict(name='authors',props={'color':finalcolor})]
def office(k,method,args,words,loss):
    r=getattr(server,method)(workspace_dir=str(case(k)),**args)
    assert r.get('ok') and not r.get('commands_failed'),str(r)[:1500]
    return event('mcp__officecli_ppt__'+method,args,json.dumps(r,ensure_ascii=False).replace(str(case(k))+'/','./'),words,loss)
def render(k):
    e=real(k)
    if (e/'render.json').exists():return
    assert (e/'crop.json').exists()
    if k in LOGOS and not (e/'logo-review.json').exists():raise ValueError('logo search needs review')
    cmds,updates=commands(k,k in PATCH)
    if k in LOGOS:s=read(e/'logo-review.json')['stop']
    else:
        loc='放在整行文字下方' if any(z['props'].get('name')=='figure_band' for z in cmds) else '留在右栏'
        s=f'我把原文图{loc}，给英文题名和署名单独留出空间。'
    ev=office(k,'render_slide',dict(output_path='cover.pptx',commands=cmds),s,k in LOGOS or k not in PATCH)
    save(e/'render.json',ev)
    if k in PATCH:shutil.copyfile(case(k)/'cover_preview.png',case(k)/'draft_preview.png')
def review(k):
    e=real(k)
    if (e/'final.json').exists():return
    render(k)
    if k in PATCH and not (e/'patch.json').exists():
        prompt='请看实际预览中作者这一行的字色与背景。说明你看到的可读性问题和应做的一项色彩修改。JSON 的 speech 字段为第一人称中文，不谈其他排版计划。'
        if k in LOGOS:
            cmd,change=commands(k,True)
            bg=cmd[1]['props']['background']
            author=next(z['props'] for z in cmd if z['props'].get('name')=='authors')
            target=change[0]['props']['color']
            action='提亮' if bg=='#192D40' else '加深'
            prompt=f'请看这张真实的初稿，定位作者署名。当前作者字色是 {author["color"]}，其背景是 {bg}；具体改动是把作者字色{action}至 {target}。请用第一人称中文说明在画面上看到什么、自己要如何{action}字色。作者目前可读，措辞应与实际差异相称。只输出 JSON，speech 一句话，以“我”开头。'
        ev,o=observe(k,'cover_preview.png','draft',prompt)
        save(e/'read-draft.json',ev)
        _,updates=commands(k,True)
        save(e/'patch.json',office(k,'patch_commands',dict(output_path='cover.pptx',updates=updates),o.get('speech') or o['answer'],True))
    prompt='请实际检查这张论文封面的英文题名、作者、机构和原图边界。若出现文字盖住其他元素、图被截断、图外残余正文明显或署名不可读，返回 JSON {"pass":false,"speech":"具体问题"}。否则返回 {"pass":true,"speech":"用一句自然的中文第一人称说明你看到且验收的具体内容，如图中某种结构或文字排布"}。'
    ev,o=observe(k,'cover_preview.png','final',prompt)
    if not o.get('pass'):raise ValueError(str(o))
    save(e/'final.json',[ev,event('delivery',{},'',o['speech'].strip()+' [下载可编辑封面](cover.pptx)')])
if __name__=='__main__':
    fn={'logo':logo,'render':render,'review':review}[sys.argv[1]]
    raise SystemExit(bool(batch(fn,sys.argv[2:] or ALL,2 if fn==review else 5)))

