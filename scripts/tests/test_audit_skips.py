"""Check skip evidence cannot hide failures, missing coverage or unrelated skips."""
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import audit_skips as audit


class SkipAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.revision='a'*40

    def junit(self,name,rows):
        root=ET.Element('testsuite')
        for test,state,reason in rows:
            c=ET.SubElement(root,'testcase',classname='tests.synthetic_module',name=test)
            if state!='passed':ET.SubElement(c,'skipped' if state=='skipped' else 'failure',message=reason)
        path=self.root/name;ET.ElementTree(root).write(path);return path

    def test_configured_ci_requires_real_executions_without_skips(self):
        path=self.junit('ci.xml',[('test_db[postgresql]','passed','')])
        result=audit.audit(path,self.revision,require_no_skips=True)
        self.assertTrue(result['policy_passed']);self.assertEqual(result['passed'],1)

    def test_an_unexpected_skip_or_failure_cannot_pass_configured_ci(self):
        for state in ('skipped','failed'):
            with self.subTest(state=state):
                path=self.junit('bad.xml',[('test_db[postgresql]',state,'synthetic test reason')])
                with self.assertRaises(ValueError):audit.audit(path,self.revision,require_no_skips=True)

    def test_each_local_database_skip_needs_its_own_passing_ci_identity(self):
        local=self.junit('local.xml',[('test_db[postgresql]','skipped','TEST_DATABASE_URL required')])
        ci=self.junit('ci.xml',[('test_db[sqlite]','passed','')])
        with self.assertRaisesRegex(ValueError,'lacks a passing'):audit.audit(local,self.revision,covering=ci)
        ci=self.junit('ci.xml',[('test_db[postgresql]','passed','')])
        result=audit.audit(local,self.revision,covering=ci)
        self.assertEqual(result['uncovered_skips'],0);self.assertTrue(result['policy_passed'])

    def test_pairing_does_not_launder_an_unexplained_skip(self):
        local=self.junit('local.xml',[('test_anything','skipped','arbitrary skip')])
        ci=self.junit('ci.xml',[('test_anything','passed','')])
        with self.assertRaisesRegex(ValueError,'Unexplained'):audit.audit(local,self.revision,covering=ci)

    def test_duplicate_identities_are_not_extra_passing_coverage(self):
        path=self.junit('duplicate.xml',[('test_a','passed','')]*2)
        with self.assertRaisesRegex(ValueError,'Duplicate'):audit.cases(path)


if __name__=='__main__':unittest.main()
