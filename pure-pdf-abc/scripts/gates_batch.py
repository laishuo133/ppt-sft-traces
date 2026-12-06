from validate import *
import time
done=set()
with ThreadPoolExecutor(5) as ex:
 futures={}
 while len(done)<len(M) or futures:
  for f,k in list(futures.items()):
   if f.done():
    del futures[f]
    try:f.result()
    except Exception as exc:print(k,'ERROR',repr(exc)[:600],flush=True)
  for k in M:
   if len(futures)>=5:break
   if k not in done and (k in P or (real(k)/'06-slide.json').exists()):
    done.add(k);futures[ex.submit(validate,k)]=k
  time.sleep(.5)
