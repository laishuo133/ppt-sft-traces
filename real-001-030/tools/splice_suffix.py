"""Replay each archived cover design using only images evidenced before the real DSH session's first render.

Run with the Python environment configured for the OfficeCLI MCP server. The optional case-level
visual_corrections.json contains reviewer-requested property updates keyed by the unique shape name.
"""
import argparse
from collections import Counter
import copy
import difflib
import hashlib
import functools
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata
from PIL import Image

AI = Path.home() / 'AI'
ROOT = Path(os.environ.get('PPT_TRACES_REPO', str(AI / 'ppt-sft-traces')))
BLUEPRINTS = AI / 'pptsft/sft_blueprints_192/samples'
SERVER = AI / 'pptsft/officecli_ppt_mcp'
sys.path.insert(0, str(SERVER))
import server
server._text_width = functools.lru_cache(maxsize=32768)(server._text_width)

RENDER = 'mcp__officecli_ppt__render_slide'
PATCH = 'mcp__officecli_ppt__patch_commands'
# Identity labels transcribed from the archived artwork. No reference image is copied.
LOGO_SLOTS = {
 1:['Virginia Tech|VT','', 'Carnegie Mellon|CMU'],2:['UMass|Massachusetts Amherst','Texas at Austin|UT Austin'],5:[''],
 8:['KU Leuven','DTAI','Leuven AI','WASP','Orebro',''],9:['Microsoft','MCDS'],11:['Karlsruhe|KIT'],12:['Carnegie Mellon|CMU'],
 13:['vLAR','Hong Kong Polytechnic|PolyU'],14:['Max Planck|MPI IS','Tubingen AI Center'],16:['Tilburg','Radboud','JADS|Jheronimus'],
 17:['Microsoft'],18:['Peking University|PKU'],19:['Inria'],21:['',''],22:['Stony Brook'],23:['Caltech|California Institute of Technology'],
 24:['Adelaide','VinAI','MBZUAI|Mohamed bin Zayed','PTIT|Posts and Telecommunications'],25:['Oxford','Microsoft'],
 26:['UCR|UC Riverside|California Riverside'],27:['SketchX','CVSSP','Surrey'],28:['IHU Strasbourg','Universite de Strasbourg|University of Strasbourg','CAMMA','ICube',''],
 29:['PAVIS|Istituto Italiano di Tecnologia','RePAIR','Future AI Research','Genova|Genoa'],
 30:['PGIMER|Postgraduate Institute','IIT Delhi|Indian Institute of Technology Delhi','CSE IITD']
}

def read(p):
    return json.loads(p.read_text())
