#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""setup_cloud_secret.py — 引导你把凭据存进 GitHub 的 Secret（一次性设置）。

做三件事：
  1. 把凭据内容复制到剪贴板（你只需 Ctrl+V，避免手动选中出错）
  2. 打开 GitHub 的「新建 Secret」页面
  3. 打印该填什么

不打印凭据内容本身。剪贴板用完请覆盖。
"""
import os
import subprocess
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import github_secret as gs          # noqa: E402

CRED = os.path.join(os.path.expanduser("~"), ".workbuddy", "auth", "cloud-plaintext.info")

# 注意：这里刻意不改 sys.stdout 的编码。Python 3.6+ 在 Windows 控制台默认就走
# Unicode 控制台接口，中文能正常显示；一旦 reconfigure 成 utf-8 反而会绕过它，
# 在 GBK 控制台上变成乱码。


def main():
    print("=" * 60)
    print("  设置云端凭据（只需做这一次）")
    print("=" * 60)
    print()

    try:
        slug = gs.resolve_repo(HERE)
    except gs.SecretError as exc:
        print("[错误] " + str(exc))
        input("\n按回车退出...")
        return 1
    new_secret = "https://github.com/%s/settings/secrets/actions/new" % slug
    print("目标仓库：" + slug)
    print()

    if not os.path.exists(CRED):
        print("[错误] 找不到凭据文件：")
        print("       " + CRED)
        print("       请先跑一次凭据导出，再来。")
        input("\n按回车退出...")
        return 1

    with open(CRED, "rb") as f:
        data = f.read()
    if not data.strip():
        print("[错误] 凭据文件是空的，请重新导出。")
        input("\n按回车退出...")
        return 1

    # 1) 复制到剪贴板
    copied = False
    try:
        p = subprocess.run("clip", input=data, shell=True)
        copied = (p.returncode == 0)
    except Exception:
        copied = False

    print("[1/3] 凭据内容复制到剪贴板：%s" % ("成功" if copied else "失败"))
    if not copied:
        print("      复制失败，请手动用记事本打开下面这个文件、全选复制：")
        print("      " + CRED)
    print()

    print("[2/3] 在打开的网页里填写：")
    print()
    print("         Name   （上格）→  WORKBUDDY_CREDENTIAL_JSON")
    print("         Secret （下格）→  Ctrl+V 直接粘贴")
    print()
    print("      填完点最下面的绿色按钮 Add secret。")
    print()

    # 2) 打开页面
    try:
        ok = webbrowser.open(new_secret)
    except Exception:
        ok = False
    if not ok:
        print("      网页没自动打开，请手动访问：")
        print("      " + new_secret)
    print()

    print("[3/3] 存好之后，告诉你的助手一声，它会帮你手动触发一次云端验证。")
    print()
    print("-" * 60)
    print("安全提醒：剪贴板里现在有敏感凭据。填完后随便复制一段")
    print("          无关文字覆盖掉它，就不会留在剪贴板里了。")
    print("-" * 60)
    input("\n按回车退出...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
