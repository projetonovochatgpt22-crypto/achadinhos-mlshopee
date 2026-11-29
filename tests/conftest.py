import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["ROBO_ENV_FILE"] = os.devnull


@pytest.fixture(autouse=True)
def banco(tmp_path, monkeypatch):
    from robo import config, db
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    # Arquivos gerados nos testes (ex.: backup) vão para pasta temporária, nunca para dados/ do projeto.
    # Sem isso, numa cópia limpa (sem a pasta dados/) o teste de backup falhava.
    monkeypatch.setattr(config, "DADOS", tmp_path)
    db._conn = None
    db.conectar(tmp_path / "t.db")
    yield
    db._conn.close()
    db._conn = None
