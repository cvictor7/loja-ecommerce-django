"""Cópia JPG das fotos.

As fotos ficam em WebP (leves para o site). O catálogo do Instagram/Meta pede
JPG ou PNG com pelo menos 500 px, e a prévia de link do WhatsApp nem sempre
mostra WebP. Então cada foto ganha uma cópia JPG de no mínimo 600 px no lado menor.
"""
import io
import logging
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

log = logging.getLogger(__name__)

LADO_MINIMO = 600
LADO_MAXIMO = 1600


def gerar_jpg(imagem):
    """Gera e grava a cópia JPG de uma ImagemProduto. Devolve True se gerou."""
    try:
        with imagem.arquivo.open("rb") as origem:
            foto = ImageOps.exif_transpose(Image.open(origem))
            foto.load()
    except (OSError, ValueError) as erro:
        log.warning("Não deu para abrir %s: %s", imagem.arquivo.name, erro)
        return False

    if foto.mode not in ("RGB", "L"):
        fundo = Image.new("RGB", foto.size, (254, 252, 242))  # creme da marca no lugar da transparência
        fundo.paste(foto, mask=foto.convert("RGBA").split()[-1])
        foto = fundo
    elif foto.mode == "L":
        foto = foto.convert("RGB")

    menor, maior = min(foto.size), max(foto.size)
    escala = 1.0
    if menor < LADO_MINIMO:
        escala = LADO_MINIMO / menor
    if maior * escala > LADO_MAXIMO:
        escala = LADO_MAXIMO / maior
    if escala != 1.0:
        foto = foto.resize((round(foto.width * escala), round(foto.height * escala)), Image.LANCZOS)

    saida = io.BytesIO()
    foto.save(saida, "JPEG", quality=88, optimize=True, progressive=True)
    nome = Path(imagem.arquivo.name).with_suffix(".jpg").name
    if imagem.arquivo_jpg:
        imagem.arquivo_jpg.delete(save=False)
    imagem.arquivo_jpg.save(nome, ContentFile(saida.getvalue()), save=False)
    type(imagem).objects.filter(pk=imagem.pk).update(arquivo_jpg=imagem.arquivo_jpg.name)
    return True
