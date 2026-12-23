# 云端部署 · GitHub Actions

本机（本目录）与云端跑的是**同一套脚本**：`signin.py`。
差别只有一处——本机凭据可能是新版 `sym-v1` 加密格式（由 WorkBuddy 客户端运行时解密）；云端没有客户端，因此用 `export_plaintext.py` 在本机导出一份明文凭据快照。

## 一、前提

- 你的仓库已就绪（仓库根目录含 `signin.py` 与 `.github/workflows/auto-signin.yml`，Fork 后记得在 Actions 页启用工作流）。
- 本机已登录 WorkBuddy 桌面端（Linux 为 CodeBuddy CLI），并装有 Python 3。
- 仅在执行「导出凭据」和「自动续期」的电脑上需要本机操作；日常签到完全在云端运行。

## 二、导出凭据（在登录过 WorkBuddy 的电脑上执行）

**Windows（PowerShell）：**

```powershell
python export_plaintext.py --write --out "$env:USERPROFILE\.workbuddy\auth\cloud-plaintext.info"
```

**macOS / Linux：**

```bash
python3 export_plaintext.py --write --out ~/.workbuddy/auth/cloud-plaintext.info
```

- `--check` 只检查不落盘；`--write` 才会写出文件。
- 落盘位置固定在 `~/.workbuddy/auth/`，**在任何 git 仓库之外**（导出脚本会强制校验，落在仓库内直接拒绝）。
- Windows 上权限自动收紧为仅当前用户完全控制（`icacls` 移除继承）；macOS / Linux 为 `600`。
- 输出文件内容是一段 JSON（含 `accessToken`），只用于放进下一步的 GitHub Secret，**不要提交进仓库**。

## 三、设置 Secret（一次性，必须手动做）

1. 打开你的仓库 **Settings → Secrets and variables → Actions → New repository secret**
2. **Name**：`WORKBUDDY_CREDENTIAL_JSON`
3. **Value**：刚才导出的 `cloud-plaintext.info` 的**全文内容**
   （形如 `{"auth":{"accessToken":"...","endpoint":"https://copilot.tencent.com"},"account":{"uid":"..."}}`）
4. 点 **Add secret** 保存

Windows 也可以双击 `setup-cloud-secret.bat`：自动把凭据复制到剪贴板并打开新建 Secret 页面，按提示粘贴即可。脚本会从 git 仓库的 `origin` 自动识别目标仓库；不在 clone 目录运行时，可设置环境变量 `WORKBUDDY_GITHUB_REPO=owner/repo` 或把 `owner/repo` 写入 `~/.workbuddy/auth/github-repo.txt`。

> Secret 保存后无法查看，只能重新导出后覆盖更新；不要把它写进代码、日志或聊天记录。

## 四、触发与验证

- 定时（已写入工作流）：
  - `0 21 * * *` UTC = **北京时间次日 05:00**
  - `0 10 * * *` UTC = **北京时间 18:00**
  - 每轮完整执行：签到 + 成长中心（含宠物旅行派出与结束后领取）+ Hy4 flash 新对话「你好」；已领取或暂时做不了的项自动跳过。
- 手动补跑：Actions → WorkBuddy Auto Signin → Run workflow
- 运行摘要（Summary）会显示 `result`、`report`、成长中心摘要；日志不会输出 token。
- 失败时 GitHub 按通知设置自动发邮件；失败日志会直接给出 `NO_AUTH` / `AUTH_REJECTED` / `NETWORK` 等结论，不会有静默成功。

## 五、凭据续期闭环（推荐）

云端用的是导出时的凭据快照，不会随本机客户端刷新而自动更新；客户端刷新后旧快照会被服务端拒绝（HTTP 401）。本机 `WorkBuddyCredentialRenew` 计划任务每天 09:30 执行一次 `sync_credential.py`（开机错过会补跑）：

1. 用客户端运行时重新解密，导出新的明文凭据（权限收紧、仓库外）
2. 立刻用该凭据请求 `POST /v2/billing/meter/checkin-activity-status`
3. **HTTP 200 才算通过**；401/其他返回非零退出码并 `needs_attention: true`
4. 用 PyNaCl 加密后经 GitHub API 写入 `WORKBUDDY_CREDENTIAL_JSON`（libsodium 密封盒）
5. **推送成功才报 `RENEWED`**；未授权/未识别仓库报 `RENEWED_MANUAL`；推送失败报 `PUSH_FAILED`

为什么需要它：签到 token 没有可预知的固定有效期，唯一可靠的失效信号是服务端返回码。这个任务不猜「还剩多少天」，只如实报告「本次校验通过 / 失败」。

### 一次性授权（Windows 双击 `setup-github-token.bat`，或运行 `python setup_github_token.py`）

1. 安装 PyNaCl（执行续期任务的同一个 Python 下）：

   ```bash
   python -m pip install pynacl
   ```

2. 在浏览器创建细粒度 PAT：<https://github.com/settings/personal-access-tokens/new>
   - Repository access → Only select repositories → 只勾选你的 `workbuddy-auto-signin` 仓库
   - Permissions 区域**先点「+ Add permissions」按钮**（列表默认收起，会显示 "No repository permissions added yet"），展开后找到 **Secrets** 设为 **Read and write**
   - 其余权限一律不给；建议有效期 90 天或更长（到期重跑该工具即可）
3. 运行授权工具，粘贴脚本生成的 `github_pat_...`（输入不回显）。令牌校验通过后保存在 `~/.workbuddy/auth/github-token.txt`（仓库外、权限收紧），并立即推送一次凭据做端到端验证。
4. 注册本机任务：
   - Windows 在仓库目录执行 `powershell -ExecutionPolicy Bypass -File .\install-windows.ps1`（创建每天的 `WorkBuddyCredentialRenew`）
   - macOS / Linux 用 cron 或 launchd 每天执行一次 `python3 /path/to/workbuddy-auto-signin/sync_credential.py`

### 续期结果（不会谎报成功）

| result | 含义 | 云端凭据 |
|---|---|---|
| `RENEWED` | 导出 + 校验 + 推送全部成功 | 已更新 ✅ |
| `RENEWED_MANUAL` | 本机已就绪，但没配令牌或未识别到仓库 | 仍是旧值 ⚠️ |
| `PUSH_FAILED` | 本机已就绪，推送失败（多为令牌过期/权限不足） | 仍是旧值 ❌ |
| `VERIFY_REJECTED` | 凭据本身失效 | 未动 |
| `EXPORT_FAILED` | 导出就失败，未覆盖任何东西 | 未动 |

### 检查续期结果

```powershell
# 成功时 result=RENEWED、http=200、push=ok
Get-Content "$env:USERPROFILE\.workbuddy\auth\renew.log" -Tail 3
```

- 出现 `RENEWED_MANUAL` → 运行 `setup-github-token.bat`（或 `python setup_github_token.py`），或检查 `WORKBUDDY_GITHUB_REPO` / `github-repo.txt`
- 出现 `PUSH_FAILED` → 多半是令牌过期或被撤销，重新创建并授权即可
- 出现 `VERIFY_REJECTED` / HTTP 401 → 在本机重新登录 WorkBuddy 桌面端，手动跑一次 `sync_credential.py`，成功后再看云端

## 六、本机与云端同时运行

本机手动执行 `python signin.py auto` 与云端 `auto` 使用同一套幂等逻辑：当天已签到只会返回「已签」，不会重复领取，任一侧成功即可。
