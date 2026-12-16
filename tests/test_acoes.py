import os

from organizer.acoes import importar_arquivos
from organizer.storage import Storage


def test_arquivo_com_falha_so_e_avisado_uma_vez(tmp_path):
    storage = Storage(tmp_path / "db.sqlite")
    ruim = tmp_path / "ruim.pdf"
    ruim.write_bytes(b"isso nao e um pdf")
    falhas: set = set()

    primeira = importar_arquivos(storage, [ruim], destino=None, falhas=falhas)
    assert [r.ok for r in primeira] == [False]
    assert "ruim.pdf" in primeira[0].mensagem

    # nas próximas voltas o mesmo arquivo não gera outro aviso
    assert importar_arquivos(storage, [ruim], destino=None, falhas=falhas) == []
    assert importar_arquivos(storage, [ruim], destino=None, falhas=falhas) == []

    # se o arquivo for trocado, tenta de novo (e avisa de novo se continuar ruim)
    ruim.write_bytes(b"outro conteudo que tambem nao e pdf")
    os.utime(ruim, ns=(1, 1))
    assert [r.ok for r in importar_arquivos(storage, [ruim], destino=None, falhas=falhas)] == [False]


def test_sem_registro_de_falhas_sempre_tenta(tmp_path):
    # linha de comando: sem `falhas`, cada execução avisa
    storage = Storage(tmp_path / "db.sqlite")
    ruim = tmp_path / "ruim.pdf"
    ruim.write_bytes(b"isso nao e um pdf")

    assert len(importar_arquivos(storage, [ruim], destino=None)) == 1
    assert len(importar_arquivos(storage, [ruim], destino=None)) == 1
