import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from jarvis_hw import revision_paths_v265 as paths, revision_json_v266 as js, atomic_revision_v267 as atomic
from jarvis_hw import recovery_v97 as recover, source_registry_v94 as registry, event_commit_v93 as commit, local_workbench_v96 as work, rehearsal_v101 as rehearsal
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest

class Base(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)
        self.specs=[dict(id='A',receipt=str(self.p/'receipt'),batch=str(self.p/'batch'),operations=str(self.p/'ops'))]
        for k in ('receipt','batch','operations'):Path(self.specs[0][k]).mkdir()
        self.prev=self.p/'previous.json';self.prev.write_text('{}')
        self.state={'specs':self.specs}
        self.reg={'state':self.state};self.anchor=digest(encoded(self.reg))

class V265(Base):
    def test_reverse_overlap(self):
        with self.assertRaises(ValueError):paths.checked_paths((self.prev,self.p/'new'/'child',self.p/'new'),self.specs,writes=(1,2))
    def test_missing_parent(self):
        with self.assertRaises(ValueError):paths.checked_paths((self.p/'missing'/'new',),self.specs,writes=(0,))
    def test_source_overlap(self):
        for p in (self.p,self.p/'ops'/'new'):
            with self.assertRaises(ValueError):paths.checked_paths((p,),self.specs,writes=(0,))
    def test_dangling_symlink(self):
        alias=self.p/'alias';alias.symlink_to(self.p/'missing')
        with self.assertRaises(ValueError):paths.checked_paths((alias,),self.specs,writes=(0,))
    def test_recovery_preflight(self):
        with patch.object(registry,'verify',return_value=self.reg),patch.object(commit,'preview_token') as preview:
            with self.assertRaises(ValueError):recover.prepare(self.prev,{},'x',self.p/'revision',self.p/'missing'/'out',self.p/'intent',parent_sha256=self.anchor,confirmation=recover.CONFIRM)
            preview.assert_not_called();self.assertFalse((self.p/'intent').exists())

class V266(Base):
    def test_duplicate_nested(self):
        self.prev.write_text('{"a":{"x":1,"x":2}}')
        with self.assertRaises(ValueError):js.read_revision(self.prev)
    def test_nonfinite(self):
        for value in ('NaN','Infinity','1e1000'):
            self.prev.write_text('{"a":'+value+'}')
            with self.assertRaises(ValueError):js.read_revision(self.prev)
    def test_canonical_unchanged(self):
        self.prev.write_text('{"b":2,"a":1}')
        self.assertEqual(encoded(js.read_revision(self.prev)),b'{"a":1,"b":2}')
    def test_registry_reject_duplicate(self):
        self.prev.write_text('{"schema":"a","schema":"b"}')
        with self.assertRaisesRegex(ValueError,'Duplicate'):registry.verify(self.prev)
    def test_intent_reject_extra(self):
        data=dict(schema='jarvis-intent-v97',parent='x',parent_sha256='x',draft={},preview_sha256='x',revision='x',registry_out='x',remote_actions=False,extra=1)
        self.prev.write_bytes(encoded(data))
        with patch.object(registry,'verify') as verify:
            with self.assertRaises(ValueError):recover.resume(self.prev,intent_sha256=digest(encoded(data)),confirmation=recover.CONFIRM)
            verify.assert_not_called()

