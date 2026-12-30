"""One GUI per service. Only allowlisted status values leave the local window."""
import os, sys, subprocess, threading, time
from pathlib import Path
from . import private_auth as vault, __version__

ROOT=Path(__file__).resolve().parents[2]
EVENTS=set('waiting verifying encrypting saving readback saved checked missing invalid storage_error save_timeout verify_timeout reauthorize forbidden rate_limited probe_failed unknown_response cancelled already_open unavailable cleared'.split())
ACTIVE={'starting','waiting','verifying','encrypting','saving','readback'}
guard=threading.Condition()
process=None
state='idle'
started=0

def info():
    return dict(version=__version__,tools=23,system=sys.platform,python=sys.version.split()[0],
                auth_mode='windows_dpapi' if vault.enabled() else 'legacy_env',
                setup='同机同用户沿用公开版加密存档。更换插件目录需重新注册，更新授权无需重启。')

def check_storage():
    if os.getenv('DSH_HW_PROBE_OFFLINE')=='1':return {'status':'offline_test'}
    if sys.platform!='win32' or not vault.enabled():return {'status':'unsupported'}
    try:
        worker=ROOT.parent/'tools'/'check_local.py'
        r=subprocess.run([sys.executable,'-B',str(worker),'--worker','--same-dir'],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         timeout=24,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        return {'status':'storage_ok' if r.returncode==0 else 'storage_failed','synthetic':True}
    except subprocess.TimeoutExpired:return {'status':'storage_timeout'}
    except OSError:return {'status':'storage_failed'}

def progress(wait_seconds=0):
    if not isinstance(wait_seconds,int) or not 0<=wait_seconds<=10:
        raise ValueError('等待范围为 0 至 10 秒')
    with guard:
        old=state
        if wait_seconds and old in ACTIVE:
            guard.wait_for(lambda:state!=old,timeout=wait_seconds)
        result=dict(status=state,window_running=process is not None)
        if state=='starting' and time.monotonic()-started>10:
            result['action']='未确认窗口显示，请检查桌面任务栏。若无窗口可用桌面授权管理。'
        if state in ('unavailable','already_open'):
            result['action']='查看已有桌面窗口；无窗口时双击华为授权管理.cmd，完成后重新检查授权。'
        if state=='saved':result['action']='已验证并保存。仅重试此次已获授权的原只读查询一次。'
        return result

def watch(p):
    global state,process
    try:
        with p.stdout as stream:
            for line in stream:
                event=line.strip()
                if event in EVENTS:
                    with guard:
                        state=event
                        guard.notify_all()
    finally:
        p.wait()
        with guard:
            if state in ACTIVE:state='unavailable'
            process=None
            guard.notify_all()

def launch(confirmed=False):
    global state,process,started
    if confirmed is not True:return {'status':'confirmation_required'}
    if not vault.enabled() or sys.platform!='win32' or os.getenv('DSH_HW_PROBE_OFFLINE')=='1':
        return {'status':'unsupported'}
    with guard:
        if process is not None:return {**progress(),'reused':True}
        try:
            process=subprocess.Popen([sys.executable,'-B','-X','utf8',str(ROOT/'manage_auth.py'),'--session'],
                cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                text=True,encoding='utf8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except OSError:
            state='unavailable'
            return progress()
        state='starting'
        started=time.monotonic()
        threading.Thread(target=watch,args=(process,),daemon=True).start()
        return progress()
