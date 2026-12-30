<p align="center">
  <img src="custom_components/ch_notify/brand/icon.png" width="104" alt="Notify 2.1.3 — Family Notification Center">
</p>

<h1 align="center">Notify 2.1.3 — Family Notification Center · Home Assistant</h1>

<p align="center">
  <a href="README.md">简体中文</a> · <strong>English</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Version-v2.1.3-2563eb?style=flat" alt="Version v2.1.3">
  <img src="https://img.shields.io/badge/Domain-ch__notify-0891b2?style=flat" alt="Domain ch_notify">
  <img src="https://img.shields.io/badge/Channels-PushPlus%20%2F%20SMTP%20%2F%20HA-16a34a?style=flat" alt="PushPlus / SMTP / HA">
  <a href="https://github.com/mr-chhome/ha-notify-center/issues"><img src="https://img.shields.io/badge/Support-GitHub_Issues-4b5563?style=flat" alt="GitHub Issues"></a>
  <a href="https://github.com/mr-chhome"><img src="https://raw.githubusercontent.com/mr-chhome/image/main/Copyright%20%C2%A9%20-CHe-orange.svg"
  alt="CHe"></a>
</p>

<p align="center">
  <a href="https://github.com/mr-chhome/ha-notify-center/archive/refs/heads/main.zip">Download ZIP</a> ·
  <a href="#-installation">Installation</a> ·
  <a href="#-getting-started">Getting started</a> ·
  <a href="#-rules-and-templates">Rules and templates</a> ·
  <a href="#-automations">Automations</a> ·
  <a href="#-diagnostics--troubleshooting">Troubleshooting</a>
</p>

---

Turn Home Assistant state changes, schedules, and events into household notifications for individuals or groups via WeChat (PushPlus), email, or existing HA notification targets.

> [!IMPORTANT]
> This unofficial custom integration sends notifications only. It cannot control devices from WeChat. Use an HA administrator account and prepare at least one delivery channel. Existing entities must supply data such as who unlocked the door or how much mobile credit remains.

## ✨ Overview

| Page | What you can do |
|---|---|
| Overview (通知概览) | Check today's activity and open the corresponding delivery records |
| Rules (通知规则) | Create, edit, duplicate, enable, or disable rules. Select multiple rules and confirm to delete them |
| Templates (模板库) | Use and manage templates. You can restore deleted built-in templates. Deleted custom templates have no direct restore option |
| Channel accounts (渠道账号) | Configure multiple accounts per channel and test each one |
| Recipients and groups (接收人与群组) | Link accounts and email addresses, then reuse delivery settings through groups |
| Delivery history (发送记录) | Inspect submission results, retry verified routes, and clear selected entries |
| System settings (系统设置) | Configure quiet hours, retries, and retention. Export or restore settings |

