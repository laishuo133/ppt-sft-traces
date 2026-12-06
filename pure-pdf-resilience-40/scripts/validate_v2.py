"""Validate the delivered JSONL, its artifacts and the tool/vision evidence, failing closed."""
from package_v2 import *
from evidence import check_public, protected
from replay import directory,equal
from validate import schemas,prohibited
import shlex,zipfile,ast
from html import unescape
from urllib.parse import urlsplit
from clean_queries import iterate
GATES=['forbidden_input','search_format','grounded_urls','observed_crop','supported_page','exclusive_text_runs_and_schema','image_alignment','picture_files','supervised_errors','patch_delta','officecli_replay','supervised_render_coverage','visual_evidence','query_hygiene','bounded_fallback_and_disjointness']
def holdouts():
    titles=['MobileNetV2: Inverted Residuals and Linear Bottlenecks','Neural Machine Translation of Rare Words with Subword Units','Feature Pyramid Networks for Object Detection','Mask R-CNN']
    base=Path.home()/'Documents/ChatGPT/gpu/qwen38-stage2/papers'
    out=[]
    for n,t in zip(['mobilenet','subword','fpn','maskrcnn'],titles):
        p=base/(n+'.pdf');txt=subprocess.check_output(['pdftotext','-f','1','-l','1','-layout',str(p),'-'],text=True)
        assert norm(t) in norm(txt)
        out.append(dict(file=p.name,title=t,sha256=sha(p)))
    return out
def disjoint():
    base=read(REPO/'real-001-030/papers.json')
    olds=[(p['id'],p['title'],p['sha256']) for p in base]+[(k,meta(k)['title'],meta(k)['pdf_sha256']) for k in common.M]
    h=holdouts();keys=[(x['file'],x['title'],x['sha256']) for x in h]+olds
    new=[(k,title(k),sha(case(k)/'paper.pdf')) for k in ALL]
    excluded=read(REPO/'pure-pdf-abc/reports/excluded-D.json')
    assert len(excluded)==227 and len(olds)==265 and len(h)==4 and len(new)==40 and set(ALL)<=set(excluded)
    assert len({k for k,_,_ in keys+new})==309
    assert len({norm(t) for _,t,_ in keys+new})==309
    assert len({sig for _,_,sig in keys+new})==309
    for k,t,sig in new:
        assert sig==meta(k)['pdf_sha256']==read(real(k)/'input.json')['sha256']
        assert read(real(k)/'input.json')['initial']==['paper.pdf']
    return dict(train_before=265,new=40,evaluation=h,normalized_title_overlap=0,pdf_sha256_overlap=0,
                selected=[dict(id=k,title=t,sha256=s) for k,t,s in new])
