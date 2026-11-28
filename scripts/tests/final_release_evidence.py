"""Validate actual accepted-source, skip and production evidence before publication."""
import json
from pathlib import Path
import re

from audit_skips import audit


def read(path):return json.loads(Path(path).read_text(encoding='utf-8'))


def validate_source_proof(proof,measured,deployed):
    if proof['measured_revision']!=measured or proof['deployment_revision']!=deployed:
        raise ValueError('Measured/deployed source proof mismatch')
    left,right=proof['measured_tree'],proof['deployed_tree']
    if not left or left!=right or len({r['path'] for r in left})!=len(left):
        raise ValueError('Measured and deployed application/test blobs differ')
    for row in left:
        if not re.fullmatch('[0-9a-f]{40}',row['oid']) or row['mode'] not in ('100644','100755'):
            raise ValueError('Invalid immutable source blob in deployment proof')
    return len(left)


def validate_live(live,source):
    if live.get('target_kind')!='actual_production' or live.get('url')!='https://fridgely-web.onrender.com':
        raise ValueError('A local fixture rehearsal is not production evidence')
    if live['expected_revision']!=source or not live['automated_checks_passed'] or live.get('manual_recipe_review_pending',True):
        raise ValueError('Production verification or content review incomplete')
    if live.get('credentials_exported') or live.get('production_load_or_attack_scan'):
        raise ValueError('Unsafe production verification evidence')
    if not live['checks'] or any(not c['passed'] for c in live['checks']):
        raise ValueError('Failed production feature check')
    if any(r['revision']!=source for r in live['requests']):
        raise ValueError('Production requests did not observe the approved source')
    generations=live['generations']
    if len(generations)!=3 or live['external_generation_requests']!=3 or {g.get('kind') for g in generations}!={'normal','quick','weekly-requested'}:
        raise ValueError('Require the three bounded real normal/Quick/requested-weekly experiments')
    ids=[]
    for g in generations:
        if g['status']!=200 or not 0<g['seconds']<30 or not g['inventory_unchanged'] or not g['preferences_unchanged'] or not g['recipes']:
            raise ValueError('Live generation result failed')
        browser=g['browser']
        if not browser['successful'] or browser['target_kind']!='actual_production' or not browser['checks'] or any(not c['passed'] for c in browser['checks']):
            raise ValueError('Actual production browser verification incomplete')
        ids.extend(r['id'] for r in g['recipes'])
    manual=live['manual_recipe_review']
    if manual['findings'] or sorted(manual['reviewed_recipe_ids'])!=sorted(ids):
        raise ValueError('Every actual recipe needs a completed, source-qualified content review')


def validate_acceptance(accepted,source,deployed):
    review=accepted['independent_approval']
    if accepted['head_sha']!=source or accepted['merge_commit_sha']!=deployed or review['state']!='APPROVED' or review['commit_id']!=source:
        raise ValueError('Missing actual accepted-head peer approval')
    if review['login'] in (accepted['implemented_by'],accepted['author']):
        raise ValueError('Implementer/PR-author acceptance is not independent approval')


def load(base,config,root):
    source=config['source_revision'];deployment=config.get('deployment')
    required={'integrated/skip-audit.json','local/backend-junit.xml','local/skip-pair-audit.json','local/source.json'}
    if deployment:
        required|={'live/production-verification.json','live/source-equivalence.json',
            'release/accepted-pr.json','release/main-ci-jobs.json'}
    elif config.get('publication_status')!='review-candidate':
        raise ValueError('Final publication requires actual accepted-source production evidence')
    index=read(root/'evidence-index.json')
    if not required.issubset(index['files']):raise ValueError('Final release evidence is not fully indexed')
    ci=audit(root/'integrated/backend-junit.xml',source,require_no_skips=True)
    if ci!=read(root/'integrated/skip-audit.json'):raise ValueError('Configured CI skip audit differs from actual JUnit')
    local=audit(root/'local/backend-junit.xml',source,covering=root/'integrated/backend-junit.xml')
    if local!=read(root/'local/skip-pair-audit.json') or local['uncovered_skips']:
        raise ValueError('Local skips lack actual passing CI coverage')
    if read(root/'local/source.json')['source_revision']!=source:
        raise ValueError('Local full-suite source mismatch')
    if not deployment:
        return {'local':local,'ci':ci,'live':None,'accepted':None,'main_ci':None}
    deployed=deployment['revision']
    live=read(root/'live/production-verification.json');validate_live(live,deployed)
    proof=read(root/'live/source-equivalence.json');blobs=validate_source_proof(proof,source,deployed)
    accepted=read(root/'release/accepted-pr.json');validate_acceptance(accepted,source,deployed)
    main=read(root/'release/main-ci-jobs.json')
    if main['head_sha']!=deployed or len(main['jobs'])!=9 or any(j['conclusion']!='success' for j in main['jobs']):
        raise ValueError('Actual merged main CI is incomplete')
    return {'local':local,'ci':ci,'live':live,'source_proof':proof,'compared_blobs':blobs,
            'accepted':accepted,'main_ci':main}
