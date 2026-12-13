"""Busca notícias nos portais e grava noticias.json para o RS Portal Contábil.

Roda pelo GitHub Actions (.github/workflows/noticias.yml).
Guarda só título, resumo curto e link para a matéria original.
Para cada portal, tenta os endereços de RSS conhecidos; se nenhum funcionar,
abre a página inicial e procura o feed anunciado por ela.
Usa apenas a biblioteca padrão do Python.
"""
import json, re, html, datetime, urllib.request
from urllib.parse import urljoin
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

# especializado=True: portal do setor, entra quase tudo que for do tema.
# especializado=False: portal geral (economia), só entra notícia com termo tributário/contábil.
FONTES = [
    {"fonte": "Contábeis", "especializado": True, "principal": True, "home": "https://www.contabeis.com.br/",
     "feeds": ["https://www.contabeis.com.br/rss/noticias/", "https://www.contabeis.com.br/rss/"],
     "extras": ["https://www.contabeis.com.br/rss/legislacao/"]},
    {"fonte": "Notícias IOB", "especializado": True, "home": "https://www.iob.com.br/noticias/",
     "feeds": ["https://www.iob.com.br/noticias/feed/", "https://www.iob.com.br/feed/"]},
    {"fonte": "LegisWeb", "especializado": True, "home": "https://www.legisweb.com.br/noticias/",
     "feeds": ["https://www.legisweb.com.br/rss/noticias.xml", "https://www.legisweb.com.br/rss/"]},
    {"fonte": "ContNews", "especializado": True, "home": "https://www.contnews.com.br/",
     "feeds": ["https://www.contnews.com.br/feed/"]},
    {"fonte": "Jornal Contábil", "especializado": True, "principal": True, "home": "https://jornalcontabil.com.br/",
     "feeds": ["https://jornalcontabil.com.br/feed/", "https://www.jornalcontabil.com.br/feed/"],
     # feeds por tema, lidos sempre, além do feed geral
     "extras": ["https://jornalcontabil.com.br/categoria/mei/feed/",
                "https://jornalcontabil.com.br/tag/simples-nacional/feed/",
                "https://jornalcontabil.com.br/tag/abertura-de-empresa/feed/",
                "https://jornalcontabil.com.br/tag/cnpj/feed/",
                "https://jornalcontabil.com.br/tag/baixa-de-empresa/feed/"]},
    {"fonte": "CFC", "especializado": True, "home": "https://cfc.org.br/noticias/",
     "feeds": ["https://cfc.org.br/feed/"]},
    {"fonte": "JOTA Tributos", "especializado": True, "home": "https://www.jota.info/tributos",
     "feeds": ["https://www.jota.info/tributos/feed", "https://www.jota.info/feed"]},
    {"fonte": "Portal da Reforma Tributária", "especializado": True, "home": "https://www.portaldareformatributaria.com/",
     "feeds": ["https://www.portaldareformatributaria.com/feed/"]},
    {"fonte": "Receita Federal", "especializado": True, "principal": True, "home": "https://www.gov.br/receitafederal/pt-br/assuntos/noticias",
     "feeds": ["https://www.gov.br/receitafederal/pt-br/assuntos/noticias/RSS",
               "https://www.gov.br/receitafederal/pt-br/assuntos/noticias/ultimas-noticias/RSS"]},
    {"fonte": "Agência Sebrae", "especializado": False, "home": "https://agenciasebrae.com.br/",
     "feeds": ["https://agenciasebrae.com.br/tag/mei/feed/"],
     "extras": ["https://agenciasebrae.com.br/tag/simples-nacional/feed/",
                "https://agenciasebrae.com.br/tag/formalizacao/feed/",
                "https://agenciasebrae.com.br/feed/"]},
    {"fonte": "Agência Brasil", "especializado": False, "home": "https://agenciabrasil.ebc.com.br/economia",
     "feeds": ["https://agenciabrasil.ebc.com.br/rss/economia/feed.xml"]},
    {"fonte": "Valor Econômico", "especializado": False, "home": "https://valor.globo.com/",
     "feeds": ["https://pox.globo.com/rss/valor/", "https://valor.globo.com/rss/valor/"]},
]

# Termos do tema. Portais gerais precisam ter pelo menos um destes no título ou no resumo.
TERMOS = ["imposto", "tribut", "receita federal", "simples nacional", "mei ", "microempreendedor",
          "irpj", "csll", "pis", "cofins", "icms", "iss ", "ipi", "cbs", "ibs", "reforma tribut",
          "imposto de renda", "irpf", "esocial", "fgts", "inss", "previd", "contab", "contador",
          "nota fiscal", "nf-e", "nfs-e", "sped", "efd", "dctf", "carf", "fisco", "fiscal",
          "arrecada", "alíquota", "aliquota", "tabela do ir", "folha de pagamento", "trabalhista",
          "clt", "abertura de empresa", "abrir empresa", "formalização", "formalizacao", "pequenos negócios", "regime híbrido", "escala 6x1", "escala 5x2", "jornada de trabalho", "salário mínimo", "salario minimo", "pronampe", "cnpj", "junta comercial"]

