# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=[('gui/style.qss', 'gui'), ('gui/icons', 'gui/icons'),
           # the farm Ingest Check job: copied as source files next to each Deadline batch
           ('farm/ingest_check_job.py', 'farm')]
          + [('logic/' + m, 'logic') for m in ('settings.py', 'schema.py', 'studio_defaults.py',
                                                 'ingest_check.py', 'ingest_finish.py', 'product_names.py',
                                                 'report_layout.py', 'report_pdf.py')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='IngestDesktop',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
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
    name='IngestDesktop',
)
