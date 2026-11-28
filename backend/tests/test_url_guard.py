"""
Testes de core/url_guard.py -- a protecao contra SSRF.

Nenhum teste aqui usa rede: o resolvedor de DNS e injetado. Isso deixa a suite
rapida e, mais importante, deterministica -- o resultado nao muda porque a
internet do momento esta ruim.
"""

import ipaddress

import pytest

from core.url_guard import (
    endereco_e_interno,
    validar_url_para_analise,
)


def resolvedor_fixo(*enderecos):
    """Cria um resolvedor falso que sempre devolve os IPs informados."""
    def _resolver(_hostname):
        return list(enderecos)
    return _resolver


def resolvedor_que_falha(_hostname):
    raise OSError("Name or service not known")


PUBLICO = resolvedor_fixo("93.184.216.34")


# ---------------------------------------------------------------------------
# Classificacao de endereco
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",        # o proprio servidor
        "127.1.2.3",        # toda a faixa 127/8, nao so o .0.1
        "10.0.0.1",         # rede privada
        "172.16.5.4",       # rede privada
        "172.31.255.255",   # ultimo endereco da faixa 172.16/12
        "192.168.0.1",      # rede privada domestica
        "169.254.169.254",  # metadados de nuvem
        "0.0.0.0",          # nao especificado
        "::1",              # loopback IPv6
        "fc00::1",          # rede privada IPv6
        "fe80::1",          # link-local IPv6
        "::ffff:127.0.0.1", # IPv4 disfarcado de IPv6
        "::ffff:10.0.0.1",  # idem, rede privada
        "224.0.0.1",        # multicast
        "240.0.0.1",        # reservado
    ],
)
def test_reconhece_endereco_interno(ip):
    assert endereco_e_interno(ip) is True, f"{ip} deveria ser tratado como interno"


@pytest.mark.parametrize(
    "ip",
    [
        "93.184.216.34",    # example.com
        "8.8.8.8",          # DNS publico do Google
        "1.1.1.1",          # DNS publico da Cloudflare
        "172.15.0.1",       # logo ANTES da faixa privada 172.16/12
        "172.32.0.1",       # logo DEPOIS da faixa privada 172.16/12
        "2606:4700::1111",  # IPv6 publico
    ],
)
def test_reconhece_endereco_publico(ip):
    assert endereco_e_interno(ip) is False, f"{ip} deveria ser tratado como publico"


def test_texto_que_nao_e_ip_e_tratado_como_interno():
    """
    Na duvida, bloqueia. Se nao da para classificar, nao da para liberar.
    """
    assert endereco_e_interno("nao-sou-um-ip") is True
    assert endereco_e_interno("") is True


def test_as_faixas_privadas_conferem_com_a_biblioteca_padrao():
    """
    Guarda contra alguem trocar a checagem por uma lista de prefixos escrita a
    mao, que e onde esse tipo de codigo costuma errar.
    """
    for rede in ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"]:
        primeiro = str(ipaddress.ip_network(rede)[1])
        assert endereco_e_interno(primeiro) is True, f"{primeiro} ({rede})"


# ---------------------------------------------------------------------------
# O caso que motivou o modulo
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url, ip",
    [
        ("http://localhost:8000/",                   "127.0.0.1"),
        ("http://127.0.0.1/",                        "127.0.0.1"),
        ("http://redis:6379/",                       "172.18.0.2"),
        ("http://10.0.0.1/",                         "10.0.0.1"),
        ("http://192.168.0.1/",                      "192.168.0.1"),
        ("http://169.254.169.254/latest/meta-data/", "169.254.169.254"),
        ("http://[::1]/",                            "::1"),
    ],
)
def test_bloqueia_enderecos_internos(url, ip):
    """
    Esta e a lista que passava batido antes da Etapa 1. Ver a mensagem do teste
    correspondente em test_validacao_url.py.
    """
    resultado = validar_url_para_analise(url, resolver=resolvedor_fixo(ip))

    assert resultado.permitido is False
    assert resultado.codigo == "url_bloqueada"


def test_bloqueia_quando_apenas_um_dos_ips_e_interno():
    """
    Um mesmo nome pode apontar para varios IPs. Basta um ser interno para o
    pedido ser perigoso -- quem escolhe qual usar e o sistema operacional, nao
    nos.
    """
    resultado = validar_url_para_analise(
        "https://site-misto.com",
        resolver=resolvedor_fixo("93.184.216.34", "10.0.0.5"),
    )

    assert resultado.permitido is False
    assert resultado.codigo == "url_bloqueada"


def test_bloqueia_nome_publico_que_aponta_para_ip_interno():
    """
    O truque mais comum de SSRF: registrar um dominio publico, de aparencia
    inocente, cujo DNS responde 127.0.0.1. So a resolucao pega isso -- olhar o
    texto da URL nunca pegaria.
    """
    resultado = validar_url_para_analise(
        "https://parece-inofensivo.com",
        resolver=resolvedor_fixo("127.0.0.1"),
    )

    assert resultado.permitido is False
    assert resultado.codigo == "url_bloqueada"


# ---------------------------------------------------------------------------
# Sites publicos continuam funcionando -- o requisito que nao pode quebrar
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "https://example.com/",
        "https://www.wikipedia.org/wiki/Acessibilidade",
        "http://example.com:8080/",
        "https://example.com:8443/pagina?busca=teste#secao",
        "https://sub.dominio.example.com",
        "https://example.com:443/",
        "http://example.com:80/",
    ],
)
def test_permite_sites_publicos(url):
    resultado = validar_url_para_analise(url, resolver=PUBLICO)

    assert resultado.permitido is True, f"{url} foi recusado indevidamente"
    assert resultado.codigo == ""


