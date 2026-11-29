"""Cliente HTTP compartilhado, com retentativas e respeito a limites (429/Retry-After)."""
import asyncio
import random

import httpx

_cliente = None
UA = "RoboAchadinhos/1.0 (+uso pessoal; APIs oficiais)"


def cliente() -> httpx.AsyncClient:
    global _cliente
    if _cliente is None or _cliente.is_closed:
        _cliente = httpx.AsyncClient(timeout=httpx.Timeout(25.0), headers={"User-Agent": UA},
                                     follow_redirects=False, limits=httpx.Limits(max_connections=10))
    return _cliente


async def fechar():
    if _cliente and not _cliente.is_closed:
        await _cliente.aclose()


async def requisitar(metodo, url, tentativas=4, **kw) -> httpx.Response:
    """Repete em falhas de rede, 429 e 5xx com backoff exponencial. Erros 4xx retornam direto."""
    ultimo = None
    for n in range(tentativas):
        try:
            r = await cliente().request(metodo, url, **kw)
            if r.status_code == 429 or r.status_code >= 500:
                espera = float(r.headers.get("Retry-After") or 0) or (2 ** n) * 2 + random.random()
                ultimo = r
                if n < tentativas - 1:
                    await asyncio.sleep(min(espera, 120))
                    continue
            return r
        except (httpx.TransportError, httpx.TimeoutException) as e:
            ultimo = e
            if n < tentativas - 1:
                await asyncio.sleep((2 ** n) * 2 + random.random())
    if isinstance(ultimo, httpx.Response):
        return ultimo
    raise ultimo
