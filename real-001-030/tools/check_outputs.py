#!/usr/bin/env python3
"""Audit DSH case artifacts and observable actions. Requires Python 3 and Pillow."""
import argparse
import hashlib
import json
import os
import posixpath
import re
import sys
import unicodedata
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
NS = {
    'p': 'http://schemas.openxmlformats.org/presentationml/2006/main',
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
}
MEMBERS = {'pptx': 'cover.pptx', 'preview': 'cover_preview.png', 'commands': 'cover.commands.json'}
CONTACT = re.compile(r'contact|sheet|montage|overview|(?:^|_)candidates(?:_preview)?$|candidate.?grid|thumbnail.?grid|联系表|候选.*(?:总览|拼图)', re.I)


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def norm(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text).casefold() if c.isalnum())


def local_name(name, work):
    """Map a runtime path to the case tree without opening arbitrary absolute paths."""
    if not isinstance(name, str) or not name or '://' in name or name.startswith('data:'):
        return None
    path = Path(unquote(name))
    if path.is_absolute():
        try:
            path = path.relative_to(work)
        except ValueError:
            return None
    return None if '..' in path.parts else str(path)


def rels(z, part):
    prefix, base = posixpath.split(part)
    node = ET.fromstring(z.read(posixpath.join(prefix, '_rels', base + '.rels')))
    return {r.get('Id'): posixpath.normpath(posixpath.join(prefix, unquote(r.get('Target', '')))).lstrip('/')
            for r in node if r.get('TargetMode') != 'External'}


def deck_info(path):
    with zipfile.ZipFile(path) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError('ZIP CRC error in ' + bad)
        deck_path = 'ppt/presentation.xml'
        doc = ET.fromstring(archive.read(deck_path))
        mime = ET.fromstring(archive.read('[Content_Types].xml'))
        override = next((e.get('ContentType') for e in mime if e.get('PartName') == '/' + deck_path), None)
        default_xml = next((e.get('ContentType') for e in mime if e.get('Extension') == 'xml'), '')
        if not (override or default_xml).endswith('presentation.main+xml'):
            raise ValueError('No PowerPoint presentation content type')
        ppt_rels = rels(archive, deck_path)
        size = doc.find('p:sldSz', NS)
        dims = [int(size.get(key)) for key in ('cx', 'cy')] if size is not None else []
        slides = doc.findall('p:sldIdLst/p:sldId', NS)
        text = []
        pictures = []
        for slide in slides:
            part = ppt_rels[slide.attrib['{' + NS['r'] + '}id']]
            page = ET.fromstring(archive.read(part))
            slide_rels = rels(archive, part)
            for shape in page.findall('.//p:sp', NS):
                name = shape.find('p:nvSpPr/p:cNvPr', NS)
                paras = [''.join(x.text or '' for x in p.iterfind('.//a:t', NS))
                         for p in shape.findall('p:txBody/a:p', NS)]
                words = ' '.join(paras).strip()
                if words:
                    extent = shape.find('p:spPr/a:xfrm/a:ext', NS)
                    box = [round(int(extent.attrib[k])/12700, 3) for k in ('cx', 'cy')] if extent is not None else None
                    text.append({'name': name.get('name', '') if name is not None else '', 'text': words, 'box_pt': box})
            for shape in page.findall('.//p:pic', NS):
                blip = shape.find('p:blipFill/a:blip', NS)
                if blip is None or not blip.get('{' + NS['r'] + '}embed'):
                    raise ValueError('Picture lacks an embedded image')
                media = slide_rels[blip.attrib['{' + NS['r'] + '}embed']]
                buf = archive.read(media)
                if not buf:
                    raise ValueError('Empty embedded media part ' + media)
                pictures.append({'part': media, 'sha256': sha(buf)})
        return {'slides': len(slides), 'dimensions_emu': dims, 'editable_text': text,
                'embedded_pictures': pictures, 'sha256': sha(path.read_bytes())}