def test_permite_a_porta_8081_usada_pelo_proprio_acessilab():
    """
    O AcessiLab roda na 8081. Bloquear portas altas impediria de analisar o
    proprio produto -- e a Etapa 6 depende justamente disso.
    """
    resultado = validar_url_para_analise(
        "http://acessilab.exemplo.com:8081/",
        resolver=PUBLICO,
    )

    assert resultado.permitido is True


# ---------------------------------------------------------------------------
# Portas de infraestrutura
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("porta", [22, 25, 53, 110, 143, 445, 993])
def test_bloqueia_portas_baixas_que_nao_sao_de_site(porta):
    resultado = validar_url_para_analise(
        f"http://example.com:{porta}/",
        resolver=PUBLICO,
    )

    assert resultado.permitido is False
    assert resultado.codigo == "url_bloqueada"


@pytest.mark.parametrize("porta", [3000, 5000, 8000, 8080, 8081, 8443, 9000])
def test_permite_portas_altas_usadas_por_sites(porta):
    resultado = validar_url_para_analise(
        f"http://example.com:{porta}/",
        resolver=PUBLICO,
    )

    assert resultado.permitido is True


# ---------------------------------------------------------------------------
# Esquemas e formatos recusados -- o comportamento antigo, preservado
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url",
    [
        "exemplo.com",
        "www.exemplo.com",
        "ftp://arquivos.exemplo.com",
        "javascript:alert(1)",
        "data:text/html,<h1>oi</h1>",
        "gopher://exemplo.com:70/",
        "",
        "   ",
    ],
)
def test_recusa_esquema_que_nao_seja_http(url):
    resultado = validar_url_para_analise(url, resolver=PUBLICO)

    assert resultado.permitido is False
    assert resultado.codigo == "url_sem_protocolo"


@pytest.mark.parametrize(
    "url",
    ["file:///etc/passwd", "file://C:/Windows/System32/drivers/etc/hosts"],
)
def test_recusa_arquivo_local(url):
    """
    `file://` e o caminho classico para ler arquivo do servidor. Continua
    recusado; desde a Etapa 8 com codigo proprio, porque a mensagem agora
    aponta o aplicativo -- onde analisar um arquivo local e o objetivo.
    """
    resultado = validar_url_para_analise(url, resolver=PUBLICO)

    assert resultado.permitido is False
    assert resultado.codigo == "arquivo_local"


@pytest.mark.parametrize("url", ["https://", "http://"])
def test_recusa_url_sem_dominio(url):
    resultado = validar_url_para_analise(url, resolver=PUBLICO)

    assert resultado.permitido is False
    assert resultado.codigo == "url_incompleta"


def test_recusa_url_com_usuario_e_senha_embutidos():
    """
    "http://example.com@10.0.0.1/" nao aponta para o example.com: aponta para
    10.0.0.1. E um disfarce classico.
    """
    resultado = validar_url_para_analise(
        "http://usuario:senha@example.com/",
        resolver=PUBLICO,
    )

    assert resultado.permitido is False
    assert resultado.codigo == "url_bloqueada"


def test_o_disfarce_com_arroba_nao_engana_a_validacao():
    resultado = validar_url_para_analise(
        "http://example.com@10.0.0.1/",
        resolver=resolvedor_fixo("10.0.0.1"),
    )

    assert resultado.permitido is False


# ---------------------------------------------------------------------------
# Falha de DNS
# ---------------------------------------------------------------------------

def test_dominio_inexistente_tem_mensagem_propria():
    """
    Site digitado errado e o erro mais comum do usuario comum. Ele merece uma
    mensagem que ajuda, e nao a mesma de "endereco bloqueado", que assustaria
    sem motivo.
    """
    resultado = validar_url_para_analise(
        "https://site-que-nao-existe-mesmo-123456.com",
        resolver=resolvedor_que_falha,
    )

    assert resultado.permitido is False
    assert resultado.codigo == "dominio_nao_encontrado"
    assert "confira" in resultado.mensagem.lower()


def test_resolucao_vazia_tambem_e_dominio_nao_encontrado():
    resultado = validar_url_para_analise(
        "https://exemplo.com",
        resolver=resolvedor_fixo(),
    )

    assert resultado.permitido is False
    assert resultado.codigo == "dominio_nao_encontrado"


# ---------------------------------------------------------------------------
# Qualidade das mensagens mostradas ao usuario
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "url, resolver",
    [
        ("http://10.0.0.1/", resolvedor_fixo("10.0.0.1")),
        ("http://example.com:22/", PUBLICO),
        ("ftp://exemplo.com", PUBLICO),
        ("https://naoexiste.com", resolvedor_que_falha),
    ],
)
def test_mensagem_de_erro_nao_usa_jargao_tecnico(url, resolver):
    """
    Regra do AGENTS.md: mensagem para usuario e simples e profissional; termo
    tecnico fica no log.
    """
    resultado = validar_url_para_analise(url, resolver=resolver)
    texto = resultado.mensagem.lower()

    assert texto.strip() != ""
    for termo in ["ssrf", "dns", "socket", "loopback", "link-local", "traceback", "ipv4", "ipv6"]:
        assert termo not in texto, f"a mensagem vaza o termo tecnico '{termo}'"


def test_url_permitida_nao_traz_mensagem_de_erro():
    resultado = validar_url_para_analise("https://example.com", resolver=PUBLICO)

    assert resultado.mensagem == ""
    assert resultado.codigo == ""
    assert resultado.enderecos_resolvidos == ("93.184.216.34",)
