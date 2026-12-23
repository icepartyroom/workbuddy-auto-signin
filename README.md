# workbuddy-auto-signin

> WorkBuddy 每日自动签到 · 成长中心（含宠物旅行）· Hy4 flash 新对话，云端 GitHub Actions 定时运行、失败发邮件提醒。
>
> 本项目基于 [88lin/workbuddy-auto-signin](https://github.com/88lin/workbuddy-auto-signin)（MIT）修改扩展，保留并沿用了原作者的签到 / 成长中心实现思路与凭据兼容方案，详见文末[与上游的关系](#-与上游-88linworkbuddy-auto-signin-的关系)。

---

## 🚀 使用方法（先看这里）

推荐直接用 **GitHub Actions 云端定时运行**：电脑关机也能跑，每天北京时间 **05:00、18:00** 各自动执行一轮；运行失败 GitHub 会自动发邮件提醒。首次只需做一次「导出凭据 → 存进仓库 Secret」，之后可选配自动续期，日常免维护。

### 第 0 步 · 准备条件

- [x] 一个 GitHub 账号，以及本仓库（**Fork** 一份到你的账号下，或把文件上传到你自己的仓库；私有仓库也可以）
- [x] 一台已登录 **WorkBuddy 桌面端** 的电脑（Windows / macOS；Linux 上登录 CodeBuddy CLI 即可），用来导出登录凭据
- [x] 这台电脑装有 **Python 3**（导出、续期脚本使用；核心脚本只用 Python 标准库，无需 `pip install`；只有第 5 步推送 Secret 才需要额外安装 `pynacl`）
- [x] 仓库的 **Actions** 已启用（Fork 后在仓库 Actions 页点一下 Enable workflow；私有仓库需注意每月免费 Actions 额度，每天两次足够用）

### 第 1 步 · 下载代码到本机

```bash
git clone https://github.com/<你的GitHub用户名>/workbuddy-auto-signin.git
cd workbuddy-auto-signin
```

> 如果你直接 Fork 了本仓库，把地址里的 `<你的GitHub用户名>` 换成你自己的账号。没有 git 也可以在仓库页点 **Code → Download ZIP** 解压。本仓库地址：<https://github.com/zhaochaohui8628/workbuddy-auto-signin>。

### 第 2 步 · 从本机导出明文凭据（只在需要导出的电脑上执行）

**Windows（PowerShell）：**

```powershell
python export_plaintext.py --write --out "$env:USERPROFILE\.workbuddy\auth\cloud-plaintext.info"
```

**Windows（命令提示符 cmd）：**

```bat
python export_plaintext.py --write --out "%USERPROFILE%\.workbuddy\auth\cloud-plaintext.info"
```

**macOS / Linux：**

```bash
python3 export_plaintext.py --write --out ~/.workbuddy/auth/cloud-plaintext.info
```

说明：

- 想先确认凭据可用但不写文件，可运行 `python export_plaintext.py --check`。
- 脚本会自动找到本机 WorkBuddy 凭据，并借助本机客户端运行时解密出明文，**不会把 token 打印到屏幕上**。
- 输出文件会强制落在 git 仓库之外，并收紧权限（Windows 用 `icacls` 只允许当前用户、macOS/Linux 为 `600`）。如果还没登录过桌面端，先登录一次再执行。
- 导出文件的内容是一段 JSON（形如 `{"auth":{"accessToken":"...","endpoint":"https://copilot.tencent.com",...},"account":{"uid":"..."}}`）。**不要把这段内容提交进仓库，也不要发给任何人**，下一步要整段贴进 GitHub Secret。

### 第 3 步 · 把凭据存进 GitHub Secret

**方式 A · 网页手动填（任何系统通用）**

1. 打开你的仓库 → **Settings → Secrets and variables → Actions → New repository secret**
2. **Name** 填：`WORKBUDDY_CREDENTIAL_JSON`
3. **Secret** 填：上一步生成的 `cloud-plaintext.info` 的**全部内容**（原样粘贴整段 JSON）
4. 点 **Add secret** 保存

> Secret 保存后无法再查看内容，后续要更新只能用新内容覆盖（重新导出后重做本步，或使用第 5 步自动更新）。剪贴板里残留过凭据，填完后随手复制一段无关文字覆盖掉。

**方式 B · Windows 辅助脚本（自动复制 + 打开页面）**

双击仓库目录里的 `setup-cloud-secret.bat`（或在命令行运行 `python setup_cloud_secret.py`）：

1. 它会读取 `~/.workbuddy/auth/cloud-plaintext.info` 并把全文复制到剪贴板
2. 自动打开目标仓库的「新建 Secret」页面
3. 按提示在 Name 填 `WORKBUDDY_CREDENTIAL_JSON`，在 Secret 处按 `Ctrl+V`，点绿色按钮保存

> 脚本会从当前 git 仓库的 `origin` 远端自动识别目标仓库；如果当前目录不是 clone 下来的（没有 `.git`），可先设置环境变量 `WORKBUDDY_GITHUB_REPO=你的用户名/仓库名`，或把 `你的用户名/仓库名` 写入 `~/.workbuddy/auth/github-repo.txt`。

### 第 4 步 · 手动触发一次，确认云端跑通

1. 打开仓库页 → **Actions** → 左侧选 **WorkBuddy Auto Signin** → 右侧 **Run workflow** → 选择 `main` 分支 → 点绿色运行
2. 等它跑完（约 1 分钟），确认结果是绿色对勾。点进这次运行，页面下方 **Summary** 会显示本次结果：`result`、中文汇报 `report`、成长中心摘要等；日志里不会出现 token 明文
3. 成功后定时就已生效：
   - `0 21 * * *` UTC = **北京时间次日 05:00**
   - `0 10 * * *` UTC = **北京时间 18:00**

   每天两轮，每轮完整执行三项任务：**每日签到**、**成长中心（含宠物旅行派出与旅行结束后领取礼物）**、**用 Hy4 flash 新建一次对话发送「你好」**。当天已经签到、奖励已经领过、暂时没有可领取内容的项目会自动跳过，接口幂等，重复运行不会多领或报错。
4. **失败邮件提醒**：工作流失败时 GitHub 会按你的通知设置发邮件。可在 GitHub 右上角头像 → **Settings → Notifications** 里确认已开启 Actions / 该仓库的邮件通知。
5. 若这次运行失败：点开失败的步骤看日志里的 `result` / `report`。最常见的是 `AUTH_REJECTED / HTTP 401`（Secret 里的凭据已过期或不是最新），回到第 2、3 步重新导出并覆盖 Secret 即可。

### 第 5 步（推荐）· 自动续期凭据，更新云端 Secret

**为什么需要这一步？** 云端用的是导出那一刻的凭据快照，它**不会随本机客户端刷新而自动更新**。WorkBuddy 客户端登录态会不定期轮换（实测短通行证约 28 天、长期通行证约 30 天；只要偶尔打开客户端就会自动续上），一旦本机刷新过，云端那份旧快照就会在之后被服务端拒绝（HTTP 401，即之前遇到过的报错）。配好本步后，本机每天自动导出最新凭据、校验通过后覆盖云端 Secret，云端就不会再因凭据过期而失败。

**5.1 安装 PyNaCl（只有推送 Secret 才用得到）**

```bash
python -m pip install pynacl
```

> 必须装在执行续期任务的那个 Python 下。Windows 计划任务会用 `pythonw.exe`，请确认它和运行 `pip` 的是同一个 Python（用 `python -c "import sys;print(sys.executable)"` 核对路径）。

**5.2 创建 GitHub 细粒度令牌（一次性）**

1. 打开 <https://github.com/settings/personal-access-tokens/new>
2. **Token name** 随便填，如 `workbuddy-secret-updater`
3. **Expiration** 建议 90 天或更长（到期后重跑一次本工具即可）
4. **Repository access** → 选 **Only select repositories** → 只勾选你的 `workbuddy-auto-signin` 仓库
5. 在 **Permissions** 区域先点右侧的 **「+ Add permissions」** 按钮（列表默认收起），找到 **Secrets**，把访问级别设为 **Read and write**；其他权限全部不给
6. 点 **Generate token**，复制生成的 `github_pat_...` 字符串

**5.3 把令牌授权给本机**

- **Windows**：在仓库目录双击 `setup-github-token.bat`（或运行 `python setup_github_token.py`）
- **macOS / Linux**：在仓库目录运行 `python3 setup_github_token.py`

按屏幕提示粘贴令牌（输入不回显），工具会先校验令牌对该仓库确实有 Secrets 读写权限，通过后保存到 `~/.workbuddy/auth/github-token.txt`（仓库目录之外，权限已收紧），然后立刻把当前凭据推送一次到云端 Secret 做端到端验证。

**5.4 注册本机续期定时任务**

- **Windows**（在仓库目录用 PowerShell 执行）：

  ```powershell
  powershell -ExecutionPolicy Bypass -File .\install-windows.ps1
  ```

  会创建一个本机任务（零模型 Token、无窗口、开机错过后自动补跑）：

  | 任务 | 时间 | 作用 |
  |---|---|---|
  | `WorkBuddyCredentialRenew` | 每天 09:30 | 读取本机最新凭据 → 服务端校验 HTTP 200 → 加密推送到云端 Secret |

- **macOS / Linux**：用 `cron` 或 launchd 每天执行一次续期脚本即可（路径换成你的实际目录）：

  ```cron
  30 9 * * * /usr/bin/python3 /path/to/workbuddy-auto-signin/sync_credential.py
  ```

**5.5 确认续期链路可用**

看最新一条续期日志（`renew.log`）：

```powershell
# Windows
Get-Content "$env:USERPROFILE\.workbuddy\auth\renew.log" -Tail 3
```

```bash
# macOS / Linux
tail -3 ~/.workbuddy/auth/renew.log
```

看到 `"result": "RENEWED"`、`"http": 200`、`"push": "ok"` 就说明「导出 → 校验 → 写进云端 Secret」已全自动闭环。

续期结果说明：

| result | 含义 | 云端凭据 |
|---|---|---|
| `RENEWED` | 导出 + 校验 + 推送全部成功 | 已更新 ✅ |
| `RENEWED_MANUAL` | 本机已就绪，但没配令牌或未识别到仓库 | 仍是旧值 ⚠️ |
| `PUSH_FAILED` | 本机已就绪，推送失败（多半是令牌过期/权限不足） | 仍是旧值 ❌ |
| `VERIFY_REJECTED` | 凭据本身被服务端拒绝（先重新登录桌面端） | 未动 |
| `EXPORT_FAILED` | 导出失败，未覆盖任何东西 | 未动 |

### 第 6 步 · 日常还要做什么？

- **基本不用管**。只要每隔一段时间（不要连续超过 28 天不开机）打开一次 WorkBuddy 桌面端，客户端会把登录态续上；第 5 步的任务每天会把新凭据同步到云端 Secret。
- 如果某天 Actions 发来失败邮件：看日志里的 `result`，多为 `AUTH_REJECTED / HTTP 401`（Secret 过期），在本机重新登录桌面端后运行 `python sync_credential.py` 手动同步一次（或重做第 2、3 步）；若 `PUSH_FAILED`，多半是 GitHub 令牌过期，重跑 `setup-github-token.bat`。
- WorkBuddy 大版本更新后接口可能变动：先在本机运行 `python signin.py doctor` 和 `python signin.py status` 检查，再看仓库是否有更新。

---

## ✨ 本项目功能

| 能力 | 说明 |
|---|---|
| 📅 **每日自动签到** | 每天自动领取 WorkBuddy「Buddy 加油站」签到积分；先查状态，已签自动跳过，幂等安全 |
| 🐾 **成长中心** | 领宠物旅行礼物、派 Buddy 出发、领取每日/阶段任务奖励、断签自动补登、连登奖励兑换、开盲盒抽奖、能量开 Buddy 盲盒；已领取或暂时做不了的项自动跳过，不再报错 |
| 🐱 **宠物旅行修复** | 修复「只派出、旅行结束后不领积分」的问题：旅行状态到达或已到到达时间都会发起领取，按桌面端约定发送空对象，领取过则按跳过处理不报错 |
| 💬 **每日新对话** | 每天新建一次对话，用 **Hy4 flash** 模型发送「你好」（对应模型 ID `hy4flash-free`），每个定时轮次执行一次 |
| ⏰ **云端双定时** | GitHub Actions 每天北京时间 **05:00、18:00** 各执行一轮完整流程；失败自动发邮件提醒 |
| 🔄 **凭据自动续期** | 本机每天导出最新明文凭据、服务端校验 HTTP 200 后自动更新云端 Secret（可选，需一次性 PAT 授权与 PyNaCl） |
| 🔐 **零密钥、可公开复用** | 仓库不含任何密钥或个人信息；不写死账号、路径、仓库名——运行时自动探测凭据、客户端运行时与目标仓库 |
| 🌍 **跨平台** | Windows / macOS / Linux 明文与受支持的加密凭据都支持；核心脚本纯标准库、单文件 `signin.py` |

---

## 🖥️ 本机手动运行（调试/备用）

在仓库目录下直接执行：

```bash
python signin.py auto           # 完整一轮：签到 + 成长中心 + Hy4 flash 新对话「你好」
python signin.py chat           # 仅新对话（调试）
python signin.py growth         # 仅成长中心（不签到）
python signin.py silent         # 同 auto，但结果写入 signin.log 而非 stdout（配合 pythonw 静默运行）
python signin.py silent-poll    # 轮询：未签才补签 + 成长中心，空跑不写日志
python signin.py status         # 仅查签到状态（调试）
python signin.py claim          # 仅领取签到（调试，幂等）
python signin.py all            # 查签到状态 + 领取（调试）
python signin.py doctor         # 离线检查凭据格式与运行时能力，不解密、不联网
```

> macOS / Linux 上若提示 `command not found`，把 `python` 换成 `python3`。

### 环境变量

| 环境变量 | 作用 |
|---|---|
| `WORKBUDDY_AUTH_FILE` | 手动指定凭据文件路径（自动探测失败时用） |
| `WORKBUDDY_EXE` | 手动指定 WorkBuddy 客户端可执行文件（解密加密凭据时用） |
| `WORKBUDDY_CHAT_MODEL` | 新对话使用的模型，默认 `hy4flash-free`（Hy4 flash） |
| `WORKBUDDY_CHAT_PROMPT` | 新对话发送的内容，默认 `你好` |
| `WORKBUDDY_SIGNIN_LOG` | `silent` 模式日志路径，默认仓库目录下 `signin.log` |
| `WORKBUDDY_RENEW_LOG` | 续期日志路径，默认 `~/.workbuddy/auth/renew.log` |
| `WORKBUDDY_GITHUB_REPO` | 目标仓库 `owner/repo`（不在 git clone 目录运行时用于识别，也可写入 `~/.workbuddy/auth/github-repo.txt`） |
| `WORKBUDDY_BUDGET_SECONDS` | 单次运行网络请求时间预算，默认 `420` 秒，上限 `540` |
| `WORKBUDDY_GROWTH_LOG_EMPTY` | 设为 `1` 时 `silent-poll`/`silent-growth` 连空跑也写日志 |

---

## 🔐 安全与隐私

- 仓库内**不包含**任何账号、令牌、Cookie、凭据或本机路径；所有脚本不打印 `accessToken`，日志里也不会出现认证头。
- 脚本只读取**运行者自己本机**的 WorkBuddy 登录凭据：明文凭据直接使用；新版 `sym-v1` 加密凭据交给本机客户端运行时在隐藏子进程内解密，只通过内存管道返回 access token，不落盘、不缓存明文。
- 导出的明文凭据强制写在 git 仓库之外，并自动收紧权限（Windows ACL 仅当前用户 / POSIX 600）。`.gitignore` 另外排除了 `*.info`、`cloud-plaintext*`、`*credential*.json`、`github-token*`，避免误提交。
- 云端运行时，工作流把 Secret 临时写入 `/tmp` 下权限 `600` 的文件，运行结束立即删除；Secret 本身保存在 GitHub，不在代码和日志里。
- GitHub 令牌存放在 `~/.workbuddy/auth/github-token.txt`（仓库之外，权限收紧），只拥有目标仓库的 Secrets 读写权限。

> ⚠️ 免责声明：本项目为非官方工具，与腾讯或 WorkBuddy 无隶属关系。签到接口来自桌面端逆向，服务端更新后可能失效。使用风险自负，请遵守相关服务条款。

---

## 🛠️ 工作原理简表

1. **定位凭据**：按平台探测桌面端（或 Linux CodeBuddy CLI）登录凭据，可用 `WORKBUDDY_AUTH_FILE` 覆盖。
2. **获取 access token**：明文直接使用；加密信封经本机客户端运行时解密（`doctor` 可检查能力）。
3. **签到**：`POST /v2/billing/meter/checkin-activity-status` 查询状态 → 未签则 `POST /v2/billing/meter/daily-checkin` 领取。
4. **成长中心**：按顺序执行宠物旅行领取/派出、任务领取与领奖、断签补登、连登兑换、盲盒抽奖等，单步失败不会掩盖其他步骤结果，部分成功如实汇报。
5. **新对话**：`POST /v2/chat/completions`，模型 `hy4flash-free`，消息仅一条 `{"role":"user","content":"你好"}`，不带历史上下文。
6. **汇报输出**：每轮输出一行 JSON（含 `result`、`report`、`needs_attention` 等），云端写入 Actions 运行摘要；本机静默模式写入 `signin.log`。

云端工作流定义在 [`.github/workflows/auto-signin.yml`](.github/workflows/auto-signin.yml)，测试工作流定义在 [`.github/workflows/tests.yml`](.github/workflows/tests.yml)。

---

## 🧪 常见问题排错

| 现象 | 可能原因与处理 |
|---|---|
| Actions 报 `AUTH_REJECTED / HTTP 401` | Secret 里的凭据已过期或不是最新。按第 2、3 步重新导出并覆盖 Secret；或按第 5 步配好自动续期 |
| Actions 报缺少 `WORKBUDDY_CREDENTIAL_JSON` | 还没建 Secret 或名字拼错，见第 3 步（注意大小写与下划线） |
| 续期日志出现 `PUSH_FAILED` | GitHub 令牌过期、被撤销或权限不足：重新创建细粒度令牌（Secrets: Read and write）并重跑 `setup-github-token.bat` |
| `RENEWED_MANUAL` | 本机还没配 GitHub 令牌或未识别目标仓库：运行 `setup_github_token.py`，或设置 `WORKBUDDY_GITHUB_REPO` |
| 缺少 PyNaCl | 在同一个 Python 下执行 `python -m pip install pynacl` |
| `NO_AUTH` / `NO_SESSION` | 先在本机登录 WorkBuddy 桌面端（Linux 为 CodeBuddy CLI），可用 `WORKBUDDY_AUTH_FILE` 指定 |
| `AUTH_ERROR / RUNTIME_NOT_FOUND` | 找不到客户端运行时，用 `WORKBUDDY_EXE` 指定 WorkBuddy 可执行文件 |
| 定时没触发或延迟 | GitHub 免费版 schedule 在整点高峰会有几分钟到几十分钟排队延迟，属正常；若 Fork 后未启用 Actions 需先点 Enable workflow |
| 某项显示「已跳过」 | 正常：当天已签到/已领过/暂时没有可领取内容，脚本会自动跳过，不算失败 |
| 想手动补跑一次 | Actions 页 → WorkBuddy Auto Signin → Run workflow；或本机运行 `python signin.py auto` |

---

## 📌 与上游 88lin/workbuddy-auto-signin 的关系

本项目**参考并基于** [88lin/workbuddy-auto-signin](https://github.com/88lin/workbuddy-auto-signin)（MIT License，Copyright © 2026 88lin）。上游提供了单文件签到脚本、成长中心自动化、加密凭据兼容与解密方案等基础实现；感谢原作者的整理与分享。

本仓库在沿用其核心思路的基础上做了以下修改与扩展：

- **新增每日 Hy4 flash 新对话任务**：每轮用 `hy4flash-free` 模型新建对话并发送「你好」，已并入 `auto` / `silent` 流程，也可 `python signin.py chat` 单独调试；
- **修复宠物旅行结束后不领取积分**：改为在到达状态/到达时间已过时发起领取，采用桌面端一致的空对象载荷，已领过则按跳过处理；
- **改为云端为主的双定时**：GitHub Actions 每天北京时间 05:00、18:00 各跑一次完整流程，失败邮件提醒；不再使用每 4 小时轮询；
- **新增凭据自动续期**：`export_plaintext.py`、`sync_credential.py`、`github_secret.py`、`setup_cloud_secret.py`、`setup_github_token.py` 及 Windows `install-windows.ps1`，实现「本机导出 → 校验 → 自动更新云端 Secret」；
- **脱敏与可复用**：移除个人账号、本机路径、旧仓库名等写死信息，仓库名统一为 `workbuddy-auto-signin`；脚本自动识别目标仓库与运行时；批处理与安装脚本改为自动探测 Python；
- **文档重写**：使用说明前移，补充云端部署的详细步骤、排错表与安全说明。

原项目的 MIT 许可证与版权声明保留在 [`LICENSE`](LICENSE) 中。

---

## 📄 许可证

[MIT](LICENSE) © 2026 88lin · 基于上游项目修改扩展
