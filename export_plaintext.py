#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""export_plaintext.py — 把本机加密凭据导出为明文凭据，供无客户端的云端使用。

设计约束（与上游 signin.py 一致，不重新实现任何解密逻辑）：
  * 复用 signin.py 的 find_auth_file / load_session_retry / resolve_session，
    解密仍走客户端运行时 + 内存管道，本脚本不接触密钥。
  * 绝不打印、记录、转发 token 内容；输出只有结构与元信息。
  * 默认检查模式（--check），必须显式 --write 才落盘。
  * 落盘权限 600，且拒绝写入 git 仓库内部。

用法：
    python export_plaintext.py --check                 # 只报告，不写
    python export_plaintext.py --write --out <路径>     # 确认后真正写出
"""
import argparse
import json
import os
import stat
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import signin  # noqa: E402  复用上游探测/解密逻辑


def _fail(code, message, extra=None):
    out = {"result": code, "report": message, "needs_attention": True}
    if extra:
        out.update(extra)
    print(json.dumps(out, ensure_ascii=False))
    return 2


def _is_inside_git_repo(path):
    """逐级向上找 .git 目录或 .git 文件（worktree 场景），命中即拒绝写入。"""
    cur = os.path.abspath(path)
    while True:
        if os.path.exists(os.path.join(cur, ".git")):
            return True
        parent = os.path.dirname(cur)
        if parent == cur:
            return False
        cur = parent


def _harden_acl_windows(path):
    """用 icacls 去掉继承权限，只留当前用户完全控制。

    Windows 没有 POSIX 权限位：os.chmod 只能翻转只读标志，os.open 的 0o600 会被
    系统忽略。所以这里必须走 ACL，否则新建文件默认继承父目录、往往是 Everyone 可读，
    会出现「代码说 600、实际任何人可读」的假象。返回可读描述，失败返回 None。
    """
    import subprocess
    current = os.environ.get("USERNAME") or ""
    if not current:
        return None
    try:
        # icacls 在中文 Windows 上输出 GBK，用 text=True 会按 UTF-8 解码并抛
        # UnicodeDecodeError（表现为 subprocess 的 reader 线程崩溃）。改用字节流。
        proc = subprocess.run(
            ["icacls", path, "/inheritance:r", "/grant:r", "%s:F" % current],
            capture_output=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return "ACL: 仅 %s 完全控制（继承已移除）" % current


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--check", action="store_true", help="只检查，不写文件（默认行为）")
    ap.add_argument("--write", action="store_true", help="确认后真正写出明文凭据")
    ap.add_argument("--out", default="", help="输出路径（--write 时必填）")
    args = ap.parse_args()

    if args.check and args.write:
        return _fail("ERROR", "--check 与 --write 不能同时使用")

    auth_file, looked_in = signin.find_auth_file()
    if not auth_file or not os.path.exists(auth_file):
        return _fail("NO_AUTH", "未找到 WorkBuddy 登录凭据，请先在本机登录桌面端",
                     {"looked_in": looked_in})

    try:
        session = signin.load_session_retry(auth_file)
    except json.JSONDecodeError:
        return _fail("ERROR", "登录凭据文件不是合法 JSON，请重新登录 WorkBuddy 桌面端")
    except Exception as exc:
        return _fail("ERROR", "读取登录凭据失败（%s）" % type(exc).__name__)

    # 复用上游解密：sym-v1 会在本机客户端子进程内解出明文，只经内存管道返回。
    try:
        resolved = signin.resolve_session(session)
    except signin.AuthError as exc:
        return _fail("AUTH_ERROR", "解密失败：%s（客户端版本与凭据可能不匹配）"
                     % exc.output().get("result", "UNKNOWN"))

    auth = resolved["auth"]
    account = resolved["account"]
    token = auth["accessToken"]
    # 只做存在性与形态校验，绝不输出 token 本身。
    if not signin._valid_token(token):
        return _fail("AUTH_ERROR", "解密结果形态校验未通过")

    endpoint = auth.get("endpoint") or signin.DEFAULT_ENDPOINT
    target = os.path.abspath(args.out) if args.out else ""

    # 云端只靠这份文件鉴权：字段与桌面端结构一致即可被 find_auth_file/validate 接受
    export = {
        "auth": {"accessToken": token, "endpoint": endpoint, "domain": auth.get("domain", "")},
        "account": {"uid": account["uid"],
                    "enterpriseId": account.get("enterpriseId", "")},
    }

    if not args.write:
        print(json.dumps({
            "result": "CHECK_OK",
            "mode": "check",
            "wrote_file": False,
            "source_credential_format": signin._token_format(session["auth"]["accessToken"]),
            "exported_format": "plaintext",
            "endpoint": endpoint,
            "has_access_token": True,
            "access_token_length": len(token),
            "has_uid": bool(account["uid"]),
            "has_enterprise_id": bool(account.get("enterpriseId")),
            "target": target or "(未指定，--write 时必填)",
            "needs_attention": False,
            "report": "检查通过：可解密为明文凭据；未写出任何文件。确认后加 --write --out <路径> 落盘",
        }, ensure_ascii=False))
        return 0

    if not target:
        return _fail("ERROR", "--write 必须用 --out 指定输出路径")
    if _is_inside_git_repo(target):
        return _fail("ERROR", "拒绝写入 git 仓库内部（含父目录链上的 .git），请选仓库外路径")

    d = os.path.dirname(target)
    if d and not os.path.isdir(d):
        return _fail("ERROR", "目标目录不存在：%s" % d)

    # 先以 600 创建，避免出现「先宽后紧」的窗口期。
    # 注意：Windows 上 os.open(..., 0o600) 不会落实 POSIX 权限位，
    # os.chmod 在 NTFS 上也只能翻转只读标志——真正收紧访问控制要靠 icacls。
    # 因此这里的 600 仅对 POSIX 生效，Windows 分支另行处理并如实报告。
    if os.name != "nt":
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        fd = os.open(target, flags, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(export, f, ensure_ascii=False)
        except Exception as exc:
            return _fail("ERROR", "写出失败（%s）" % type(exc).__name__)
        os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)  # 600
        perm_desc, perm_ok = "600", True
    else:
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        fd = os.open(target, flags, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(export, f, ensure_ascii=False)
        except Exception as exc:
            return _fail("ERROR", "写出失败（%s）" % type(exc).__name__)
        acl = _harden_acl_windows(target)
        perm_ok = acl is not None
        perm_desc = acl or "ACL收紧失败：文件对所有用户可读写（需手动处理）"
        if not perm_ok:
            print(json.dumps({
                "result": "WROTE",
                "mode": "write",
                "wrote_file": True,
                "path": target,
                "mode_bits": perm_desc,
                "exported_format": "plaintext",
                "needs_attention": True,
                "report": "文件已写出，但权限未能收紧；请立刻手动收紧 ACL 或删除该文件",
            }, ensure_ascii=False))
            return 1

    print(json.dumps({
        "result": "WROTE",
        "mode": "write",
        "wrote_file": True,
        "path": target,
        "mode_bits": perm_desc,
        "permission_enforced": perm_ok,
        "exported_format": "plaintext",
        "endpoint": endpoint,
        "bytes": os.path.getsize(target),
        "needs_attention": False,
        "report": "明文凭据已写出（权限已收紧，位于 git 仓库之外）；未打印任何 token 内容",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
