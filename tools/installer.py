"""Community Huawei Windows installer. Standard library bootstrap, no real account calls."""
import argparse, datetime, hashlib, json, os, platform, re, shutil, subprocess, sys, time, uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
UP=ROOT/'upstream'
TOOLS=ROOT/'tools'
LOCAL=ROOT/'local'
VENV=UP/'.venv'
PY=VENV/'Scripts/python.exe'
LOCK=ROOT/'requirements-win.lock'
MANIFEST=ROOT/'COMPONENT-SHA256.txt'
BUNDLE='dsh-huawei-health-mcp'
LOG=None
class Problem(Exception): pass

def say(message):
    print(message,flush=True)
    if LOG:
        with LOG.open('a',encoding='utf-8') as f:
            f.write(datetime.datetime.now().isoformat(timespec='seconds')+' '+message+'\n')

def invoke(args,timeout,tag,*,optional=False,cwd=ROOT,extra=None):
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('HTC_','DSH_HW_','PYTHONPATH','PYTHONHOME'))}
    env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',FASTMCP_CHECK_FOR_UPDATES='off',PIP_DISABLE_PIP_VERSION_CHECK='1',PIP_NO_INPUT='1')
    if extra:env.update(extra)
    try:
        proc=subprocess.Popen(list(map(str,args)),env=env,cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    except OSError:
        if optional:return None
        raise Problem(tag+' 启动失败，检查路径和文件权限。') from None
    try:
        data=proc.communicate(timeout=timeout)[0]
    except (subprocess.TimeoutExpired,KeyboardInterrupt):
        if os.name=='nt':
            try: subprocess.run([str(Path(os.getenv('SystemRoot','C:/Windows'))/'System32/taskkill.exe'),'/PID',str(proc.pid),'/T','/F'],capture_output=True,timeout=6)
            except (OSError,subprocess.TimeoutExpired):pass
        if proc.poll() is None:proc.kill()
        try:proc.wait(timeout=4)
        except subprocess.TimeoutExpired:pass
        proc.stdout.close()
        raise Problem(f'{tag} 取消或超时（上限 {timeout} 秒）。请关闭占用程序，改用桌面终端；下载阶段请检查网络。') from None
    if proc.returncode:
        if optional:return None
        hint='请查看安装说明对应阶段。'
        if tag.startswith('依赖下载'):
            low=data.lower()
            hint='检查软件源、网络、代理、磁盘空间与 Python 版本，恢复后双击修复安装。'
            if b'certificate_verify_failed' in low:hint='证书验证失败，请检查系统时间和受信任证书。'
            elif b'proxyerror' in low:hint='代理连接异常，请检查本机代理设置。'
            elif b'no matching distribution' in low:hint='软件源没有匹配的安装包，请检查软件源、网络与 Python 架构。'
        raise Problem(f'{tag} 失败（退出码 {proc.returncode}）。'+hint)
    return data.decode('utf-8','replace').strip()

def verify_files():
    count=0
    for row in MANIFEST.read_text('utf-8').splitlines():
        digest,name=row.split('  ',1)
        p=(ROOT/name).resolve()
        if not p.is_relative_to(ROOT) or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:
            raise Problem('组件文件缺失或内容改变，请重新解压原始压缩包到新目录。')
        count+=1
    if count<10:raise Problem('清单不完整。')
    return count

def prepare(py,legacy):
    code="""import sys,platform,struct
assert sys.implementation.name=='cpython' and (3,12)<=sys.version_info[:2]<(3,15)
assert struct.calcsize('P')==8 and platform.machine().upper() in ('AMD64','X86_64')
print(platform.python_version())"""
    ver=invoke([py,'-I','-c',code],15,'解释器检查',optional=True)
    if not ver:raise Problem('需要标准 Windows x64 CPython 3.12、3.13 或 3.14。建议 3.12。')
    say('Python '+ver+'  x64')
    if not legacy and invoke([py,'-I','-c','import tkinter as t; r=t.Tk();r.withdraw();r.update_idletasks();r.destroy()'],20,'图形环境检查',optional=True) is None:
        raise Problem('无法启动 Tk 图形界面。请在 Windows 桌面运行，检查 Python 是否包含 Tcl/Tk。')

def deps_ready(py,lock):
    code="""from importlib.metadata import version
from pathlib import Path
import sys
for l in Path(sys.argv[1]).read_text('utf8').splitlines():
 if l and not l.startswith('#'):
  name,want=l.split('==')
  if version(name)!=want:sys.exit(1)
import fastmcp,httpx,pydantic,mcp,socksio"""
    return invoke([py,'-B','-c',code,lock],60,'版本核对',optional=True) is not None and invoke([py,'-m','pip','check'],60,'依赖核对',optional=True) is not None

def ensure_deps(py,lock,managed,repair=False):
    if invoke([py,'-m','pip','--version'],30,'pip 预检',optional=True) is None:
        if not managed:raise Problem('外部环境缺少 pip。取消 -Python 使用独立环境。')
        invoke([py,'-m','ensurepip','--upgrade'],120,'恢复 pip')
    if deps_ready(py,lock) and not (managed and repair):
        say('依赖完整，跳过下载。')
        return
    if not managed:raise Problem('依赖未通过核对，检查模式不会修改环境。请运行修复安装，或取消 -Python 重新安装。')
    say('正在从已配置的 pip 软件源获取固定依赖，最多等待 10 分钟。')
    args=[py,'-m','pip','install','--only-binary=:all:','--timeout','18','--retries','2','-r',lock]
    if repair:args.append('--force-reinstall')
    invoke(args,600,'依赖下载与安装')
    if not deps_ready(py,lock):raise Problem('依赖复核失败，请运行修复安装或在新文件夹重新解压。')

def managed_python(repair):
    if VENV.is_symlink() or (hasattr(VENV,'is_junction') and VENV.is_junction()):
        raise Problem('发现外部环境链接，请使用新的解压目录。')
    if VENV.exists() and not (VENV/'pyvenv.cfg').is_file():
        if not repair:raise Problem('发现未完成的 .venv，请关闭旧服务，运行修复安装。')
        VENV.rename(UP/('.venv-incomplete-'+uuid.uuid4().hex[:10]))
    if PY.is_file() and repair and invoke([PY,'-I','-c','import tkinter,venv,sys;assert (3,12)<=sys.version_info[:2]<(3,15)'],15,'环境检查',optional=True) is None:
        VENV.rename(UP/('.venv-invalid-'+uuid.uuid4().hex[:10]))
    if PY.is_file() and invoke([PY,'-I','-c','import sys;assert sys.prefix!=sys.base_prefix'],15,'现有环境',optional=True) is not None:
        return PY
    if VENV.exists():
        if not repair:raise Problem('独立环境失效，请关闭旧服务并运行修复安装。')
        VENV.rename(UP/('.venv-invalid-'+uuid.uuid4().hex[:10]))
    invoke([sys.executable,'-I','-c','import ensurepip,venv'],15,'venv 和 ensurepip 预检')
    invoke([sys.executable,'-I','-m','venv',VENV],180,'创建独立环境')
    return PY

def config(py,legacy):
    text=(TOOLS/'patch.template.yml').read_text('utf8')
    if legacy:text=text.replace("'community-dpapi'","'legacy-env'")
    else:text=re.sub(r'(?m)^ +HTC_[A-Z_]+:.*$','',text)
    return re.sub('PYTHON_PATH|UPSTREAM_DIR',lambda m:str(py if m[0]=='PYTHON_PATH' else UP).replace("'","''"),text)

def publish(py,legacy):
    dest=LOCAL/BUNDLE
    file=LOCAL/'python-path.txt'
    slot=LOCAL/('.stage-'+uuid.uuid4().hex)
    old=LOCAL/('.old-'+uuid.uuid4().hex)
    newpath=slot/'python-path.txt'
    try:
        shutil.copytree(ROOT/'bundle',slot/BUNDLE)
        (slot/BUNDLE/'cordis.patch.yml').write_text(config(py,legacy),'utf8')
        newpath.write_text(str(py),'utf8')
        if dest.exists():
            if dest.is_symlink() or not (dest/'package.json').is_file() or json.loads((dest/'package.json').read_text('utf-8-sig')).get('name')!=BUNDLE:
                raise Problem('目标目录不像原华为插件，已停止，请使用新的解压目录。')
            if (dest/'cordis.patch.yml').is_file():
                # No original lines or paths are copied. Keep a safe structural summary only.
                meta={'name':BUNDLE,'version':'unknown','transport':'stdio','secrets':'omitted'}
                v=json.loads((dest/'package.json').read_text('utf-8-sig')).get('version','')
                if re.fullmatch(r'\d+\.\d+\.\d+',str(v)):meta['version']=v
                (LOCAL/'previous-summary.json').write_text(json.dumps(meta),'utf8')
            dest.rename(old)
        try:
            (slot/BUNDLE).rename(dest)
            try:os.replace(newpath,file)
            except BaseException:
                dest.rename(slot/BUNDLE)
                raise
        except BaseException:
            if old.exists():old.rename(dest)
            raise
        if old.exists():
            try:shutil.rmtree(old)
            except OSError:say('旧生成目录未能清理，可能含旧配置。请关闭宿主后在本机检查 local，不要分享。')
    finally:
        if slot.exists():shutil.rmtree(slot,ignore_errors=True)

def local_status(py):
    result=invoke([py,'-B','-c','from src.huawei_health_mcp.private_auth import local_status;print(local_status())'],15,'本地授权检查',cwd=UP)
    return {'missing':'尚未授权。请双击华为授权管理.cmd，完成本人验证。','configured_unverified':'已保存且本机可读，尚未在线验证。','storage_error':'存档不可读，请检查 Windows 用户或重新授权。'}.get(result,'未确认，请打开授权管理检查。')

def selftest(py,legacy):
    if not legacy:
        say('本机加密检查（30 秒上限，使用临时假数据）')
        invoke([py,'-B',TOOLS/'check_local.py'],30,'Windows 加密自检')
        say('Windows DPAPI 回读正常。')
    invoke([py,'-B',TOOLS/'huawei_offline.py'],90,'离线测试')
    say('原有离线测试通过。')
    invoke([py,'-B',TOOLS/'session_test.py'],90,'会话授权回归')
    say('会话授权回归通过。')
    invoke([py,'-B',TOOLS/'verify_mcp.py','--python',py,'--cwd',UP],150,'MCP 协议测试')
    say('23 项工具已注册，未授权查询按预期被拒。')

def main():
    global LOG
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['install','repair','check','verify','auth'])
    parser.add_argument('--python',type=Path)
    parser.add_argument('--legacy',action='store_true')
    a=parser.parse_args()
    if a.action=='verify':
        say(f'校验通过，共 {verify_files()} 项组件文件。')
        return
    if sys.platform!='win32':raise Problem('仅适用于 Windows 桌面，请在本机运行。')
    if a.action=='auth':
        verify_files()
        if (LOCAL/BUNDLE/'cordis.patch.yml').is_file() and "'legacy-env'" in (LOCAL/BUNDLE/'cordis.patch.yml').read_text('utf8'):
            raise Problem('当前是环境变量兼容模式。请按兼容说明使用，或重新运行一键安装恢复加密模式。')
        py=Path((LOCAL/'python-path.txt').read_text('utf8').strip())
        if not py.is_file() or py.name.lower()!='python.exe':raise Problem('原解释器失效，请修复安装。')
        raise SystemExit(subprocess.call([py,'-B','-X','utf8',UP/'manage_auth.py'],cwd=UP))
    LOCAL.mkdir(exist_ok=True)
    import msvcrt
    guard=(LOCAL/'install.lock').open('a+b')
    try:msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:raise Problem('已有安装或检查在运行。请等待结束后重试。') from None
    LOG=LOCAL/'install.log'
    say('华为公开版 2.1.0 · '+a.action)
    say(f'[1/5] {verify_files()} 项组件文件校验通过。')
    if a.action=='check':
        py=Path((LOCAL/'python-path.txt').read_text('utf8').strip())
        patch=(LOCAL/BUNDLE/'cordis.patch.yml').read_text('utf8')
        a.legacy="'legacy-env'" in patch
        if patch!=config(py,a.legacy):raise Problem('路径或配置已变化，请修复安装。')
    else:
        if (LOCAL/BUNDLE).exists():say('已有本地注册目录，请确保已停用华为插件并退出 Harness。')
        powershell=Path(os.environ.get('SystemRoot','C:/Windows'))/'System32/WindowsPowerShell/v1.0/powershell.exe'
        scan="$ErrorActionPreference='Stop'; if(Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*src.huawei_health_mcp.server*' }){'busy'}else{'clear'}"
        try:seen=invoke([powershell,'-NoProfile','-NonInteractive','-Command',scan],15,'进程检查',optional=True)
        except Problem:seen=None
        if seen=='busy':raise Problem('检测到华为 MCP 进程，请停用旧插件、完全退出 Harness 后重试。不会代你终止进程。')
        if seen!='clear':say('系统无法确认旧进程，请自行确保已关闭旧服务。')
        for folder in (UP,LOCAL):
            f=folder/('.probe-'+uuid.uuid4().hex)
            with f.open('xb'):pass
            f.unlink()
        if not a.python:prepare(sys.executable,a.legacy)
        py=a.python.resolve() if a.python else managed_python(a.action=='repair')
    say('[2/5] 核对运行环境及锁定版本。')
    prepare(py,a.legacy)
    ensure_deps(py,LOCK,a.action!='check' and not a.python,a.action=='repair')
    say('[3/5] 启动离线检查。')
    selftest(py,a.legacy)
    say('[4/5] 确认本地插件目录。')
    if a.action!='check':publish(py,a.legacy)
    say('[5/5] 安装与服务自检通过。请在 Harness 添加下方目录：')
    print(LOCAL/BUNDLE,flush=True)
    if a.python:say('你选择了外部解释器。请保留对应目录。')
    if not a.legacy:say('授权管理入口：华为授权管理.cmd')
    say('本机授权：'+('旧环境变量模式，请按兼容说明使用。' if a.legacy else local_status(py)))
    say('联网状态：未请求本人数据。手动验证请在授权管理点击“检查已保存授权”。')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        msg=str(exc) if isinstance(exc,Problem) else {
            PermissionError:'目录不可写或被占用。关闭旧服务，改用桌面和可写目录。',
            FileNotFoundError:'文件或解释器缺失，请完整解压、先安装或运行修复安装。'
        }.get(type(exc),'本机文件或环境异常。请用全新目录重试。')
        print('未完成：'+msg,flush=True)
        if LOG:
            try:
                with LOG.open('a',encoding='utf8') as f:f.write('失败 '+msg+'\n')
            except OSError:pass
        sys.exit(1)
