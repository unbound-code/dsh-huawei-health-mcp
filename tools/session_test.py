"""No network, no real credentials or user profile. Uses a real stalled child process."""
import sys, os, io, subprocess, unittest, uuid, tempfile, shutil, time
from pathlib import Path
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'upstream'))
import manage_auth as gui
from src.huawei_health_mcp import private_auth as v, session_auth as session, server as s

class Session(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(tempfile.gettempdir())/('dsh-session-'+uuid.uuid4().hex)
        self.tmp.mkdir()
        self.addCleanup(shutil.rmtree,self.tmp)
        self.dest=self.tmp/'mock.dpapi'
        for p in (patch.object(v,'location',return_value=self.dest),
                  patch.object(v,'_crypt',side_effect=lambda data,decrypt=False:data[::-1]),
                  patch.dict(os.environ,{'DSH_HW_AUTH_MODE':'community-dpapi','DSH_HW_PROBE_OFFLINE':'0'})):
            p.start()
            self.addCleanup(p.stop)
        self.a=v.normalized('Bearer synthetic-A','demo')
        self.b=v.normalized('Bearer synthetic-B','demo')
    def test_token_only(self):
        v.save(self.a)
        with patch.object(gui,'verify',return_value='activity_endpoint_ok') as check:
            self.assertEqual(gui.update(self.b['Authorization']),'activity_endpoint_ok')
            check.assert_called_once_with(self.b)
        self.assertEqual(s.build_htc_headers(),self.b)
    def test_first_use(self):
        with patch.object(gui,'verify',side_effect=AssertionError):
            self.assertEqual(gui.update(self.b['Authorization']),'missing')
        self.assertFalse(self.dest.exists())
    def test_new_id(self):
        v.save(self.a)
        with patch.object(gui,'verify',return_value='activity_endpoint_ok'):
            gui.update(self.b['Authorization'],'new-demo')
        self.assertEqual(v.load()['x-client-id'],'new-demo')
    def test_empty_explicit_replacement(self):
        v.save(self.a)
        with patch.object(gui,'verify',side_effect=AssertionError):
            with self.assertRaises(gui.InvalidInput):gui.update(self.b['Authorization'],'')
        self.assertEqual(v.load(),self.a)
    def test_rejected_reuse(self):
        v.save(self.a)
        ciphertext=self.dest.read_bytes()
        with patch.object(gui,'verify',return_value='reauthorize'):
            self.assertEqual(gui.update(self.b['Authorization']),'reauthorize')
        self.assertEqual(self.dest.read_bytes(),ciphertext)
    def test_corrupt_reuse(self):
        self.dest.write_bytes(b'broken')
        with patch.object(gui,'verify',side_effect=AssertionError):
            with self.assertRaises(v.VaultError):gui.update(self.b['Authorization'])
        self.assertEqual(self.dest.read_bytes(),b'broken')
    def test_existing(self):
        with patch.object(tempfile,'NamedTemporaryFile',side_effect=AssertionError):
            v.save(self.a)
            v.save(v.load())
        self.assertEqual(self.a,v.load())
        self.assertEqual(list(self.tmp.iterdir()),[self.dest])
    def test_stalled_writer(self):
        v.save(self.a)
        original=self.dest.read_bytes()
        spawn=subprocess.Popen
        def stall(args,**kwargs):
            code="import sys,time;f=open(sys.argv[1],'xb');print('owned',flush=True);f.write(b'incomplete');time.sleep(60)"
            return spawn([sys.executable,'-I','-c',code,args[-1]],**kwargs)
        start=time.monotonic()
        with patch.object(v,'STAGE_TIMEOUT',1.5),patch.object(subprocess,'Popen',side_effect=stall):
            with self.assertRaises(TimeoutError):v.save(self.b)
        self.assertLess(time.monotonic()-start,8)
        self.assertEqual(original,self.dest.read_bytes())
        self.assertEqual(list(self.tmp.iterdir()),[self.dest])
    def test_collision(self):
        existing=self.tmp/'.dsh-stage-fixed.tmp'
        existing.write_bytes(b'existing')
        with patch.object(v.uuid,'uuid4',return_value=Mock(hex='fixed')):
            with self.assertRaises(v.VaultError):v.save(self.a)
        self.assertEqual(existing.read_bytes(),b'existing')
    def test_hot_reload(self):
        v.save(self.a)
        events=[]
        with patch.object(gui,'verify',return_value='activity_endpoint_ok'):
            self.assertEqual(gui.update(*self.b.values(),progress=events.append),'activity_endpoint_ok')
        self.assertEqual(events,['verifying','encrypting','saving','readback'])
        self.assertEqual(s.build_htc_headers(),self.b)
    def test_verify_timeout(self):
        v.save(self.a)
        with patch.object(subprocess,'run',side_effect=subprocess.TimeoutExpired('worker',22)) as run:
            self.assertEqual(gui.update(*self.b.values()),'verify_timeout')
            self.assertNotIn('synthetic',str(run.call_args.args))
        self.assertEqual(v.load(),self.a)
    def test_offline(self):
        v.save(self.a)
        with patch.object(s,'create_htc_client',side_effect=AssertionError):
            status=s.diagnose_connection()
            self.assertEqual(status['auth']['status'],'configured_unverified')
            self.assertNotIn('synthetic',str(status))
            self.assertFalse(s.health_check()['authorization_checked_online'])
    def test_no_open_without_consent(self):
        with patch.object(subprocess,'Popen',side_effect=AssertionError):
            self.assertEqual(s.open_auth_manager()['status'],'confirmation_required')
    def test_double_open(self):
        with patch.object(session.sys,'platform','win32'),patch.object(session,'process',Mock()),patch.object(subprocess,'Popen',side_effect=AssertionError):
            self.assertTrue(session.launch(True)['reused'])
    def test_status_allowlist(self):
        with patch.object(session,'state','starting'):
            for event in ['cancelled','saved','verify_timeout','save_timeout']:
                session.watch(Mock(stdout=io.StringIO('waiting\n'+event+'\nBearer synthetic-A\n')))
                self.assertEqual(s.get_auth_progress()['status'],event)
            with self.assertRaises(ValueError):s.get_auth_progress(11)
    def test_storage_timeout(self):
        with patch.object(session.sys,'platform','win32'),patch.object(subprocess,'run',side_effect=subprocess.TimeoutExpired('worker',24)):
            self.assertEqual(s.check_auth_storage()['status'],'storage_timeout')
    def test_denied(self):
        with patch.object(session.sys,'platform','win32'),patch.object(subprocess,'Popen',side_effect=PermissionError),patch.object(session,'state','idle'):
            self.assertEqual(s.open_auth_manager(True)['status'],'unavailable')

if __name__=='__main__':
    unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout))
