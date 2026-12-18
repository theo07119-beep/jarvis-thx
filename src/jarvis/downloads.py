"""Indicador de downloads do Vértice, mostrado na aba Sobre das configurações.

Soma o ``download_count`` público dos assets ``Vertice-Setup-*.exe`` das
releases oficiais no GitHub. É só isso — downloads, não "pessoas online
agora": sem servidor próprio não dá para saber quem está usando neste
momento, e nenhum dado de quem usa é coletado. O número fica em cache local
(``downloads_cache.json``) por algumas horas; sem internet e sem cache, a
tela simplesmente esconde o número em vez de inventar um.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from jarvis import dados

logger = logging.getLogger(__name__)

ARQUIVO_CACHE_DOWNLOADS = "downloads_cache.json"
REPOSITORIO = "theo07119-beep/vertice"
URL_RELEASES = f"https://api.github.com/repos/{REPOSITORIO}/releases?per_page=100"
CACHE_DOWNLOADS_HORAS = 6
_TIMEOUT_DOWNLOADS_S = 5.0


def _cache_downloads(pasta: Path | None) -> tuple[int | None, datetime | None]:
    """(downloads, quando foi buscado) do cache local; (None, None) sem cache válido."""
    bruto = dados.ler(ARQUIVO_CACHE_DOWNLOADS, {}, pasta=pasta)
    if not isinstance(bruto, dict):
        return None, None
    total = bruto.get("downloads")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        return None, None
    quando = None
    if isinstance(bruto.get("atualizado_em"), str):
        try:
            quando = datetime.fromisoformat(bruto["atualizado_em"])
        except ValueError:
            quando = None
    return total, quando


def somar_downloads(releases: object) -> int | None:
    """Soma o download_count público dos instaladores; None se o formato não presta."""
    if not isinstance(releases, list):
        return None
    total = 0
    achou = False
    for release in releases:
        if not isinstance(release, dict):
            continue
        assets = release.get("assets")
        if not isinstance(assets, list):
            continue
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            nome = asset.get("name")
            contagem = asset.get("download_count")
            if (
                isinstance(nome, str)
                and nome.startswith(("Vertice-Setup-", "Vértice-Setup-"))
                and nome.endswith(".exe")
                and isinstance(contagem, int)
                and not isinstance(contagem, bool)
                and contagem >= 0
            ):
                total += contagem
                achou = True
    return total if achou else None


def downloads_instalador(
    *,
    pasta: Path | None = None,
    cliente: Any = None,
    agora: datetime | None = None,
) -> int | None:
    """Downloads do instalador (GitHub Releases), com cache local e falha silenciosa.

    Cache fresco (menos de ``CACHE_DOWNLOADS_HORAS``) evita chamar a API. Sem
    internet ou com a API fora do ar, devolve o último número conhecido do
    cache; sem cache nenhum, devolve None e a tela esconde o indicador.
    Nunca levanta exceção e nunca inventa número.

    Args:
        pasta: pasta de dados; None usa a pasta do usuário.
        cliente: cliente HTTP compatível com ``httpx.Client`` (injetável em testes).
        agora: relógio injetável em testes; None usa a hora real.
    """
    momento = agora or datetime.now()
    cache, quando = _cache_downloads(pasta)
    if cache is not None and quando is not None:
        if momento - quando < timedelta(hours=CACHE_DOWNLOADS_HORAS):
            return cache
    proprio = cliente is None
    http = cliente
    try:
        if http is None:
            import httpx

            http = httpx.Client(
                timeout=httpx.Timeout(_TIMEOUT_DOWNLOADS_S),
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "Vertice",
                },
            )
        resposta = http.get(URL_RELEASES)
        if resposta.status_code != 200:
            logger.debug("downloads: GitHub respondeu %s", resposta.status_code)
            return cache
        total = somar_downloads(resposta.json())
    except Exception:  # noqa: BLE001 - sem internet o indicador só some
        logger.debug("downloads: nao consegui consultar o GitHub", exc_info=True)
        return cache
    finally:
        if proprio and http is not None:
            http.close()
    if total is None:
        return cache
    dados.gravar(
        ARQUIVO_CACHE_DOWNLOADS,
        {"downloads": total, "atualizado_em": momento.isoformat(timespec="seconds")},
        pasta=pasta,
    )
    return total


def estado_para_tela(
    *,
    pasta: Path | None = None,
    cliente: Any = None,
    agora: datetime | None = None,
    buscar_rede: bool = False,
) -> dict[str, Any]:
    """O que a aba Sobre mostra: ``{"downloads": N}`` ou ``{"downloads": None}``.

    Sem ``buscar_rede``, usa só o cache local (abrir as configurações nunca
    espera a internet); com ele, consulta o GitHub e atualiza o cache.
    """
    if buscar_rede:
        total = downloads_instalador(pasta=pasta, cliente=cliente, agora=agora)
    else:
        total, _quando = _cache_downloads(pasta)
    return {"downloads": total}
