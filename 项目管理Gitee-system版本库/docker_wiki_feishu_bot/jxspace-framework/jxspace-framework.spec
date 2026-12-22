# -*- mode: python ; coding: utf-8 -*-
"""
jxspace-framework V1.0.0
PyInstaller 打包配置文件
"""
import os, sys

block_cipher = None

app_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
icon_path = os.path.join(app_dir, 'app_icon.ico')

a = Analysis(
    ['app.py'],
    pathex=[app_dir],
    binaries=[],
    datas=[
        ('config.py', '.'),
        ('pages\\__init__.py', 'pages'),
        ('pages\\task_manager_page.py', 'pages'),
        ('pages\\task_monitor_page.py', 'pages'),
        ('pages\\task_file_list_page.py', 'pages'),
        ('feishu_bot.py', '.'),
        ('task_engine.py', '.'),
        ('app_icon.ico', '.'),
    ],
    hiddenimports=[
        'email',
        'email.mime',
        'email.mime.multipart',
        'email.mime.text',
        'email.mime.base',
        'email.mime.image',
        'ssl',
        '_ssl',
        'smtplib',
        'zipimport',
        'requests',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='jxspace-framework',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)