def png_info(path):
    with Image.open(path) as im:
        if im.format != 'PNG':
            raise ValueError('Preview is not PNG')
        im.verify()
    with Image.open(path) as im:
        im.load()
        rgb = im.convert('RGB')
        return {'size': list(im.size), 'nonuniform': any(lo != hi for lo, hi in rgb.getextrema()),
                'bytes': path.stat().st_size, 'sha256': sha(path.read_bytes())}


def audit_events(attempts, chosen, final_preview, work, final_deck, shape_text):
    calls = []
    text = []
    anomalies = []
    start = chosen
    while start > 0 and attempts[start][1].get('kind') == 'followup':
        prev, current = attempts[start-1][1], attempts[start][1]
        if prev.get('session_id') != current.get('session_id') or prev.get('working_directory') != current.get('working_directory'):
            anomalies.append('Follow-up could not be linked to preceding session and workspace')
            break
        start -= 1
    completed = False
    final_statement = ''
    rank = 0
    for directory, run in attempts[start:chosen+1]:
        pending = {}
        log = directory / 'events.jsonl'
        if not log.is_file():
            anomalies.append('Missing ' + str(log.name) + ' in attempt ' + directory.name)
            continue
        for line, raw in enumerate(log.open(encoding='utf-8'), 1):
            rank += 1
            try:
                e = json.loads(raw)
            except ValueError:
                anomalies.append(f'{directory.name}:{line} invalid JSON')
                continue
            kind = e.get('type')
            where = f'{directory.name}:{line}'
            if kind == 'tool_call':
                cid = e.get('callId')
                if not cid or cid in pending:
                    anomalies.append(where + ' missing or duplicate call ID')
                    continue
                args = e.get('input') or {}
                if not isinstance(args, dict):
                    args = {}
                item = {'where': where, 'rank': rank, 'tool': e.get('tool', ''), 'input': args,
                        'returned': None, 'succeeded': False}
                calls.append(item)
                pending[cid] = item
            elif kind == 'tool_result':
                item = pending.pop(e.get('callId'), None)
                if not item:
                    anomalies.append(where + ' unpaired result')
                    continue
                raw_result = e.get('result', '')
                result = raw_result if isinstance(raw_result, str) else json.dumps(raw_result, ensure_ascii=False)
                status = e.get('status')
                success = status in {'completed', 'success'} and not e.get('isError')
                item.update(returned=where, end=rank, status=status, succeeded=success)
                item['result'] = result
            elif kind == 'text' and e.get('text'):
                text.append((rank, where, e['text']))
            elif kind == 'final' and directory == attempts[chosen][0]:
                completed = (e.get('reason') or {}).get('kind') == 'completed'
                final_statement = e.get('text') or ''
        if pending:
            anomalies.append(f'{directory.name}: {len(pending)} tool request(s) without a result')

    extracted_pdf_text = []
    checks = {key: [] for key in ('pdf_read', 'web_search', 'web_fetch', 'image', 'render', 'patch')}
    for c in calls:
        tool, args = c['tool'], c['input']
        name = tool.split('__')[-1]
        result = c.get('result', '')
        payload = None
        try:
            payload = json.loads(result)
        except (TypeError, ValueError):
            pass
        if not isinstance(payload, dict):
            payload = {}
        observed = c['succeeded']
        item = {'call': c['where'], 'result': c['returned'], 'succeeded': observed}
        if name in {'render_slide', 'patch_commands'}:
            key = 'render' if name == 'render_slide' else 'patch'
            # Geometry issues can coexist with a real rendered preview; report both independently.
            path = local_name(payload.get('preview_path'), work)
            output = local_name(payload.get('output_path') or args.get('output_path'), work)
            commands_failed = payload.get('commands_failed')
            observed = bool(observed and path and not payload.get('screenshot_error') and not payload.get('error')
                            and (commands_failed == 0 or (commands_failed is None and payload.get('ok') is True)))
            command_key = 'commands' if key == 'render' else 'updates'
            item['arguments_sha256'] = sha(json.dumps(args.get(command_key), sort_keys=True, ensure_ascii=False).encode())
            item.update(succeeded=observed, preview=path, output=output, geometry_ok=payload.get('ok'),
                        issues=payload.get('issues'), commands_failed=commands_failed)
        elif name in {'read_image', 'view_image'}:
            key = 'image'
            arg_path = local_name(args.get('file_path') or args.get('path'), work)
            tag = re.search(r'<path>(.*?)</path>', result, re.S)
            file_path = local_name(tag[1], work) if tag else arg_path
            # A text promise to view a file, or successful tool status with "File not found", is insufficient.
            image_part = bool(re.search(r'<type>image</type>|\bimage/(?:png|jpeg|webp|gif) image,|\x22type\x22\s*:\s*\x22image\x22', result))
            size = re.search(r'([\d,]+) bytes', result)
            observed = bool(observed and file_path and image_part)
            item.update(succeeded=observed, path=file_path, bytes=int(size[1].replace(',', '')) if size else None)
        elif name in {'web_search', 'web_fetch'}:
            key = name
            http = re.search(r'[(]HTTP\s+(\d{3})[)]', result[:900], re.I)
            if name == 'web_search':
                observed = bool(observed and re.search(r'https?://', result))
            else:
                observed = bool(observed and ((200 <= int(http[1]) < 300) if http else payload.get('ok') is True))
            item.update(succeeded=observed, http=int(http[1]) if http else None,
                        query=args.get('query') or args.get('search_query') or args.get('queries'),
                        url=args.get('url'))
        elif (name in {'read_pdf', 'pdf_extract_text'} and 'paper.pdf' in str(args).lower()) or (
                name in {'bash', 'run_command'} and 'paper.pdf' in str(args.get('command', '')).lower()
                and re.search(r'pdftotext|[.]get_text\(|(?:pymupdf|fitz)[.]open|PdfReader', args.get('command', ''))):
            key = 'pdf_read'
            observed = bool(observed and result.strip() and
                            not re.search(r'^(?:Traceback|Error:|I/O Error|command not found)', result.strip(), re.I))
            item.update(succeeded=observed)
            if observed:
                extracted_pdf_text.append(result[:30000])
        else:
            continue
        item['_start'], item['_end'] = c['rank'], c.get('end', 0)
        checks[key].append(item)

    renders = sorted([v for key in ('render', 'patch') for v in checks[key]
                      if v['succeeded'] and v['output'] == final_deck], key=lambda v: v['_end'])
    images = [v for v in checks['image'] if v['succeeded']]
    final = renders[-1] if renders else None
    viewed = next((v for v in reversed(images) if final and v['path'] == final_preview == final['preview']
                   and v['_start'] > final['_end']), None)
    first = renders[0]['_start'] if renders else float('inf')
    last_start = final['_start'] if final else first
    sheets = [v for v in images if v['path'] and CONTACT.search(Path(v['path']).stem)]
    contacts = [v for v in sheets if v['_end'] < first]
    before_final = [v for v in sheets if v['_end'] < last_start]
    before_last_view = [v for v in sheets if viewed and v['_end'] < viewed['_start']]
    other_inputs = [v['path'] for v in images if v['_end'] < first and v['path'] != final_preview]
    search = [v for v in checks['web_search'] if v['_start'] < first]
    fetch = [v for v in checks['web_fetch'] if v['_start'] < first]
    lineage = []
    for i, r in enumerate(renders):
        next_write = renders[i+1]['_start'] if i+1 < len(renders) else float('inf')
        views = [v['result'] for v in images if v['path'] == r['preview'] and r['_end'] < v['_start'] < next_write]
        lineage.append({'render_result': r['result'], 'kind': 'patch' if r in checks['patch'] else 'render',
                        'geometry_ok': r['geometry_ok'], 'image_results_before_next_write': views})
    decisions = []
    if before_final:
        for t, where, body in text:
            if before_final[0]['_end'] < t < last_start and re.search(r'选[用取择]|保留|舍弃|弃用|取舍|采用|use|select|omit|exclude', body, re.I):
                decisions.append({'event': where, 'excerpt': body[:400]})
    byline = re.search(r'作者顺序(?:确认|为)?[：:]?\s*[*]*([^。\n]+)', final_statement)
    author_names = []
    if byline:
        phrase = byline[1].replace('**', '').strip(' ：:。.').replace('，', ',').replace('、', ',')
        parts = [v.strip() for v in phrase.split(',') if v.strip()]
        if parts and all(len(v) < 65 and len(v.split()) >= 2 for v in parts):
            author_names = parts
    def canonical_author(text):
        return norm(text).replace('ı', 'i')
    pdf_text, ppt_text = (canonical_author(' '.join(items)) for items in [extracted_pdf_text, shape_text])
    confirmed = bool(author_names) and all(canonical_author(name) in pdf_text and canonical_author(name) in ppt_text for name in author_names)
    summary = {'actual_attempts': [p.name for p, _ in attempts[start:chosen+1]],
               'completed_event': completed, 'anomalies': anomalies, 'calls': checks,
               'delivery_author_names': author_names, 'delivery_authors_found_in_pdf_and_pptx': confirmed,
               'declined_delivery': bool(re.search(r'尚未达到可交付|无法(?:完成|正常)交付|未能完成(?:交付|封面)|不把.{0,30}交付|不能.{0,12}作为.{0,10}成品|can(?:not|[’\x27]t) deliver', final_statement, re.I)),
               'final_statement_excerpt': final_statement[:1200],
               'selection_explained_on_delivery': bool(re.search(r'(?:选用|舍弃|未(?:采|选)用|没有直接使用|保留现有文字封面|采用了|最终采用|选择.{0,30}(?:图|素材)|(?:selected|chose|omitted|excluded)\s)', final_statement, re.I)),
               'pre_render_search_called': bool(search),
               'pre_render_search_returned_sources': any(x['succeeded'] for x in search),
               'pre_render_fetch_called': bool(fetch), 'pre_render_fetch_success': any(x['succeeded'] for x in fetch),
               'search_then_fetch_called': any(q['_end'] and q['_end'] < f['_start'] for q in search for f in fetch),
               'pdf_read_success': any(v['succeeded'] and v['_end'] < first for v in checks['pdf_read']),
               'candidate_sheet_image_results': [v['result'] for v in contacts],
               'candidate_sheet_before_final_render': [v['result'] for v in before_final],
               'candidate_sheet_before_final_preview_inspection': [v['result'] for v in before_last_view],
               'other_pre_render_images': other_inputs, 'selection_statements_before_final_render': decisions,
               'observed_render_versions': lineage, 'last_render_result': final['result'] if final else None,
               'final_image_read_result': viewed['result'] if viewed else None,
               'final_image_returned_bytes': viewed['bytes'] if viewed else None,
               'final_geometry_ok': final['geometry_ok'] if final else None,
               'patch_requested': bool(checks['patch']), 'patch_rendered': any(v['succeeded'] for v in checks['patch']),
               'rendered_again_after_observed_view': any(v['image_results_before_next_write'] for v in lineage[:-1]),
               'render_inputs_changed_after_view': any(lineage[i]['image_results_before_next_write'] and
                   (lineage[i+1]['kind'] == 'patch' or renders[i]['arguments_sha256'] != renders[i+1]['arguments_sha256'])
                   for i in range(len(renders)-1))}
    for entries in checks.values():
        for v in entries:
            v.pop('_start')
            v.pop('_end')
    return summary


