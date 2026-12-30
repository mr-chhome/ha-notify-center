<p align="center">
  <img src="custom_components/ch_notify/brand/icon.png" width="104" alt="Notify 2.1.3 — 家庭通知中心图标">
</p>

<h1 align="center">Notify 2.1.3 — 家庭通知中心 · Home Assistant</h1>

<p align="center">
  <strong>简体中文</strong> · <a href="README.en.md">English</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/版本-v2.1.3-2563eb?style=flat" alt="版本 v2.1.3">
  <img src="https://img.shields.io/badge/集成域-ch__notify-0891b2?style=flat" alt="集成域 ch_notify">
  <img src="https://img.shields.io/badge/通知渠道-PushPlus%20%2F%20SMTP%20%2F%20HA-16a34a?style=flat" alt="PushPlus / SMTP / HA">
  <a href="https://github.com/mr-chhome/ha-notify-center/issues"><img src="https://img.shields.io/badge/反馈问题-GitHub_Issues-4b5563?style=flat" alt="反馈问题"></a>
  <a href="https://github.com/mr-chhome"><img src="https://raw.githubusercontent.com/mr-chhome/image/main/Copyright%20%C2%A9%20-CHe-orange.svg" 
  alt="CHe"></a>
</p>

<p align="center">
  <a href="https://github.com/mr-chhome/ha-notify-center/archive/refs/heads/main.zip">下载最新源码</a> ·
  <a href="#-安装方法">安装方法</a> ·
  <a href="#-快速上手">快速上手</a> ·
  <a href="#-通知规则与模板">通知规则与模板</a> ·
  <a href="#-自动化联动">自动化联动</a> ·
  <a href="#-诊断与常见问题">常见问题</a>
</p>

---

将 Home Assistant 的实体变化、定时任务和事件整理成一条家庭通知，按接收人或群组发送到微信（PushPlus）、邮箱或已有的 HA 通知目标。

> [!IMPORTANT]
> 本项目是非官方自定义集成，仅用于发送通知，不提供微信反向控制。请使用 HA 管理员账号配置，并先准备至少一个可用的通知渠道。门锁识别、话费查询等数据由已有实体提供。

## ✨ 功能概览

| 页面 | 用途 |
|---|---|
| 通知概览 | 查看今日发送情况，跳转到对应记录 |
| 通知规则 | 新建、编辑、复制、启停规则，勾选多条后确认删除 |
| 模板库 | 使用或管理模板。删除的默认模板可恢复，自建模板删除后无法直接恢复 |
| 渠道账号 | 同一渠道配置多个账号，分别测试发送 |
| 接收人与群组 | 关联账号和收件地址，按群组复用接收设置 |
| 发送记录 | 查看提交结果、重试可核实的发送路径、选择记录清理 |
| 系统设置 | 设置免打扰、重试和记录保留策略，导出或恢复配置 |

