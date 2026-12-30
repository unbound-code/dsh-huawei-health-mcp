"""No network. With --stub, only the FastMCP decorator/registry is imitated."""
import sys, types, os, unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'upstream'))
registry={}
if '--stub' in sys.argv:
    sys.argv.remove('--stub')
    class Recorder:
        def __init__(self,*a,**kw): pass
        def tool(self):
            def add(fn):
                assert fn.__name__ not in registry
                registry[fn.__name__]=fn
                return fn
            return add
    sys.modules['fastmcp']=types.SimpleNamespace(FastMCP=Recorder)
from src.huawei_health_mcp import server as s
from src.huawei_health_mcp import quality as q
from src.huawei_health_mcp.models import ActivityDetail, DetailCollector, DetailSamplePoint
from src.huawei_health_mcp.parser import parse_activity_record
class TestV2(unittest.TestCase):
    def setUp(self):
        start=datetime(2025,5,5,18,tzinfo=timezone.utc)
        self.record=parse_activity_record({'id':'test','startTime':int(start.timestamp()*1000),'endTime':int(start.timestamp()*1000)+620000,'activeTime':620000})
        self.record.distance=2480
        self.detail=ActivityDetail(details=[DetailCollector(sample_points=[
          DetailSamplePoint(timestamp=start+timedelta(seconds=i),data_type_name=q.SPEED_TYPE,values={'speed':4.}) for i in range(0,621,5)])])
        self.pts=self.detail.details[0].sample_points
    def test_registry(self):
        if registry:self.assertEqual(len(registry),23)
        self.assertTrue(s.health_check()['ready'])
    def test_speed(self):
        x=q.splits(self.record,self.detail)
        self.assertEqual(x['source'],'speed_integrated')
        self.assertEqual([r['segment_s'] for r in x['splits']],[250,250,120])
        self.assertEqual(sum(r['segment_s'] for r in q.splits(self.record,self.detail,400)['splits']),620)
    def test_cumulative(self):
        for i,p in enumerate(self.pts):
            p.data_type_name=q.CUMULATIVE
            p.values={'distance':20*i}
        self.assertEqual(q.splits(self.record,self.detail)['source'],'cumulative_interpolated')
    def test_native(self):
        r=parse_activity_record({'activitySummary':{'paceSummary':{'paceMap':[{'distanceMeters':1000,'durationSeconds':255},{'distanceMeters':1000,'durationSeconds':245},{'distanceMeters':480,'durationSeconds':120}]}}})
        r.distance=2480
        self.assertEqual(q.splits(r,self.detail)['splits'][0]['elapsed_s'],255)
        self.assertFalse(q.native_segments({'activitySummary':{'splits':[{'distance':1,'time':345}]}}))
    def test_gaps(self):
        del self.pts[20:25]
        self.assertEqual(q.splits(self.record,self.detail)['source'],'unavailable')
    def test_pauses(self):
        self.record.active_time_ms=450000
        self.assertFalse(q.splits(self.record,self.detail)['splits'])
        self.assertEqual(q.inspect(self.record,self.detail)['elapsed_minus_active_s'],170)
    def test_denied(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertEqual(s.auth_status()['status'],'missing')
        with patch.dict(os.environ,{'HTC_AUTHORIZATION':'demo','HTC_CLIENT_ID':'test'}),patch.object(s,'create_htc_client') as create:
            self.assertFalse(s.auth_status()['verified'])
            create.assert_not_called()
            create.return_value.query_activity_records.side_effect=s.HTCHTTPError(401,'unused')
            self.assertEqual(s.auth_status(True)['status'],'reauthorize')
    def test_coverage(self):
        with patch.object(s,'create_htc_client') as create:
            hit={'id':'x','startTime':int((datetime.now(timezone.utc)-timedelta(hours=1)).timestamp()*1000)}
            create.return_value.query_activity_records.return_value=[hit,hit]
            x=s.get_training_coverage(3,2)
            self.assertTrue(x['possible_truncation'])
            self.assertEqual(x['skipped'],1)
            self.assertEqual(len(x['records']),1)
    def test_units(self):
        with patch.object(s,'_pair',return_value=(self.record,self.detail)):
            x=s.get_activity_quality('test')
            self.assertEqual(x['start_local'][:10],'2025-05-06')
            self.assertEqual(x['active_s'],620)
            self.assertEqual(len(s.get_activity_splits('test')['splits']),3)
    def test_mismatch(self):
        self.record.distance=3000
        self.assertFalse(q.splits(self.record,self.detail)['splits'])
        with self.assertRaises(ValueError):q.splits(self.record,self.detail,0)
class TestSecure(unittest.TestCase):
    def setUp(self):
        import tempfile
        import manage_auth
        self.m=manage_auth
        self.v=s.vault
        self.a=self.v.normalized('Bearer test-only-A','mock-client')
        self.b=self.v.normalized('Bearer test-only-B','mock-client')
        import uuid, shutil
        tmp=Path(tempfile.gettempdir())/('dsh-hw-test-'+uuid.uuid4().hex)
        tmp.mkdir()
        self.addCleanup(shutil.rmtree,tmp)
        self.file=tmp/'v'
        def fake(data,decrypt=False):
            return data[::-1] # isolated simulation, never called by the actual service
        for p in (patch.object(self.v,'location',return_value=self.file),patch.object(self.v,'_crypt',side_effect=fake),patch.dict(os.environ,{'DSH_HW_AUTH_MODE':'community-dpapi','HTC_AUTHORIZATION':'old','HTC_CLIENT_ID':'stale'})):
            p.start()
            self.addCleanup(p.stop)
    def test_no_silent_fallback(self):
        self.assertEqual(s.auth_status()['status'],'missing')
        with self.assertRaises(ValueError):s.build_htc_headers()
    def test_hot_update(self):
        self.v.save(self.a)
        self.assertEqual(s.build_htc_headers(),self.a)
        with patch.object(self.m,'verify',return_value='activity_endpoint_ok'):
            self.m.update(*self.b.values())
        self.assertEqual(s.build_htc_headers(),self.b)
        self.file.unlink()
        self.assertEqual(s.auth_status()['status'],'missing')
    def test_bad_input(self):
        for x in ['Bearer Bearer demo','demo','Bearer <placeholder>','Bearer a\rb']:
            with self.assertRaises(self.v.VaultError):self.v.normalized(x,'mock')
    def test_no_overwrite(self):
        self.v.save(self.a)
        for state in ['reauthorize','forbidden','rate_limited','probe_failed','unknown_response']:
            with patch.object(self.m,'verify',return_value=state):
                self.assertEqual(self.m.update(*self.b.values()),state)
            self.assertEqual(self.v.load(),self.a)
    def test_damaged(self):
        self.file.write_bytes(b'garbage')
        self.assertEqual(s.auth_status(True)['status'],'storage_error')
        with self.assertRaises(self.v.VaultError):s.build_htc_headers()
    def test_no_leak(self):
        self.v.save(self.a)
        with patch.object(s,'create_htc_client') as create:
            self.assertEqual(s.auth_status()['status'],'configured_unverified')
            create.assert_not_called()
            create.return_value.query_activity_records.side_effect=s.HTCHTTPError(401,'unused')
            status=s.auth_status(True)
            self.assertIn('manage-auth.cmd',status['action'])
            self.assertNotIn('test-only',str(status))
            create.assert_called_once()
    def test_failed_replace(self):
        self.v.save(self.a)
        with patch.object(os,'replace',side_effect=OSError):
            with self.assertRaises(OSError):self.v.save(self.b)
        self.assertEqual(self.v.load(),self.a)
        self.assertEqual(list(self.file.parent.iterdir()),[self.file])
    def test_legacy(self):
        self.v.save(self.a)
        with patch.dict(os.environ,{'DSH_HW_AUTH_MODE':'legacy-env'}):
            self.assertEqual(s.build_htc_headers()['Authorization'],'old')

if __name__=='__main__':unittest.main(testRunner=unittest.TextTestRunner(stream=sys.stdout))