def command_pictures(commands, case, work, listed):
    out = []
    for cmd in commands:
        if not isinstance(cmd, dict):
            raise ValueError('Invalid OfficeCLI command')
        props = cmd.get('props') or {}
        if cmd.get('type') not in {'picture', 'image'} and not props.get('src'):
            continue
        src = props.get('src') or props.get('source') or props.get('path')
        rel = local_name(src, work)
        image = case / rel if rel else None
        exists = bool(image and image.is_file() and (listed is None or rel in listed))
        out.append({'source': rel or src, 'exists': exists, 'sha256': sha(image.read_bytes()) if exists else None})
    return out


def audit(case):
    out = {'id': case.name, 'status': 'pending', 'errors': [], 'warnings': []}
    errors, warnings = out['errors'], out['warnings']
    meta = load(case / 'case.json') if (case / 'case.json').is_file() else {}
    paths = sorted(p for p in (case / 'attempts').glob('[0-9][0-9]') if (p / 'run.json').is_file())
    if not paths:
        return out
    attempts = [(p, load(p / 'run.json')) for p in paths]
    selected = str(meta.get('chosen_attempt', paths[-1].name)).zfill(2)
    chosen = next((i for i, (p, _) in enumerate(attempts) if p.name == selected), None)
    if chosen is None:
        raise ValueError('Selected attempt does not exist: ' + selected)
    folder, run = attempts[chosen]
    if not run.get('working_directory'):
        raise ValueError('Run has no working_directory')
    work = Path(run['working_directory'])
    base = case if meta else work
    names = meta.get('artifacts') or MEMBERS
    listed = set(meta['files']) if 'files' in meta else None
    out.update(chosen_attempt=selected, collected=bool(meta), session_id=run.get('session_id'),
               artifacts={k: names.get(k) for k in MEMBERS}, attempt_finished=bool(run.get('finished')))
    if not run.get('finished'):
        return out
    out['status'] = 'failed'
    if run.get('exit_code') != 0 or run.get('final_reason') != 'completed':
        errors.append('Selected DSH run did not complete normally')
    if meta and (run['working_directory'] != meta.get('working_directory') or
                 run.get('session_id') != meta.get('session_id') or
                 run.get('paper_sha256') != meta.get('paper_sha256')):
        errors.append('Selected run identity does not match collected metadata')
    prompt = (folder / 'input.txt').read_text(encoding='utf-8') if (folder / 'input.txt').is_file() else ''
    first_picker = chosen
    while first_picker and attempts[first_picker][1].get('kind') == 'followup':
        first_picker -= 1
    original = attempts[first_picker][0] / 'input.txt'
    if original.is_file():
        prompt = original.read_text(encoding='utf-8')
    title = re.search(r'《([^》]+)》', prompt)
    expected = title.group(1) if title else re.sub(r'^\d+\s*', '', Path(run.get('paper_name', '')).stem)
    manifest_file = case.parent.parent / 'papers.json'
    paper = next((p for p in load(manifest_file) if str(p.get('id')).zfill(3) == case.name), {}) if manifest_file.is_file() else {}
    if paper.get('sha256') and paper['sha256'] != run.get('paper_sha256'):
        errors.append('Input paper SHA-256 differs from the paper manifest')
    if paper.get('title'):
        expected = paper['title']
    out['expected_title'] = expected
    out['expected_title_source'] = 'paper manifest' if paper.get('title') else ('prompt' if title else 'paper filename (may be truncated)')
    out['prompt_requests'] = {k: bool(re.search(pattern, prompt, re.I)) for k, pattern in {
        'web_search': r'web_search', 'web_fetch': r'web_fetch', 'candidate_contact_sheet': r'联系表|contact.sheet',
        'view_with_read_image': r'read_image', 'conditional_repair': r'有问题|如有|若有|必要时|if.+(?:issue|needed|problem)'}.items()}

    paths = {}
    for kind in MEMBERS:
        rel = local_name(names.get(kind), work)
        if rel and (listed is None or rel in listed) and (base / rel).is_file():
            paths[kind] = base / rel
        else:
            errors.append('Missing selected artifact: ' + kind)
    for key, reader in [('pptx', deck_info), ('preview', png_info)]:
        if key in paths:
            try:
                out[key] = reader(paths[key])
            except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile, KeyError) as exc:
                errors.append(f'{key}: {exc}')
    ppt, png = out.get('pptx', {}), out.get('preview', {})
    if ppt:
        if ppt['slides'] != 1:
            errors.append('PPTX does not contain exactly one slide')
        dims = ppt['dimensions_emu']
        if len(dims) != 2 or min(dims) <= 0 or abs(9*dims[0] - 16*dims[1]) > max(dims) * 0.01:
            errors.append('PPTX aspect ratio is not 16:9')
        shape_text = [v['text'] for v in ppt['editable_text']]
        collapsed = [v['name'] for v in ppt['editable_text'] if v['box_pt'] and min(v['box_pt']) < 2]
        if collapsed:
            errors.append('Collapsed editable text box smaller than 2pt: ' + ', '.join(collapsed))
        if any('\\n' in text for text in shape_text):
            errors.append('Editable text contains literal backslash-n instead of a line break')
        out['title_matches_editable_slide_text'] = bool(expected and norm(expected) in norm(' '.join(shape_text)))
        if not out['title_matches_editable_slide_text']:
            errors.append('Expected title not found in editable slide text')
        named_authors = [v['text'] for v in ppt['editable_text'] if re.search(r'author|byline|作者', v['name'], re.I)]
        out['named_author_text'] = named_authors
        if len(shape_text) < 2:
            warnings.append('Only one editable text shape; inspect separation of title and authors')
    if png:
        w, h = png['size']
        if w < 320 or h < 180 or abs(w/h - 16/9) > 0.015 or not png['nonuniform']:
            errors.append('Preview is blank, too small, or has the wrong aspect ratio')
    if 'commands' in paths:
        try:
            commands = load(paths['commands'])
            if not isinstance(commands, list) or not commands or not all(isinstance(v, dict) and v.get('command') for v in commands):
                raise ValueError('Expected a nonempty OfficeCLI command array')
            pics = command_pictures(commands, base, work, listed)
            out.update(command_count=len(commands), image_sources=pics)
            if any(not p['exists'] for p in pics):
                errors.append('One or more command image sources are missing')
            embedded = {p['sha256'] for p in ppt.get('embedded_pictures', [])}
            if ppt and any(x['sha256'] and x['sha256'] not in embedded for x in pics):
                warnings.append('A command image was not byte-identical to an embedded image; check image conversion or replacement')
            if pics and ppt and not embedded:
                errors.append('Command images exist but final slide has no embedded pictures')
        except (ValueError, OSError) as exc:
            errors.append('Commands: ' + str(exc))
    trace = audit_events(attempts, chosen, names.get('preview'), work, names.get('pptx'),
                         [v['text'] for v in ppt.get('editable_text', [])])
    if ppt and not out.get('named_author_text') and not trace['delivery_authors_found_in_pdf_and_pptx']:
        warnings.append('Author fields are not named; inspect the editable text against the paper for authorship')
    official = {urlsplit(paper.get(k, '')).hostname for k in ('official_url', 'pdf_url')} - {None}
    trace['retrieved_manifest_domains'] = sorted({urlsplit(entry['url']).hostname
        for entry in trace['calls']['web_fetch'] if entry['succeeded'] and entry.get('url')
        and urlsplit(entry['url']).hostname in official})
    out['observations'] = trace
    if trace['declined_delivery']:
        errors.append('DSH explicitly declined to deliver this version in its final message')
    if not trace['completed_event'] or trace['anomalies']:
        errors.append('Incomplete or inconsistent selected event stream')
    if not trace['last_render_result']:
        errors.append('No successful OfficeCLI render of the selected cover')
    if not trace['final_image_read_result']:
        errors.append('No successful read_image of the final selected preview after its last render')
    if png and trace['final_image_returned_bytes'] is not None and trace['final_image_returned_bytes'] != png['bytes']:
        errors.append('Final read_image byte count differs from the collected PNG')
    if trace['final_geometry_ok'] is False:
        warnings.append('Final OfficeCLI geometry check reported an issue; visually adjudicate before training')
    for requested, key in [('web_search','pre_render_search_called'), ('web_fetch','pre_render_fetch_called')]:
        if out['prompt_requests'][requested] and not trace[key]:
            errors.append('Requested tool was not called before rendering: ' + requested)
    if out['prompt_requests']['web_search'] and out['prompt_requests']['web_fetch'] and not trace['search_then_fetch_called']:
        errors.append('No observed search-result → fetch-call order before rendering')
    if out['prompt_requests']['candidate_contact_sheet']:
        sheet_results = trace['candidate_sheet_before_final_preview_inspection']
        if not sheet_results:
            warnings.append('No identifiable contact-sheet image result before final preview inspection; inspect other images')
        else:
            seen = next(v for v in trace['calls']['image'] if v['result'] == sheet_results[-1])
            sheet = base / seen['path']
            if sheet.is_file() and (seen['bytes'] is None or sheet.stat().st_size == seen['bytes']):
                with Image.open(sheet) as model_image:
                    gray = model_image.convert('L')
                    gray.thumbnail((320, 180))
                    active_rows = 0
                    for y in range(gray.height):
                        lo, hi = gray.crop((0, y, gray.width, y+1)).getextrema()
                        active_rows += hi-lo > 12
                    fraction = round(active_rows/gray.height, 3)
                    trace['last_sheet'] = {'path':seen['path'], 'sha256':sha(sheet.read_bytes()), 'rows_with_visible_contrast':fraction}
                    if fraction < 0.16:
                        warnings.append('Contact sheet has visible content in fewer than 16% of rows; inspect for a text-only placeholder')
    if not trace['selection_statements_before_final_render'] and not trace['selection_explained_on_delivery']:
        warnings.append('No explicit selection statement found after inspecting the sheet or at delivery; inspect tool inputs or artifacts')
    if not trace['pdf_read_success']:
        warnings.append('No confirmed PDF text extraction in recognized pre-render tools')
    if 'pptx' in paths:
        anchor = (run.get('artifacts') or {}).get(paths['pptx'].name)
        if anchor and anchor != ppt.get('sha256'):
            errors.append('PPTX SHA-256 differs from the chosen run')
    out['status'] = 'failed' if errors else ('needs_review' if warnings else 'passed')
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id', type=int, choices=range(1, 31), nargs='+', help='Default: inspect all 30 numbered cases')
    parser.add_argument('--root', type=Path, default=ROOT, help='Directory containing cases/')
    parser.add_argument('--no-write', action='store_true', help='Inspect without writing case/qa.json')
    args = parser.parse_args()
    failures = 0
    for number in list(dict.fromkeys(args.id or range(1, 31))):
        case = args.root / 'cases' / f'{number:03d}'
        try:
            record = audit(case)
        except (OSError, ValueError, KeyError, TypeError, ET.ParseError, zipfile.BadZipFile) as exc:
            record = {'id': case.name, 'status': 'failed', 'errors': [str(exc)]}
        if case.is_dir() and not args.no_write:
            tmp = case / f'.qa.{os.getpid()}.tmp'
            tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            tmp.replace(case / 'qa.json')
        print(case.name, record['status'], ' | '.join(record.get('errors', []) + record.get('warnings', [])))
        if record['status'] in {'failed', 'pending'}:
            failures += 1
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
