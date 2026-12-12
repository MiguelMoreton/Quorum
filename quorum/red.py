import ipaddress
import json
import re
import socket
import time
import urllib.request as http
import urllib.parse as url
import xml.etree.ElementTree as xml
from html.parser import HTMLParser
from datetime import date


def validate(address):
    parts=url.urlsplit(address)
    if parts.scheme!="https" or not parts.hostname or parts.port not in (None,443) or parts.username is not None or "\\" in address:
        raise ValueError("Usa HTTPS público")
    for item in socket.getaddrinfo(parts.hostname,443):
        if not ipaddress.ip_address(item[4][0]).is_global:
            raise ValueError("Destino privado")
    return address


class Redirect(http.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return super().redirect_request(req,fp,code,msg,headers,validate(newurl))


def fetch(address,limit=16000000,deadline_s=None):
    request=http.Request(validate(address),headers={"User-Agent":"Quorum/1.0 (personal research)"})
    deadline=time.monotonic()+deadline_s if deadline_s else None
    with http.build_opener(Redirect).open(request,timeout=min(24,deadline_s or 24)) as result:
        if deadline is None:
            data=result.read(limit+1)
        else:
            data=bytearray()
            while len(data)<=limit:
                if time.monotonic()>=deadline:
                    raise TimeoutError("La página agotó el tiempo de lectura.")
                part=result.read1(min(65536,limit+1-len(data)))
                if not part:
                    break
                data.extend(part)
        if len(data)>limit:
            raise ValueError("El documento supera el límite de tamaño")
        return bytes(data),result.url,result.headers


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts=[]
        self.links=[]
        self.hidden=False
        self.anchor=None
        self.dates=[]
        self.metadata={}
        self.paragraphs=[]
        self.paragraph=None
        self.in_article=0

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("script","style"):
            self.hidden=True
        if tag in ("main","article"):
            self.in_article+=1
        if tag=="p":
            self.paragraph=[]
        if tag=="meta":
            key=(a.get("property") or a.get("name") or "").lower()
            if key in ("og:title","og:description","description","article:published_time") and a.get("content"):
                self.metadata[key]=" ".join(a["content"].split())
        if tag=="a" and a.get("href"):
            self.anchor=[a["href"],"",a.get("class","")]
            self.links.append(self.anchor)
        if tag=="meta" and a.get("property","") in ("article:published_time","article:modified_time"):
            self.dates.append([a["property"],a.get("content")])
        if tag in ("p","br","tr","div","li","h1","h2","h3","pre"):
            self.parts.append("\n")
        if tag in ("th","td"):
            self.parts.append(" | ")

    def handle_data(self,data):
        if not self.hidden:
            self.parts.append(data)
            if self.paragraph is not None:
                self.paragraph.append(data)
            if self.anchor:
                self.anchor[1]+=data

    def handle_endtag(self,tag):
        if tag=="p" and self.paragraph is not None:
            text=" ".join("".join(self.paragraph).split())
            if len(text)>=65:
                self.paragraphs.append((self.in_article>0,text))
            self.paragraph=None
        if tag in ("main","article"):
            self.in_article=max(0,self.in_article-1)
        if tag in ("script","style"):
            self.hidden=False
        if tag=="a":
            self.anchor=None


def search(query,kind="web"):
    q=url.quote(query)
    if kind=="papers":
        data,_,_=fetch("https://api.crossref.org/works?rows=7&query.bibliographic="+q)
        return [[x.get("title"),x.get("published"),x.get("URL")] for x in json.loads(data)["message"]["items"]]
    if kind=="news":
        address="https://news.google.com/rss/search?hl=es&gl=ES&ceid=ES:es&q="+q
    else:
        try:
            data,_,_=fetch("https://html.duckduckgo.com/html/?q="+q)
            page=Page()
            page.feed(data.decode(errors="replace"))
            hits=[]
            for link,title,cls in page.links:
                if "result__a" in cls:
                    link=url.parse_qs(url.urlsplit(link).query).get("uddg",[link])[0]
                    hits.append([title,link])
            if hits:
                return hits[:9]
        except OSError:
            pass
        address="https://www.bing.com/search?format=rss&q="+q
    data,_,_=fetch(address)
    items=xml.fromstring(data).findall(".//item")
    if kind=="news" and not items:
        address="https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="+q
        data,_,_=fetch(address)
        items=xml.fromstring(data).findall(".//item")
    if not items:
        raise ValueError("Sin resultados. Prueba otro buscador o una URL oficial.")
    if kind=="web":
        terms=set(re.findall(r"[\w]{3,}",query.casefold()))
        if terms and not any(t in (i.findtext("title","")+" "+i.findtext("link","")).casefold() for i in items for t in terms):
            raise ValueError("Resultados sin relación con la búsqueda. Reformula la consulta.")
    rows=[[i.findtext("title"),i.findtext("pubDate"),i.findtext("link")] for i in items[:8]]
    if kind=="news":
        for row,item in zip(rows,items):
            source=item.find("source")
            if source is not None:
                row.append(source.get("url",""))
    return rows


def page_text(address):
    data,final,headers=fetch(address,deadline_s=24)
    if data.startswith(b"%PDF"):
        raise ValueError("Usa download con archivo .pdf.")
    raw=data.decode(headers.get_content_charset() or "utf-8",errors="replace")
    head=f"{final}\nConsulta {date.today()}\n"
    if "html" not in headers.get_content_type():
        return head+raw
    p=Page()
    p.feed(raw)
    meta=p.metadata
    summary=[]
    for label,value in (("Título",meta.get("og:title")),("Publicación",meta.get("article:published_time")),
                        ("Descripción",meta.get("og:description") or meta.get("description"))):
        if value:
            summary.append(label+": "+value[:550])
    description=meta.get("og:description") or meta.get("description") or ""
    article=list(dict.fromkeys(text for inside,text in p.paragraphs if inside and text.strip(". ")!=description.strip(". ")))
    if article:
        summary.append("Texto del artículo: "+" ".join(article[:4])[:1800])
    body="\n".join(s.strip() for s in "".join(p.parts).splitlines() if s.strip())
    links=[f"{title.strip()} {url.urljoin(final,link)}" for link,title,_ in p.links if title.strip()]
    return head+"\n".join(summary+[str(p.dates),body,"Enlaces",*links])
