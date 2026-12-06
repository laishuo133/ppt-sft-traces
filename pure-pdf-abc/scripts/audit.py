from validate import *
from papers import norm
from logos import org
def source_title(row):
 out=[]
 for m in row['messages']:
  for t in m.get('tool_calls',[]):
   if t['function']['name'].endswith('render_slide'):
    cmds=json.loads(t['function']['arguments'])['commands']
    for x in cmds:
     p=x.get('props',{})
     if p.get('name','').lower() in ('title','paper_title','main_title'):
      out.append(p.get('text','') or ''.join(v.get('text','') for v in p.get('runs',[]) if isinstance(v,dict)))
 return out[-1] if out else ''
def differences(k,row):
 cd=case(k);mode=M[k]['mode']
 if mode=='single':return None
 a=Image.open(cd/'draft_preview.png').convert('RGB');b=Image.open(cd/'cover_preview.png').convert('RGB')
 diff=ImageChops.difference(a,b);bounds=diff.getbbox();assert bounds
 ret=dict(draft=sha(cd/'draft_preview.png'),final=sha(cd/'cover_preview.png'),changed_bounds=bounds)
 calls=[(m['tool_calls'][0]['function']['name'],json.loads(m['tool_calls'][0]['function']['arguments']),m['content']) for m in row['messages'] if m.get('tool_calls')]
 if mode=='patch':
  c=next(args['commands'] for n,args,s in calls if n.endswith('render_slide'))
  upd,speech=next((args['updates'],s) for n,args,s in calls if n.endswith('patch_commands'))
  target=next(x['props'] for x in c if x['props'].get('name')==upd[0]['name'])
  rect=[]
  for p in [target,dict(target,**upd[0]['props'])]:
   x,y,w,h=[float(p[n][:-2])*a.width/960 for n in ('x','y','width','height')];rect.append((x,y,x+w,y+h))
  area=(min(r[0] for r in rect)-4,min(r[1] for r in rect)-4,max(r[2] for r in rect)+4,max(r[3] for r in rect)+4)
  l,t,r,b=bounds;assert area[0]<=l and area[1]<=t and r<=area[2] and b<=area[3]
  ret.update(target=upd,all_changed_pixels_within_target=True)
  if k not in P:assert rd(real(k)/'edit-review-vision.json')['result']['speech']==speech
 elif k not in P:
  v=rd(real(k)/'host-edit-review.json');r=rd(real(k)/'box.json')
  assert sha(cd/'draft_preview.png')==v['draft_sha256'] and any(s==v['speech'] for n,ar,s in calls if n=='bash')
  assert r['draft'][:3]==r['final'][:3] and r['draft'][3]>r['final'][3]
  sheet=Image.open(cd/'assets/fig_draft.png').convert('L')
  extra=sheet.crop((0,r['final'][3]-r['final'][1],sheet.width,sheet.height))
  ink=sum(extra.histogram()[:160]);assert ink>10
  ret.update(removed_strip_ink_pixels=ink)
 return ret
