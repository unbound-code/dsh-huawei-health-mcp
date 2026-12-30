"""Local interactive management only. Only status codes are sent to the MCP service."""
import sys
import webbrowser, subprocess, json, queue, threading, time
from pathlib import Path
from src.huawei_health_mcp import private_auth as vault

MESSAGES={
 'missing':'没有保存授权。打开官网并填写本人的两项授权信息。',
 'configured_unverified':'已加密保存，可在当前用户下读取。尚未联网验证。',
 'storage_error':'无法解密。请检查 Windows 账户，或重新配置。',
 'activity_endpoint_ok':'活动接口已验证。不必重启 Harness，可重新发起查询。',
 'reauthorize':'401 授权失效或有误。请核对新 Bearer。若客户端已变，请勾选更换 x-client-id。',
 'forbidden':'403 访问被拒，请检查本人账号、数据权限及服务区域。',
 'rate_limited':'429 请求过多，请稍后再试。',
 'probe_failed':'连接未成功，请检查网络或服务，未写入任何新信息。',
 'unknown_response':'接口响应格式与预期不符，未确认授权。'
}

def _online(h):
    from src.huawei_health_mcp.client import HTCClient, HTCHTTPError
    from src.huawei_health_mcp.server import _default_time_range, _list_shape
    c=HTCClient(headers=h,timeout=10)
    try:
        start,end=_default_time_range(1)
        value=c.query_activity_records(start_time=start,end_time=end,limit=1)
        return 'activity_endpoint_ok' if _list_shape(value) else 'unknown_response'
    except HTCHTTPError as exc:
        return {401:'reauthorize',403:'forbidden',429:'rate_limited'}.get(exc.status_code,'probe_failed')
    except Exception:
        return 'probe_failed'
    finally:
        c.close()

def verify(h):
    # A private inherited pipe, no token arguments, logging, clipboard or environment.
    try:
        r=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).resolve()),'--verify-only'],
                         input=json.dumps(h).encode(),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         timeout=22,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        state=r.stdout.decode('ascii','ignore').strip()
        return state if not r.returncode and state in MESSAGES else 'probe_failed'
    except subprocess.TimeoutExpired:return 'verify_timeout'
    except OSError:return 'probe_failed'

class InvalidInput(ValueError):
    pass

def update(token,client=None,progress=lambda event: None):
    # None explicitly means reuse. A blank replacement must never fall back.
    if client is None:
        previous=vault.load()
        if not previous:
            return 'missing'
        client=previous['x-client-id']
    try:
        h=vault.normalized(token,client)
    except vault.VaultError:
        raise InvalidInput('invalid authorization fields') from None
    progress("verifying")
    state=verify(h)
    if state=='activity_endpoint_ok':
        vault.save(h,progress)
    return state

MESSAGES.update(waiting='等待本机操作', verifying='正在联网验证…', encrypting='正在加密授权…',
    saving='正在写入加密候选文件…', readback='正在核验候选文件…',
    saved='已验证并保存。可返回原会话继续查询。',checked='已验证现有授权，未修改存档。',
    verify_timeout='验证超时，未更改原文件。',save_timeout='写入超时，未替换原文件。请先检查存储。',
    invalid='请检查 Bearer 格式及窗口中要求填写的字段。',cleared='已清除本机授权。')

def emit(event):
    if '--session' in sys.argv:
        try:print(event,flush=True)
        except OSError:pass

def single_window():
    import ctypes
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    f=k.CreateMutexW
    f.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
    f.restype=ctypes.c_void_p
    handle=f(None,False,r'Local\DSHRunningCommunity_Huawei_Auth_v1')
    if not handle:raise OSError()
    return ctypes.get_last_error()!=183  # handle held until process exits

