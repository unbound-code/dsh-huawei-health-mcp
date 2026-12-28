"""Community Windows profile. No network, no browser or environment credentials here."""
import ctypes
import json
import os
from pathlib import Path
import re
import tempfile

class VaultError(Exception):
    pass

def location():
    folder = os.getenv('LOCALAPPDATA')
    if not folder or not Path(folder).is_absolute():
        raise VaultError('无法定位当前用户的本地目录')
    return Path(folder)/'DSHRunningCommunity'/'Huawei'/'auth-v1.dpapi'

def enabled():
    return os.getenv('DSH_HW_AUTH_MODE') == 'community-dpapi'

def normalized(token, client):
    if not isinstance(token, str) or not isinstance(client, str):
        raise VaultError('请输入两项本人授权信息')
    token, client = token.strip(), client.strip()
    if not re.fullmatch(r'Bearer [!-~]{1,16384}', token, re.I):
        raise VaultError('第一项须为 Bearer 加一个空格和完整令牌，不含字段名或引号')
    if not re.fullmatch(r'[!-~]{1,512}',client) or client.lower().startswith('x-client-id:'):
        raise VaultError('第二项仅填写客户端标识的值')
    if any(c in token+client for c in ('"', "'", '<', '>')):
        raise VaultError('不要带引号、占位符或换行')
    return {'Authorization':'Bearer '+token[7:], 'x-client-id':client}

def _crypt(data, decrypt=False):
    if os.name!='nt' or not data:
        raise VaultError('仅支持 Windows 当前用户加密')
    from ctypes import wintypes as w
    class Blob(ctypes.Structure):
        _fields_=[('cbData',w.DWORD),('pbData',ctypes.POINTER(ctypes.c_ubyte))]
    buf=(ctypes.c_ubyte*len(data)).from_buffer_copy(data)
    src,dest=Blob(len(data),buf),Blob()
    lib=ctypes.WinDLL('crypt32.dll',use_last_error=True)
    f=lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    ptr=ctypes.POINTER(Blob)
    f.argtypes=[ptr,ctypes.c_void_p,ptr,ctypes.c_void_p,ctypes.c_void_p,w.DWORD,ptr]
    f.restype=w.BOOL
    free=ctypes.WinDLL('kernel32.dll').LocalFree
    free.argtypes=[ctypes.c_void_p]
    free.restype=ctypes.c_void_p
    try:
        # CRYPTPROTECT_UI_FORBIDDEN only. Never CRYPTPROTECT_LOCAL_MACHINE.
        if not f(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dest)):
            raise VaultError('Windows 无法处理本机授权，请使用原 Windows 用户或重新授权')
        return ctypes.string_at(dest.pbData,dest.cbData)
    finally:
        ctypes.memset(buf,0,len(data))
        if dest.pbData:
            ctypes.memset(dest.pbData,0,dest.cbData)
            free(dest.pbData)

def _decode(raw):
    obj=json.loads(_crypt(raw,True))
    if obj['version']!=1:
        raise VaultError('授权格式版本不支持')
    return normalized(obj['Authorization'],obj['x-client-id'])

def load():
    try:
        raw=location().read_bytes()
    except FileNotFoundError:
        return None
    except Exception:
        raise VaultError('无法读取本机授权文件') from None
    try:
        return _decode(raw)
    except Exception:
        raise VaultError('本机授权不可解密，请在原 Windows 账户中打开授权管理重新配置') from None

def save(headers):
    h=normalized(headers['Authorization'],headers['x-client-id'])
    raw=_crypt(json.dumps(dict(version=1,**h)).encode())
    if _decode(raw)!=h:
        raise VaultError('加密回读失败，没有覆盖原文件')
    dest=location()
    dest.parent.mkdir(parents=True,exist_ok=True)
    name=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as tmp:
            name=tmp.name
            tmp.write(raw)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(name,dest)
    finally:
        if name:
            Path(name).unlink(missing_ok=True)

def local_status():
    try:
        return 'configured_unverified' if load() else 'missing'
    except VaultError:
        return 'storage_error'