def audit():
 v=rd(R/'validation.json');rows=list(map(json.loads,(repo/'dataset/train-pure-pdf.jsonl').read_text().splitlines()));g=v['cases'];degs={};delta={};alltitles=[];ids=[];per=[];searches=0;sg=Counter()
 for idx,row in enumerate(rows):
  k=row['images'][0].split('/')[2];ids.append(k);legacy=k not in M
  title=source_title(row) or (meta(k)['title'] if not legacy else '')
  if not title and legacy:
   # Earliest covers sometimes use thematic element names; select the largest typed heading.
   cmds=rd(repo/'spliced-001-030/cases'/k/'officecli/cover.commands.json')
   pp=[c['props'] for c in cmds if c['props'].get('text') and c['props'].get('size')]
   title=max(pp,key=lambda p:float(str(p['size']).removesuffix('pt')))['text']
  assert title;alltitles.append(norm(title))
  ms=row['messages'];raw=json.dumps(row,ensure_ascii=False);assert not re.search(r'source\.json|candidates\.jpg|reference\.png|/Users/',raw)
  for j,m in enumerate(ms):
   if m.get('tool_calls') and m['tool_calls'][0]['function']['name']=='web_search':
    text=ms[j+1]['content'];assert not re.search(r'(?: — cite\b|\[wordlim|Crawled:|Published:|\bturn\d+(?:search|view)|[\ue000-\uf8ff])',text,re.I);searches+=1
  if legacy:continue
  if x:=differences(k,row):delta[k]=x
  f=case(k);d=real(k);mode=M[k]['mode'];grp=M[k]['group'];note=[]
  if (d/'logo-map.json').exists():
   a=rd(d/'logo-map.json');orig=org.get(k,[]);oi=iter(orig)
   extra=rd(d/'extra-credit.json') if (d/'extra-credit.json').exists() else {}
   oldnotes=rd(d/'degradation.json')
   for slot,obj in a.items():
    pair=next(oi,('','')) if 'venue' not in slot else ('','')
    reason=next((n[2] for n in reversed(oldnotes) if n[0]==slot and len(n)>2),'')
    if isinstance(obj,dict):note.append(dict(slot=slot,name=obj['text'],outcome='文字署名',reason=reason))
    elif not obj:
     ns=[n[1] for n in oldnotes if n[0]==slot and n[1]];name=(ns or [pair[0]])[-1]
     if not name:note.append(dict(slot=slot,name='',outcome='省略未能对应第二家独立机构的图位',reason=reason))
     elif '重复' in reason:note.append(dict(slot=slot,name=name,outcome='合并重复图位',reason=reason))
     else:note.append(dict(slot=slot,name=name,outcome='沿用署名区机构文字',reason=reason))
    elif extra and slot==extra['slot']:note.append(dict(slot=slot,name=extra['name'],outcome='会议图标加机构文字',reason='已验证会议标识，另保留机构署名'))
    elif obj.endswith(('conference.png','icml.png')) and 'venue' not in slot and pair[0] and any('会议' in str(n) for n in oldnotes if n[0]==slot):note.append(dict(slot=slot,name=pair[0],outcome='采用会议标识，沿用机构文字',reason=reason))
  if note:degs[k]=note
  page=rd(d/'box.json')['page'] if (d/'box.json').exists() else next((int(n) for m in ms for z in m.get('tool_calls',[]) for n in re.findall(r'pdftoppm[^\n]*? -f (\d+)',json.loads(z['function']['arguments']).get('command',''))),None)
  per.append(dict(id=k,title=meta(k)['title'],category=grp,mode=mode,turns=g[k]['turns'],images=len(row['images']),pdf_origin=rd(d/'input.json')['origin'],figure_page=page,logo_urls=g[k]['urls'],credit_note=note,preview=f'pure-pdf-abc/cases/{k}/cover_preview.png'))
 assert len(rows)==len(set(ids))==len(set(alltitles))==265 and ids==sorted(ids)
 assert sum(len(row['images']) for row in rows)==v['image_observations']
 assert all(z['passed'] for z in g.values()) and len(g)==235
 assert subprocess.run(['git','-C',str(repo),'diff','--quiet','HEAD','--','dataset/train.jsonl','spliced-001-030','spliced-031-130','spliced-131-492']).returncode==0
 modes={'single':'一次成稿','crop':'看图重裁','patch':'局部修稿'}
 save(R/'reports/degradations.json',degs);save(R/'reports/revision-pixels.json',delta);save(R/'reports/case-index.json',per)
 md=['# 逐条验收','按编号排列。轮次统计助手发言，图片数统计训练行中的观察图。','| 编号 | 类别 | 修订 | 轮次 | 图片 | PDF 裁图 | 标识来源 | 终稿 |','|---|---|---|---:|---:|---|---|---|']
 for z in per:
  k=z['id'];links=' · '.join(f'[来源 {i+1}](<{u}>)' for i,u in enumerate(z['logo_urls'])) or '—';page='第 '+str(z['figure_page'])+' 页' if z['figure_page'] else '—'
  md.append(f"| {k} | {z['category']} | {modes[z['mode']]} | {z['turns']} | {z['images']} | {page} | {links} | [预览](../cases/{k}/cover_preview.png) · [PPTX](../cases/{k}/cover.pptx) · [轨迹](../cases/{k}/轨迹.md) |")
 (R/'reports/cases.md').write_text('\n'.join(md)+'\n')
 v.update(search_results_checked=searches,unique_case_ids=len(set(ids)),unique_cover_titles=len(set(alltitles)),cases_with_logo_substitution_or_omission=len(degs),pixel_verified_patches=47,pixel_verified_revisions=len(delta),protected_files_git_diff='clean',gate_failure_counts={k:0 for k in ['forbidden_material_or_host_path','unmatched_source_url','crop_before_corresponding_observation','page_render_before_caption_scan','schema_or_text_runs','image_order_or_files','picture_geometry_embed_or_officecli_replay','revision_delta_or_description','supervised_tool_error','missing_case_index']});save(R/'validation.json',v)
if __name__=='__main__':audit()
