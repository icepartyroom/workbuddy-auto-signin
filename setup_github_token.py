#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""setup_github_token.py — 一次性授权：让本机能够自动更新云端 Secret。

它会：
  1. 让你粘贴一个 GitHub 细粒度令牌（输入不回显，不在屏幕上出现）
  2. 立刻验证令牌对该仓库是否有 Secrets 读写权限
  3. 验证通过才保存到仓库之外、权限已收紧的文件里
  4. 顺手把当前凭据推送一次，端到端确认整条链路可用

安全约定：全程不打印令牌内容。令牌只写入本机受限文件，不进 git 仓库。
"""
import getpass
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import github_secret as gs          # noqa: E402
import export_plaintext as ep       # noqa: E402  复用 ACL 收紧逻辑

SECRET_NAME = "WORKBUDDY_CREDENTIAL_JSON"
CRED = os.path.join(os.path.expanduser("~"), ".workbuddy", "auth", "cloud-plaintext.info")


def line(t=""):
    print(t)


def main():
    line("=" * 62)
    line("  一次性授权：让本机自动更新云端凭据（只需做这一次）")
    line("=" * 62)
    line()
    try:
        slug = gs.resolve_repo(HERE)
    except gs.SecretError as exc:
        line("[异常] " + str(exc))
        input("\n按回车退出...")
        return 1
    owner, repo = slug.split("/", 1)
    line("目标仓库：" + slug)
    line()
    line("在开始前，请先在浏览器里创建令牌（细粒度）：")
    line("  1. 打开 https://github.com/settings/personal-access-tokens/new")
    line("  2. Token name 随便填，例如 workbuddy-secret-updater")
    line("  3. Expiration 建议选 90 天或更长（到期后重跑本工具即可）")
    line("  4. Repository access → Only select repositories → 选 " + repo)
    line("  5. Permissions 区域点右侧的「+ Add permissions」按钮  ← 先点这个，")
    line("        列表才会展开；然后在里面找到 Secrets")
    line("        把它的访问级别设为 Read and write")
    line("  6. 点最下面的 Generate token，复制那串以 github_pat_ 开头的字符")
    line()
    line("  提示：Secrets 在 Repository permissions 分组里，可按字母顺序往下找，")
    line("        或在展开后的搜索框中输入 Secrets 快速定位。")
    line()

    try:
        token = getpass.getpass("请粘贴令牌后按回车（输入不会显示）: ")
    except (KeyboardInterrupt, EOFError):
        line("\n已取消，未做任何改动。")
        return 1
    token = token.strip()
    if not token:
        line("没有输入内容，已取消。")
        return 1

    line()
    line("正在验证令牌……")
    ok, msg = gs.verify_token(owner, repo, token)
    line(("[正常] " if ok else "[异常] ") + msg)
    if not ok:
        line()
        line("未保存。请按上面的提示检查令牌权限后重跑本工具。")
        input("\n按回车退出...")
        return 1

    # 保存（权限收紧，仓库之外）
    target = gs.TOKEN_FILE
    d = os.path.dirname(target)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(target, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(token)
    acl = None
    if os.name == "nt":
        acl = ep._harden_acl_windows(target)
    gs.save_repo(slug)
    line("[正常] 令牌已保存到本机受限文件：")
    line("       " + target)
    line("       访问权限：" + (acl or "600（POSIX）"))
    line("       该文件在任何 git 仓库之外，不会被提交。")

    # 端到端验收：把当前凭据真的推一次
    line()
    line("正在做一次端到端验证（把当前凭据推送到云端 Secret）……")
    if not os.path.exists(CRED):
        line("[注意] 还没导出过凭据，跳过推送验证。")
        line("       稍后跑一次凭据续期任务即可。")
    else:
        try:
            with open(CRED, "r", encoding="utf-8") as f:
                value = f.read().strip()
            res = gs.push_secret(owner, repo, SECRET_NAME, value, token)
            line("[正常] 云端 Secret 已更新（HTTP %s，密钥尾部 %s）"
                 % (res["http"], res["key_id_tail"]))
            line("       仓库：" + res["repo"] + "  Secret：" + res["secret"])
            line("       至此『导出 → 校验 → 写进云端』已全自动闭环。")
        except gs.SecretError as exc:
            line("[异常] 推送失败：" + str(exc))
            line("       令牌已保存，但这次推送没成功。")
            input("\n按回车退出...")
            return 1

    line()
    line("完成。以后本机的续期任务会自动更新云端凭据，你不用再手动贴。")
    input("\n按回车退出...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
