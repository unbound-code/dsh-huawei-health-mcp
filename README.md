# 华为运动健康桥接器 · dsh-huawei-health-mcp · v2.0.1

[接入准备](#接入准备) · [五步上手](#五步上手) · [试一次查询](#试一次查询) · [工具清单](#工具清单) · [常见问题](#常见问题)

想看上周跑了多少公里，或者检查昨天的间歇跑有没有漏记心率？这个连接器让 DeepSeek Harness 在你授权后读取华为运动健康数据。可以单独使用，也可搭配 [DSH Running Club](https://github.com/unbound-code/dsh-running-club)。

## 项目来源与致谢

我最初跟着 [yinxu-xiong](https://github.com/yinxu-xiong) 的 [huawei-training-camp-mcp-connector](https://github.com/yinxu-xiong/huawei-training-camp-mcp-connector) 学习华为运动健康的 MCP 接入。本连接器基于其开源代码修改，沿用上游的 14 项工具。感谢原作者公开实现和接入教程，也为这份说明提供了结构参考。

在此基础上，本版加入 DeepSeek Harness 安装脚本，以及授权状态、训练记录覆盖范围、活动数据质量和分段分析 4 项工具，共 18 项。原作者的许可声明见 [upstream/LICENSE](upstream/LICENSE)。本版本独立维护，与设备厂商没有官方隶属关系。

## 接入准备

先确认最近一次运动已同步到华为运动健康。以下步骤面向 Windows、Python 3.12+ 和支持本地插件的 Harness。安装与离线自检无需个人授权，读取记录需要本人有效授权。**本版使用进程环境变量，请按下文配置，不要混用上游其他版本的凭证管理命令。**

| 手表平台 | 数据来源 | 接入方式 |
|---|---|---|
| 高驰 COROS | [官方 MCP 接入指南](https://github.com/coroslab/COROS-MCP/blob/main/docs/zh/getting-started.md) | 在支持远程 MCP 和授权的客户端添加服务，按账号区域登录。中国大陆用 `https://mcpcn.coros.com/mcp`，其他区域参照官方指南。 |
| 佳明 Garmin | 社区 MCP 示例 · [中国区](https://github.com/xinyuxinyuxintaihaohao/garmin-cn-mcp) · [国际版](https://github.com/angel-georgiev/Garmin-MCP) | 已连接即可沿用。首次配置先核对账号区域、代码与授权方式，按所选项目说明启动服务并在宿主注册。 |
| 华为运动健康 | [华为运动健康桥接器](https://github.com/unbound-code/dsh-huawei-health-mcp) | 单独下载华为源码包，按其 README 运行 setup.ps1 并导入生成的本地插件。 |

仅使用高驰或佳明的跑友可跳过以下步骤。

## 五步上手

### 1. 下载源码

在本仓库选择 **Code → Download ZIP**。解压到固定可写目录，在包含 setup.ps1 的目录打开 PowerShell。若已安装合集中的旧连接器，先保留旧目录和虚拟环境。新服务自检成功后停用旧注册，再导入新目录并重启宿主，避免重名。回滚时停用新版并重新导入原目录。

### 2. 运行安装脚本

Windows 需要 Python 3.12+。安装依赖需要网络。可运行下列脚本，它优先使用本包 .venv，其次尝试旧默认工作区已配好的环境，否则创建虚拟环境安装依赖。使用自定义解释器时请提供装好依赖的 python.exe 路径。

```powershell
.\setup.ps1
# 指定已有解释器时改用
# .\setup.ps1 -Python 'D:\已有环境\Scripts\python.exe'
```

脚本会在无凭证子进程里启动服务、枚举 18 项工具、测试 health_check 和缺少授权时的错误。

### 3. 导入连接器

自检成功后在插件管理中选择脚本输出的 **local\dsh-huawei-health-mcp**。bundle 是生成模板。移动目录后重新运行脚本并重新注册。旧环境被复用时请保留它。安装失败可用虚拟环境的 python.exe 执行 `-m pip install -r upstream\requirements.txt` 后重试。Python 启动器存在但未注册解释器时请直接传 -Python。

### 4. 配置本机授权

连接器沿用当前用户合法取得的 HTC_AUTHORIZATION 和 HTC_CLIENT_ID，另有可选 HTC_VERSION 和 HTC_COOKIE。只在本机配置，勿写入聊天、代码、录屏或仓库。之前已配好的可继续使用。未配置者可跳过联网功能。需要临时设置时，在 Windows PowerShell 中完全退出宿主后运行附带的启动脚本，输入自己的有效授权信息。该脚本不读取浏览器，也不会刷新授权。

```powershell
.\start-local.ps1 -Harness 'D:\ds\DeepSeek Harness.exe'
```

### 5. 验证服务与账号

在新会话中先调用 `mcp__huawei__health_check`，再调用 `mcp__huawei__auth_status`。前者检查服务是否响应，后者默认只检查本机配置。需要验证联网权限时，在确认授权后再设置 `probe=true`。一次成功只说明被测接口当时可访问。

## 试一次查询

> 只读最近 7 天的华为运动记录，按跑步项目筛选。列出日期、距离和移动时间，告诉我是否可能有遗漏。不要读取轨迹，也不要写入档案。

先对照 App 中的一次活动。日期和距离一致后，可以继续问：

> 检查这次跑步有没有心率空档。按公里列出分段，注明是原始分段还是根据采样重建的。数据不足时请说明原因。

## 工具清单

保留上游 14 项，新增 4 项。所有工具在 Harness 中使用 mcp__huawei__ 前缀。

| 工具 | 用法与限制 |
|---|---|
| auth_status | 配置状态与可选在线验证。verified 只代表单个活动接口请求成功，无剩余时长推断 |
| get_training_coverage | 按自然日统计，默认 UTC+8，含未结束的今天。limit ≤ 100，达到上限提示截断；不按类型自动认定为跑步 |
| get_activity_quality | activity_id 必填。时差、心率空档、首末速度样本偏移、原生段数，提供 reference_m 时附距离差 |
| get_activity_splits | step_m 默认 1000，范围100–50000。明确米秒的分段优先，累计距离插值其次，最后使用速度梯形积分 |

原有工具按功能分组：health_check；get_recent_activities、get_activity_detail、get_training_summary、get_session_metrics；get_training_period_summary、get_training_period_comparison、get_training_weekly_trend、get_training_weekly_trend_delta；get_sleep_records、get_resting_heart_rate、get_hrv_stats；get_athletic_performance、get_personal_bests。

## 常见问题

| 现象 | 处理方式 |
|---|---|
| 找不到工具 | 确认导入的是生成的 local 子目录。新建会话后仍不可用，检查插件状态和脚本自检结果。 |
| 服务正常却读不到数据 | 先核对账号、同步状态和日期范围。服务在线不代表授权有效。 |
| 401、403 或 429 | 401 更新授权后彻底退出并重启宿主，403 检查访问权限，429 稍后重试。工具无法预测凭证何时过期。 |
| 分段与手表有差异 | 检查来源、暂停和采样空档。重建结果只作估算，具体限制见下文。 |

## 字段与已知限制

- active_time 和 active_time_ms 为毫秒，avg_pace 为秒/公里，distance 为米。质量报告 active_s、elapsed_s 为秒，二者差可能来自暂停或记录偏差。活动和采样时间原始单位不同，解析后用 UTC。自然日工具可指定 utc_offset_min，跨夏令时需分别核对。
- go_bed_time 可能缺失，sleep_type 数字语义暂未确认。设备负荷、状态、疲劳和跑力不作为医学诊断。旧 pace_map 兼容字段仍可能为空，请使用新分段工具。
- 原生候选为 activitySummary 或其 paceSummary 内含 distanceMeters 和 durationSeconds 的 splits、paceMap、laps 数组。仅在段长和总长核对通过时采用。此格式及累计距离采集器为兼容分支，尚未由本人设备确认，缺字段自动回退。原始详情默认只请求上游的常用采集器，未必有累计距离。
- 重建须有设备总距离，最大采样空档 ≤10 秒，首尾偏移及运动时差 ≤5 秒，距离误差不超过 5 米和 3% 中较大者。工程阈值不代表设备精度。结果以首个样本为起点，不跨明显暂停，不强制把距离调平。短暂漏点或并行采集器仍可造成误差。详情定位只看最多50条，扩大日期范围不一定找到老记录。
- setup.ps1 生成本地绝对路径，local 已排除在 Git 之外。服务无登录、抓取浏览器凭证或自动续期功能。上游测试和开发文档保留在 upstream，使用本版以此处为准。

## 开发与发布

从项目根目录在 Python 3.12 虚拟环境内运行以下命令。第一步需要联网，后续自检无需个人账户。

```powershell
python -m pip install -r upstream/requirements.txt pytest
python tests/huawei_offline.py
python tools/verify_mcp.py --python (Get-Command python).Source
Push-Location upstream
try { python -m pytest tests -q } finally { Pop-Location }
```

发布时用独立仓库 dsh-huawei-health-mcp，保留 .github、.gitignore 和许可证。不要上传 local、虚拟环境、环境变量、活动数据或日志。进程环境可能被其他插件读取，工具结果可能发送到模型服务。录屏请使用模拟数据并关闭真实授权。

## 许可

本版与上游许可声明均收录于 [LICENSE](LICENSE)。
