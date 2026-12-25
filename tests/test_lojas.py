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


# ---------------------------------------------------------- conteúdo adulto
from resgategratis.lojas import adulto, luna  # noqa: E402


def test_steam_guarda_descritores_e_classifica(monkeypatch, cfg):
    monkeypatch.setattr(steam, "http_get", _steam_http)
    loja = steam.Steam(None, cfg)
    ofertas = loja.buscar_ofertas()
    assert all(o.extra["descritores"] == [] for o in ofertas)
    assert loja.conteudo_adulto(ofertas[0]) is None
    # Violência, "mature" genérico e "alguma nudez" (The Witcher 3, Cyberpunk 2077) não contam.
    ofertas[0].extra["descritores"] = [1, 2, 5]
    assert loja.conteudo_adulto(ofertas[0]) is None
    ofertas[0].extra["descritores"] = [1, 3, 5, 4]  # HuniePop
    assert loja.conteudo_adulto(ofertas[0]) == (
        "Steam: conteúdo sexual só para adultos, nudez ou conteúdo sexual frequente"
    )


def test_tags_gog_so_conteudo_erotico():
    witcher = [{"name": n, "slug": s} for n, s in (("Sexual Content", "sexual-content"), ("Nudity", "nudity"), ("Mature", "mature"))]
    assert adulto.tags_gog(witcher) is None
    assert adulto.tags_gog(witcher + [{"name": "NSFW", "slug": "nsfw"}]) == "GOG: NSFW"


def test_variantes_ignoram_edicao_e_simbolos():
    assert adulto.variantes("Skull and Bones Deluxe Edition") == {"skull and bones deluxe edition", "skull and bones"}
    assert "warhammer 40 000 space marine" in adulto.variantes("Warhammer 40,000: Space Marine - Master Crafted Edition")
    assert adulto.normalizar("HuniePop™") == "huniepop"


def test_verificar_consulta_steam_pelo_titulo(monkeypatch):
    adulto.pela_steam.cache_clear()

    def http(url, *a, **k):
        if "storesearch" in url:
            return {"items": [{"type": "app", "name": "HuniePop 2", "id": 2}, {"type": "app", "name": "HuniePop", "id": 1}]}
        assert "appids=1&" in url
        return {"1": {"success": True, "data": {"content_descriptors": {"ids": [1, 3, 5]}}}}

    monkeypatch.setattr(adulto, "http_get", http)
    assert adulto.verificar("HuniePop™", fontes=(adulto.pela_steam,)) == "Steam: conteúdo sexual só para adultos"


def test_verificar_titulo_e_falhas():
    def quebra(_t):
        raise OSError("sem rede")

    assert adulto.verificar("Super Hentai Puzzle", fontes=()) == "o título indica conteúdo adulto"
    assert adulto.verificar("Unrailed!", fontes=(quebra,)) is None
    assert adulto.verificar("Jogo", fontes=(quebra, lambda t: "GOG: Nudity")) == "GOG: Nudity"


# -------------------------------------------------------------- Amazon Luna
def test_luna_le_cards():
    cards = [
        {"titulo": "WarBreeds", "texto": "WarBreeds\nClaim game",
         "href": "/claims/warbreeds-gog/dp/amzn1.pg.item.886d058d-6e68?ingress=amzn&ref_=x"},
        {"titulo": "Arcadia Fallen", "texto": "Arcadia Fallen\nCollected",
         "href": "/claims/arcadia-fallen-aga/dp/amzn1.pg.item.5e2bfe23-c415"},
        {"titulo": "WarBreeds", "texto": "", "href": "/claims/warbreeds-gog/dp/amzn1.pg.item.886d058d-6e68"},
        {"titulo": "Sem link", "texto": "", "href": ""},
    ]
    ofertas = luna.ofertas_dos_cards(cards)
    assert [o.titulo for o in ofertas] == ["WarBreeds", "Arcadia Fallen"]
    gog = ofertas[0]
    assert gog.id == "amzn1.pg.item.886d058d-6e68"
    assert gog.url == "https://luna.amazon.com/claims/warbreeds-gog/dp/amzn1.pg.item.886d058d-6e68"
    assert gog.extra == {"plataforma": "GOG", "ja_resgatado": False}
    assert ofertas[1].extra == {"plataforma": "Amazon Games", "ja_resgatado": True}


def test_luna_card_resgatado_pelo_botao():
    # Textos reais dos cards logado: o botão muda de "Claim game" para "Play game" depois do resgate.
    assert not luna._ja_resgatado("Unrailed!\n\nClaim game")
    assert luna._ja_resgatado("Arcadia Fallen\n\nPlay game")
    assert luna._ja_resgatado("WarBreeds\n\nView code")
    assert not luna._ja_resgatado("Play Together: Claim game")  # sem botão separado do título
    assert not luna._ja_resgatado("")


def test_luna_plataforma_pelo_endereco():
    assert luna.plataforma("/claims/unrailed-epic/dp/x") == "Epic Games"
    assert luna.plataforma("/claims/algo-novo/dp/x") is None
    assert luna.plataforma("/claims/semhifen/dp/x") is None
