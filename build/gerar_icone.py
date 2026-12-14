"""Gera resgategratis/recursos/icone.png e icone.ico (rodar só quando quiser mudar o ícone)."""
from pathlib import Path

from PIL import Image, ImageDraw

DESTINO = Path(__file__).resolve().parent.parent / "resgategratis" / "recursos"
T = 512


def gradiente(t: int) -> Image.Image:
    topo, base = (255, 79, 216), (47, 198, 255)
    img = Image.new("RGB", (t, t))
    d = ImageDraw.Draw(img)
    for y in range(t):
        k = y / (t - 1)
        d.line([(0, y), (t, y)], fill=tuple(round(a + (b - a) * k) for a, b in zip(topo, base)))
    return img


def main() -> None:
    DESTINO.mkdir(parents=True, exist_ok=True)
    fundo = gradiente(T).convert("RGBA")
    mascara = Image.new("L", (T, T), 0)
    ImageDraw.Draw(mascara).rounded_rectangle([0, 0, T - 1, T - 1], radius=T // 5, fill=255)
    icone = Image.new("RGBA", (T, T), (0, 0, 0, 0))
    icone.paste(fundo, mask=mascara)

    d = ImageDraw.Draw(icone)
    # Controle de videogame estilizado
    cor = (255, 255, 255, 255)
    d.rounded_rectangle([96, 176, 416, 352], radius=88, fill=cor)
    d.ellipse([96, 232, 216, 392], fill=cor)
    d.ellipse([296, 232, 416, 392], fill=cor)
    roxo = (122, 77, 255, 255)
    d.rectangle([150, 248, 174, 312], fill=roxo)   # direcional
    d.rectangle([130, 268, 194, 292], fill=roxo)
    d.ellipse([318, 240, 350, 272], fill=roxo)     # botões
    d.ellipse([350, 272, 382, 304], fill=roxo)
    # Seta grossa de "resgate" (download), legível mesmo em 16 px
    d.rounded_rectangle([226, 40, 286, 120], radius=10, fill=cor)
    d.polygon([(176, 104), (336, 104), (256, 168)], fill=cor)

    icone.save(DESTINO / "icone.png")
    icone.save(DESTINO / "icone.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("ícone gerado em", DESTINO)


if __name__ == "__main__":
    main()
