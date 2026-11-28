"""
Desenha o icone do aplicativo (desktop/icone.ico).

O icone repete o detalhe que distingue a marca no site: o "i" sem pingo com
o losango por cima (ver frontend/src/components/Marca.jsx), em branco sobre o
azul do "Lab" (blue-700 do Tailwind).

Desenhado em 1024px e reduzido para cada tamanho que o Windows pede, para os
cantos sairem lisos ate no 16x16 da barra de tarefas.

    py -3.14 desktop\\gerar_icone.py
"""

from pathlib import Path

from PIL import Image, ImageDraw


AZUL = (29, 78, 216, 255)       # blue-700, o "Lab" da marca
BRANCO = (255, 255, 255, 255)
LADO = 1024
TAMANHOS = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def desenhar() -> Image.Image:
    imagem = Image.new("RGBA", (LADO, LADO), (0, 0, 0, 0))
    d = ImageDraw.Draw(imagem)

    # Fundo: quadrado de cantos arredondados, como os icones do Windows 11.
    d.rounded_rectangle((32, 32, LADO - 32, LADO - 32), radius=220, fill=AZUL)

    centro = LADO // 2

    # A haste do "i".
    largura_haste = 150
    d.rounded_rectangle(
        (centro - largura_haste // 2, 430, centro + largura_haste // 2, 820),
        radius=40,
        fill=BRANCO,
    )

    # O losango: um quadrado girado 45 graus, acima da haste.
    meio = 118
    cy = 270
    d.polygon(
        [(centro, cy - meio), (centro + meio, cy), (centro, cy + meio), (centro - meio, cy)],
        fill=BRANCO,
    )

    return imagem


if __name__ == "__main__":
    pasta = Path(__file__).resolve().parent
    icone = desenhar()
    icone.save(pasta / "icone.ico", sizes=[(t, t) for t in TAMANHOS])
    icone.resize((256, 256), Image.LANCZOS).save(pasta / "icone.png")
    print(f"icone salvo em {pasta / 'icone.ico'}")
