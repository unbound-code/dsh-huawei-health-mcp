"""Run from the DSH terminal. Only synthetic input, never restore or touch the real file."""
import sys, subprocess, time, uuid, os
from pathlib import Path
from unittest.mock import patch

def worker():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'upstream'))
    from src.huawei_health_mcp import private_auth as vault
    import manage_auth
    folder=vault.location().parent
    folder.mkdir(parents=True,exist_ok=True)
    output=folder/('dsh-test-'+uuid.uuid4().hex+'.dpapi')
    demo=vault.normalized('Bearer offline-only-demo','demo-id')
    if output.exists():raise RuntimeError()
    with patch.object(vault,'location',return_value=output),patch.object(manage_auth,'verify',return_value='activity_endpoint_ok'):
        try:
            start=time.monotonic()
            def report(stage):print(stage,flush=True)
            result=manage_auth.update(*demo.values(),progress=report)
            if result!='activity_endpoint_ok' or vault.load()!=demo:raise RuntimeError()
            print('PASS simulated online response + real DPAPI save: %.2fs'%(time.monotonic()-start),flush=True)
            start=time.monotonic()
            vault.save(vault.load(),report)
            if vault.load()!=demo or b'offline-only-demo' in output.read_bytes():raise RuntimeError()
            print('PASS resave: %.2fs'%(time.monotonic()-start),flush=True)
            demo['Authorization']='Bearer offline-only-rotated'
            if manage_auth.update(demo['Authorization'])!='activity_endpoint_ok' or vault.load()!=demo:
                raise RuntimeError()
            print('PASS token-only update with stored client ID',flush=True)
            before=output.read_bytes()
            with patch.object(os,'replace',side_effect=PermissionError):
                try:vault.save(demo)
                except PermissionError:pass
                else:raise RuntimeError()
            if before!=output.read_bytes():raise RuntimeError()
            print('PASS replace denied, previous ciphertext unchanged',flush=True)
        finally:output.unlink(missing_ok=True)

if __name__=='__main__':
    if sys.platform!='win32':sys.exit('Requires Windows, run in the DSH terminal.')
    if '--worker' in sys.argv:
        try:worker()
        except Exception as e:sys.exit('FAIL '+type(e).__name__)
    else:
        try:
            sys.exit(subprocess.run([sys.executable,'-B','-X','utf8',__file__,'--worker'],timeout=45).returncode)
        except subprocess.TimeoutExpired:sys.exit('TIMEOUT 45s. No live vault was used.')
