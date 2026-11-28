"""Reject concrete release-evidence mistakes without network/provider calls."""
from copy import deepcopy
from pathlib import Path
import unittest

from final_release_evidence import load, validate_acceptance, validate_live, validate_source_proof

SOURCE='a'*40
DEPLOYED='b'*40


class ReleaseEvidenceTests(unittest.TestCase):
    def test_candidate_cannot_be_relabelled_final_without_actual_release_evidence(self):
        config={'source_revision':SOURCE,'deployment':None,'publication_status':'verified-release'}
        with self.assertRaisesRegex(ValueError,'Final publication requires'):
            load(Path('.'),config,Path('.'))

    def live(self):
        return {'target_kind':'actual_production','url':'https://fridgely-web.onrender.com',
            'expected_revision':DEPLOYED,'automated_checks_passed':True,
            'manual_recipe_review_pending':False,'credentials_exported':False,
            'production_load_or_attack_scan':False,'checks':[{'passed':True}],
            'requests':[{'revision':DEPLOYED}],'external_generation_requests':3,
            'generations':[{'kind':i,'status':200,'seconds':5,'inventory_unchanged':True,
                'preferences_unchanged':True,'recipes':[{'id':i}],
                'browser':{'successful':True,'target_kind':'actual_production','checks':[{'passed':True}]}}
                for i in ('normal','quick','weekly-requested')],
            'manual_recipe_review':{'findings':[],'reviewed_recipe_ids':['normal','quick','weekly-requested']}}

    def test_actual_complete_live_evidence_is_accepted(self):
        validate_live(self.live(),DEPLOYED)

    def test_local_rehearsal_cannot_be_presented_as_production(self):
        value=self.live();value['target_kind']='isolated_fixture'
        with self.assertRaisesRegex(ValueError,'local fixture'):validate_live(value,DEPLOYED)

    def test_earlier_revision_and_unreviewed_recipe_cannot_publish(self):
        for change in ('stale','missing-review','stock','failed-ui'):
            value=self.live()
            if change=='stale':value['requests'][0]['revision']=SOURCE
            if change=='missing-review':value['manual_recipe_review']['reviewed_recipe_ids'].pop()
            if change=='stock':value['generations'][0]['inventory_unchanged']=False
            if change=='failed-ui':value['generations'][0]['browser']['successful']=False
            with self.subTest(change=change),self.assertRaises(ValueError):validate_live(value,DEPLOYED)

    def test_extra_provider_request_is_not_hidden(self):
        value=self.live();value['external_generation_requests']=4
        with self.assertRaisesRegex(ValueError,'three bounded'):validate_live(value,DEPLOYED)

    def test_a_repeated_normal_request_cannot_stand_in_for_requested_weekly_coverage(self):
        value=self.live();value['generations'][-1]['kind']='normal'
        with self.assertRaisesRegex(ValueError,'three bounded'):validate_live(value,DEPLOYED)

    def test_changed_runtime_blob_cannot_use_old_measurement(self):
        rows=[{'path':'backend/src/example.py','mode':'100644','oid':'c'*40}]
        value={'measured_revision':SOURCE,'deployment_revision':DEPLOYED,
            'measured_tree':rows,'deployed_tree':deepcopy(rows)}
        self.assertEqual(validate_source_proof(value,SOURCE,DEPLOYED),1)
        value['deployed_tree'][0]['oid']='d'*40
        with self.assertRaisesRegex(ValueError,'blobs differ'):validate_source_proof(value,SOURCE,DEPLOYED)

    def test_implementer_author_and_old_head_do_not_count_as_peer_approval(self):
        for reviewer,revision in [('SarpCizer',SOURCE),('berfingokgoz',SOURCE),('aysedn','c'*40),('aysedn',SOURCE)]:
            value={'head_sha':SOURCE,'merge_commit_sha':DEPLOYED,'implemented_by':'SarpCizer',
                'author':'berfingokgoz','independent_approval':{'login':reviewer,'commit_id':revision,'state':'APPROVED'}}
            with self.subTest(reviewer=reviewer,revision=revision):
                if reviewer=='aysedn' and revision==SOURCE:validate_acceptance(value,SOURCE,DEPLOYED)
                else:
                    with self.assertRaises(ValueError):validate_acceptance(value,SOURCE,DEPLOYED)


if __name__=='__main__':unittest.main()
