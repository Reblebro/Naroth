"""Test actual native neural inference through topic links, not a stub."""
import tempfile,json
from pathlib import Path
import native,topics,topic_ground,torch
from retrieval_curriculum import build
from retrieval_benchmark import score

def run():
    torch.set_num_threads(2);model,c=native.load(Path(__file__).parent/'seed'/'best.pt');rows=[]
    with tempfile.TemporaryDirectory() as d:
        base=Path(d);db=base/'memory.sqlite';sources=base/'references';sources.mkdir();topics.create(db,'Shared references');topics.create(db,'Example project');topics.connect_topics(db,'Example project','Shared references')
        cases=build(48,62397,'check_')
        for i,item in enumerate(cases):
            ref,header,last=item['text'].splitlines();(sources/f'ref_{i}.py').write_text(ref+'\n')
        topics.register(db,'Shared references',sources)
        for r in topics.show(db,'Shared references')['files']:topics.link_revision(db,'Example project',r['revision'])
        for item in cases:
            ref,header,last=item['text'].splitlines();prompt=header+'\n    return ';expected=last.removeprefix('    return ');result=topic_ground.complete_topic(model,db,'Example project',prompt);rows.append(dict(prompt=prompt,expected=expected,completion=result['completion'],match=score(result['completion'],expected),status=result['status']))
        return dict(step=c['step'],total=len(rows),correct=sum(r['match'] for r in rows),references=sum(r['status']=='experimental_suggestion' for r in rows),storage=topics.stats(db),cases=rows)
if __name__=='__main__':
    result=run();Path('topic-benchmark.json').write_text(json.dumps(result,indent=2));print({k:v for k,v in result.items() if k!='cases'})