def aud(k,row,ref,legacy):
    issues={g:[] for g in GATES}
    def ck(x,g,msg):
        if not x:issues[g].append(msg)
    ms=row['messages'];d=directory(k);seen=set();hist=[];views=[];qs=[];priorq=None;images=row['images'];lastcmd=None;patch=[];renders=[];names=[];bounds={};source=read(real(k)/'page-render.json') if k in ALL else None
    ck(not re.search(r'source\.json|candidates\.jpg|reference\.png|/Users/|/home/lss/',json.dumps(row)),GATES[0],'material/path')
    ck(ms[0]==ref['messages'][0] and row['tools']==ref['tools'],GATES[5],'schema identity')
    for j,m in enumerate(ms):
        for c in m.get('tool_calls',[]):
            f=c['function'];n=f['name'];a=json.loads(f['arguments']);sup=m.get('loss',True)
            o=ms[j+1];s=o['content'];cmd=a.get('command','');names.append(n)
            ck(o['role']=='tool' and o.get('tool_call_id')==c['id'],GATES[5],c['id'])
            ck(n in schemas and schemas[n].is_valid(a),GATES[5],n)
            if n=='web_search':
                ck(s.startswith(PREFIX) and not prohibited.search(s) and all(re.match(r'^- \[.+\]\(https?://.+\) — .+',l) for l in s[len(PREFIX):].splitlines()) and len(s)>len(PREFIX),GATES[1],str(j))
                hist.append(s)
                for q in a['queries']:
                    ck(not re.search(r'https?://',q,re.I) and q!=priorq,GATES[13],q);qs.append(q);priorq=q
            if n=='web_fetch':
                ck(any(a['url'] in x for x in hist),GATES[2],a['url']);hist.append(s)
                if sup:ck(not re.search(r'^HTTP (?:4|5)\d\d|^.*(?:Read timed out|ConnectTimeout)',s[:200]),GATES[8],str(j))
            if n=='bash':
                for l in cmd.splitlines():
                    if re.search(r'\bcurl\s',l):
                        for arg in shlex.split(l):
                            if arg.startswith(('http://','https://')):ck(any(arg in x for x in hist),GATES[2],arg)
                if sup:ck(not re.search(r'(?m)^Traceback \(most recent call last\):|^curl: \(\d+\)|^bash: .*not found',s),GATES[8],str(j))
                if k in ALL:
                    if cmd==scan:bounds['scan']=j;bounds['scanout']=s
                    if 'pdftoppm' in cmd:ck('scan' in bounds and re.search(r'^p\.'+str(source['page'])+r' ',bounds['scanout'],re.M),GATES[4],str(j))
                    if '.crop(' in cmd:
                        b=read(real(k)/'geometry.json');ck(b['page'] in seen,GATES[3],str(j))
                        box=ast.literal_eval(re.search(r'\.crop\((\([0-9, ]+\))\)',cmd)[1])
                        with Image.open(d/b['page']) as im,Image.open(d/'assets/fig_main.png') as im2:
                            ck(list(box)==b['box'] and 0<=box[0]<box[2]<=im.width and 0<=box[1]<box[3]<=im.height and im.crop(box).tobytes()==im2.tobytes(),GATES[3],'source pixel replay')
            if n=='read_image':
                idx=len(views);ck(idx<len(images) and ms[j+2]['role']=='user' and ms[j+2]['content']=='Attached image(s) from tool result:<image>',GATES[6],str(j))
                p=REPO/images[idx];views.append(p);seen.add(a['file_path'])
                ck(not Path(images[idx]).is_absolute() and '..' not in Path(images[idx]).parts and p.is_file() and p.stat().st_size>0,GATES[6],images[idx])
                with Image.open(p) as im:im.verify()
            if n.startswith('mcp__'):
                resp=json.loads(s);ck(not sup or resp.get('ok') and not resp.get('commands_failed',0),GATES[8],n)
                if n.endswith('render_slide'):
                    lastcmd=a['commands'];renders.append(sup)
                else:
                    patch.append(sup)
                    for z in a['updates']:
                        prop=next(x['props'] for x in lastcmd if x['props'].get('name')==z['name'])
                        if 'text' in z['props']:prop.pop('runs',None)
                        if 'runs' in z['props']:prop.pop('text',None)
                        prop.update(z['props'])
                for x in lastcmd:
                    p=x['props'];ck(not {'text','runs'}<=p.keys(),GATES[5],p.get('name'))
                    if x.get('type')=='picture':
                        root=d/'officecli' if int(k)<=30 else d
                        ck((root/p['src']).is_file(),GATES[7],p['src'])
    ck(len(views)==len(images)==sum(m['content'].count('<image>') for m in ms),GATES[6],'count')
    ck(equal(views[-1],d/'cover_preview.png'),GATES[6],'final observation')
    ck('cover.pptx' in ms[-1]['content'],GATES[14],'delivery')
    if patch:ck(not equal(d/'draft_preview.png',d/'cover_preview.png') and sha(d/'draft_preview.png')!=sha(d/'cover_preview.png'),GATES[9],'identical revisions')
    rp=read(ROOT/'reports/replay'/f'{k}.json')
    ck(rp['passed'] and rp['matched_pixels'] and rp['pptx_sha256']==sha(d/'cover.pptx') and rp['preview_sha256']==sha(d/'cover_preview.png'),GATES[10],'independent validate/render')
    if k in ALL:
        e=real(k);loc=read(e/'crop-locator-vision.json');final=read(e/'final-vision.json')
        for v,p in [(loc,views[0]),(final,views[-1])]+([(read(e/'draft-vision.json'),views[-2])] if patch else []):
            ck(v['sha256']==sha(p) and v['response']['done'] and json.loads(v['response']['message']['content'])==v['result'],GATES[12],'multimodal receipt')
        ck(final['result'].get('pass') and final['result']['speech'] in ms[-1]['content'],GATES[12],'final speech')
        ck(read(e/'crop-curated.json')['speech'] in (loc['result'].get('speech'),loc['result'].get('answer')),GATES[12],'locator speech')
        if patch:
            utterance=read(e/'patch.json')['speech']
            ck(utterance in [read(e/'draft-vision.json')['result'].get(t) for t in ('speech','answer')],GATES[12],'revision speech')
            original=read(e/'render.json')['args']['commands']
            author=next(z['props'] for z in original if z['props'].get('name')=='authors')
            proposed=read(e/'patch.json')['args']['updates']
            ck(len(proposed)==1 and proposed[0]['name']=='authors' and set(proposed[0]['props'])=={'color'},GATES[9],'patch scope')
            old=sum(bytes.fromhex(author['color'].lstrip('#')));new=sum(bytes.fromhex(proposed[0]['props']['color'].lstrip('#')))
            direction=r'提亮|更亮|白色|调亮|亮色' if new>old else r'加深|调深|深灰|深色|黑色'
            ck(new!=old and re.search(direction,utterance),GATES[9],'revision direction')
        ck(read(d/'cover.commands.json')==lastcmd,GATES[5],'final commands')
        pics=[x['props'] for x in lastcmd if x.get('type')=='picture']
        ck(len(pics)==1 and pics[0]['src']=='assets/fig_main.png',GATES[14],'PDF figure only')
        for p in pics:
            with Image.open(d/p['src']) as im:
                xx,yy,w,h=[float(p[n][:-2]) for n in ('x','y','width','height')]
                ck(min(xx,yy)>=0 and xx+w<=960.01 and yy+h<=540.01 and abs(w/h/(im.width/im.height)-1)<.0001,GATES[7],'picture placement')
        with zipfile.ZipFile(d/'cover.pptx') as z:
            ck((d/'assets/fig_main.png').read_bytes() in [z.read(s) for s in z.namelist() if s.startswith('ppt/media/')],GATES[7],'embedded figure')
        after=[(i,m,m['tool_calls'][0]['function']['name']) for i,m in enumerate(ms) if m.get('tool_calls')]
        search=[i for i,m,n in after if n=='web_search']
        crop=next(i for i,m,n in after if n=='bash' and '.crop(' in json.loads(m['tool_calls'][0]['function']['arguments'])['command'])
        if k in PAPERS:
            ck(len(search)==1+(PAPERS.index(k)>=10) and max(search)<bounds['scan'] and ms[bounds['scan']]['content']==PAPER_STOPS[k] and ms[bounds['scan']]['loss'],GATES[14],'paper stop/order')
            for no in range(1,len(search)+1):
                a=read(e/f'paper-query-{no}.json')
                ck(norm(unescape(title(k))) not in norm(unescape(a['out'].split('Sources:\n',1)[1])),GATES[14],'exact title in results')
            if k in {'098','111','124','144'}:
                ex=read(e/'timeout.json');ck('timed out' in ex['exception'].lower() and not ex['event']['loss'] and any(m.get('tool_calls') and m['tool_calls'][0]['function']['name']=='web_fetch' and m['loss']==False for m in ms),GATES[14],'actual timeout')
        else:
            si=[i for i in search if i>crop]
            renderj=next(i for i,m,n in after if n.endswith('render_slide'))
            ck(1<=len(si)<=2 and all(i<renderj for i in si) and len(search)==len(si)+1 and ms[renderj]['loss'] and ms[renderj]['content']==LOGO_STOPS[k],GATES[14],'logo stop/order')
            ck(not any(re.search(r'\b(?:curl|wget)\s',str(m)) for m in ms),GATES[14],'unverified transfer')
        ck(renders==([False] if k in PATCH and k in PAPERS else [True]) and patch==([True] if k in PATCH else []),GATES[8],'loss mask')
    elif int(k)<=30:
        z=legacy[k];witness=read(ROOT/'reports/legacy-visual'/f'{k}.json')
        ck(z['reviewed_png_sha256']==sha(d/'cover_preview.png')==witness['case_preview_sha256'] and witness['assistant_time']>witness['review_time'] and witness['mean_rgb_delta_0_255']<7,GATES[12],'historical visual witness')
        for v in z['crop_evidence']:
            ck(v['view_turn']<v['crop_turn'] and sha(REPO/'spliced-001-030'/v['observation'])==v['observation_sha256'],GATES[3],'historical crop observation')
        sel=z.get('page_selection',{})
        if sel:ck(sel['pages_scanned'] and sel['scan_turn']<sel['first_page_render_turn'],GATES[4],'non-first page selection')
    else:
        e=REPO/'pure-pdf-abc/real'/k;g=read(e/'gate.json')
        ck(g['passed'] and not g['errors'],GATES[3],'inherited figure/crop gate')
        ck(g['passed'] and not g['errors'],GATES[4],'inherited selection gate')
        if (e/'vision.jsonl').exists():
            signed=[json.loads(x) for x in (e/'vision.jsonl').open()]
            ck(all(any(Path(v['observation']).name==p.name and v['viewer_result'] and v['assistant_call'] for v in signed) for p in views),GATES[12],'pilot raw vision receipts')
        else:
            for tag,p in [('final',views[-1])]+([('crop-review',views[0])] if g['group'] in ('B','C2') else [])+([('draft',views[-2])] if g['mode']!='single' else []):
                v=read(e/(tag+'-vision.json'));ck(v['sha256']==sha(p) and v['response']['done'],GATES[12],'archived '+tag)
    return dict(id=k,errors={g:e for g,e in issues.items() if e},render=renders,patch=patch,images=len(views),turns=sum(m['role']=='assistant' for m in ms),queries=len(qs),preview=str((d/'cover_preview.png').relative_to(REPO)))
