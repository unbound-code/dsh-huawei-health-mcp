"""Windows offline test. Never reads a real store or contacts a service."""
from pathlib import Path
import sys
import tempfile, shutil, uuid
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'upstream'))
from src.huawei_health_mcp import private_auth as vault

def check():
    import tkinter
    tkinter.Tcl()
    temp=Path(tempfile.gettempdir())/('dsh-hw-check-'+uuid.uuid4().hex)
    temp.mkdir()
    try:
        f=Path(temp)/'test.dpapi'
        with patch.object(vault,'location',return_value=f):
            demo=vault.normalized('Bearer offline-demo-not-a-token','local-demo')
            vault.save(demo)
            if b'offline-demo' in f.read_bytes() or demo!=vault.load():
                raise RuntimeError('DPAPI roundtrip failed')
            f.write_bytes(b'bad')
            if vault.local_status()!='storage_error':
                raise RuntimeError('invalid store was accepted')
    finally:
        shutil.rmtree(temp)
    print('Windows local encryption check passed (offline).')

if __name__=='__main__':
    if '--worker' in sys.argv:
        check()
    else:
        import subprocess
        try:
            sys.exit(subprocess.run([sys.executable,'-B',__file__,'--worker'],timeout=25).returncode)
        except subprocess.TimeoutExpired:
            sys.exit('本机加密自检超时，请用 Windows 桌面终端重试。')