def dump(p, val):
    tmp=p.with_name(p.name+'.part')
    tmp.write_text(json.dumps(val,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(p)
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(s):
    s=unicodedata.normalize('NFKD',str(s));return ''.join(c.lower() for c in s if c.isascii() and c.isalnum())
def pt(x):
    return float(str(x).removesuffix('pt'))
def unit(x):
    return f'{round(x,1):g}pt'
def bbox(p):
    return tuple(pt(p[k]) for k in ('x','y','width','height'))
def labeltext(p):
    return p.get('text') or ''.join(str(r.get('text','')) for r in p.get('runs',[]))
def sourcepath(case, asset, meta):
    rel=Path(asset['path'])
    if rel.is_absolute() or '..' in rel.parts: raise ValueError(f'non-local prefix asset: {rel}')
    home=Path(asset.get('workspace') or meta['workspace']).resolve()
    src=(home/rel).resolve()
    if asset.get('snapshot'):
        snap=(case/asset['snapshot']).resolve()
        if case.resolve() not in snap.parents:raise ValueError('external prefix snapshot')
        home=case.resolve();src=snap
    if home not in src.parents or not src.is_file() or digest(src)!=asset['sha256']: raise ValueError(f'prefix source not verified: {src}')
    dst=case/rel
    if dst.is_file() and digest(dst)!=digest(src): raise ValueError(f'conflicting asset: {dst}')
    dst.parent.mkdir(parents=True,exist_ok=True)
    if not dst.exists(): shutil.copyfile(src,dst)
    return rel.as_posix()
def token(rule, words):
    return any(norm(t) in words for t in rule.split('|') if t)
def eligible(asset):
    evidence=asset.get('evidence')
    return bool(evidence and asset.get('sha256') and asset.get('width') and asset.get('height') and not asset.get('excluded'))
def likely_figure(a):
    if a.get('role') not in ('figure','teaser','paper_figure','pdf_figure','illustration','project_figure','research_figure'):return False
    name=Path(a['path']).stem.lower()
    if any(s in name for s in ('contact','sheet','montage_candidates','titlepage','fullpage','screenshot_full')):return False
    if re.search(r'^(?:paper_)?(?:page|pg|p)[_-]?\d+$',name):return False
    if 0.76<a['width']/a['height']<0.8 and a['height']>1200:return False
    if not a.get('width') or not a.get('height'):return False
    return max(a['width'],a['height'])/min(a['width'],a['height'])<7
def compatible(sid, key, asset, venue):
    role=asset.get('role')
    identity=asset.get('identity') or ''
    if not isinstance(identity,str):identity=json.dumps(identity,ensure_ascii=False)
    words=norm(identity+' '+Path(asset['path']).stem)
    target=key.strip('{}').split(':')
    if target[0]=='avatar':
        return role in ('avatar','portrait','headshot') and len(target)>1 and not target[1].isdigit() and norm(target[1]) in words
    if target[0]=='venue_logo':
        return role in ('logo','venue_logo','conference_logo') and token(venue,words)
    if target[0]=='logo':
        labels=LOGO_SLOTS.get(int(sid),[]);index=int(target[1])-1
        return role in ('logo','institution_logo','project_logo','conference_logo') and index <len(labels) and token(labels[index],words)
    if target[0]=='teaser':
        return likely_figure(asset)
    return False
def inscribe(p,a):
    x,y,w,h=bbox(p);aspect=a['width']/a['height']
    nw=min(w,h*aspect);nh=nw/aspect
    p.update(x=unit(x+(w-nw)/2),y=unit(y+(h-nh)/2),width=unit(nw),height=unit(nh))
def fold_runs(commands):
    shapes=[];result=[]
    for c in copy.deepcopy(commands):
        if c.get('type')=='shape':shapes.append(c['props'])
        if c.get('type')=='run':
            target=re.fullmatch(r'/slide\[1\]/shape\[(\d+)\]/paragraph\[1\]',c['parent'])
            if not target:raise ValueError(c['parent'])
            shapes[int(target.group(1))-1].setdefault('runs',[]).append(c['props'])
        else:result.append(c)
    for p in shapes:
        if not p.get('runs'):continue
        for key in ('size','font','color'):
            counts=Counter()
            for r in p['runs']:
                if r.get(key):counts[r[key]]+=max(1,len(r.get('text','').strip()))
            if key not in p and counts:p[key]=counts.most_common(1)[0][0]
    return result
def style_text(p,text):
    runs=p.pop('runs',[])
    if runs:
        body=max(runs,key=lambda r:len(r.get('text','')))
        for k in ('font','size','color','bold','italic'):
            if k in body: p[k]=body[k]
    p['text']=text
def add_figure_position(cmds,a):
    ratio=a['width']/a['height']
    occupied=[]
    for c in cmds:
        if c.get('type') not in ('shape','picture'):continue
        p=c['props']
        if c.get('type')=='shape' and not labeltext(p):continue
        occupied.append(bbox(p))
    best=None
    for width in range(560,154,-12):
        height=width/ratio
        if height>245 or height<55:continue
        for x in list(range(24,math.floor(936-width)+1,12))+[round((960-width)/2)]:
            for y in range(16,math.floor(524-height)+1,8):
                if any(min(x+width,l+w)-max(x,l)>-4 and min(y+height,t+h)-max(y,t)>-4 for l,t,w,h in occupied):continue
                score=width*height-abs(x+width/2-480)*13-abs(y+height/2-285)*5
                if best is None or score>best[0]:best=(score,(x,y,width,height))
    return best[1] if best else None
def prepare(case, bp, paper, meta):
    sid=paper['id']; source=fold_runs(bp['commands']);out=[];bound=[];omitted=[];used=set()
    pool=[a for a in meta['assets'] if eligible(a)]; year=str(paper['year'])
    venue=paper['conference']+'|'+({'NeurIPS':'Neural Information Processing Systems','CVPR':'Computer Vision and Pattern Recognition','ICLR':'International Conference on Learning Representations'}.get(paper['conference'],''))
    def material(a,p,slot,reason):
        rel=sourcepath(case,a,meta);p['src']=rel;p.pop('crop',None);used.add(a['sha256'])
        bound.append(dict(slot=slot,name=p['name'],path=rel,sha256=a['sha256'],role=a['role'],identity=a.get('identity'),evidence=a['evidence'],semantic_evidence=a.get('semantic_evidence'),reason=reason,source_dimensions=[a['width'],a['height']]))
    for c in source:
        p=c.get('props',{})
        if c.get('type')=='picture':
            slot=p['src'];candidates=[a for a in pool if a['sha256'] not in used and compatible(sid,slot,a,venue)]
            if not candidates:
                omitted.append(dict(slot=slot,name=p['name'],reason='No verified, semantically matching image in the real prefix.'));continue
            a=max(candidates,key=lambda it:it['width']*it['height']);inscribe(p,a);material(a,p,slot,'Verified prefix picture matches the subject of this archive slot; aspect ratio preserved within its original bounds.')
            # Some archived pictures are full-slide backgrounds. Keep a retrieved institution mark compact in its original corner.
            if slot=='{{logo:1}}' and sid in ('009','005'):
                p.update(x='18pt',y='14pt',width='145pt',height='49pt');inscribe(p,a)
        if c.get('type')=='shape' and p.get('name')=='title' and ' '.join(labeltext(p).split())!=paper['title'] and (not p.get('runs') or norm(labeltext(p))!=norm(paper['title'])):
            style_text(p,paper['title'])
        if c.get('type')=='shape' and sid in ('009','021') and p.get('name') in ('Project Page','My website','OCL GitHub') and not any(a['slot'].startswith('{{qr_code') for a in bound):
            omitted.append(dict(name=p['name'],reason='The related QR graphic has no matched prefix material.'));continue
        if c.get('type')=='shape' and sid=='027' and p.get('name','').startswith('panel_') and not any(a.get('role') in ('avatar','portrait') for a in pool):
            omitted.append(dict(name=p['name'],reason='Empty picture-frame decoration for a missing portrait.'));continue
        out.append(c)
    if not any(b['role'] in ('figure','teaser','pdf_figure','paper_figure','illustration','project_figure','research_figure') for b in bound):
        for a in sorted((a for a in pool if a['sha256'] not in used and likely_figure(a)),key=lambda a:-a['width']*a['height']):
            spot=add_figure_position(out,a)
            if not spot:continue
            p=dict(name='paper_figure',**dict(zip(('x','y','width','height'),map(unit,spot))))
            material(a,p,None,'A same-paper figure from the actual prefix fits an unoccupied region around the original title and author objects; no corresponding research-figure slot was available.')
            out.append(dict(command='add',parent='/slide[1]',type='picture',props=p));break
    return out,bound,omitted

def fit_text(c):
    p=c['props'];s=labeltext(p)
    if not s:return
    x,y,w,h=bbox(p);size=pt(p.get('size','18pt'));bold=str(p.get('bold','')).lower()=='true'
    wrap=str(p.get('wrap','true')).lower()=='true'
    if size<=0:return
    def fits(font):
        lines=server._wrap_lines(s,font,bold,w) if wrap else [s]
        return len(lines)*font*1.2<=h+1 and max(server._text_width(line,font,bold) for line in lines)<=w+1
    # A narrow label can expand toward a free canvas edge before its type is scaled.
    if not fits(size) and not wrap:
        target=math.ceil(server._text_width(s,size,bold))+2
        if target>w and target<w*1.27 and x+target<=949:
            p['width']=unit(target);w=target
    if not fits(size):
        new=size
        while new>6 and not fits(new):new-=.5
        if new!=size:
            p['size']=unit(new)
            for run in p.get('runs',[]):
                if 'size' in run:run['size']=unit(max(5,pt(run['size'])*new/size))
    new=pt(p.get('size','18pt'))
    if y+new*1.2>539:p['y']=unit(539-new*1.2)
def patch_plan(draft):
    fixed=copy.deepcopy(draft)
    for c in fixed:
        if c.get('type')=='shape':fit_text(c)
    # Resolve remaining issues one element at a time while preferring minimal distance from the archived geometry.
    for _ in range(24):
        report=server.geometry_report(fixed)
        if report['ok']:break
        shape_by_name={q.get('props',{}).get('name'):q for q in fixed if q.get('type') in ('shape','picture')}
        changed=False
        for issue in report['issues']:
            if issue['type'] not in ('overlap','out_of_canvas'):continue
            left=shape_by_name.get(issue.get('a'));right=shape_by_name.get(issue.get('b'))
            candidate=shape_by_name.get(issue.get('id')) if issue['type']=='out_of_canvas' else right
            if not candidate:continue
            if left and candidate['props'].get('name')=='title':candidate=left
            q=candidate['props'];x,y,w,h=bbox(q);before=len(report['issues']);winner=None
            for d in range(3,82,3):
                for dx,dy in ((0,d),(0,-d),(-d,0),(d,0)):
                    nx=x+dx;ny=y+dy
                    if nx < 0 or nx+w>962 or ny<0 or ny+h>542:continue
                    q['x']=unit(nx);q['y']=unit(ny);n=len(server.geometry_report(fixed)['issues'])
                    if n<before:
                        winner=(nx,ny);break
                if winner:break
            q['x']=unit(winner[0] if winner else x);q['y']=unit(winner[1] if winner else y)
            if winner:changed=True;break
        if not changed:break
    return fixed
def local_updates(old,new):
    patches=[]
    for a,b in zip(old,new):
        if a==b:continue
        ap=a.get('props',{});bp=b.get('props',{})
        diff={k:v for k,v in bp.items() if ap.get(k)!=v}
        if not bp.get('name') or not diff:raise ValueError('unnamed or unsupported structural patch')
        patches.append(dict(name=bp['name'],props=diff))
    return patches

# The following crops are from the exact prefix rasters, determined by inspecting those rasters.
# Coordinates use left, top, right, bottom pixels in the original (unscaled) image.
CROPS = {'001':('candidates/paper_page3.png',(191,116,752,333),'paper_figure', (262,248,436)),
         '004':('candidate_figure.png',(162,168,983,356),'paper_figure',(80,310,800)),
         '005':('fig2-02.png',(295,192,1410,512),'teaser_1',(84,38,792))}
CROPS.update({'008':('candidate-p3-03.png',(193,309,825,524),'paper_figure',(253,355,454)),
              '012':('figure-candidate.png',(74,0,799,397),'paper_figure',(203,207,554)),
              '013':('figure3.png',(199,172,997,338),'paper_figure',(152,14,656)),
              '024':('candidate-01.png',(33,10,791,184),'paper_figure',(121,155,718))})
REVIEWED_CASES=set('001 002 003 004 005 006 007 008 009 012 013 019 020 021 022 023 024'.split())
def revised(case,sid,bp,paper,meta,baseline,bound,turns,review):
    if sid in ('007','009','022','024'):
        cmds,picks,_=prepare(case,bp,paper,meta);bound[:]=picks
    else:cmds=copy.deepcopy(baseline)
    by_name={c.get('props',{}).get('name'):c['props'] for c in cmds if c.get('type') in ('shape','picture')}
    if sid in CROPS:
        path,coords,name,position=CROPS[sid]
        asset=next(a for a in meta['assets'] if a['path']==path)
        src=sourcepath(case,asset,meta);dest=f'assets/reviewed_figure_{sid}.png'
        cmd=("python3 - <<'PY'\nfrom pathlib import Path\nfrom PIL import Image\n"
             +f'dest = Path({dest!r})\ndest.parent.mkdir(parents=True, exist_ok=True)\n'
             +f'with Image.open({src!r}) as image:\n    crop = image.crop({coords!r})\n    crop.save(dest)\n'
             +'    print(str(dest), crop.width, crop.height)\nPY')
        run=subprocess.run(['/bin/bash','-c',cmd],cwd=case,capture_output=True,text=True,check=True)
        turns.append(dict(tool='bash',arguments={'command':cmd,'description':'从已核验的本篇图源完整裁出示意图'},result=run.stdout.strip(),assistant_text=review['review'],loss=True,origin='real offline crop of bytes frozen at the prefix boundary'))
        if name not in by_name:
            p={'name':name};cmds.append(dict(command='add',parent='/slide[1]',type='picture',props=p));by_name[name]=p
        p=by_name[name];x,y,w=position;h=w*(coords[3]-coords[1])/(coords[2]-coords[0]);p.update(src=dest,crop='0,0,0,0',x=unit(x),y=unit(y),width=unit(w),height=unit(h))
        bound[:]=[b for b in bound if b['name']!=name]
        bound.append(dict(slot='{{teaser:1}}' if sid=='005' else None,name=name,path=dest,sha256=digest(case/dest),role='figure',identity=None,evidence=asset['evidence'],prefix_path=src,prefix_sha256=asset['sha256'],crop_pixels=coords,source_dimensions=[coords[2]-coords[0],coords[3]-coords[1]],reason='Visual review identified an incomplete figure or extraneous PDF prose; the recorded crop uses the full graph from an existing prefix raster.'))
    if sid=='001':
        for name,p in by_name.items():
            if name=='title':p.update(y='56pt')
            elif name in ('*Kazem Meidani','*Parshin Shojaee','Chandan K. Reddy','Amir Barati Farimani'):p['y']='183pt'
            elif name=='*Equal contribution':p.update(y='208pt')
            elif name=='ICLR 2024 Spotlight Presentation':p.update(y='455pt')
    if sid=='002':
        title=by_name['title'];style_text(title,paper['title'])
        title.update(x='46pt',y='55pt',width='860pt',height='108pt',size='34pt')
        by_name['Sandeep Mishra*    Oindrila Saha*     Alan C. Bovik'].update(x='46pt',y='177pt',width='850pt',height='35pt',size='23pt')
        by_name['*equal contribution'].update(x='46pt',y='474pt',height='30pt',width='300pt',size='16pt')
        by_name['teaser_1'].update(x='46pt',y='225pt',width='868pt',height=unit(868*450/1890))
    if sid=='003':
        author_names=['Martin Pelikan','Sheikh Shams Azam','Vitaly Feldman','Jan “Honza” Silovsky','Kunal Talwar','Christopher G. Brinton','Tatiana Likhomanenko']
        old=next(c['props'] for c in cmds if c.get('props',{}).get('name')=='Martin')
        copies=[]
        for j,authors in enumerate([author_names[:4],author_names[4:]]):
            a=copy.deepcopy(old);a.update(name=f'authors_{j+1}',text='  ·  '.join(authors),x='52pt',y=unit(319+j*39),width='860pt',height='32pt',size='21pt')
            copies.append(dict(command='add',parent='/slide[1]',type='shape',props=a))
        cmds=[c for c in cmds if c.get('type')!='shape' or c['props'].get('name')=='title' or c['props'].get('name','').startswith('Neural Information')]
        cmds+=copies;by_name['title'].update(y='102pt')
        footer=next(p for name,p in by_name.items() if name.startswith('Neural Information'));style_text(footer,'NeurIPS 2025   |   Apple   ·   Purdue University');footer.update(y='448pt',size='17pt',width='860pt',height='30pt')
    if sid=='005':
        for name,p in by_name.items():
            if name.startswith('Konstantin') or name.startswith('Xavier'):
                p['size']='16pt';p['width']='830pt';p['height']='23pt';p['y']='402pt' if name.startswith('Konstantin') else '427pt'
                for r in p.get('runs',[]):r['size']='13pt' if len(r.get('text','').strip())<=2 else '16pt'
            if name.startswith(('1 AI:','2 Samsung','3 Institut')):
                p['width']='820pt';p['height']='21pt';p['size']='13pt'
                for r in p.get('runs',[]):r['size']='10pt' if len(r.get('text','').strip())<=2 else '13pt'
    if sid=='006':
        by_name['Karthikeyan Shanmugam (Google India)'].update(text='Karthikeyan Shanmugam (Google DeepMind)',width='375pt',x='303pt')
    if sid=='020':by_name['NeuriPS 2025'].update(text='NeurIPS 2025')
    if sid=='021':by_name['Tony M. Yousefnezhad'].update(text='Tony Muhammad Yousefnezhad',x='275pt',width='450pt')
    if sid=='023':by_name['Armeet Jatyani*'].update(text='Armeet Singh Jatyani*',width='233pt',x='54pt',size='22pt')
    if sid=='007':
        cmds=[c for c in cmds if c.get('props',{}).get('name')!='1/13']
        if 'paper_figure' in by_name:
            f=by_name['paper_figure'];f.update(x='290pt',y='326pt',width='380pt',height=unit(380*211/430))
    if sid=='009':
        byline=by_name['Badri Patro and Vijay Agneeswaran'];style_text(byline,'Badri Narayana Patro  ·  Vijay Srinivas Agneeswaran');byline.update(width='820pt',height='30pt',y='262pt',size='22pt')
        by_name['Microsoft'].update(y='303pt')
        cmds=[c for c in cmds if c.get('props',{}).get('name') not in ('Badri N. Patro','Vijay Agneeswaran','SVT Model') and not c.get('props',{}).get('name','').startswith('avatar_')]
        bound[:]=[a for a in bound if a['role'] not in ('avatar','portrait')]
        if 'teaser_1' in by_name:
            f=by_name['teaser_1'];r=next(a for a in bound if a['name']=='teaser_1');w=395;h=w*r['source_dimensions'][1]/r['source_dimensions'][0];f.update(x='279pt',y='346pt',width=unit(w),height=unit(h))
    if sid=='012':
        by_name['title'].update(y='47pt',height='74pt',width='860pt',size='40pt')
        by_name['Jing Yu Koh, Daniel Fried, Ruslan Salakhutdinov'].update(y='133pt')
        by_name['NeurIPS 2023'].update(y='168pt')
    if sid=='019':
        a=by_name['Romain Cosson Laurent Massoulié'];style_text(a,'Romain Cosson  ·  Laurent Massoulié');a.update(x='310pt',width='345pt',align='center')
    if sid=='024':
        a=by_name['title']
        if a.get('runs'):
            for r in a['runs']:
                if 'Blur2Blur' in r.get('text','') and ':' not in r['text']:
                    r['text']=r['text'].replace('Blur2Blur','Blur2Blur:');break
            if ':' not in labeltext(a):style_text(a,paper['title'])
        else:style_text(a,paper['title'])
        a.update(y='32pt'); 
        for name,p in by_name.items():
            if name.startswith(('Bang-Dang','Phong Tran','Anh Tran')):p['y']='351pt'
            if name.startswith(('Cuong Pham','Rang Nguyen','Minh Hoai')):p['y']='390pt'
            if name[:1].isdigit():p['y']='445pt'
            if name.startswith('https://'):p['y']='493pt'
    return patch_plan(cmds)

def replay(case,paper,meta,bp_path):
    bp=read(bp_path);original=bp['commands']
    semantics=case/'asset_semantics.json'
    if semantics.is_file():
        annotations={(a['path'],a['sha256']):a for a in read(semantics)['assets']}
        for asset in meta['assets']:
            note=annotations.get((asset['path'],asset['sha256']))
            if note:
                for key in ('role','identity','semantic_evidence'):asset[key]=note[key]
    draft,bound,omitted=prepare(case,bp,paper,meta)
    review_path=case/'visual_review.json'
    alignment=case/'prefix_alignment_review.json'
    if alignment.is_file() and (not review_path.exists() or read(review_path).get('decision')=='pass'):review_path=alignment
    history=case/'revision_history'/'original_reviewed'
    if review_path.exists() and (case/'cover_preview.png').exists():
        live=read(review_path); preview_sha=digest(case/'cover_preview.png')
        if live.get('decision')=='revise' and live.get('sha256')==preview_sha and history.exists() and read(history/'visual_review.json')['sha256']!=preview_sha:
            archive=history.parent/('reviewed_'+preview_sha[:12]);archive.mkdir(exist_ok=True)
            for name in ('visual_review.json','cover_preview.png','cover.commands.json','cover.pptx','suffix.json'):
                if not (archive/name).exists():shutil.copyfile(case/name,archive/name)
    if review_path.exists() and not history.exists() and (case/'cover_preview.png').exists():
        review=read(review_path)
        if review.get('decision')=='revise' and review['sha256']==digest(case/'cover_preview.png'):
            history.mkdir(parents=True,exist_ok=True)
            for name in ['visual_review.json','cover_preview.png','cover.commands.json','cover.pptx','suffix.json']:
                shutil.copyfile(case/name,history/name)
            if review_path!=case/'visual_review.json':
                shutil.copyfile(case/'visual_review.json',history/'visual_only_review.json');shutil.copyfile(review_path,history/'visual_review.json')
    review=read(history/'visual_review.json') if (history/'visual_review.json').exists() else {}
    real_revision=bool(review and (paper['id'] in REVIEWED_CASES or (case/'visual_corrections.json').is_file()))
    if real_revision:
        draft=read(history/'cover.commands.json')
        bound=read(history/'suffix.json')['assets']
    evidence_log=[]
    turns=[]
    def render(tool,args,call,narration,loss):
        r=call()
        if r.get('error') or r.get('screenshot_error') or r.get('commands_failed') or not (case/'cover_preview.png').exists():
            raise RuntimeError('OfficeCLI render or screenshot failed: '+str(r))
        turns.append(dict(tool=tool,arguments=args,result=r,assistant_text=narration,loss=loss,origin='offline replay of the OfficeCLI MCP implementation'))
        return r
    def image_turn(saved):
        with Image.open(case/saved) as im:w,h=im.size;im.verify()
        n=(case/saved).stat().st_size
        wire=f'<path>{case}/cover_preview.png</path>\n<type>image</type>\n<content>\nimage/png image, {w}x{h} px, {n} bytes\n</content>'
        turns.append(dict(tool='read_image',arguments={'file_path':'cover_preview.png'},result=wire,image=saved,assistant_text='查看刚导出的封面预览。',loss=True,origin='PNG from offline OfficeCLI replay; image attachment assembled offline, not a call from the original DSH session'))
    args={'output_path':'cover.pptx','commands':draft,'workspace_dir':'.'}
    draft_report=render(RENDER,args,lambda:server.render_slide('cover.pptx',draft,str(case)),'用 OfficeCLI 放置标题、署名及已核验的素材，生成封面。',True)
    if real_revision:
        if digest(case/'cover_preview.png')!=review['sha256']: raise ValueError('reviewed draft pixels failed to replay')
        shutil.copyfile(case/'cover_preview.png',case/'draft_preview.png')
        image_turn('draft_preview.png')
        fixed=revised(case,paper['id'],bp,paper,meta,draft,bound,turns,review)
    else:
        fixed=patch_plan(draft) if draft_report['issues'] else copy.deepcopy(draft)
    manual=case/'visual_corrections.json'
    if manual.exists():
        extra=read(manual);by_name={c.get('props',{}).get('name'):c.get('props',{}) for c in fixed if c.get('type') in ('shape','picture')}
        for change in extra['updates']:by_name[change['name']].update(change['props'])
        for name, replacement in extra.get('material_replacements', {}).items():
            asset=next(a for a in meta['assets'] if a['path']==replacement['prefix_path'])
            local=sourcepath(case,asset,meta)
            if by_name[name].get('src')!=local:
                raise ValueError(f'{name}: replacement source differs from the applied picture path')
            binding=next(b for b in bound if b['name']==name)
            binding.update(path=local,sha256=asset['sha256'],role=asset['role'],identity=asset.get('identity'),
                           evidence=asset['evidence'],reason=replacement['reason'],source_dimensions=[asset['width'],asset['height']])

    structural=(len(draft)!=len(fixed) or [c.get('props',{}).get('name') for c in draft]!=[c.get('props',{}).get('name') for c in fixed])
    patches=[] if structural else local_updates(draft,fixed)
    if patches or structural:
        turns[0]['loss']=False
        shutil.copyfile(case/'cover.pptx',case/'draft.pptx');shutil.copyfile(case/'cover_preview.png',case/'draft_preview.png');dump(case/'draft.commands.json',draft)
        if not real_revision:image_turn('draft_preview.png')
        why='修正 OfficeCLI 检查指出的文字尺寸或元素位置。' if draft_report['issues'] else '根据离线复核进行针对性的版面调整。'
        if real_revision:why=(review['review'] if not any(t['tool']=='bash' for t in turns) else '按已检查的裁图和版面修改，重新导出封面。')
        if structural:
            args={'output_path':'cover.pptx','commands':fixed,'workspace_dir':'.'}
            final=render(RENDER,args,lambda:server.render_slide('cover.pptx',fixed,str(case)),why,True)
        else:
            args={'output_path':'cover.pptx','updates':patches,'workspace_dir':'.'}
            final=render(PATCH,args,lambda:server.patch_commands('cover.pptx',patches,str(case)),why,True)
        if not real_revision and digest(case/'draft_preview.png')==digest(case/'cover_preview.png'):
            # Preserve the actual geometry-only draft and patch in the audit but teach a one-pass sample.
            evidence_log=copy.deepcopy(turns);turns.clear()
            args={'output_path':'cover.pptx','commands':fixed,'workspace_dir':'.'}
            final=render(RENDER,args,lambda:server.render_slide('cover.pptx',fixed,str(case)),'用 OfficeCLI 生成可编辑的封面并导出预览。',True)
    else:final=draft_report
    image_turn('cover_preview.png')
    applied=read(case/'cover.commands.json')
    diff=''.join(difflib.unified_diff(json.dumps(original,ensure_ascii=False,indent=2).splitlines(keepends=True),json.dumps(applied,ensure_ascii=False,indent=2).splitlines(keepends=True),fromfile='archived-cleaned-commands',tofile='replayed-final-commands'))
    (case/'commands.diff').write_text(diff)
    result=dict(id=paper['id'],kind='fix_once' if any(t['tool']==PATCH for t in turns) or sum(t['tool']==RENDER for t in turns)>1 else 'clean',geometry_only_diagnostic_turns=evidence_log,external_draft_review=review or None,turns=turns,assets=bound,omitted=omitted,
        blueprint={'sample':bp['sample_id'],'filename':'sft_blueprint.json','sha256':digest(bp_path),'source_commands_count':len(original)},
        diff='commands.diff',source_session_id=meta['session_id'],source_prefix_sha256=digest(case/'prefix_assets.json'),asset_semantics_sha256=digest(semantics) if semantics.is_file() else None,
        title_source='Verified paper archive record',material_method='Exact pre-render event evidence and bytes in prefix_assets.json; offline binding. Source reference artwork is never copied.',
        transformations=['Fold positional rich-text runs into inline runs for independent geometry checks and stable targets; retain run styling.','Use archive design and correct full paper title against the source index.','Fit retained images to source aspect ratios; omit unbound original picture slots.','Geometry-based local corrections when indicated; manual edits, if any, recorded separately.'],
        manual_corrections=read(manual) if manual.exists() else None,final_geometry=final,external_visual_review='pending until a separate per-case reviewer report is available',
        artifacts={'pptx':'cover.pptx','preview':'cover_preview.png','commands':'cover.commands.json','preview_sha256':digest(case/'cover_preview.png')})
    dump(case/'suffix.json',result)
    return final
def main():
    ap=argparse.ArgumentParser();ap.add_argument('ids',nargs='+',help='Numbered case IDs with finished prefix manifests');args=ap.parse_args()
    papers={r['id']:r for r in read(ROOT/'real-001-030/papers.json')}
    for i in args.ids:
        sid=f'{int(i):03}';case=ROOT/'spliced-001-030/cases'/sid
        r=replay(case,papers[sid],read(case/'prefix_assets.json'),BLUEPRINTS/sid/'sft_blueprint.json')
        print(sid,'ok' if r['ok'] else r['issues'],flush=True)
if __name__=='__main__':main()