> [!NOTE]
> Installation options depend on repository availability and catalog inclusion. If search returns no results, add the repository by URL or install manually. Connect GitHub before adding a custom repository. See the [HA 2026.11 release notes](https://www.home-assistant.io/blog/2026/11/04/release-202611/) and [Marketplace repository guide](https://contributors.home-assistant.io/marketplace/guides/catalog/).

## 🔧 Installation

> [!NOTE]
> **Starting with Home Assistant 2026.11, the built-in Marketplace replaces HACS.**
> HACS cannot be installed on 2026.11 or later. Marketplace takes over existing HACS installations after upgrading, without a reinstall.

### Method 1 — Marketplace (Home Assistant 2026.11 and later, recommended)

[![Open in Marketplace](https://raw.githubusercontent.com/mr-chhome/image/main/hacs.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=mr-chhome&repository=ha-notify-center&category=integration)

1. Open **Settings > Marketplace** as an administrator. Accept the community content notice on first use.
2. Select the top-right menu **⋮ > Add repository by URL** and enter `https://github.com/mr-chhome/ha-notify-center`.
   Alternatively, search Marketplace for **Notify 2.1.3 — 家庭通知中心**.
3. Select **Install**. Restart Home Assistant if prompted.
4. Open **Settings > Devices & services > Add integration** and select **Notify 2.1.3 — 家庭通知中心**.

### Method 2 — HACS (Home Assistant 2026.10 and earlier)

1. Open **HACS > Integrations > ⋮ > Custom repositories**.
2. Add `https://github.com/mr-chhome/ha-notify-center` and select **Integration**.
3. Search for **Notify 2.1.3 — 家庭通知中心** and install it.
4. Restart Home Assistant.
5. Open **Settings > Devices & services > Add integration** and select **Notify 2.1.3 — 家庭通知中心**.

### Method 3 — Manual installation (all versions)

1. Download the [main branch ZIP](https://github.com/mr-chhome/ha-notify-center/archive/refs/heads/main.zip).
2. Extract the archive and copy the `ch_notify` directory into `custom_components/` in your HA configuration directory, checking that `/config/custom_components/ch_notify/manifest.json` exists without an extra directory level.
3. Restart Home Assistant.
4. Open **Settings > Devices & services > Add integration** and search for **Notify 2.1.3 — 家庭通知中心**.

<details>
<summary>Upgrading and rolling back</summary>

- Create a full Home Assistant backup before upgrading. From Beta 3, 2.1, 2.1.1, or 2.1.2, keep the existing integration entry, replace the component directory, restart HA, and refresh your browser.
- To roll back, restore the full pre-upgrade backup so the component and configuration match. Automatic migration from 1.x is unavailable.
- **Deleting the integration entry removes settings, credentials, and delivery history.** Disable the integration to pause it.

</details>

## 🚀 Getting started

The integration entry starts and stops the service. Add it once per HA instance. Administrators configure it from **通知中心管理** in the sidebar.

1. Open **渠道账号** and add an account. Enter a PushPlus token for WeChat, configure the SMTP server, port, SSL or STARTTLS, and credentials for email, or select an existing HA notification target.
2. In **接收人与群组**, create a recipient and link a channel account. For email, enter the recipient's address.
3. Choose **模板库 → 家庭早报 → 使用模板** (Templates → Morning briefing → Use template). Set a delivery time, bind the entities to display, and remove unused variables and text.
4. Select recipients and click **模拟测试** (Simulate) to check the title, message, and variable values.
5. New rules start disabled. Enable and save the rule when ready. Review it in **通知规则** and check results in **发送记录**.

> [!WARNING]
> Simulation sends no messages. Direct test sends, channel tests, and manual retries send to real destinations.

## 🧩 Rules and templates

**Triggers** determine when a rule runs. **Information sources** supply values for the message. Changes to an entity used only for display do not trigger the rule.

| Trigger | Example or setting |
|---|---|
| Entity state or attribute | An unlock signal changes to `on`, a battery reaches a threshold, or a device stays offline |
| Schedule | Morning briefing defaults to 08:00 daily. Mobile balance defaults to 08:00 on the first day of each month |
| Interval | Set the start time, interval, and unit |
| HA event | Specify the event type to listen for |
| Manual | Call an enabled rule from an automation |

Built-in templates cover morning briefings, door unlocks, lock alarms, mobile balances, fully charged vehicles, offline cameras, and custom notifications.

### Who unlocked the door

In **大门开锁**, select a separate unlock feedback entity for each person. Trigger when its main state changes to `on` and enter a display name such as “👴 Grandpa”. Share one message or customize the title and body for each person. Keep the variable names as shown.

```text
🔓 Welcome home, {姓名}!
👤 Unlocked by: {姓名}
🕒 Unlock time: {开门时间}
```

The overall lock state alone cannot identify the person. Set the hold time to 0 for short pulses. Use a read delay to let related entities update. Each trigger source has its own cooldown.

### Mobile credit and data

Under **信息来源**, bind `{话费余额}` to the balance entity's main state and `{剩余流量}` to another entity's state or a specific attribute. Set the unit, decimal places, and fallback for missing values independently.

```text
💰 Mobile credit: {话费余额}
📶 Data remaining: {剩余流量}
🕒 Checked at: {查询时间}
```

Choose colored variable chips, raw variables, or advanced Jinja2 mode. Use single braces in standard mode and switch to advanced mode for double-brace templates.

### Hold time, read delay, and cooldown

| Setting | Behavior |
|---|---|
| Hold time in seconds | The state must persist. The offline camera template waits 180 seconds by default |
| Read delay in seconds | Wait for related data to update after the trigger. The door unlock template defaults to 1 second and can still send after a brief pulse ends |
| Cooldown in seconds | Once any route accepts a submission, the same trigger source cannot send again during the cooldown |

## 🤖 Automations

| Entity or action | Purpose |
|---|---|
| `notify.ch_notify_pushplus` | Sends to all enabled PushPlus accounts. Rule notifications follow the routes selected in the rule |
| `sensor.ch_notify_pushplus_fa_song_zhuang_tai` | Shows the latest PushPlus submission status. API acceptance does not guarantee delivery to WeChat |
| `ch_notify.send_rule` | Calls an enabled rule and respects quiet hours, cooldowns, and additional conditions |

Copy the rule ID from the rules list. For multiple trigger sources, specify `source` as the entity ID followed by the attribute name. Use an empty string for the main state. Replace the rule and entity IDs below.

```yaml
action: ch_notify.send_rule
data:
  rule_id: "YOUR_RULE_ID"
  source: ["binary_sensor.example_door", ""]
  before: "off"
  after: "on"
```

## 🔒 System settings and privacy

| Setting | Default | Behavior |
|---|---|---|
| Quiet hours | Off, preset from 22:00 to 07:00 the next day | Urgent rules can bypass quiet hours |
| Automatic retries | 0 | Choose 0 to 5 retries. An unknown delivery outcome stops automatic retries |
| Filter old events at startup | On | Reduces false triggers during HA startup |
| Delivery history | 30 days, up to 2,000 entries | Message bodies are excluded by default. Records may still contain names, email addresses, entities, and trigger states |

- Panel exports exclude secrets and delivery history but may contain personal information. Keep HA backups, configuration, logs, tokens, email authorization codes, and delivery records private.
- PushPlus forwards WeChat notifications. Email passes through your configured SMTP server. Choose recipients appropriate for the message content.

## 🔍 Diagnostics & troubleshooting

| Symptom | What to check |
|---|---|
| Sidebar entry missing | Sign in as an administrator, check that the integration is enabled, restart HA, and refresh the page |
| Preview works but nothing arrives | Check that the rule and account are enabled. Review the trigger source, additional conditions, quiet hours, and cooldown |
| Wrong name on unlock | Simulate each source and check its entity and display name. If filtering by person, verify the person variable binding |
| Older rule reports an empty trigger source | Edit the rule, select a valid source, and save. The rule is skipped until repaired |
| Submitted or delivery outcome unknown | Check the receiving end before retrying to avoid duplicates. Direct retries are blocked if the original destination changed or cannot be verified |
| Restore requests an authorization code | Exports omit secrets. Re-enter credentials when prompted for new accounts or changed SMTP connection settings |

## 🛠️ Changes in 2.1.3

Fixes cover removal of person bindings, Chinese input during search, unsaved-change prompts, and SMTP port type comparisons. Older rules with empty trigger sources are flagged individually and skipped until edited. Entity refresh filters invalid entities. Browsers without support for colored chips automatically use raw variable mode.

## 🧪 Development tests

With Python 3.12, `aiohttp`, and `voluptuous`, run `python -B tests/test_center.py` from the repository root. Browser tests require Node.js, Playwright, and Edge. From `custom_components/ch_notify`, run `node ../../tests/panel.cjs` and `node ../../tests/linked.cjs`.

The linked tests use the actual Python rule engine with simulated HA and external delivery. `tests/compat.py` also requires sibling source directories for earlier versions. See the top of that script.

## 📜 License and copyright

Copyright © 2026 CH.e. Licensed under [GNU AGPL-3.0-only](LICENSE). Commercial use is permitted. Distribution and network access to modified versions carry applicable source code, licensing, and attribution obligations. Proprietary commercial terms cannot override these obligations.

Retain applicable copyright and legal notices. Trademark rights in the project name and logo are reserved. Obtain written permission before using them to name derivative projects or imply commercial endorsement. See [NOTICE](NOTICE).

Third-party names and logos belong to their respective owners. This project has no official affiliation with or endorsement from Home Assistant, PushPlus, or other third-party services.
