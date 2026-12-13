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


# ===================== AGENDA DE OBRIGAÇÕES (Agenda Tributária da Receita Federal) =====================
# A Receita publica uma página por data de vencimento, já ajustada para fins de semana e feriados.
# DAS, DAS-MEI, FGTS e 5º dia útil não estão nessa agenda: são calculados aqui pelas regras oficiais.
from html.parser import HTMLParser

AGENDA_BASE = "https://www.gov.br/receitafederal/pt-br/assuntos/agenda-tributaria"
MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]

# Para os filtros do site: quem costuma se interessar por cada tributo/declaração
REG_TRIBUTO = {"IRPJ": ["presumido", "real"], "CSLL": ["presumido", "real"], "PIS/Pasep": ["presumido", "real"],
               "Cofins": ["presumido", "real"], "IPI": ["presumido", "real"],
               "IRRF": ["simples", "presumido", "real"], "Contribuição Previdenciária": ["simples", "presumido", "real"]}
REG_DECL = [("DCTFWeb", ["simples", "presumido", "real"]), ("EFD-Reinf", ["simples", "presumido", "real"]),
            ("EFD-Contribuições", ["presumido", "real"]), ("Dirbi", ["presumido", "real"]),
            ("ECD", ["presumido", "real"]), ("ECF", ["presumido", "real"]), ("DEFIS", ["simples"]),
            ("DASN-SIMEI", ["mei"]), ("DIRF", ["simples", "presumido", "real"])]


class _Tabelas(HTMLParser):
    def __init__(self):
        super().__init__(); self.tabelas = []; self._cel = None; self._lin = None; self.links = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table": self.tabelas.append([])
        elif tag == "tr" and self.tabelas: self._lin = []
        elif tag in ("td", "th") and self._lin is not None: self._cel = []
        elif tag == "a" and a.get("href"): self.links.append(a["href"])
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cel is not None:
            self._lin.append(re.sub(r"\s+", " ", "".join(self._cel)).strip()); self._cel = None
        elif tag == "tr" and self._lin is not None:
            if self._lin and self.tabelas: self.tabelas[-1].append(self._lin)
            self._lin = None
    def handle_data(self, d):
        if self._cel is not None: self._cel.append(d)


def _parse(url):
    p = _Tabelas(); p.feed(baixar(url).decode("utf-8", "ignore")); return p


