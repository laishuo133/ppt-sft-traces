"""Run one numbered paper through the installed DSH and preserve each actual attempt."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
AI = Path.home() / 'AI'
PAPERS = AI / '192篇会议论文原版PDF'
DEFAULT_WORK = AI / 'pptsft' / 'real_front30_runs'
DSH = '/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh'
PATCH = AI / 'pptsft/pilot_2_polished/headless_pilot.patch.yml'

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def write_json(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    tmp.replace(path)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('id', type=int, choices=range(1,31))
    ap.add_argument('--work-root', type=Path, default=DEFAULT_WORK)
    ap.add_argument('--followup', type=Path, help='Send an actual follow-up instruction in the prior session')
    ap.add_argument('--retry', action='store_true', help='Start another DSH session for the same paper and original prompt')
    args = ap.parse_args()
    sid = f'{args.id:03d}'
    case = ROOT / 'cases' / sid
    attempts = case / 'attempts'
    attempts.mkdir(parents=True, exist_ok=True)
    old = sorted(p for p in attempts.iterdir() if p.is_dir() and p.name.isdecimal())
    if old and not (args.followup or args.retry):
        raise SystemExit(f'{sid} already has attempts')
    if args.followup and not old:
        raise SystemExit('Follow-up needs a previous session')
    prompt = (args.followup or ROOT / 'prompts' / f'{sid}.txt').read_bytes()
    archive = ROOT / 'papers' / (sid + '.pdf')
    catalog = ROOT / 'papers.json'
    entry = next((x for x in json.loads(catalog.read_text()) if x['id'] == sid), {}) if catalog.exists() else {}
    if archive.is_file():
        src = archive
    else:
        src, = PAPERS.glob(sid + ' *.pdf')
    source_sha = hashlib.sha256(src.read_bytes()).hexdigest()
    if entry.get('sha256') and entry['sha256'] != source_sha:
        raise SystemExit(f'{sid} PDF checksum differs from the source manifest')
    attempt = f'{len(old)+1:02d}'
    prev = json.loads((old[-1] / 'run.json').read_text()) if old else {}
    work = Path(prev['working_directory']) if args.followup else args.work_root / sid / ('workspace-' + attempt)
    if not args.followup:
        work.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(src, work / 'paper.pdf')
    destination = attempts / attempt
    destination.mkdir()
    logs = args.work_root / sid / ('logs-' + attempt)
    logs.mkdir(parents=True, exist_ok=False)
    (destination / 'input.txt').write_bytes(prompt)
    command = [DSH, '--profile','headless','--patch',str(PATCH),'--permission-mode','workspace-write','--approval-policy','never','--json']
    if args.followup:
        command.extend(['--session-id',prev['session_id']])
    command.append('-')
    meta = dict(id=sid, attempt=attempt, kind='followup' if args.followup else 'fresh', started=now(), working_directory=str(work), command=command, paper_name=entry.get('pdf_name',src.name), paper_sha256=source_sha, prompt_sha256=hashlib.sha256(prompt).hexdigest(), private_stdout=str(logs / 'stdout.jsonl'), session_id=None, exit_code=None)
    write_json(destination / 'run.json',meta)
    with (logs / 'stderr.log').open('wb') as stderr, (logs / 'stdout.jsonl').open('wb') as raw, (destination / 'events.jsonl').open('w',buffering=1) as visible:
        proc = subprocess.Popen(command,cwd=work,env=os.environ.copy(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=stderr)
        proc.stdin.write(prompt)
        proc.stdin.close()
        for line in proc.stdout:
            raw.write(line)
            raw.flush()
            try:
                event=json.loads(line)
            except (UnicodeDecodeError,ValueError):
                continue
            kind=event.get('type')
            if kind=='session':
                meta['session_id']=event['sessionId']
                write_json(destination / 'run.json',meta)
            if kind=='final':
                reason=event.get('reason',{})
                meta['final_reason']=reason.get('kind')
            if kind in {'session','status','text','tool_call','tool_result','final','error'}:
                visible.write(json.dumps(event,ensure_ascii=False,separators=(',',':'))+'\n')
        meta['exit_code']=proc.wait()
    meta['finished']=now()
    meta['artifacts']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in work.iterdir() if p.is_file() and p.suffix in ['.pptx'] }
    write_json(destination / 'run.json',meta)
    print(sid,attempt,meta['exit_code'],meta.get('final_reason'),list(meta['artifacts']),flush=True)
    return meta['exit_code']

if __name__=='__main__':
    sys.exit(main())
