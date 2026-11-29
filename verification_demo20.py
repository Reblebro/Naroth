"""Measure review prioritization on identical archived test sources, not test execution."""
import json, shutil, statistics, tempfile, time
from pathlib import Path
import self_dossier as sd
import self_plan as sp
import self_verify as sv
import topics
ROOT=Path(__file__).resolve().parent

def run():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/'app';root.mkdir();db=root.parent/'db.sqlite'
        for n in sd.MODULES+sp.TESTS+sp.HELPERS:shutil.copyfile(ROOT/n,root/n)
        a=sd.full_audit(db,root)['id'];rows=[];demo=None; timings=[];all_symbols=0
        for n in sd.MODULES:
            p=sp.plan(db,a,n);start=time.perf_counter();r=sv.report(db,p['knowledge']);timings.append(time.perf_counter()-start)
            all_symbols+=len(r['symbols'])
            for symbol,count in r['symbols'].items():
                if count:
                    baseline=r['file_review_cases']
                    rows.append({'module':n,'symbol':symbol,'file_review_cases':baseline,'prioritized_cases':count,'reduction':1-count/baseline if baseline else None})
            if n=='hardware.py':demo=sv.report(db,p['knowledge'],'memory_budget')
        eligible=[r for r in rows if r['reduction'] is not None];coarse=sum(r['file_review_cases'] for r in eligible);focused=sum(r['prioritized_cases'] for r in eligible)
        return {'scope':'Static prioritization of named test definitions, not runtime coverage or test selection. Both methods use the same archived v0.20 sources. Only symbols with syntactic matches are included in workload comparison; unmatched symbols have no prioritized shortlist. Full regression still required.',
                'modules':len(sd.MODULES),'total_unique_top_level_symbols':all_symbols,'symbols_with_matches':len(rows),'file_review_case_opportunities':coarse,'prioritized_case_opportunities':focused,'reduction_percent':100*(1-focused/coarse),'median_report_ms':1000*statistics.median(timings),'hardware_example':demo,'rows':rows,'integrity_ok':topics.verify(db)['ok']}
if __name__=='__main__':
    r=run();(ROOT/'self-development-v20.json').write_text(json.dumps(r,indent=2));print(json.dumps({k:v for k,v in r.items() if k not in ('rows','hardware_example')},indent=2)); print('hardware',r['hardware_example']['file_review_cases'],len(r['hardware_example']['matched_cases']),[(x['file'],x['test']) for x in r['hardware_example']['matched_cases']])
