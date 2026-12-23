#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""health_check.py — 一键体检：告诉你现在能不能正常自动签到。

输出是给人看的中文，不是 JSON。不读取、不打印任何 token 内容。
只读凭据里的到期时间字段（expiresAt / refreshExpiresAt 本来就是明文数字）。

用法：双击同目录的「health-check.bat」，或命令行 python health_check.py
"""
import datetime
import json
import os
import subprocess
import sys

PY = sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))

SRC_CRED = os.path.join(
    os.environ.get("LOCALAPPDATA", ""),
    "CodeBuddyExtension", "Data", "Public", "auth", "workbuddy-desktop.info")
CLOUD_CRED = os.path.expanduser(r"~\.workbuddy\auth\cloud-plaintext.info")
SIGNIN_LOG = os.path.join(HERE, "signin.log")
RENEW_LOG = os.path.expanduser(r"~\.workbuddy\auth\renew.log")

NOW = datetime.datetime.now()
OK, WARN, BAD = "[正常]", "[注意]", "[异常]"


def line(text=""):
    print(text)


def head(title):
    line()
    line("=" * 56)
    line("  " + title)
    line("=" * 56)


def days_left(ms):
    return (ms / 1000 - NOW.timestamp()) / 86400


def fmt_ms(ms):
    return datetime.datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M")


def check_login_state():
    """检查本机登录凭据：是否存在、多久到期。不解密、不碰 token。"""
    head("1. WorkBuddy 登录状态（本机签到的前提）")
    if not os.path.exists(SRC_CRED):
        line(BAD + " 找不到登录凭据文件：")
        line("       " + SRC_CRED)
        line("  → 请打开 WorkBuddy 桌面端登录一次，然后再双击本检查。")
        return False
    try:
        with open(SRC_CRED, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        line(BAD + " 凭据文件读取失败（%s），请重新登录 WorkBuddy。" % type(exc).__name__)
        return False

    auth = data.get("auth") or {}
    tok = auth.get("accessToken")
    if isinstance(tok, dict) and tok.get("$wbEncrypted") == 1:
        line(OK + " 凭据格式：加密 sym-v1（新版本格式，本机可解密）")
    elif isinstance(tok, str):
        line(OK + " 凭据格式：明文（旧版本格式）")
    else:
        line(BAD + " 凭据格式无法识别，可能客户端有大改版。")
        return False

    exp = auth.get("expiresAt")
    rexp = auth.get("refreshExpiresAt")
    if isinstance(exp, (int, float)):
        d = days_left(exp)
        tag = OK if d > 7 else (WARN if d > 0 else BAD)
        line("%s 签到用的通行证（access token）还有 %.1f 天到期（%s）"
             % (tag, d, fmt_ms(exp)))
        if 0 < d <= 7:
            line("  → 快到期了：打开一次 WorkBuddy 桌面端，它会自动续。")
        elif d <= 0:
            line("  → 已过期：打开 WorkBuddy 桌面端重新登录。")
    if isinstance(rexp, (int, float)):
        d2 = days_left(rexp)
        line("     长期通行证（refresh token）还有 %.1f 天到期（%s）" % (d2, fmt_ms(rexp)))
    return True


def run_signin(cmd):
    """跑一次 signin.py。返回 (状态, stdout, stderr)。
    状态取值：ok / notfound / timeout / error。不臆断成败。"""
    script = os.path.join(HERE, "signin.py")
    if not os.path.exists(script):
        return "notfound", "", "找不到 signin.py"
    try:
        p = subprocess.run([PY, script] + cmd, capture_output=True, timeout=180)
    except subprocess.TimeoutExpired:
        return "timeout", "", "超时"
    except Exception as exc:
        return "error", "", type(exc).__name__
    return "ok", p.stdout.decode("utf-8", "replace").strip(), \
        p.stderr.decode("utf-8", "replace").strip()


def check_online():
    """真连一次服务端，确认凭据当前有效。这是唯一可靠的『证书没过期』证据。"""
    head("2. 服务端认证（唯一可靠的『还能用』证据）")
    st, out, err = run_signin(["status"])
    if st != "ok":
        line(WARN + " 无法完成检查（%s）——这不代表凭据失效，只是这次没跑起来。"
             % {"notfound": "找不到脚本", "timeout": "执行超时",
                "error": "执行出错"}.get(st, st))
        if err:
            line("       " + err[:200])
        return None
    try:
        d = json.loads(out)
    except Exception:
        line(BAD + " 返回无法解析，原始输出前 200 字：")
        line("       " + out[:200])
        return None
    http = d.get("http")
    res = d.get("result")
    if http == 200:
        data = (d.get("body") or {}).get("data") or {}
        if data.get("active") is False:
            line(WARN + " 认证通过（HTTP 200），但当前『不在签到活动期内』。")
            line("       这是正常的赛季间歇，不是故障，等下一期开始就恢复。")
        else:
            line(OK + " 认证通过（HTTP 200）——凭据有效，签到可用。")
            line("       连续 %s 天，累计 %s 积分（活动至 %s）"
                 % (data.get("streak_days"), data.get("total_credits"),
                    str(data.get("end_time", ""))[:10] or "未知"))
        return True
    if res == "AUTH_REJECTED" or http == 401:
        line(BAD + " 服务端拒绝认证（HTTP 401）——通行证失效了。")
        line("  → 打开 WorkBuddy 桌面端重新登录，再双击本检查。")
        return False
    if res == "NETWORK":
        line(WARN + " 网络不通，暂时判断不了。过一会儿再试。")
        return False
    line(WARN + " 返回未预期：result=%s http=%s" % (res, http))
    line("       原始输出前 200 字：" + out[:200])
    return None


def check_runtime():
    head("3. 客户端运行时（解密和自动续期都靠它）")
    st, out, err = run_signin(["doctor"])
    if st != "ok":
        line(WARN + " 无法完成检查（%s），这次没跑起来，不代表运行时坏了。" % st)
        return
    try:
        d = json.loads(out)
    except Exception:
        line(BAD + " doctor 输出无法解析，请把下面这行发给我：")
        line("       " + out[:200])
        return
    r = d.get("result")
    if r == "AUTH_READY":
        rt = d.get("runtime") or "(明文凭据，不需要运行时)"
        line(OK + " 可解密，客户端位置：")
        line("       " + rt)
        if d.get("electron_version"):
            line("       内核版本：" + str(d["electron_version"]))
    else:
        line(BAD + " 运行时不可用（result=%s）。" % r)
        line("  → 多半是 WorkBuddy 大版本更新后改了内部接口。")
        line("    请到仓库页面看有没有新版 signin.py，或把这条发给我。")
        line("       原始输出：" + out[:250])


def _query_task(name):
    """查询计划任务，返回 (状态, 结果码, 下次运行) 或 None。

    关键：必须区分「确认任务不存在」和「查询本身失败」。早期版本把查询失败
    也当成"任务不存在"，等于谎报故障——这里查询失败一律返回 None，由调用方
    如实说"无法确认"，绝不臆断。
    """
    ps = ("$t=Get-ScheduledTask -TaskName '%s' -ErrorAction SilentlyContinue;"
          "if($t){$i=Get-ScheduledTaskInfo -TaskName '%s';"
          "Write-Output ($t.State+'~'+$i.LastTaskResult+'~'+$i.NextRunTime)}"
          "else{Write-Output 'NO_SUCH_TASK'}" % (name, name))
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, timeout=45)
    except Exception:
        return None                      # 起不来 → 无法确认
    if p.returncode != 0:
        return None                      # 非零退出 → 无法确认
    txt = p.stdout.decode("gbk", "replace").strip()
    if not txt:
        return None                      # 空输出 → 无法确认
    if "NO_SUCH_TASK" in txt:
        return ("MISSING", "", "")
    parts = txt.split("~")
    if len(parts) < 3:
        return None
    return (parts[0].strip(), parts[1].strip(), parts[2].strip())


def check_tasks():
    head("4. 定时任务（每天自动跑的）")
    labels = {
        "WorkBuddyCredentialRenew": "每日凭据续期并同步云端 Secret（09:30）",
    }
    unknown = []
    for name, label in labels.items():
        r = _query_task(name)
        if r is None:
            unknown.append(label)
            continue
        state, rc, nxt = r
        if state == "MISSING":
            line(BAD + " %s（%s）不存在" % (label, name))
            line("  → 任务被删了，或换了用户/电脑。需要重建（找我重跑一次安装）。")
            continue
        if rc == "0":
            line(OK + " %s 正常（上次成功，下次 %s）" % (label, nxt))
        elif rc == "267011":
            line(WARN + " %s 已就绪但还没跑过（下次 %s）" % (label, nxt))
        else:
            line(WARN + " %s 上次结果码 %s（非 0），下次 %s" % (label, rc, nxt))
            line("       把这条发我，我帮你看是哪一步失败。")
    if unknown:
        line(WARN + " 无法自动确认：%s" % "、".join(unknown))
        line("       （查询计划任务被系统策略拦下了，不代表任务有问题）")
        line("       想确认的话：按 Win+R 输入 taskschd.msc，看有没有这些任务名。")


def check_logs():
    head("5. 最近的运行记录")
    if os.path.exists(SIGNIN_LOG):
        try:
            tail = [l for l in open(SIGNIN_LOG, encoding="utf-8").read().splitlines() if l.strip()][-3:]
        except Exception:
            tail = []
        if tail:
            line(" 签到日志（最近 3 条）：")
            for t in tail:
                line("   " + t[:150])
        else:
            line(" 签到日志为空（还没跑过，或都被清理了）。")
    else:
        line(" 还没生成签到日志（任务尚未运行）。")

    if os.path.exists(RENEW_LOG):
        try:
            tail2 = [l for l in open(RENEW_LOG, encoding="utf-8").read().splitlines() if l.strip()][-2:]
        except Exception:
            tail2 = []
        if tail2:
            line(" 续期日志（最近 2 条）：")
            for t in tail2:
                line("   " + t[:150])


def main():
    line("WorkBuddy 自动签到 · 体检报告")
    line("检查时间：" + NOW.strftime("%Y-%m-%d %H:%M:%S"))
    login_ok = check_login_state()
    if login_ok:
        check_online()
    else:
        head("2. 服务端认证")
        line(" 已跳过（登录凭据缺失）。")
    check_runtime()
    check_tasks()
    check_logs()
    head("结论怎么读")
    line(" 出现 [异常]  → 按它下面的 → 提示做一步，再做一次体检。")
    line(" 只有 [正常]/[注意] → 不用管，继续正常使用即可。")
    line()
    line(" 平时要不要做什么？→ 不用。只要你偶尔开着 WorkBuddy，")
    line(" 它会自动把通行证续上；每天凌晨 05:00 自动签到、成长中心与新对话。")
    line()


if __name__ == "__main__":
    main()
