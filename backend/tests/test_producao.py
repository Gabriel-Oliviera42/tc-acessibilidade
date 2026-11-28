"""
Conferencias estaticas dos arquivos de producao (Docker, Nginx, aquecimento).

Nao depende de Docker instalado: le os proprios arquivos de configuracao e
garante que as protecoes de producao nao regridam por descuido.
"""

import re
from pathlib import Path


RAIZ = Path(__file__).resolve().parent.parent.parent


def _ler(caminho_relativo: str) -> str:
    return (RAIZ / caminho_relativo).read_text(encoding="utf-8")


def _linhas_ativas(texto: str) -> str:
    return "\n".join(
        linha for linha in texto.splitlines() if not linha.strip().startswith("#")
    )


def test_compose_prod_nao_usa_reload_nem_bind_mount_de_codigo():
    conteudo = _linhas_ativas(_ler("docker-compose.prod.yml"))

    assert "--reload" not in conteudo
    assert "./backend:/app" not in conteudo
    assert "./frontend:/app" not in conteudo


def test_compose_prod_compartilha_volume_de_capturas_entre_backend_e_worker():
    conteudo = _linhas_ativas(_ler("docker-compose.prod.yml"))

    assert conteudo.count("capturas_data:/app/capturas") >= 2
    assert "capturas_data:" in conteudo


def test_compose_prod_mantem_porta_8081_e_redis_interno():
    conteudo = _linhas_ativas(_ler("docker-compose.prod.yml"))

    assert '"8081:80"' in conteudo
    assert "6379:" not in conteudo
    assert "Dockerfile.prod" in conteudo
    assert "nginx.prod.conf" in conteudo
    assert "mem_limit:" in conteudo


def test_dockerfile_backend_cria_pasta_de_capturas_com_appuser():
    conteudo = _linhas_ativas(_ler("backend/Dockerfile"))

    assert "mkdir -p /app/capturas" in conteudo
    assert "USER appuser" in conteudo


def test_nginx_prod_tem_timeout_para_chat_e_analisar_e_cabecalhos():
    conteudo = _linhas_ativas(_ler("nginx.prod.conf"))

    bloco_chat = re.search(r"location\s+/chat\s*\{([^}]*)\}", conteudo)
    bloco_analisar = re.search(r"location\s+/analisar\s*\{([^}]*)\}", conteudo)

    assert bloco_chat is not None
    assert bloco_analisar is not None
    assert "proxy_read_timeout" in bloco_chat.group(1)
    assert "proxy_read_timeout" in bloco_analisar.group(1)
    assert "X-Real-IP" in bloco_chat.group(1)
    assert "X-Real-IP" in bloco_analisar.group(1)
    assert "server_tokens off;" in conteudo
    assert "X-Frame-Options" in conteudo


def test_aquecimento_usa_flags_seguras_para_container_linux():
    conteudo = _ler("backend/services/aquecimento.py")

    assert "--no-sandbox" in conteudo
    assert "--disable-dev-shm-usage" in conteudo


def test_requirements_fixa_todas_as_versoes():
    linhas = [
        linha.strip()
        for linha in _linhas_ativas(_ler("backend/requirements.txt")).splitlines()
        if linha.strip()
    ]

    assert len(linhas) >= 10
    for linha in linhas:
        assert "==" in linha, f"Dependencia sem versao fixa em requirements.txt: {linha}"
