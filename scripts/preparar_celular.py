"""Prepara o acesso ao painel pelo celular (mesmo Wi-Fi ou Tailscale).

Garante uma senha do painel (mínimo 12 caracteres) e mostra o endereço para abrir no celular.
Não altera regras do robô. Uso: chamado por scripts/iniciar-celular.bat (ou .sh).
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from robo import config  # noqa: E402


def garantir_senha(entrada=getpass.getpass, saida=print) -> bool:
    config.carregar()
    if config.senha_ok(config.get("PAINEL_SENHA")):
        return True
    saida(f"Para abrir o painel no celular é preciso uma senha (mínimo {config.SENHA_MIN} caracteres).")
    for _ in range(3):
        s1 = entrada("Crie a senha do painel: ")
        s2 = entrada("Repita a senha: ")
        if s1 != s2:
            saida("As senhas não conferem. Tente de novo.")
            continue
        try:
            config.salvar({"PAINEL_SENHA": s1})
        except ValueError as e:
            saida(str(e))
            continue
        saida("Senha salva no arquivo .env (não compartilhe esse arquivo).")
        return True
    return False


if __name__ == "__main__":
    sys.exit(0 if garantir_senha() else 1)
