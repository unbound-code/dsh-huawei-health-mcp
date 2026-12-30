# dsh-huawei-health-mcp · 华为运动健康连接器 v2.1.0

在 Windows 上把华为运动健康接入 DeepSeek Harness，按需查询训练、睡眠与恢复数据。可单独使用，也可搭配 [dsh-running-club](https://github.com/unbound-code/dsh-running-club)。只使用高驰或佳明无需安装。本项目面向中国区服务，非官方接口可能随服务变化。

## 更新授权时只填 Bearer

首次使用或本机存档已清除、无法读取时，在授权窗口填写 Authorization 和 x-client-id。以后同一账号和客户端只需粘贴完整的 `Bearer ` 加令牌值，点击“验证并加密保存”。窗口不会回显已保存的 ID。切换账号或客户端时，勾选“同时更换 x-client-id”，填写同一条成功请求的两项新值。验证不通过不会替换原存档。无需先清除授权，也不要将任何凭证发给模型。

## 第一次使用

1. 安装 Windows x64 Python 3.12（包含 Tcl/Tk 和 pip），解压到可长期保留的目录，双击 **一键安装.cmd**。
2. 在 Harness 注册脚本生成的 **local/dsh-huawei-health-mcp**。升级换路径时先移除旧注册，不删除旧目录。
3. 双击 **华为授权管理.cmd**，按[首次授权](首次授权.md)在自己的电脑上填写本人的网页会话信息。从公开版 2.0.4 升级时，同机同用户可先检查原存档。请勿发送任何授权值、完整请求或截图。
4. 新会话中说“只检查华为服务和本机授权状态，probe=false，不读取训练记录”。服务正常与账号授权有效分开判断。要联网验证时再明确允许 auth_status(probe=true)。

| 看到的状态 | 怎么处理 |
|---|---|
| ready | 本地服务已启动，仍需查看 authorization |
| missing / storage_error | 首次配置，或检查当前 Windows 用户和本地存档 |
| configured_unverified | 可以读取本机存档，本次没有联网核验 |
| activity_endpoint_ok | 本次活动接口验证通过，其他接口可能有独立权限 |
| 401 / reauthorize | 重新登录网页，在授权管理里验证并更新，再重新查询。无法自动续期 |

[安装、修复与回滚](安装说明.md) · [授权与隐私](个人授权.md) · [更新记录](CHANGELOG.md)

## 可以怎么问

- “检查华为连接，先离线诊断。如果确实需要更新，请先问我，再打开本机授权窗口。”

- “先查近两周活动覆盖情况，告诉我哪些天可能缺数据，再比较两个训练周。”
- “检查上次跑步的采样空档，再按公里列分段，区分原生数据和估算。”
- “列出最近几晚的主睡眠、静息心率和 HRV，缺失的不要补零。”

## 23 项工具

新增五项会话工具。详细用法见[会话授权与终端验收](会话授权.md)。

| 工具 | 功能 |
|---|---|
| get_connector_info | 版本、系统和运行环境 |
| diagnose_connection | 综合诊断，默认不联网 |
| check_auth_storage | 模拟存储测试，不碰正式授权文件 |
| open_auth_manager | 经本人同意后打开本机窗口，授权值不通过聊天传递 |
| get_auth_progress | 查看当前服务打开的窗口进度，保存后可重试原查询 |

原有 18 项工具继续提供。

其中上游提供 14 项，另有以下 4 项数据与授权扩展。

| 工具 | 用法与限制 |
|---|---|
| auth_status | 配置状态与可选在线验证。verified 只代表单个活动接口请求成功，无剩余时长推断 |
| get_training_coverage | 按自然日统计，默认 UTC+8，含未结束的今天。limit ≤ 100，达到上限提示截断；不按类型自动认定为跑步 |
| get_activity_quality | activity_id 必填。时差、心率空档、首末速度样本偏移、原生段数，提供 reference_m 时附距离差 |
| get_activity_splits | step_m 默认 1000，范围100–50000。明确米秒的分段优先，累计距离插值其次，最后使用速度梯形积分 |

原有工具按功能分组：health_check；get_recent_activities、get_activity_detail、get_training_summary、get_session_metrics；get_training_period_summary、get_training_period_comparison、get_training_weekly_trend、get_training_weekly_trend_delta；get_sleep_records、get_resting_heart_rate、get_hrv_stats；get_athletic_performance、get_personal_bests。

## 字段与已知限制

- active_time 和 active_time_ms 为毫秒，avg_pace 为秒/公里，distance 为米。质量报告 active_s、elapsed_s 为秒，二者差可能来自暂停或记录偏差。活动和采样时间原始单位不同，解析后用 UTC。自然日工具可指定 utc_offset_min，跨夏令时需分别核对。
- go_bed_time 可能缺失，sleep_type 数字语义暂未确认。设备负荷、状态、疲劳和跑力不作为医学诊断。旧 pace_map 兼容字段仍可能为空，请使用新分段工具。
- 原生候选为 activitySummary 或其 paceSummary 内含 distanceMeters 和 durationSeconds 的 splits、paceMap、laps 数组。仅在段长和总长核对通过时采用。此格式及累计距离采集器为兼容分支，尚未由本人设备确认，缺字段自动回退。原始详情默认只请求上游的常用采集器，未必有累计距离。
- 重建须有设备总距离，最大采样空档 ≤10 秒，首尾偏移及运动时差 ≤5 秒，距离误差不超过 5 米和 3% 中较大者。工程阈值不代表设备精度。结果以首个样本为起点，不跨明显暂停，不强制把距离调平。短暂漏点或并行采集器仍可造成误差。详情定位只看最多50条，扩大日期范围不一定找到老记录。
- setup.ps1 生成本地绝对路径，local 已排除在 Git 之外。服务无登录、抓取浏览器凭证或自动续期功能。上游测试和开发文档保留在 upstream，使用本版以此处为准。

## 来源与致谢

我最初通过 [yinxu-xiong 的 huawei-training-camp-mcp-connector](https://github.com/yinxu-xiong/huawei-training-camp-mcp-connector) 学习华为运动健康的 MCP 接入。本项目基于其开源代码修改，感谢原作者提供实现和教程。保留[上游许可声明](upstream/LICENSE)，本版独立维护，与设备厂商没有官方隶属关系。


## 发布与隐私

只发布干净源码。运行生成的 local、虚拟环境、日志、授权存档和导出数据不要提交。工具结果会进入宿主会话，分享前检查时间、活动标识和定位信息。上游 README 仅供开发参考，本版安装以本页为准。
