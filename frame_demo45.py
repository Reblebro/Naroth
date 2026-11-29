"""Targeted synthetic comparison against the previous headline-only comparator."""
import importlib.util
import json
from pathlib import Path
import tempfile
import crash_frames as cf


def main():
    spec=importlib.util.spec_from_file_location('logs44',Path(__file__).resolve().parent.parent/'seth-native-v44/project_logs.py')
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    a='#00 pc 00001abc /lib/libunity.so (BuildId: aabbccdd)\n'
    cases=[('offset',a,a.replace('1abc','2abc'),True),('library',a,a.replace('libunity','libil2cpp'),True),('build',a,a.replace('aabbccdd','11223344'),True),('late_frame',a*40,a*39+a.replace('1abc','3abc'),True),('occurrences',a,a*3,True),('unchanged',a,a,False)]
    rows=[]
    for name,before,after,expected in cases:
        with tempfile.TemporaryDirectory() as d:
            p,q=Path(d)/'before.log',Path(d)/'after.log'
            p.write_text('Fatal signal 11\n'+before);q.write_text('Fatal signal 11\n'+after)
            r0=old.report(q,p); r1=cf.report(q,p)
            h=any(x['status']!='unchanged' for x in r0['comparison']['changes'])
            f=any(x['status']!='unchanged' for x in r1['frame_changes'])
            rows.append(dict(case=name,expected_change=expected,old_headline_comparison_flags_change=h,new_frame_comparison_flags_change=f,frame_changes=r1['frame_changes']))
            if name=='late_frame':
                root=Path(__file__).resolve().parent
                (root/'frame-example-v45/previous.log').write_bytes(p.read_bytes())
                (root/'frame-example-v45/current.log').write_bytes(q.read_bytes())
                (root/'frame-report-v45.json').write_text(json.dumps(r1,indent=2)+'\n')
    print(json.dumps(dict(scope='Synthetic native-frame changes; old headline comparator did not provide structured frame comparisons. Not actual Anubis logs or overall intelligence.',cases=rows,old_correct=sum(x['expected_change']==x['old_headline_comparison_flags_change'] for x in rows),new_correct=sum(x['expected_change']==x['new_frame_comparison_flags_change'] for x in rows),changed_cases=5,old_changes_flagged=sum(x['expected_change'] and x['old_headline_comparison_flags_change'] for x in rows),new_changes_flagged=sum(x['expected_change'] and x['new_frame_comparison_flags_change'] for x in rows)),indent=2))

if __name__=='__main__':main()
