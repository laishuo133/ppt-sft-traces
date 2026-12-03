"""Index the 30 real DSH cases and their separately replayed SFT counterparts."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/'real-001-030'
SFT=ROOT/'spliced-001-030'
def read(path):return json.loads(path.read_text())
def checksum(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def out(path,body):
    path.parent.mkdir(parents=True,exist_ok=True)
    staging=path.with_suffix(path.suffix+'.tmp')
    staging.write_text(body)
    staging.replace(path)
def relative(path):return path.relative_to(ROOT).as_posix()
def link(text,path):return f'[{text}](<{relative(path)}>)'
def js(data):return json.dumps(data,ensure_ascii=False,separators=(',',':'))
def main():
    papers=read(RAW/'papers.json')
    assert [p['id'] for p in papers]==[f'{v:03d}' for v in range(1,31)]
    source_split=read(SFT/'resources/source_splits.json');blind=set(source_split['test_blind_20'])
    rows=[];manifest=[];table=[];kinds=Counter();raw_status=Counter()
    for paper in papers:
        key=paper['id']
        case=RAW/'cases'/key;sp=SFT/'cases'/key
        meta=read(case/'case.json');qa=read(case/'qa.json');suffix=read(sp/'suffix.json');review=read(sp/'visual_review.json')
        row_file=SFT/'dataset/rows'/(key+'.json')
        row=read(row_file);rows.append((key,row_file.read_text().strip()))
        attempts=sorted((case/'attempts').glob('[0-9][0-9]'))
        selected=case/'attempts'/meta['chosen_attempt'];last=read(selected/'run.json')
        assert last['finished'] and all((p/'steps.jsonl').is_file() and (p/'trace.md').is_file() for p in attempts)
        assert qa['chosen_attempt']==meta['chosen_attempt']
        assert checksum(RAW/'papers'/(key+'.pdf'))==paper['sha256']==meta['paper_sha256']
        assert review['decision'] in ('pass','passed','approved','通过')
        assert review['sha256']==checksum(sp/'cover_preview.png')
        assert checksum(SFT/'resources/blueprints'/(key+'.json'))==suffix['blueprint']['sha256']
        assert all((SFT/i).exists() for i in row['images'])
        deck=case/meta['artifacts']['pptx'];real_view=case/meta['artifacts']['preview']
        assert deck.is_file() and real_view.is_file()
        source_category=next(k for k,v in source_split.items() if key in v)
        info={'id':key,'title':paper['title'],'split':'test_blind' if key in blind else 'train','original_blueprint_split':source_category,
              'paper_sha256':paper['sha256'],'real_session_id':meta['session_id'],'real_attempts':len(attempts),'chosen_attempt':selected.name,
              'real_quality':qa['status'],'real_errors':qa['errors'],'real_warnings':qa['warnings'],'real_cover_sha256':checksum(deck),
              'native_steps':sum(sum(1 for _ in (p/'steps.jsonl').open()) for p in attempts),
              'prefix_session_id':suffix['source_session_id'],'splice_kind':suffix['kind'],'sft_row_sha256':checksum(row_file),
              'splice_cover_sha256':checksum(sp/'cover.pptx'),'splice_final_png_sha256':review['sha256'],'sft_images':len(row['images'])}
        manifest.append(info);kinds[suffix['kind']]+=1;raw_status[qa['status']]+=1
        tries='、'.join(link(p.name,p/'trace.md') for p in attempts)
        table.append('| '+' | '.join([key,paper['title'].replace('|','／'),tries,link('PPT',deck)+' · '+link('图',real_view),
            link('逐步讲解',sp/'逐步讲解.md')+' · '+link('逐轮',sp/'轨迹.md')+' · '+link('图',sp/'cover_preview.png')+' · '+link('PPT',sp/'cover.pptx'),'留出' if key in blind else '训练'])+' |')
    for name,records in [('all',rows),('train',[r for r in rows if r[0] not in blind]),('test_blind',[r for r in rows if r[0] in blind])]:
        out(SFT/'dataset'/(name+'.jsonl'),''.join(s+'\n' for _,s in records))
    out(ROOT/'manifest.jsonl',''.join(js(r)+'\n' for r in manifest))
    summary={'papers':len(papers),'real_attempts':sum(r['real_attempts'] for r in manifest),'raw_quality_counts':dict(raw_status),
             'splice_outcomes':dict(kinds),'training':len(rows)-len(blind),'held_out':sorted(blind),
             'dataset_sha256':{n:checksum(SFT/'dataset'/(n+'.jsonl')) for n in ('all','train','test_blind')}}
    out(ROOT/'summary.json',json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    intro=[
        '# 30 篇论文封面的 DSH 会话与 OfficeCLI 训练轨迹','',
        f'原论文编号 001–030。每篇对应一组真实 DSH 记录和一条单独拼接的训练样本。共记录 {summary["real_attempts"]} 次 DSH 启动或续跑，保留初次失败、后续指令与最终输出。','',
        '## 真实会话','',
        '每篇从独立目录里的论文 PDF 起步。提示按论文定制，指定检索方向、候选图、OfficeCLI 制页和预览审查。DSH 的公开工具调用、返回、运行错误和能按哈希核实的图像观察都按实际顺序保留。模型可能先做封面再补查素材，也可能遇到服务中断或需要外部反馈。表中每个尝试编号链接到那一轮的输入输出。','',
        '原始 PDF 在 [papers](real-001-030/papers/)，题名、来源网址和 SHA-256 见 [论文目录](real-001-030/papers.json)。首次完整提示在 [prompts](real-001-030/prompts/)，每次实际发送的文本在该次尝试的 input.txt。DSH 原生压缩会话由本机 DSH 保存，仓库收录公开事件与逐轮导出，排除了服务凭证与私有推理。每份 qa.json 单列工具执行、缺失和检查结果。','',
        '## 拼接训练版','',
        '用户轮使用简短的制页要求。前半段来自同一论文的真实会话，在首次有页面内容的 OfficeCLI 制作调用前切分。后半段取自原封面清洗后的 OfficeCLI 蓝图，按前半段确实取得的素材绑定或删减图位，重新执行命令并保存预览。视觉复核由本次制作训练集的模型另行完成，意见和最终图片哈希见各样本 visual_review.json。署名、素材或版面的调整见 suffix.json 和 commands.diff。','',
        '完整前缀回执见各样本 prefix.json。训练行将过长的工具回执标记省略，并将图片作为多模态输入。失败调用和有缺陷的示范初稿通过 assistant 的 loss 字段标记。监督修订、交付与普通工具调用的标签和图片编码见 [模板检查](spliced-001-030/reports/template.json)。','',
        '按原有论文级留出名单，011 和 013 只进留出集。运行训练时以 spliced-001-030 为数据根目录，以便解析行内图片路径。','',
        '[全部 30 条](spliced-001-030/dataset/all.jsonl) · [训练 28 条](spliced-001-030/dataset/train.jsonl) · [留出 2 条](spliced-001-030/dataset/test_blind.jsonl) · [文件索引与校验值](manifest.jsonl)','',
        '## 核验记录','',
        '这些真实会话通过 DSH 的 headless 配置运行，事件中的模型标识为 gpt-6.1-sol。原封面清洗命令与真实模型产物分开存放。训练版的通过或修订次数反映这一批的拼接与审核，不能据此估计真实模型的首次成功率。','',
        '[真实调用、图片及素材来源审计](reports/provenance.json) · [30 份最终命令的独立 OfficeCLI 回放](spliced-001-030/reports/replay.json) · [多模态训练标签和长度核验](spliced-001-030/reports/template.json)','',
        '## 逐篇查看','',
        '从每行的「逐步讲解」可以看到模型每轮拿到什么、调用什么、看了哪张图，以及哪些输出计入训练损失。讲解中标出了真实 DSH 会话与后续 OfficeCLI 回放的拼接位置。「逐轮」可对照完整的训练对话。','',
        '| 编号 | 论文 | 真实输入输出（尝试编号） | 真实产物 | 拼接训练版 | 分组 |','|---|---|---|---|---|---|']
    out(ROOT/'README.md','\n'.join(intro+table)+'\n')
    print(json.dumps(summary,ensure_ascii=False))
if __name__=='__main__':main()
