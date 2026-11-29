# PyInstaller: gera RoboAchadinhos.exe (um único arquivo). Usado pelo workflow "Executável Windows".
# Uso local: pyinstaller robo.spec
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

ocultos = collect_submodules("uvicorn") + collect_submodules("robo")
dados = [("robo/web/index.html", "robo/web")] + collect_data_files("tzdata")

a = Analysis(["run.py"], pathex=["."], datas=dados, hiddenimports=ocultos, excludes=["tkinter", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="RoboAchadinhos", console=True, upx=False)
