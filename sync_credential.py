#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync_credential.py — 半月一次的凭据续期：导出 → 校验 → 写进云端。

给本机计划任务调用（无窗口）。三步：
  1. 复用客户端运行时重新解密，导出新的明文凭据（权限收紧、仓库之外）
  2. 立刻用这份凭据跑一次 status，HTTP 200 才算通过
     （凭据「能解密」不等于「服务端认」，只做前者会漏掉已失效的情况）
  3. 加密后写入 GitHub Actions Secret，让云端凭据自动跟上

  * 绝不打印任何 token / 令牌内容；输出只含结构、状态码与非敏感对账信息。
  * 第 3 步未配置令牌时如实报 RENEWED_MANUAL，不谎报成自动完成。
  * 第 3 步依赖 PyNaCl，必须用装了它的隔离 venv 解释器运行。

用法（计划任务里）：
    python sync_credential.py --out <路径>
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import export_plaintext  # noqa: E402
import signin  # noqa: E402

SECRET_NAME = "WORKBUDDY_CREDENTIAL_JSON"

# 计划任务用 pythonw 跑，sys.stdout 是 None，print 会静默成功而结果永远看不到。
# 续期是低频高价值动作，每次都必须留痕，所以同时追加到日志文件。
RENEW_LOG = os.environ.get(
    "WORKBUDDY_RENEW_LOG",
    os.path.expanduser(r"~\.workbuddy\auth\renew.log"))


def _emit(obj, code):
    payload = json.dumps(obj, ensure_ascii=False)
    for value in signin._sensitive_values:      # 双保险：即使上游漏了也不泄露
        payload = payload.replace(value, "[REDACTED]")
    # 再兜一层：万一 GitHub 令牌被异常信息带出来，也在这里抹掉
    try:
        import github_secret as _gs
        if os.path.exists(_gs.TOKEN_FILE):
            with open(_gs.TOKEN_FILE, "r", encoding="utf-8") as _f:
                _tok = _f.read().strip()
            if _tok:
                payload = payload.replace(_tok, "[REDACTED]")
    except Exception:
        pass
    try:
        print(payload)
    except Exception:
        pass
    try:
        with open(RENEW_LOG, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (signin.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), payload))
    except Exception:
        pass
    return code


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.expanduser(
        r"~\.workbuddy\auth\cloud-plaintext.info"))
    args = ap.parse_args()

    # 1) 导出（内部已含 600 / git 仓库外 / 拒绝 Windows ACL 收紧失败的写入）
    sys.argv = ["export_plaintext.py", "--write", "--out", args.out]
    rc = export_plaintext.main()
    if rc != 0:
        return _emit({"result": "EXPORT_FAILED",
                      "report": "导出明文凭据失败，续期中止；云端仍用旧凭据，未被覆盖",
                      "needs_attention": True}, rc)

    # 2) 立刻校验：明文凭据能否通过服务端认证
    auth_file, _ = signin.find_auth_file()
    prev = os.environ.get("WORKBUDDY_AUTH_FILE")
    os.environ["WORKBUDDY_AUTH_FILE"] = args.out
    try:
        session = signin.load_session_retry(args.out)
        resolved = signin.resolve_session(session)
        headers = signin.build_headers(resolved)
        endpoint = ((resolved.get("auth") or {}).get("endpoint")
                    or signin.DEFAULT_ENDPOINT).rstrip("/")
        http, body = signin.post(endpoint + "/v2/billing/meter/checkin-activity-status",
                                 headers, retry=True)
    except Exception as exc:
        return _emit({"result": "VERIFY_FAILED",
                      "report": "凭据已导出，但服务端校验异常（%s）；云端可能已失效"
                                % type(exc).__name__,
                      "path": args.out, "needs_attention": True}, 1)
    finally:
        if prev is None:
            os.environ.pop("WORKBUDDY_AUTH_FILE", None)
        else:
            os.environ["WORKBUDDY_AUTH_FILE"] = prev

    if http != 200:
        return _emit({"result": "VERIFY_REJECTED", "http": http,
                      "report": "凭据已导出，但服务端返回 HTTP %s——续期未成功，"
                                "请在本机重新登录 WorkBuddy 后重跑" % http,
                      "path": args.out, "needs_attention": True}, 1)

    data = (body or {}).get("data") or {}

    # 3) 写进云端：把新凭据推送到 GitHub Actions Secret
    #    设计上分三态，绝不把「没配令牌」谎报成成功，也不因推送失败否定已完成的续期：
    #      已配令牌 + 推送成功 -> RENEWED（云端正本已更新）
    #      未配令牌            -> RENEWED_MANUAL（本机已就绪，需人工贴一次）
    #      推送失败            -> PUSH_FAILED（本机已就绪，云端仍是旧凭据）
    base = {
        "verified": True,
        "http": http,
        "path": args.out,
        "credential_format": "plaintext",
        "permission": "600 / ACL 已收紧（Windows）",
        "outside_git_repo": True,
        "streak_days": data.get("streak_days"),
        "total_credits": data.get("total_credits"),
    }

    push = None
    try:
        import github_secret as gs
        slug = gs.resolve_repo(HERE)
        owner, repo = slug.split("/", 1)
        token = gs.load_token()
        with open(args.out, "r", encoding="utf-8") as f:
            value = f.read().strip()
        push = gs.push_secret(owner, repo, SECRET_NAME, value, token)
    except Exception as exc:
        reason = str(exc)
        # 没配令牌 / 没识别到仓库属于"还没做一次性授权"，与真正的推送失败要分开报
        not_configured = ("未找到 GitHub 令牌文件" in reason
                          or "无法确定 GitHub 仓库" in reason)
        if not_configured:
            return _emit(dict(base, result="RENEWED_MANUAL", push="not_configured",
                              needs_attention=False,
                              report="明文凭据已重新导出并通过服务端校验（HTTP 200）。"
                                     "尚未完成 GitHub 授权或未识别目标仓库，云端 Secret 仍是旧值——"
                                     "请在仓库目录运行 setup-github-token.bat（或 python setup_github_token.py）"
                                     "完成一次性授权，之后这一步会自动完成。"), 0)
        return _emit(dict(base, result="PUSH_FAILED", push="failed", error=reason[:200],
                          needs_attention=True,
                          report="凭据已导出并通过校验，但写入云端 Secret 失败（%s）——"
                                 "云端仍是旧凭据，请检查令牌后重跑" % reason[:120]), 1)

    return _emit(dict(base, result="RENEWED", push="ok",
                      push_http=push["http"], key_id_tail=push["key_id_tail"],
                      needs_attention=False,
                      report="明文凭据已重新导出、通过服务端校验（HTTP 200），"
                             "并已自动写入云端 Secret（HTTP %s）——无需人工操作"
                             % push["http"]), 0)


if __name__ == "__main__":
    sys.exit(main())
