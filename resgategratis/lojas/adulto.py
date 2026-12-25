"""Detecta jogos com conteúdo adulto/erótico para pedir confirmação antes de resgatar.

Fontes, da mais confiável para a menos:
  - Steam: os "content descriptors" da própria loja (ids 3 e 4 = conteúdo sexual adulto/frequente).
  - GOG: as tags "NSFW", "Hentai" etc. do catálogo.
  - Palavras no título ("hentai", "erotic"...).
Epic, GOG e Amazon não informam isso de forma confiável, então o jogo é procurado pelo
título na Steam e na GOG. Violência ou terror sozinhos NÃO contam como conteúdo adulto.
"""
from __future__ import annotations

import logging
import re
import unicodedata
import urllib.parse
from functools import lru_cache

from .base import http_get

log = logging.getLogger(__name__)

STEAM_BUSCA = "https://store.steampowered.com/api/storesearch/?term={termo}&cc=US&l=english"
STEAM_DETALHES = "https://store.steampowered.com/api/appdetails?appids={appid}&filters=content_descriptors"
GOG_BUSCA = "https://catalog.gog.com/v1/catalog?query=like%3A{termo}&limit=10&locale=en-US"

# https://store.steampowered.com/account/preferences (seção "Mature Content").
# O id 1 ("alguma nudez ou conteúdo sexual") fica de fora de propósito: The Witcher 3, Cyberpunk 2077
# e Baldur's Gate 3 têm esse id. Os jogos eróticos (ex.: HuniePop) têm o 3 e/ou o 4.
DESCRITORES_STEAM = {
    3: "conteúdo sexual só para adultos",
    4: "nudez ou conteúdo sexual frequente",
}
# Na GOG, "Sexual Content" e "Nudity" também aparecem em The Witcher 3; "NSFW" só nos eróticos.
TAGS_GOG = {"nsfw", "hentai", "erotic", "eroge"}
PALAVRAS = re.compile(r"\b(hentai|erotic[ao]?|eroge|nsfw|porn\w*|uncensored)\b|18\+", re.I)
EDICAO = re.compile(
    r"[\s:–—-]*\b(digital\s+)?(deluxe|gold|complete|definitive|ultimate|standard|premium|enhanced|special|"
    r"collector'?s|anniversary|remastered|master\s+crafted|game\s+of\s+the\s+year|goty)\s+edition\s*$",
    re.I,
)


def normalizar(titulo: str) -> str:
    texto = re.sub(r"[™®©]", "", titulo)  # NFKD transformaria ™ em "TM"
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto.lower()).split())


def variantes(titulo: str) -> set[str]:
    """O título e o título sem o sufixo de edição ("Deluxe Edition" etc.)."""
    return {normalizar(titulo), normalizar(EDICAO.sub("", titulo))} - {""}


def descritores_steam(ids) -> str | None:
    motivos = list(dict.fromkeys(DESCRITORES_STEAM[i] for i in ids or [] if i in DESCRITORES_STEAM))
    return f"Steam: {', '.join(motivos)}" if motivos else None


def tags_gog(tags) -> str | None:
    achadas = [t.get("name") or t.get("slug") for t in tags or [] if t.get("slug") in TAGS_GOG]
    return f"GOG: {', '.join(achadas)}" if achadas else None


@lru_cache(maxsize=64)
def pela_steam(titulo: str) -> str | None:
    alvo = variantes(titulo)
    dados = http_get(STEAM_BUSCA.format(termo=urllib.parse.quote(titulo)))
    for item in dados.get("items") or []:
        if item.get("type") != "app" or normalizar(item.get("name", "")) not in alvo:
            continue
        appid = str(item["id"])
        d = http_get(STEAM_DETALHES.format(appid=appid)).get(appid) or {}
        if d.get("success"):
            return descritores_steam(((d.get("data") or {}).get("content_descriptors") or {}).get("ids"))
    return None


@lru_cache(maxsize=64)
def pela_gog(titulo: str) -> str | None:
    alvo = variantes(titulo)
    dados = http_get(GOG_BUSCA.format(termo=urllib.parse.quote(titulo)))
    for produto in dados.get("products") or []:
        if normalizar(produto.get("title", "")) in alvo:
            return tags_gog(produto.get("tags"))
    return None


def verificar(titulo: str, fontes=(pela_steam, pela_gog)) -> str | None:
    """Motivo (texto curto) se o jogo parece ter conteúdo adulto/erótico; None se não."""
    if PALAVRAS.search(titulo):
        return "o título indica conteúdo adulto"
    for fonte in fontes:
        try:
            motivo = fonte(titulo)
        except Exception as ex:  # consulta é acessória: sem resposta, segue para a próxima
            log.warning("classificação de '%s' em %s falhou: %s", titulo, fonte.__name__, ex)
            continue
        if motivo:
            return motivo
    return None
