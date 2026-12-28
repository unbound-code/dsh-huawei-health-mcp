"""Local interactive management only. Never expose these actions as MCP tools."""
import sys
import webbrowser
from src.huawei_health_mcp import private_auth as vault

MESSAGES={
 'missing':'没有保存授权。打开官网并填写本人的两项授权信息。',
 'configured_unverified':'已加密保存，可在当前用户下读取。尚未联网验证。',
 'storage_error':'无法解密。请检查 Windows 账户，或重新配置。',
 'activity_endpoint_ok':'活动接口已验证。不必重启 Harness，可重新发起查询。',
 'reauthorize':'401 授权失效或有误。请在官网重新登录后更新两项信息。',
 'forbidden':'403 访问被拒，请检查本人账号、数据权限及服务区域。',
 'rate_limited':'429 请求过多，请稍后再试。',
 'probe_failed':'连接未成功，请检查网络或服务，未写入任何新信息。',
 'unknown_response':'接口响应格式与预期不符，未确认授权。'
}

def verify(h):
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

def update(token,client):
    h=vault.normalized(token,client)
    state=verify(h)
    if state=='activity_endpoint_ok':
        vault.save(h)
    return state

def main():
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
    status=tk.StringVar(value=MESSAGES[vault.local_status()])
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
    client=entry('x-client-id 值（同一次授权）')
    label('点击验证会访问一次华为活动接口，最多查询一条记录。验证通过才替换旧值。')
    bar=ttk.Frame(area)
    bar.pack(anchor='w',pady=8)
    def clear():
        for f in (token,client):
            f.delete(0,tk.END)
    def act(mode):
        try:
            if mode=='delete':
                if messagebox.askyesno('清除本机授权','仅删除本机加密文件，不会注销华为账号。确认清除？'):
                    vault.location().unlink(missing_ok=True)
                    clear()
                    status.set(MESSAGES['missing'])
                return
            status.set('正在验证，请稍候…')
            root.update_idletasks()
            if mode=='update':
                state=update(token.get(),client.get())
                if state=='activity_endpoint_ok':
                    clear()
            else:
                h=vault.load()
                state=verify(h) if h else 'missing'
            status.set(MESSAGES[state])
        except vault.VaultError as e:
            status.set(str(e))
        except Exception:
            status.set('操作失败。请检查安装依赖、网络与本地目录权限。')
    for title,mode in [('验证并加密保存','update'),('检查已保存授权','check'),('清除本机授权','delete')]:
        ttk.Button(bar,text=title,command=lambda m=mode:act(m)).pack(side='left',padx=3)
    label('更新后重新发起查询即可。请勿把授权信息发送到聊天、日志或录屏。')
    root.mainloop()

if __name__=='__main__':
    if sys.platform!='win32':
        sys.exit('请在 Windows 运行。')
    main()