# Assuntos que não interessam mesmo vindo de portal especializado
EXCLUIR = ["horóscopo", "futebol", "receita de bolo", "novela"]

CATEGORIAS = [  # a ordem importa: a primeira que bater define a categoria
    ("MEI", ["mei", "microempreendedor", "das-mei", "dasn-simei", "dasn"]),
    ("Simples Nacional", ["simples nacional", "pgdas", "defis", "fator r", "sublimite", "regime híbrido", "anexo iii", "anexo v"]),
    ("Legalização", ["abertura de empresa", "abrir empresa", "abertura de cnpj", "cnpj", "contrato social", "alteração contratual",
                     "baixa de empresa", "encerrar empresa", "fechar empresa", "junta comercial", "jucerja", "redesim", "alvará",
                     "inscrição estadual", "inscrição municipal", "formalização", "formalizacao", "registro de empresa"]),
    ("Reforma Tributária", ["reforma tribut", "cbs", "ibs", "imposto seletivo", "split payment", "iva"]),
    ("Trabalhista", ["esocial", "fgts", "inss", "trabalhist", "folha", "salário", "salario", "clt", "férias", "rescis", "escala 6x1", "escala 5x2", "jornada", "banco de horas"]),
    ("Tributário", ["imposto", "tribut", "icms", "iss ", "irpj", "irpf", "pis", "cofins", "receita federal", "carf", "fisco", "efd", "dctf", "obrigação acessória", "obrigações acessórias", "multa", "declaração"]),
    ("Contabilidade", ["contab", "contador", "cfc", "crc", "nbc", "balanço", "sped", "ecd", "ecf"]),
]


MAX_POR_FONTE = 4            # portais de apoio
MAX_POR_PRINCIPAL = 12       # Contábeis, Receita Federal e Jornal Contábil
DESTAQUES_PRINCIPAIS = 6     # as primeiras notícias do site (destaques e mais lidas) vêm dos portais principais
MAX_ITENS = 60
MIN_POR_CATEGORIA = 4       # garante conteúdo em todas as categorias, quando houver notícia
POOL_POR_FONTE = 40
MAX_RESUMO = 200
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36 RSPortalContabil/1.0"