def _pascoa(a):
    b, c = divmod(a, 100); d = (19 * (a % 19) + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7; f = d + e - 7 * ((a % 19 + 11 * d + 22 * e) // 451) + 114
    return datetime.date(a, f // 31, f % 31 + 1)


def feriados(ano, locais=True):
    """Feriados nacionais e bancários (Carnaval, Sexta-feira Santa, Corpus Christi).
    locais=True inclui os do município do Rio (São Sebastião 20/01 e São Jorge 23/04)."""
    pa = _pascoa(ano); D = datetime.date; td = datetime.timedelta
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)]
    if locais:
        fixos += [(1, 20), (4, 23)]
    return {D(ano, m, d) for m, d in fixos} | {pa - td(48), pa - td(47), pa - td(2), pa + td(60)}


def dia_util(d, sabado=False, locais=True):
    return d not in feriados(d.year, locais) and (d.weekday() < 5 or (sabado and d.weekday() == 5))


def ajustar(d, para_tras):
    # Quando o prazo é ADIADO (DAS), só feriados nacionais contam, para nunca empurrar o pagamento além do devido.
    # Quando é ANTECIPADO (FGTS), os feriados do Rio também contam: no pior caso, paga-se um dia antes.
    passo = datetime.timedelta(days=-1 if para_tras else 1)
    while not dia_util(d, locais=para_tras):
        d += passo
    return d


def quinto_dia_util(ano, mes):
    d, n = datetime.date(ano, mes, 1), 0
    while True:
        if dia_util(d, sabado=True):
            n += 1
            if n == 5: return d
        d += datetime.timedelta(days=1)


def _comp(ano, mes):
    a, m = (ano, mes - 1) if mes > 1 else (ano - 1, 12)
    return f"{MESES[m - 1]}/{a}"


def agenda_mes(ano, mes):
    """Lê o mês na Receita (se já publicado) e acrescenta os vencimentos calculados."""
    dias = {}
    url_mes = None
    for nome in (MESES[mes - 1], MESES[mes - 1].lower(), MESES[mes - 1].replace("ç", "c"), MESES[mes - 1].replace("ç", "c").lower(), f"{mes:02d}", str(mes)):
        try:
            pm = _parse(f"{AGENDA_BASE}/{ano}/{nome}")
            links = sorted({h for h in pm.links if re.search(r"dia-\d\d-\d\d-\d{4}", h)})
            if links:
                url_mes = f"{AGENDA_BASE}/{ano}/{nome}"
                break
        except Exception:
            continue
    if url_mes:
        for h in links:
            url = urljoin(url_mes + "/", h)
            m = re.search(r"dia-(\d\d)-(\d\d)-(\d{4})", h)
            data = f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
            try:
                tabs = _parse(url).tabelas
            except Exception:
                continue
            dia = dias.setdefault(data, {"data": data, "receita": url, "tributos": {}, "declaracoes": [], "calculados": []})
            for t in tabs:
                if not t: continue
                cab = [c.lower() for c in t[0]]
                for lin in t[1:]:
                    if cab and cab[0].startswith("código") and len(lin) >= 4 and re.match(r"^\d", lin[0]):
                        g = lin[1]
                        dia["tributos"].setdefault(g, {"grupo": g, "regimes": REG_TRIBUTO.get(g, []), "itens": []})["itens"].append(
                            {"codigo": lin[0], "descricao": lin[2], "periodo": lin[3]})
                    elif cab and cab[0].startswith("interessado") and len(lin) >= 3:
                        regs = next((r for k, r in REG_DECL if lin[1].lower().startswith(k.lower())), [])
                        dia["declaracoes"].append({"nome": lin[1], "interessado": lin[0], "periodo": lin[2], "regimes": regs})
    # vencimentos que não estão na agenda da Receita
    vinte = datetime.date(ano, mes, 20)
    calc = [
        (ajustar(vinte, False), "DAS do Simples Nacional", f"Competência {_comp(ano, mes)} · dia 20; se não for dia útil, passa para o próximo", ["simples"]),
        (ajustar(vinte, False), "DAS-MEI", f"Competência {_comp(ano, mes)} · dia 20; se não for dia útil, passa para o próximo", ["mei"]),
        (ajustar(vinte, True), "FGTS Digital", f"Competência {_comp(ano, mes)} · dia 20; se não for dia útil, antecipa para o dia útil anterior", ["mei", "simples", "presumido", "real"]),
        (quinto_dia_util(ano, mes), "Pagamento de salários (5º dia útil)", f"Folha de {_comp(ano, mes)} · conta sábados, exceto feriados", ["mei", "simples", "presumido", "real"]),
    ]
    for d, nome, regra, regs in calc:
        k = d.isoformat()
        dias.setdefault(k, {"data": k, "receita": None, "tributos": {}, "declaracoes": [], "calculados": []})["calculados"].append(
            {"nome": nome, "regra": regra, "regimes": regs})
    lista = []
    for k in sorted(dias):
        d = dias[k]; d["tributos"] = sorted(d["tributos"].values(), key=lambda x: x["grupo"]); lista.append(d)
    return {"ano": ano, "mes": mes, "nome": f"{MESES[mes - 1]} de {ano}", "receita_mes": url_mes, "dias": lista}


def gerar_agenda():
    hoje = datetime.date.today()
    prox = (hoje.year + (hoje.month == 12), hoje.month % 12 + 1)
    meses = []
    for a, m in [(hoje.year, hoje.month), prox]:
        try:
            meses.append(agenda_mes(a, m))
            print(f"Agenda {MESES[m-1]}/{a}: {len(meses[-1]['dias'])} datas" + ("" if meses[-1]["receita_mes"] else " (Receita ainda não publicou; só vencimentos calculados)"))
        except Exception as e:
            print(f"Agenda {m}/{a} falhou: {e}")
    return {"atualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(), "meses": meses}


def coletar_noticias():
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

    return {"atualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "fontes": relatorio, "categorias": cats, "itens": escolhidas}


def main():
    # notícias e agenda vão no mesmo arquivo (noticias.json), que é o que a rotina do GitHub salva
    try:
        with open("noticias.json", encoding="utf-8") as fp:
            anterior = json.load(fp)
    except Exception:
        anterior = {}
    saida = coletar_noticias()
    if not saida["itens"]:
        print("Nenhuma notícia coletada; mantendo as notícias anteriores.")
        saida = {k: anterior.get(k) for k in ("atualizado", "fontes", "categorias", "itens") if k in anterior}
    try:
        saida["agenda"] = gerar_agenda()
    except Exception as e:
        print(f"Agenda falhou: {e}")
        if "agenda" in anterior:
            saida["agenda"] = anterior["agenda"]
    if not saida.get("itens") and not saida.get("agenda"):
        return
    with open("noticias.json", "w", encoding="utf-8") as fp:
        json.dump(saida, fp, ensure_ascii=False, indent=1)
    print(f"{len(saida.get('itens') or [])} notícias gravadas; agenda com {sum(len(m['dias']) for m in saida.get('agenda', {}).get('meses', []))} datas.")


if __name__ == "__main__":
    main()
