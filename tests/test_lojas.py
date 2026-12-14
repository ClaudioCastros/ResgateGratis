from datetime import datetime, timezone

from conftest import fixture

from resgategratis.lojas import epic, steam


# ------------------------------------------------------------------- Steam
def _steam_http(url, *a, **k):
    if "search/results" in url:
        return fixture("steam_busca.json")
    appid = url.split("appids=")[1].split("&")[0]
    return fixture(f"steam_app_{appid}.json")


def test_steam_encontra_itens_com_100_por_cento(monkeypatch, cfg):
    monkeypatch.setattr(steam, "http_get", _steam_http)
    ofertas = steam.Steam(None, cfg).buscar_ofertas()

    assert [o.extra["appid"] for o in ofertas] == ["844890", "3896600"]
    wows = ofertas[0]
    assert wows.id == "app:844890"
    assert wows.titulo == "World of Warships — Starter Pack: Ishizuchi"
    assert wows.url == "https://store.steampowered.com/app/844890/World_of_Warships_Starter_Pack_Ishizuchi/"
    assert wows.extra["tipo"] == "dlc"
    assert wows.extra["jogo_base"] == (552990, "World of Warships")


def test_steam_sem_dlc_quando_desligado(monkeypatch, cfg):
    monkeypatch.setattr(steam, "http_get", _steam_http)
    cfg["steam"]["incluir_dlc"] = False
    assert steam.Steam(None, cfg).buscar_ofertas() == []


def test_steam_ignora_linha_sem_desconto_total(monkeypatch, cfg):
    html = (
        '<a href="https://store.steampowered.com/app/1/X/?snr=1" data-ds-appid="1" class="search_result_row">'
        '<span class="title">Pago</span><div data-price-final="999" data-discount="50"></div></a>'
    )
    monkeypatch.setattr(steam, "http_get", lambda url, *a, **k: {"results_html": html})
    assert steam.Steam(None, cfg).buscar_ofertas() == []


# -------------------------------------------------------------------- Epic
def test_epic_oferta_ativa(monkeypatch, cfg):
    monkeypatch.setattr(epic, "http_get", lambda url, *a, **k: fixture("epic_promocoes.json"))
    monkeypatch.setattr(epic, "agora", lambda: datetime(2026, 12, 14, 12, tzinfo=timezone.utc))
    loja = epic.Epic(None, cfg)
    ofertas = loja.buscar_ofertas()

    assert len(ofertas) == 1
    o = ofertas[0]
    assert o.titulo == "Skull and Bones Deluxe Edition"
    assert o.url == "https://store.epicgames.com/en-US/p/skull-and-bones--deluxe-edition"
    assert o.termina == datetime(2026, 12, 17, 16, tzinfo=timezone.utc)
    assert [t for t, _ in loja.proximas] == ["Mystery Game 2 - Holiday Sale 2026"]


def test_epic_oferta_expirada(monkeypatch, cfg):
    monkeypatch.setattr(epic, "http_get", lambda url, *a, **k: fixture("epic_promocoes.json"))
    monkeypatch.setattr(epic, "agora", lambda: datetime(2026, 12, 18, tzinfo=timezone.utc))
    assert epic.Epic(None, cfg).buscar_ofertas() == []


def test_epic_slug_prioriza_pagina_e_remove_home():
    assert epic._slug({"offerMappings": [{"pageSlug": "jogo-a"}], "productSlug": "outro"}) == "jogo-a"
    assert epic._slug({"catalogNs": {"mappings": [{"pageSlug": "jogo-b"}]}}) == "jogo-b"
    assert epic._slug({"productSlug": "jogo-c/home"}) == "jogo-c"
    assert epic._slug({}) is None


def test_epic_gratis_so_com_desconto_total_no_periodo():
    t = datetime(2026, 1, 10, tzinfo=timezone.utc)
    oferta = {
        "startDate": "2026-01-08T16:00:00.000Z",
        "endDate": "2026-01-15T16:00:00.000Z",
        "discountSetting": {"discountPercentage": 0},
    }
    assert epic._gratis([oferta], t) is oferta
    assert epic._gratis([{**oferta, "discountSetting": {"discountPercentage": 50}}], t) is None
    assert epic._gratis([oferta], datetime(2026, 1, 16, tzinfo=timezone.utc)) is None