def baixar(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.8, */*;q=0.5"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def limpar(txt):
    txt = html.unescape(re.sub(r"<[^>]+>", " ", txt or ""))
    return re.sub(r"\s+", " ", txt).strip()


def data_iso(txt):
    txt = (txt or "").strip()
    for f in (lambda t: parsedate_to_datetime(t), lambda t: datetime.datetime.fromisoformat(t.replace("Z", "+00:00"))):
        try:
            d = f(txt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=datetime.timezone.utc)
            return d.isoformat()
        except Exception:
            pass
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def ler_xml(conteudo, fonte):
    raiz = ET.fromstring(conteudo)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    itens = raiz.findall(".//item") or raiz.findall(".//a:entry", ns)
    saida = []
    for it in itens:
        titulo = limpar(it.findtext("title") or it.findtext("a:title", namespaces=ns))
        link = (it.findtext("link") or "").strip()
        if not link:
            el = it.find("a:link", ns)
            link = el.get("href", "") if el is not None else ""
        resumo = limpar(it.findtext("description") or it.findtext("a:summary", namespaces=ns) or it.findtext("a:content", namespaces=ns))
        data = it.findtext("pubDate") or it.findtext("a:updated", namespaces=ns) or it.findtext("a:published", namespaces=ns) or it.findtext("{http://purl.org/dc/elements/1.1/}date")
        if titulo and link.startswith("http"):
            saida.append({"titulo": titulo, "link": link, "resumo": resumo, "fonte": fonte, "data": data_iso(data)})
    return saida


def descobrir_feeds(home):
    """Procura <link rel="alternate" type="application/rss+xml"> na página inicial."""
    pagina = baixar(home).decode("utf-8", "ignore")
    achados = []
    for tag in re.findall(r"<link[^>]+>", pagina, flags=re.I):
        if re.search(r"application/(rss|atom)\+xml", tag, re.I):
            m = re.search(r'href=["\']([^"\']+)', tag, re.I)
            if m:
                achados.append(urljoin(home, html.unescape(m.group(1))))
    base = re.match(r"https?://[^/]+", home).group(0)
    achados += [home.rstrip("/") + "/feed/", base + "/feed/", base + "/rss", base + "/rss.xml"]
    return achados


def coletar(f):
    itens, origem = coletar_principal(f)
    for url in f.get("extras", []):
        try:
            novos = ler_xml(baixar(url), f["fonte"])
            itens += novos
            origem += f" + {url.split('/')[-3] if url.endswith('/feed/') else url.rsplit('/', 2)[-2]} ({len(novos)})"
        except Exception:
            origem += f" + falhou: {url}"
    return itens, origem


def coletar_principal(f):
    tentados = []
    candidatos = list(f["feeds"])
    for i in range(2):  # 1ª volta: feeds conhecidos; 2ª: descobertos na página inicial
        for url in candidatos:
            if url in tentados:
                continue
            tentados.append(url)
            try:
                itens = ler_xml(baixar(url), f["fonte"])
                if itens:
                    return itens, url
            except Exception:
                continue
        if i == 0:
            try:
                candidatos = descobrir_feeds(f["home"])
            except Exception as e:
                return [], f"falhou ({type(e).__name__})"
    return [], "nenhum feed encontrado"


def _padrao(termo):
    """Siglas e palavras curtas só valem inteiras; radicais (tribut, contab...) valem no começo da palavra."""
    t = termo.strip()
    if len(t) <= 4 or termo.endswith(" "):
        return r"(?<![\w])" + re.escape(t) + r"(?![\w])"
    return r"(?<![\w])" + re.escape(t)


def tem(texto, termos):
    return any(re.search(_padrao(t), texto) for t in termos)


def no_tema(texto, especializado):
    if tem(texto, EXCLUIR):
        return False
    if especializado:
        return True
    return tem(texto, TERMOS)


def categoria(texto, especializado=True, titulo=""):
    # o título pesa mais: primeiro tenta só pelo título, depois pelo texto todo
    for alvo in (titulo, texto):
        for nome, termos in CATEGORIAS:
            if alvo and tem(alvo, termos):
                return nome
    return "Contabilidade" if especializado else "Economia"


def main():
    pool, vistos, relatorio = [], set(), {}
    for f in FONTES:
        itens, origem = coletar(f)
        aceitos = 0
        for n in sorted(itens, key=lambda n: n["data"], reverse=True):
            if len(n["titulo"]) < 20:  # descarta itens soltos de página, como "Carrossel"
                continue
            texto = (" " + n["titulo"] + " " + n["resumo"] + " ").lower()
            if n["link"] in vistos or n["titulo"].lower() in vistos or not no_tema(texto, f["especializado"]):
                continue
            vistos.update([n["link"], n["titulo"].lower()])
            if len(n["resumo"]) > MAX_RESUMO:
                n["resumo"] = n["resumo"][:MAX_RESUMO].rsplit(" ", 1)[0] + "…"
            n["categoria"] = categoria(texto, f["especializado"], (" " + n["titulo"] + " ").lower())
            n["principal"] = bool(f.get("principal"))
            n["_limite"] = MAX_POR_PRINCIPAL if f.get("principal") else MAX_POR_FONTE
            pool.append(n)
            aceitos += 1
            if aceitos >= POOL_POR_FONTE:
                break
        relatorio[f["fonte"]] = {"lidas": len(itens), "no_tema": aceitos, "origem": origem}
        print(f"{f['fonte']}: {len(itens)} lidas, {aceitos} no tema — {origem}")

    pool.sort(key=lambda n: n["data"], reverse=True)
    escolhidas, por_fonte = [], {}

    def pegar(n):
        escolhidas.append(n)
        por_fonte[n["fonte"]] = por_fonte.get(n["fonte"], 0) + 1

    # 1) mínimo por categoria (as mais recentes de cada uma)
    for nome, _ in CATEGORIAS + [("Economia", [])]:
        for n in [x for x in pool if x["categoria"] == nome][:MIN_POR_CATEGORIA]:
            if n not in escolhidas:
                pegar(n)
    # 2) completa por data, respeitando o limite de cada fonte
    for n in pool:
        if len(escolhidas) >= MAX_ITENS:
            break
        if n not in escolhidas and por_fonte.get(n["fonte"], 0) < n["_limite"]:
            pegar(n)

    escolhidas.sort(key=lambda n: n["data"], reverse=True)
    topo = [n for n in escolhidas if n["principal"]][:DESTAQUES_PRINCIPAIS]
    escolhidas = topo + [n for n in escolhidas if n not in topo]
    for n in escolhidas:
        n.pop("_limite", None)
    for nome in relatorio:
        relatorio[nome]["publicadas"] = por_fonte.get(nome, 0)
    cats = {}
    for n in escolhidas:
        cats[n["categoria"]] = cats.get(n["categoria"], 0) + 1
    print("Por categoria:", cats)

    saida = {"atualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(),
             "fontes": relatorio, "categorias": cats, "itens": escolhidas}
    if not saida["itens"]:
        print("Nenhuma notícia coletada; noticias.json mantido como está.")
        return
    with open("noticias.json", "w", encoding="utf-8") as fp:
        json.dump(saida, fp, ensure_ascii=False, indent=1)
    print(f"{len(saida['itens'])} notícias gravadas.")


if __name__ == "__main__":
    main()
