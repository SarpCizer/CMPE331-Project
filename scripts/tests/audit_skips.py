"""Fail closed on unexplained skips and match local variants to executed CI cases."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]


def cases(path):
    result = {}
    for case in ET.parse(path).getroot().iter('testcase'):
        key = case.get('classname','').removeprefix('backend.')+'::'+case.get('name','')
        if key in result:
            raise ValueError('Duplicate test execution identity: '+key)
        skipped = case.find('skipped')
        result[key] = {'state':'failed' if case.find('failure') is not None or case.find('error') is not None
                      else 'skipped' if skipped is not None else 'passed',
                      'reason':skipped.get('message','') if skipped is not None else ''}
    if not result:
        raise ValueError('No executed test cases in JUnit')
    return result


def audit(path, revision, *, require_no_skips=False, covering=None):
    if not re.fullmatch('[0-9a-f]{40}',revision): raise ValueError('Use the full measured source SHA')
    primary = cases(path)
    failed = [name for name,c in primary.items() if c['state']=='failed']
    skipped = {name:c['reason'] for name,c in primary.items() if c['state']=='skipped'}
    if failed: raise ValueError('Failed/error test cases are not acceptable: '+', '.join(failed))
    if require_no_skips and skipped:
        raise ValueError('Configured CI must execute every applicable case; found skips: '+', '.join(skipped))
    covered = []
    if covering is not None:
        other = cases(covering)
        for name,reason in skipped.items():
            if not re.search(r'(?:\[|-)postgresql(?:-|\])',name) or 'TEST_DATABASE_URL' not in reason:
                raise ValueError('Unexplained local skip: '+name)
            if other.get(name,{}).get('state')!='passed':
                raise ValueError('Local PostgreSQL skip lacks a passing same-source CI counterpart: '+name)
            covered.append(name)
    return {'source_revision':revision,'passed':sum(c['state']=='passed' for c in primary.values()),
        'skipped':len(skipped),'skipped_cases':skipped,'require_no_skips':require_no_skips,
        'covered_by_other_run':covered,'uncovered_skips':len(skipped)-len(covered),
        'policy_passed':not skipped if require_no_skips else not skipped or covering is not None}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--junit',required=True,type=Path)
    parser.add_argument('--revision',required=True);parser.add_argument('--require-no-skips',action='store_true')
    parser.add_argument('--covered-by',type=Path);parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args()
    actual=subprocess.check_output(['git','-c','safe.directory='+str(ROOT),'-C',str(ROOT),'rev-parse','HEAD']).decode().strip()
    if actual!=args.revision: raise ValueError('Skip audit source differs from checked-out commit')
    result=audit(args.junit,args.revision,require_no_skips=args.require_no_skips,covering=args.covered_by)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('source_revision','passed','skipped','policy_passed')}))
    return 0 if result['policy_passed'] else 1


if __name__=='__main__':raise SystemExit(main())
