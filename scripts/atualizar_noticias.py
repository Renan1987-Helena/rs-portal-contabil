"""Busca notícias nos feeds RSS dos portais e grava noticias.json.

Roda toda manhã pelo GitHub Actions (ver .github/workflows/noticias.yml).
Guarda só título, resumo curto e link para a fonte original, sem copiar a matéria.
Usa apenas a biblioteca padrão do Python.
"""
import json, re, html, datetime, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

# Confira cada endereço antes de publicar: portais mudam o caminho do RSS com frequência.
FEEDS = [
    ("Agência Brasil", "https://agenciabrasil.ebc.com.br/rss/economia/feed.xml"),
    ("Receita Federal", "https://www.gov.br/receitafederal/pt-br/assuntos/noticias/RSS"),
    ("Jornal Contábil", "https://www.jornalcontabil.com.br/feed/"),
    ("Contábeis", "https://www.contabeis.com.br/rss/noticias/"),
]

# Só entram notícias com pelo menos um destes termos no título ou resumo
PALAVRAS = ["imposto", "tribut", "receita federal", "simples nacional", "mei", "irpj", "csll",
            "pis", "cofins", "icms", "iss", "cbs", "ibs", "reforma", "esocial", "fgts", "inss",
            "contab", "nota fiscal", "nfs-e", "sped", "declaração", "empresa", "cnpj", "folha"]

CATEGORIAS = [
    ("Reforma Tributária", ["reforma", "cbs", "ibs", "imposto seletivo", "split payment"]),
    ("MEI", ["mei", "microempreendedor"]),
    ("Simples Nacional", ["simples nacional", "pgdas", "defis"]),
    ("Trabalhista", ["esocial", "fgts", "inss", "trabalhist", "folha", "salário"]),
    ("Legalização", ["cnpj", "abertura", "junta", "redesim", "alvará"]),
    ("Tributário", ["imposto", "tribut", "icms", "iss", "irpj", "pis", "cofins"]),
]

MAX_ITENS = 30
MAX_RESUMO = 200


def limpar(txt):
    txt = html.unescape(re.sub(r"<[^>]+>", " ", txt or ""))
    return re.sub(r"\s+", " ", txt).strip()


def data_iso(txt):
    try:
        return parsedate_to_datetime(txt).isoformat()
    except Exception:
        try:
            return datetime.datetime.fromisoformat(txt.replace("Z", "+00:00")).isoformat()
        except Exception:
            return datetime.datetime.now(datetime.timezone.utc).isoformat()


def categoria(texto):
    t = texto.lower()
    for nome, termos in CATEGORIAS:
        if any(p in t for p in termos):
            return nome
    return "Contabilidade"


def ler_feed(fonte, url):
    req = urllib.request.Request(url, headers={"User-Agent": "RS-Portal-Contabil/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        raiz = ET.fromstring(r.read())
    ns = {"a": "http://www.w3.org/2005/Atom"}
    itens = raiz.findall(".//item") or raiz.findall(".//a:entry", ns)
    for it in itens:
        titulo = limpar(it.findtext("title") or it.findtext("a:title", namespaces=ns))
        link = it.findtext("link") or ""
        if not link:
            el = it.find("a:link", ns)
            link = el.get("href") if el is not None else ""
        resumo = limpar(it.findtext("description") or it.findtext("a:summary", namespaces=ns))
        data = it.findtext("pubDate") or it.findtext("a:updated", namespaces=ns) or ""
        if titulo and link.strip():
            yield {"titulo": titulo, "link": link.strip(), "resumo": resumo, "fonte": fonte, "data": data_iso(data)}


def main():
    todos, vistos = [], set()
    for fonte, url in FEEDS:
        try:
            for n in ler_feed(fonte, url):
                texto = (n["titulo"] + " " + n["resumo"]).lower()
                if n["link"] in vistos or not any(p in texto for p in PALAVRAS):
                    continue
                vistos.add(n["link"])
                if len(n["resumo"]) > MAX_RESUMO:
                    n["resumo"] = n["resumo"][:MAX_RESUMO].rsplit(" ", 1)[0] + "…"
                n["categoria"] = categoria(texto)
                todos.append(n)
        except Exception as e:
            print(f"Falha em {fonte}: {e}")
    todos.sort(key=lambda n: n["data"], reverse=True)
    saida = {"atualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(), "itens": todos[:MAX_ITENS]}
    if not saida["itens"]:
        print("Nenhuma notícia coletada; noticias.json mantido como está.")
        return
    with open("noticias.json", "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    print(f"{len(saida['itens'])} notícias gravadas.")


if __name__ == "__main__":
    main()
