"""Verify integrated full policy against the saved Batch 3 development scan."""
import csv, json, argparse
from .data import REPORTS, records
from .research_session import ResearchSession

def verify():
    folder=REPORTS/'v2_cue'/'SC4001E0-PSG_30600_900_v2'
    report=json.loads((folder/'summary.json').read_text(encoding='utf-8'))
    with (folder/'cues.csv').open(newline='',encoding='utf-8') as f:
        expected=[(int(r['time']),r['cue']) for r in csv.DictReader(f) if r['mode']=='full']
    s=ResearchSession(records()[report['recording']],report['start'],'v2')
    actual=[]
    try:
        if s.provenance['sha256']!=report['model']['sha256']:
            raise ValueError('Model hash differs from saved scan')
        for _ in range(report['processed_seconds']):
            e=s.tick()
            if e is None: raise RuntimeError('Replay ended early')
            if e['cue']: actual.append((e['time'],e['cue']))
        if actual!=expected: raise AssertionError(f'Expected {expected}; received {actual}')
        summary=s.save()
    finally: s.close()
    print('PASS: integrated policy matches every saved development cue timestamp and type.')
    print('Start at 30600; do not seek directly to a cue (would reset calibration).')
    for t,c in actual: print(f'{t} s (+{t-report["start"]} s): {c}')
    print('Integrated server-side replay latency and export:',summary)
    print(REPORTS/s.id)

if __name__=='__main__': verify()
