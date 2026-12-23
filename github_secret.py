#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""github_secret.py — 把凭据写入 GitHub 仓库的 Actions Secret。

GitHub 要求 Secret 值必须用「仓库公钥 + libsodium 密封盒」加密后上传，
标准库做不到，因此依赖 PyNaCl。**必须用装了 PyNaCl 的解释器运行**
（本项目的隔离 venv），否则会如实报错而不是静默失败。

安全约定（与整个项目一致）：
  * 绝不打印 GitHub 令牌内容
  * 绝不打印被写入的凭据值
  * 任何异常信息都经过脱敏，不含令牌
"""
import base64
import json
import os
import urllib.error
import urllib.request

API = "https://api.github.com"
API_VERSION = "2022-11-28"
TOKEN_FILE = os.path.expanduser(r"~\.workbuddy\auth\github-token.txt")

REPO_CONFIG_FILE = os.path.expanduser(r"~\.workbuddy\auth\github-repo.txt")
ENV_REPO_KEYS = ("WORKBUDDY_GITHUB_REPO", "GITHUB_REPOSITORY")


def _parse_repo_slug(text):
    """从 owner/repo、https 或 ssh 形式的地址中提取 owner/repo。解析失败返回 None。"""
    raw = (text or "").strip()
    if not raw:
        return None
    if raw.startswith("git@") and ":" in raw:
        raw = raw.split(":", 1)[1]
    elif "://" in raw:
        raw = raw.split("://", 1)[1]
        raw = raw.split("/", 1)[1] if "/" in raw else ""
    raw = raw.strip("/")
    if raw.endswith(".git"):
        raw = raw[:-4]
    parts = raw.split("/")
    if len(parts) == 2 and all(parts) and " " not in raw:
        return raw
    return None


def resolve_repo(start_dir=None):
    """解析目标仓库 'owner/repo'，代码里不写死任何账号或仓库名。

    优先级：环境变量 -> 脚本所在 git 仓库的 origin 远端 -> 本机配置文件。
    三处都没有时抛 SecretError，并说明三种配置方式。
    """
    for key in ENV_REPO_KEYS:
        slug = _parse_repo_slug(os.environ.get(key))
        if slug:
            return slug

    start = start_dir or os.path.dirname(os.path.abspath(__file__))
    try:
        import subprocess
        proc = subprocess.run(
            ["git", "-C", start, "config", "--get", "remote.origin.url"],
            capture_output=True, timeout=10,
        )
        if proc.returncode == 0:
            slug = _parse_repo_slug(proc.stdout.decode("utf-8", "replace"))
            if slug:
                return slug
    except Exception:
        pass

    try:
        if os.path.isfile(REPO_CONFIG_FILE):
            with open(REPO_CONFIG_FILE, "r", encoding="utf-8") as f:
                slug = _parse_repo_slug(f.read())
            if slug:
                return slug
    except Exception:
        pass

    raise SecretError(
        "无法确定 GitHub 仓库（owner/repo）。请任选一种方式：\n"
        "  1) 在 git clone 的仓库目录内运行（自动读取 origin 远端）；\n"
        "  2) 设置环境变量 WORKBUDDY_GITHUB_REPO=owner/repo；\n"
        "  3) 把 owner/repo 写入文件：%s" % REPO_CONFIG_FILE)


def save_repo(slug):
    """把目标仓库记到本机配置文件（仓库外），供无 .git 的部署目录复用。"""
    parsed = _parse_repo_slug(slug)
    if not parsed:
        return False
    try:
        d = os.path.dirname(REPO_CONFIG_FILE)
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        with open(REPO_CONFIG_FILE, "w", encoding="utf-8") as f:
            f.write(parsed + "\n")
        return True
    except OSError:
        return False


class SecretError(Exception):
    """写入失败。message 已脱敏，不含任何令牌或凭据内容。"""


def load_token(path=TOKEN_FILE):
    """读取本机存放的 GitHub 令牌。找不到时给出可执行的下一步提示。"""
    if not os.path.exists(path):
        raise SecretError(
            "未找到 GitHub 令牌文件：%s\n"
            "请先双击 setup-github-token.bat 完成一次性授权。" % path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            token = f.read().strip()
    except OSError as exc:
        raise SecretError("读取令牌文件失败（%s）" % type(exc).__name__) from None
    if not token:
        raise SecretError("令牌文件是空的，请重新运行 setup-github-token.bat")
    return token


def _request(method, url, token, payload=None):
    """发一次 API 请求。返回 (status, body)。异常信息不含令牌。"""
    data = None
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": "workbuddy-auto-signin",
    }
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            body = json.loads(raw)
        except Exception:
            body = {"message": raw[:200]}
        return exc.code, body
    except Exception as exc:
        raise SecretError("网络请求失败（%s）" % type(exc).__name__) from None


def _seal(public_key_b64, value):
    """用仓库公钥做 libsodium 密封盒加密，返回 base64 密文。

    GitHub 服务端用对应私钥解开，中间过程不落盘、不打印。
    """
    try:
        from nacl import encoding, public
    except ImportError:
        raise SecretError(
            "缺少 PyNaCl，无法加密。请先安装再重试：\n"
            "  python -m pip install pynacl\n"
            "（必须装在本脚本所用的解释器下；计划任务用 pythonw，请用同一个 Python 安装）"
        ) from None
    pk = public.PublicKey(public_key_b64.encode("ascii"), encoding.Base64Encoder())
    sealed = public.SealedBox(pk).encrypt(value.encode("utf-8"))
    return base64.b64encode(sealed).decode("ascii")


def push_secret(owner, repo, secret_name, value, token):
    """写入（或覆盖）一个 Actions Secret。返回结果摘要 dict。

    失败抛 SecretError；成功返回 http 状态与 key_id 末 4 位（便于对账，无敏感性）。
    """
    base = "%s/repos/%s/%s" % (API, owner, repo)

    status, body = _request("GET", base + "/actions/secrets/public-key", token)
    if status == 401:
        raise SecretError("令牌被拒绝（HTTP 401）：令牌可能已过期或被撤销")
    if status == 403:
        raise SecretError("权限不足（HTTP 403）：请确认令牌对该仓库有 Secrets 读写权限")
    if status == 404:
        raise SecretError("仓库不存在或令牌无权访问：%s/%s" % (owner, repo))
    if status != 200:
        raise SecretError("获取仓库公钥失败（HTTP %s）" % status)

    key_id = body.get("key_id")
    pubkey = body.get("key")
    if not key_id or not pubkey:
        raise SecretError("仓库公钥返回格式异常")

    encrypted = _seal(pubkey, value)

    status, body = _request(
        "PUT", "%s/actions/secrets/%s" % (base, secret_name), token,
        {"encrypted_value": encrypted, "key_id": key_id})
    if status not in (201, 204):
        msg = (body or {}).get("message") or ""
        raise SecretError("写入 Secret 失败（HTTP %s）%s" % (status, msg[:120]))

    return {"http": status, "key_id_tail": key_id[-4:], "secret": secret_name,
            "repo": "%s/%s" % (owner, repo)}


def verify_token(owner, repo, token):
    """验证令牌是否可用（只读探测）。返回 (ok, 说明文字)。不泄露令牌。"""
    base = "%s/repos/%s/%s" % (API, owner, repo)
    status, body = _request("GET", base, token)
    if status == 200:
        name = body.get("full_name", "%s/%s" % (owner, repo))
        if not body.get("permissions", {}).get("admin") and \
           not body.get("permissions", {}).get("push"):
            return False, "令牌能读到仓库 %s，但看起来没有写权限" % name
        status2, _ = _request("GET", base + "/actions/secrets/public-key", token)
        if status2 != 200:
            return False, ("能访问仓库，但读不到 Secrets 公钥（HTTP %s）——"
                           "请给令牌加上 Secrets: Read and write 权限" % status2)
        return True, "令牌有效，且对该仓库具备 Secrets 读写权限"
    if status == 401:
        return False, "令牌无效或已过期（HTTP 401）"
    if status == 404:
        return False, ("访问不到仓库 %s/%s（HTTP 404）——"
                       "请确认令牌已勾选这个仓库" % (owner, repo))
    return False, "验证失败（HTTP %s）" % status
