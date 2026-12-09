# -*- mode: python ; coding: utf-8 -*-
"""Comfyui-Box PyInstaller spec (onedir 模式)

- 入口: source-code/backend/main.py
- exe 图标: source-code/resource/img/logo/icon.ico
- 数据文件:
    source-code/resource/{config,models,img/logo} -> 同名子目录
        (onedir 下落到 _internal/resource，只含运行时必读的配置模板/模型/图标)
    source-code/dist     -> dist         (onedir 下落到 _internal/dist，main.py 已做 _internal 回退)
- 依赖: pythonnet / webview 用 collect_all 收集 native 依赖
"""
import os
from PyInstaller.utils.hooks import collect_all

# SPECPATH 由 PyInstaller 注入，指向本 spec 所在目录（即 source-code），
# 因此换机器、换盘符、换 clone 位置都能直接打包，与 updater.spec 的取法保持一致。
ROOT = os.path.abspath(SPECPATH)
BACKEND = os.path.join(ROOT, 'backend')

pythonnet_datas, pythonnet_bins, pythonnet_hiddenimports = collect_all('pythonnet')
webview_datas, webview_bins, webview_hiddenimports = collect_all('webview')

a = Analysis(
    [os.path.join(BACKEND, 'main.py')],
    pathex=[BACKEND, ROOT],
    binaries=[*pythonnet_bins, *webview_bins],
    datas=[
        # 只收运行时真正会读的子目录：config 模板、NSFW 模型、窗口/托盘图标。
        # img 下的 icons/avatars/qr 已由 vite publicDir 复制进 dist，这里再整包
        # resource 会让同一批文件在 _internal 下出现两份。
        (os.path.join(ROOT, 'resource', 'config'), 'resource/config'),
        (os.path.join(ROOT, 'resource', 'models'), 'resource/models'),
        (os.path.join(ROOT, 'resource', 'img', 'logo'), 'resource/img/logo'),
        (os.path.join(ROOT, 'dist'), 'dist'),
    ],
    hiddenimports=[
        'pythonnet', 'clr',
        *pythonnet_hiddenimports,
        *webview_hiddenimports,
        'backend', 'backend.src',
    ],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Comfyui-Box',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    # 先保留控制台便于排查打包问题；验证通过后改为 False 可隐藏黑窗口
    console=True,
    icon=os.path.join(ROOT, 'resource', 'img', 'logo', 'icon.ico'),
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Comfyui-Box',
)