> [!NOTE]
> 以下安装入口取决于仓库发布和收录情况。若搜索不到项目，请通过仓库链接添加或手动安装。添加自定义仓库前请先连接 GitHub。参见 [HA 2026.11 发布说明](https://www.home-assistant.io/blog/2026/11/04/release-202611/) 和 [Marketplace 仓库说明](https://contributors.home-assistant.io/marketplace/guides/catalog/)。

## 🔧 安装方法

> [!NOTE]
> **Home Assistant 2026.11 起，官方已内置 Marketplace（商店）并取代 HACS。**
> HACS 无法再安装到 2026.11 及以上版本；此前用 HACS 装过的用户，升级后 Marketplace 会自动接管，无需重装。

### 方式一：Marketplace（Home Assistant 2026.11 及以上，推荐）

[![在 Marketplace 中打开](https://raw.githubusercontent.com/mr-chhome/image/main/hacs.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=mr-chhome&repository=ha-notify-center&category=integration)

1. 进入 **设置 > Marketplace**（仅管理员可见），首次打开需确认社区内容安全提示
2. 点右上角「⋮」> 「通过链接添加仓库」，填入：`https://github.com/mr-chhome/ha-notify-center`
   （或在 Marketplace 搜索框直接搜索 "Notify 2.1.3 — 家庭通知中心"）
3. 点击「安装」。部分版本需重启 Home Assistant 后生效（界面会提示）
4. 进入 **设置 > 设备与服务**，点「添加集成」，搜索并选择 `Notify 2.1.3 — 家庭通知中心`

### 方式二：HACS（Home Assistant 2026.10 及更早版本）

1. 打开 HACS > 集成 > 三个点 > 自定义存储库
2. 添加仓库地址 `https://github.com/mr-chhome/ha-notify-center`，类型选择 "集成"
3. 搜索 "Notify 2.1.3 — 家庭通知中心" 并安装
4. 安装完成后重启 Home Assistant
5. 进入设置 > 集成，点击添加集成，搜索并选择 `Notify 2.1.3 — 家庭通知中心`

### 方式三：手动安装（任意版本均可用）

1. 从 [GitHub 主分支](https://github.com/mr-chhome/ha-notify-center/archive/refs/heads/main.zip) 下载集成压缩包
2. 解压后把 `ch_notify` 文件夹放入 Home Assistant 配置目录的 `custom_components/` 下，确认路径为 `/config/custom_components/ch_notify/manifest.json`（避免多套一层目录）
3. 重启 Home Assistant
4. 进入 设置 > 设备与服务，添加集成，搜索 "Notify 2.1.3 — 家庭通知中心"

<details>
<summary>升级与回退</summary>

- 更新前先创建完整的 Home Assistant 备份。从 Beta 3、2.1、2.1.1 或 2.1.2 更新时，保留集成条目，替换同名组件目录，重启 HA 并刷新浏览器。
- 回退时恢复升级前的完整备份，确保组件版本和配置匹配。本版不提供 1.x 自动迁移。
- **删除集成条目会清除配置、凭据和发送记录。** 暂停使用时请禁用集成。

</details>

## 🚀 快速上手

集成条目负责启动和停止。管理员从左侧 **通知中心管理** 完成配置。每个 HA 实例只需添加一次集成。

1. 打开 **渠道账号**，添加一个账号。微信填写 PushPlus Token，邮件按服务商要求设置 SMTP 服务器、端口、SSL 或 STARTTLS 和授权凭据，HA 通知选择已有目标。
2. 在 **接收人与群组** 新建接收人，关联渠道账号。使用邮件时填写收件地址。
3. 打开 **模板库 → 家庭早报 → 使用模板**，设置发送时间，绑定要展示的实体，删除用不到的变量和文案。
4. 选择接收人，点击 **模拟测试**，检查标题、正文和变量值。
5. 新规则默认停用。确认内容后启用并保存，在 **通知规则** 查看规则，在 **发送记录** 查看投递结果。

> [!WARNING]
> 模拟测试不会发送消息。直接试发、渠道测试发送和手动重试会向真实目标发送消息。

## 🧩 通知规则与模板

**触发条件**决定何时执行，**信息来源**决定正文读取哪些数据。只用于展示的实体发生变化时，不会因此触发通知。

| 触发方式 | 配置示例 |
|---|---|
| 实体状态或属性 | 开门反馈变为 `on`、电量达到阈值、设备持续离线 |
| 定时 | 家庭早报默认每天 08:00，话费余额默认每月 1 日 08:00 |
| 周期 | 设置起始时间、间隔数值和单位 |
| HA 事件 | 指定要监听的事件类型 |
| 手动调用 | 由自动化调用已启用的规则 |

内置模板包括家庭早报、大门开锁、门锁报警、话费余额、车辆充满电、摄像头离线和自定义通知。

### 家庭成员开门

在「大门开锁」模板中，为每个人选择独立的开门反馈实体，设置主状态变为 `on`，填写显示名称，例如「👴爷爷」。可以共用文案，也可以为某位成员设置独立标题和正文。

```text
🔓 欢迎 {姓名} 回家！
👤 开门人员：{姓名}
🕒 开门时间：{开门时间}
```

门锁总状态只能用于判断开关，无法单独识别人员。短时反馈可将持续秒数设为 0。需要等待关联实体更新时，使用延迟读取。各触发来源分别计算冷却时间。

### 话费与流量

在「信息来源」中，将 `{话费余额}` 绑定到余额实体的主状态，将 `{剩余流量}` 绑定到另一实体的主状态或指定属性。可分别设置单位、小数位数和空值替换。

```text
💰 话费余额：{话费余额}
📶 剩余流量：{剩余流量}
🕒 查询时间：{查询时间}
```

支持彩色变量标签、原始变量和高级 Jinja2 模式。普通模式使用单花括号，双花括号模板请使用高级模式。

### 持续、延迟与冷却

| 参数 | 执行方式 |
|---|---|
| 持续秒数 | 状态需持续满足要求。摄像头离线模板默认等待 180 秒 |
| 延迟读取秒数 | 触发后等待关联数据更新。大门开锁模板默认等待 1 秒，短暂的开门信号恢复后仍可发送 |
| 冷却秒数 | 任一路径成功提交后，同一触发来源在冷却期内不重复发送 |

## 🤖 自动化联动

| 实体或动作 | 用途 |
|---|---|
| `notify.ch_notify_pushplus` | 向全部已启用的 PushPlus 账号发送，规则通知则按规则选择的路径发送 |
| `sensor.ch_notify_pushplus_fa_song_zhuang_tai` | 查看 PushPlus 最近发送状态，接口接收不代表微信实际到达 |
| `ch_notify.send_rule` | 调用已启用的规则，遵守免打扰、冷却及附加条件 |

在规则列表取得「规则 ID」。多来源规则需指定 `source`，第一项是实体 ID，第二项是属性名，主状态填空字符串。以下示例需替换为自己的规则和实体。

```yaml
action: ch_notify.send_rule
data:
  rule_id: "替换为规则ID"
  source: ["binary_sensor.example_door", ""]
  before: "off"
  after: "on"
```

## 🔒 系统设置与隐私

| 设置 | 默认值 | 行为 |
|---|---|---|
| 免打扰 | 关闭，预设 22:00 至次日 07:00 | 启用后，紧急规则可绕过免打扰 |
| 自动重试 | 0 次 | 可设 0 至 5 次，发送结果未知时停止自动重试 |
| 启动期间过滤旧事件 | 开启 | 减少 HA 启动时的误触发 |
| 发送记录 | 30 天，最多 2,000 条 | 默认不记录正文，仍可能包含姓名、邮箱、实体和触发状态 |

- 面板导出的配置不含密钥和发送历史，仍可能包含个人信息。请勿公开 HA 备份、配置、日志、Token、邮箱授权码或发送记录。
- 微信通知经 PushPlus 转发，邮件经所配置的 SMTP 服务器发送。请根据通知内容选择合适的接收方。

## 🔍 诊断与常见问题

| 现象 | 排查方法 |
|---|---|
| 找不到左侧管理入口 | 确认以管理员身份登录、集成已启用，重启 HA 后刷新页面 |
| 预览正确但没有发送 | 检查规则与账号是否启用，核对触发来源、附加条件、免打扰和冷却时间 |
| 开门显示错误的姓名 | 逐一模拟每个触发来源，核对实体与显示名称。如设置了人员筛选，还需检查人员变量绑定 |
| 旧规则提示触发来源为空 | 编辑该规则，重新选择有效来源并保存。修复前该规则会跳过执行 |
| 显示已提交或发送结果未知 | 先核对接收端，避免重复发送。原目标已变更或无法核实的记录不能直接重试 |
| 恢复后要求重填授权码 | 导出文件不含密钥。新增账号或更改 SMTP 连接信息时按提示重新填写 |

## 🛠️ 2.1.3 更新

修复人员绑定移除、中文搜索、未保存提醒和 SMTP 端口类型判断。旧规则触发来源为空时单独提示并跳过执行，可编辑修复。主动刷新会过滤无效实体，不支持彩色编辑的浏览器自动使用原始变量模式。

## 🧪 开发测试

在具备 Python 3.12、`aiohttp` 和 `voluptuous` 的环境中，从仓库根目录运行 `python -B tests/test_center.py`。浏览器测试需要 Node.js、Playwright 和 Edge。在 `custom_components/ch_notify` 下运行 `node ../../tests/panel.cjs` 与 `node ../../tests/linked.cjs`。

联动测试调用实际 Python 规则引擎，HA 环境和外部投递使用模拟对象。`tests/compat.py` 另需同级旧版源码目录，详见脚本开头。

## 📜 许可与版权

Copyright © 2026 CH.e。采用 [GNU AGPL-3.0-only](LICENSE)。允许商业使用，分发及通过网络提供修改版服务时须履行适用的源码提供、许可和署名义务。不能以闭源商业条款规避这些义务。

请保留适用的版权与法律声明。项目名称和标志的商标权予以保留，未经书面授权不得用于衍生项目命名或商业背书。详见 [NOTICE](NOTICE)。

第三方名称与标志的权利归各自权利人所有。本项目与 Home Assistant、PushPlus 等第三方服务没有官方隶属或背书关系。