def main():
    if not single_window():
        emit('already_open')
        if '--session' not in sys.argv:
            from tkinter import messagebox
            messagebox.showinfo('华为授权','已有授权窗口，请查看任务栏。')
        return
    import tkinter as tk
    from tkinter import ttk,messagebox
    root=tk.Tk()
    root.title('华为运动健康  |  公开版授权管理')
    root.resizable(False,False)
    area=ttk.Frame(root,padding=24)
    area.pack()
    def label(s):
        ttk.Label(area,text=s,wraplength=560,justify='left').pack(anchor='w',pady=5)
    label('使用当前 Windows 用户的本机加密存储。已保存的值不会显示。')
    initial=vault.local_status()
    status=tk.StringVar(value=MESSAGES[initial])
    ttk.Label(area,textvariable=status,foreground='#135e80',wraplength=560).pack(anchor='w',pady=9)
    def website():
        webbrowser.open('https://health.cloud.huawei.com/TrainingCamp')
    ttk.Button(area,text='打开华为官网（本人登录）',command=website).pack(anchor='w')
    label('在本人网页中查看训练记录。此工具不会读取浏览器。详细步骤见包内说明。')
    def entry(title):
        label(title)
        e=ttk.Entry(area,width=62,show='*')
        e.pack(fill='x')
        return e
    token=entry('Authorization 完整值（保留 Bearer 和空格）')
    replace_id=tk.BooleanVar(value=False)
    switch=ttk.Checkbutton(area,text='换账号或客户端？同时更换 x-client-id',variable=replace_id)
    switch.pack(anchor='w',pady=4)
    line=ttk.Frame(area)
    line.pack(fill='x')
    hint=tk.StringVar()
    ttk.Label(line,textvariable=hint).pack(anchor='w',pady=4)
    client=ttk.Entry(line,width=62,show='*')
    def toggle():
        if replace_id.get():
            hint.set('请输入同一条请求的 x-client-id 值')
            client.pack(fill='x')
        else:
            client.delete(0,tk.END)
            client.pack_forget()
            hint.set('已保存 x-client-id，本次只需粘贴新的 Bearer。')
        root.after_idle(lambda:root.geometry(''))
    def setup_fields(reusable):
        replace_id.set(not reusable)
        switch.configure(state='normal' if reusable else 'disabled')
        toggle()
    switch.configure(command=toggle)
    setup_fields(initial=='configured_unverified')
    label('点击验证会访问一次华为活动接口，最多查询一条记录。验证通过才替换旧值。')
    bar=ttk.Frame(area)
    bar.pack(anchor='w',pady=8)
    def clear():
        for f in (token,client):
            f.delete(0,tk.END)
    buttons=[]
    events=queue.Queue()
    busy=False
    current='waiting'
    since=0
    def show(value):
        nonlocal current,since
        current=value
        since=time.monotonic()
        status.set(MESSAGES[value])
        emit(value)
    def run(mode,values):
        try:
            if mode=='update':
                state=update(*values,progress=lambda event:events.put(('progress',event)))
                if state=='activity_endpoint_ok':state='saved'
            else:
                h=vault.load()
                state=verify(h) if h else 'missing'
                if state=='activity_endpoint_ok':state='checked'
        except InvalidInput:state='invalid'
        except TimeoutError:state='save_timeout'
        except Exception:state='storage_error'
        events.put(('done',state))
    def poll():
        nonlocal busy
        while not events.empty():
            kind,state=events.get_nowait()
            show(state)
            if kind=='done':
                busy=False
                for btn in buttons:btn.configure(state='normal')
                for field in (token,client):field.configure(state='normal')
                if state in ('saved','checked'):setup_fields(True)
                elif state in ('missing','storage_error'):setup_fields(False)
                else:switch.configure(state=prior_switch)
                return
        if time.monotonic()-since>5:
            status.set(MESSAGES[current]+' 已等待超过 5 秒，请勿重复提交。')
        root.after(100,poll)
    prior_switch="normal"
    def act(mode):
        nonlocal busy,prior_switch
        if busy:return
        if mode=='delete':
            if messagebox.askyesno('清除本机授权','仅删除本机加密文件，不会注销华为账号。确认清除？'):
                try:
                    vault.location().unlink(missing_ok=True)
                    clear()
                    setup_fields(False)
                    show('cleared')
                except Exception:show('storage_error')
            return
        values=(token.get(),client.get() if replace_id.get() else None) if mode=='update' else ()
        prior_switch=str(switch.cget('state'))
        switch.configure(state='disabled')
        clear()
        for field in (token,client):field.configure(state='disabled')
        busy=True
        for btn in buttons:btn.configure(state='disabled')
        show('verifying')
        threading.Thread(target=run,args=(mode,values),daemon=True).start()
        root.after(100,poll)
    def close():
        if busy:
            status.set('处理尚未结束，请等结果返回再关闭。')
            return
        if current=='waiting':emit('cancelled')
        clear()
        root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    for title,mode in [('验证并加密保存','update'),('检查已保存授权','check'),('清除本机授权','delete')]:
        btn=ttk.Button(bar,text=title,command=lambda m=mode:act(m))
        btn.pack(side='left',padx=3)
        buttons.append(btn)
    label('更新后无需重启。请勿把授权信息发送到聊天、日志或录屏。')
    root.after(150,lambda:emit('waiting') if current=='waiting' else None)
    root.mainloop()

if __name__=='__main__':
    if '--verify-only' in sys.argv:
        try:
            h=json.loads(sys.stdin.buffer.read())
            print(_online(vault.normalized(h['Authorization'],h['x-client-id'])),flush=True)
        except Exception:print('probe_failed',flush=True)
    elif sys.platform!='win32':
        sys.exit('请在 Windows 运行。')
    else:
        try:main()
        except Exception:
            emit('unavailable')
            sys.exit('无法启动授权窗口，请使用当前用户的 Windows 桌面。')
