from validate import *
from migrate import legacy_search
def legacy():
 rows=[];reports=[]
 for idx,line in enumerate((repo/'spliced-001-030/dataset/train.jsonl').read_text().splitlines(),1):
  k=f'{idx:03}';r=json.loads(line)
  r['images']=[s if s.startswith('spliced-001-030/') else 'spliced-001-030/'+s for s in r['images']]
  for j,m in enumerate(r['messages']):
   if m.get('tool_calls') and m['tool_calls'][0]['function']['name']=='web_search':r['messages'][j+1]['content']=legacy_search(r['messages'][j+1]['content'])
  reports.append(check(k,r,new=False));rows.append(r)
 return rows,reports
def put_rows(path,rows):
 tmp=path.with_suffix('.tmp');tmp.write_text(''.join(json.dumps(row,ensure_ascii=False,separators=(',',':'))+'\n' for row in rows));tmp.replace(path)
def merge():
 old,legacy_reports=legacy();allids=[s['case_id'] for s in legacy_reports];gates={k:rd(real(k)/'gate.json') for k in M};assert all(z['passed'] for z in legacy_reports),[(z['case_id'],z['errors']) for z in legacy_reports if not z['passed']]
 assert all(z['passed'] for z in gates.values())
 new=[rd(R/'dataset/rows'/(k+'.json')) for k in gates];allids.extend(gates);assert len(old)==30 and len(set(allids))==len(allids)==265
 modes=Counter(z['mode'] for z in gates.values());groups=Counter(z['group'] for z in gates.values());cov=sum(any(x['render_loss']) for x in gates.values());rt=sum(sum(x['render_loss']) for x in gates.values());rn=sum(len(x['render_loss']) for x in gates.values());nr=sum(x['network_retry'] for x in gates.values())
 assert modes==dict(single=164,crop=24,patch=47) and groups==dict(A=73,B=61,C1=83,C2=18) and cov/len(new)>=.78 and nr/len(new)<=.05
 allrows=old+new;flat=[im for row in allrows for im in row['images']];assert all((repo/im).is_file() for im in flat)
 put_rows(R/'dataset/train.jsonl',new);put_rows(repo/'dataset/train-pure-pdf.jsonl',allrows)
 save(R/'reports/skipped.json',[])
 save(R/'reports/excluded-D.json',[f'{i:03}' for i in range(31,493) if f'{i:03}' not in M])
 save(R/'reports/legacy-validation.json',legacy_reports)
 save(R/'reports/degradations.json',{k:rd(real(k)/'degradation.json') for k in M if (real(k)/'degradation.json').exists() and rd(real(k)/'degradation.json')})
 save(R/'validation.json',dict(passed=True,rows=len(new),merged_rows=len(allrows),image_observations=len(flat),new_observations=sum(len(r['images']) for r in new),categories=groups,revision_modes=modes,rows_with_supervised_render=cov,trajectory_render_coverage=cov/len(new),supervised_render_calls=rt,all_render_calls=rn,call_render_coverage=rt/rn,network_retry_turns=nr,network_retry_fraction=nr/len(new),excluded_D=227,order='ascending case ID',merged_sha256=sha(repo/'dataset/train-pure-pdf.jsonl'),cases=gates))
if __name__=='__main__':merge()