def main():
    rows=[json.loads(x) for x in (REPO/'dataset/train-pure-pdf-v2.jsonl').open()]
    orig,a=clean_history();ids=[f'{i:03}' for i in range(1,31)]+sorted(common.M)+ALL
    assert len(rows)==len(ids)==len(set(ids))==305 and rows[:265]==orig
    legacy={z['id']:z for z in read(REPO/'spliced-001-030/dataset/validation.json')['examples']}
    for k in ALL:check_public(k)
    safety=protected()
    assert len([k for k in PAPERS if (real(k)/'timeout.json').exists()])==4 and len(OPEN)==8
    assert len(PATCH&set(PAPERS))==len(PATCH&set(LOGOS))==4
    papers=disjoint();save(ROOT/'reports/overlap.json',papers)
    checks=[aud(k,r,rows[0],legacy) for k,r in zip(ids,rows)]
    for chunk,data,file in [(checks[-40:],rows[-40:],ROOT/'validation.json'),(checks,rows,REPO/'dataset/validation-pure-pdf-v2.json')]:
        errors={g:sum(g in c['errors'] for c in chunk) for g in GATES}
        cov=sum(any(c['render']) for c in chunk)/len(chunk)
        if cov<.78:errors[GATES[11]]+=1
        st=stats(data)
        if st['site_percent']>35:errors[GATES[13]]+=1
        output=dict(passed=not any(errors.values()),gate_failures=errors,rows=len(chunk),images=sum(c['images'] for c in chunk),query_stats=st,
                    render_trajectory_coverage=cov,render_rows=sum(any(c['render']) for c in chunk),render_call_coverage=sum(sum(c['render']) for c in chunk)/sum(len(c['render']) for c in chunk),
                    resilience=dict(paper=20,logo=20,paper_one_search=10,paper_two_searches=10,open_prompts=8,fetch_timeouts=4,logo_one_search=sum(not (real(k)/'logo-query-2.json').exists() for k in LOGOS),logo_two_searches=sum((real(k)/'logo-query-2.json').exists() for k in LOGOS),paper_patches=len(PATCH&set(PAPERS)),logo_patches=len(PATCH&set(LOGOS))),
                    protected_sha256=safety,data_sha256=sha(REPO/'dataset/train-pure-pdf-v2.jsonl' if len(chunk)==305 else ROOT/'dataset/resilience-40.jsonl'),previous_query_stats=a['before'],overlap=papers,base_commit='337a254f',cases=chunk)
        save(file,output);print(file.name,output['passed'],errors,st,cov)
    assert not any(errors.values()),[(c['id'],c['errors']) for c in checks if c['errors']]
if __name__=='__main__':main()

