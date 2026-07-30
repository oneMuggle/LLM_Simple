# -*- mode: python ; coding: utf-8 -*-
a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('marketplace', 'marketplace'),
        ('skills', 'skills'),
        ('prompts', 'prompts'),
    ],
    hiddenimports=[
        'PyQt5.QtCore', 'PyQt5.QtGui', 'PyQt5.QtWidgets',
        'api.client', 'api.config', 'api.types',
        'api.middleware.prompt', 'api.middleware.circuit', 'api.middleware.compact',
        'agent.context_manager', 'agent.tool_chain_tracker',
        'tools.manager', 'tools.marketplace', 'tools.registry',
        'skills.loader', 'skills.frontmatter', 'skills.tool',
    ],
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'unittest', 'email', 'xmlrpc', 'pydoc'],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, a.binaries, a.datas,
    name='LLM_Simple',
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=None,
)
