"""Inicia o Robô de Achadinhos (painel + motor) em um único processo.

    python run.py            # painel em http://127.0.0.1:8000
    python run.py --parar    # encerra o robô que está rodando em segundo plano
"""
import logging
import logging.handlers
import os
import signal
import socket
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from robo import config  # noqa: E402

config.carregar()
PID = config.DADOS / "robo.pid"
HOST = os.environ.get("ROBO_HOST", "127.0.0.1")
# PORT: variável padrão de plataformas como Railway/Render
PORTA = int(os.environ.get("PORT") or os.environ.get("ROBO_PORTA", "8000"))


def vivo(pid: int) -> bool:
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def ip_local() -> str | None:
    """IP do PC na rede local (não envia nada: só consulta a rota de saída)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
            return None if ip.startswith("127.") else ip
    except OSError:
        return None


def abrir_navegador(url: str):
    """Executável: abre o painel no navegador assim que o servidor responder."""
    import threading
    import webbrowser

    def esperar():
        for _ in range(60):
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", PORTA)) == 0:
                    webbrowser.open(url)
                    return
            threading.Event().wait(0.5)
    threading.Thread(target=esperar, daemon=True).start()


def parar():
    if not PID.exists():
        print("Robô não está rodando (sem arquivo de PID).")
        return
    pid = int(PID.read_text().strip() or 0)
    if pid and vivo(pid):
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            os.kill(pid, signal.SIGTERM)
        print(f"Robô (PID {pid}) encerrado.")
    PID.unlink(missing_ok=True)


def main():
    if "--parar" in sys.argv:
        return parar()
    config.DADOS.mkdir(parents=True, exist_ok=True)
    if PID.exists():
        antigo = int(PID.read_text().strip() or 0)
        if antigo and antigo != os.getpid() and vivo(antigo):
            print(f"O robô já está rodando (PID {antigo}). Painel: http://{HOST}:{PORTA}")
            if getattr(sys, "frozen", False):
                import webbrowser
                webbrowser.open(f"http://127.0.0.1:{PORTA}")
            return
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1" if HOST in ("0.0.0.0", "::") else HOST, PORTA)) == 0:
            print(f"A porta {PORTA} já está em uso. Defina ROBO_PORTA para outra porta.")
            return
    if HOST not in ("127.0.0.1", "localhost", "::1") and not config.senha_ok(config.get("PAINEL_SENHA")):
        print(f"Segurança: para expor o painel na rede (ROBO_HOST diferente de 127.0.0.1) defina PAINEL_SENHA "
              f"com pelo menos {config.SENHA_MIN} caracteres (variável de ambiente ou dados/.env). Encerrando.")
        sys.exit(2)
    PID.write_text(str(os.getpid()))
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    arq = logging.handlers.RotatingFileHandler(config.DADOS / "robo.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    arq.setFormatter(fmt)
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    raiz.addHandler(arq)
    # httpx registra URLs completas em INFO (a URL do Telegram contém o token) -> silenciar
    for ruidoso in ("httpx", "httpcore"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)
    if sys.stdout:
        con = logging.StreamHandler(sys.stdout)
        con.setFormatter(fmt)
        raiz.addHandler(con)
    import uvicorn
    from robo.web import app
    if getattr(sys, "frozen", False) and "--sem-navegador" not in sys.argv:
        abrir_navegador(f"http://127.0.0.1:{PORTA}")
    print(f"Robô de Achadinhos — painel em http://{'127.0.0.1' if HOST == '0.0.0.0' else HOST}:{PORTA}  (Ctrl+C para encerrar)")
    if HOST in ("0.0.0.0", "::"):
        ip = ip_local()
        if ip:
            print(f"No celular (mesmo Wi-Fi): http://{ip}:{PORTA}   | usuário: qualquer | senha: a do painel")
    try:
        uvicorn.run(app, host=HOST, port=PORTA, log_level="warning", access_log=False, log_config=None)
    finally:
        PID.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