class V267(Base):
    def test_publish_exact_and_no_overwrite(self):
        p=self.p/'new';atomic.publish_new(p,{'x':1});self.assertEqual(p.read_bytes(),b'{"x":1}\n')
        with self.assertRaises(FileExistsError):atomic.publish_new(p,{'x':2})
        self.assertEqual(p.read_bytes(),b'{"x":1}\n');self.assertEqual(list(self.p.glob('.jarvis-*')),[])
    def test_link_failure_no_partial(self):
        p=self.p/'new'
        with patch.object(atomic.os,'link',side_effect=OSError('simulated')):
            with self.assertRaises(OSError):atomic.publish_new(p,{'x':1})
        self.assertFalse(p.exists());self.assertEqual(list(self.p.glob('.jarvis-*')),[])
    def test_fsync_failure_before_publish(self):
        p=self.p/'new'
        with patch.object(atomic.os,'fsync',side_effect=OSError('simulated')):
            with self.assertRaises(OSError):atomic.publish_new(p,{'x':1})
        self.assertFalse(p.exists());self.assertEqual(list(self.p.glob('.jarvis-*')),[])
    def test_directory_fsync_failure_preserves_published_file(self):
        p=self.p/'new'
        with patch.object(atomic.os,'fsync',side_effect=[None,OSError('directory fsync failed')]):
            with self.assertRaises(OSError):atomic.publish_new(p,{'x':1})
        self.assertEqual(p.read_bytes(),b'{"x":1}\n')
        with self.assertRaises(FileExistsError):atomic.publish_new(p,{'x':2})
        self.assertEqual(list(self.p.glob('.jarvis-*')),[])
    def test_registry_create_uses_atomic(self):
        p=self.p/'new'
        with patch.object(registry,'snapshot',return_value=self.state),patch.object(atomic.os,'link',side_effect=OSError()):
            with self.assertRaises(OSError):registry.create(self.specs,p,confirmed=True)
        self.assertFalse(p.exists())

class V268(Base):
    def test_advance_missing_parent_no_commit(self):
        with patch.object(registry,'verify',return_value=self.reg),patch.object(registry,'snapshot',return_value=self.state),patch.object(commit,'commit') as c:
            with self.assertRaises(ValueError):work.advance(self.specs,{},'x',self.p/'revision',self.prev,self.p/'missing'/'next',expected_parent_sha256=self.anchor,confirmation=recover.CONFIRM)
            c.assert_not_called()
    def test_advance_nested_no_commit(self):
        with patch.object(registry,'verify',return_value=self.reg),patch.object(registry,'snapshot',return_value=self.state),patch.object(commit,'commit') as c:
            with self.assertRaises(ValueError):work.advance(self.specs,{},'x',self.p/'revision',self.prev,self.p/'revision'/'next',expected_parent_sha256=self.anchor,confirmation=recover.CONFIRM)
            c.assert_not_called()
    def test_direct_commit_alias_no_write(self):
        p=self.p/'alias';p.symlink_to(self.p/'not_created')
        with patch.object(commit,'preview_token',return_value=({'collection':'A'},'x')),patch.object(commit.src,'load'),patch.object(commit.src,'binding',return_value='binding'),patch.object(commit.ops,'extend') as ex:
            with self.assertRaises(ValueError):commit.commit(self.specs,{'portfolio_sha256':'binding'},p,expected_preview_sha256='x',confirmation=recover.CONFIRM)
            ex.assert_not_called();self.assertFalse((self.p/'not_created').exists())

class V269(Base):
    def test_rehearsal_alias_no_capture(self):
        p=self.p/'alias';p.symlink_to(self.p/'new')
        with patch.object(registry,'verify',return_value=self.reg),patch.object(rehearsal.portable,'capture') as c:
            with self.assertRaises(ValueError):rehearsal.run(self.prev,p,parent_sha256=self.anchor,confirmation='CONFIRM_LOCAL_REHEARSAL')
            c.assert_not_called();self.assertFalse((self.p/'new').exists())
    def test_rehearsal_inside_source_no_capture(self):
        with patch.object(registry,'verify',return_value=self.reg),patch.object(rehearsal.portable,'capture') as c:
            with self.assertRaises(ValueError):rehearsal.run(self.prev,self.p/'ops'/'new',parent_sha256=self.anchor,confirmation='CONFIRM_LOCAL_REHEARSAL')
            c.assert_not_called()
    def test_registry_inside_source_no_write(self):
        p=self.p/'ops'/'new'
        with patch.object(registry,'snapshot',return_value=self.state):
            with self.assertRaises(ValueError):registry.create(self.specs,p,confirmed=True)
        self.assertFalse(p.exists())
