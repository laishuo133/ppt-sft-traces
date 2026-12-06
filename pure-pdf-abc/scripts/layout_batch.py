from slides import *
import time
pending=set(M)-P;attempted=set()
with ThreadPoolExecutor(7) as pool:
 futures={}
 while True:
  for f,k in list(futures.items()):
   if f.done():
    del futures[f]
    try:f.result()
    except Exception as exc:print(k,'ERROR',str(exc)[:750],flush=True)
  for k in sorted(pending-attempted):
   if len(futures)>=7:break
   e=real(k);g=M[k]['group']
   if (e/'06-slide.json').exists():attempted.add(k);continue
   if g in ('B','C2') and (not (e/'03-figure.json').exists() or not (e/'box.json').exists() or not rd(e/'box.json').get('host_review')):continue
   if g.startswith('C') and not (e/'05b-brand.json').exists():continue
   attempted.add(k);futures[pool.submit(make,k)]=k
  if not futures and not (pending-attempted):break
  if not futures and (R/'reports/all-input-stages-finished').exists():break
  time.sleep(.35)
