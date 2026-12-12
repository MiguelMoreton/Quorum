"""Presentación nativa de Markdown en Tk. Se conserva la respuesta original para copiarla."""
from pathlib import PureWindowsPath
import tkinter as tk
from tkinter import ttk
from urllib.parse import unquote, urlsplit

import mistune
from mistune.plugins.table import table_in_quote, table_in_list
from PIL import Image, ImageTk

from quorum.tablas_chat import Tabla, boton_texto, copiar, planos
from quorum.tema import C


analizar = mistune.create_markdown(renderer="ast", plugins=["table","url","strikethrough","task_lists","footnotes",table_in_quote,table_in_list])


def url_web(url):
    try:
        partes = urlsplit(url)
        return partes.scheme.lower() in ("http", "https") and bool(partes.hostname)
    except ValueError:
        return False


IMAGENES = {".png",".jpg",".jpeg",".webp",".gif"}
DOCUMENTOS = IMAGENES | {".pdf",".docx",".xlsx",".pptx",".csv",".md",".txt",".json"}


def ruta_relativa(url, extensiones):
    try:
        partes = urlsplit(url)
    except ValueError:
        return ""
    nombre = unquote(partes.path)
    ruta = PureWindowsPath(nombre)
    if (partes.scheme or partes.netloc or ruta.anchor or ".." in ruta.parts or ":" in nombre
            or "\x00" in nombre or ruta.suffix.lower() not in extensiones):
        return ""
    return ruta.as_posix()


def imagen_relativa(url):
    return ruta_relativa(url,IMAGENES)


class Codigo(tk.Frame):
    def __init__(self, padre, fuente, px, lenguaje, codigo):
        fondo, tapa = "#192946", "#233653"
        super().__init__(padre, bg=fondo, highlightthickness=1, highlightbackground="#304362")
        cab = tk.Frame(self, bg=tapa, padx=px(9), pady=px(3))
        cab.grid(row=0,column=0,columnspan=2,sticky="ew")
        tk.Label(cab,text=lenguaje or "Código",font=fuente["aviso"],fg="#D7E7FF",bg=tapa).pack(side="left")
        self.copiar = boton_texto(cab,"Copiar código",lambda: copiar(self.copiar,codigo),tapa,"#D7E7FF")
        self.copiar.pack(side="right")
        visible = codigo.removesuffix("\n")
        lineas = visible.count("\n")+1
        self.texto = tk.Text(self, wrap="none", width=1, height=min(lineas,12), borderwidth=0,
                             highlightthickness=0, bg=fondo, fg="#F0F4FF", font=fuente["mono"],
                             padx=px(11),pady=px(9), selectbackground="#365994",inactiveselectbackground="#365994")
        self.texto.grid(row=1,column=0,sticky="ew")
        self.texto.insert("1.0",visible)
        self.texto.configure(state="disabled")
        if lineas>12:
            v=ttk.Scrollbar(self,orient="vertical",command=self.texto.yview)
            v.grid(row=1,column=1,sticky="ns")
            self.texto.configure(yscrollcommand=v.set)
        self.texto.bind("<MouseWheel>",self.rueda)
        h=ttk.Scrollbar(self,orient="horizontal",command=self.texto.xview)
        def desplazar(a,b):
            h.set(a,b)
            if float(b)-float(a) < .999:
                h.grid(row=2,column=0,columnspan=2,sticky="ew")
            else:
                h.grid_remove()
        self.texto.configure(xscrollcommand=desplazar)
        self.columnconfigure(0,weight=1)
        self.separacion=px(18) if lineas>12 else 0

    def ajustar(self,ancho):
        self.columnconfigure(0,minsize=ancho-2-self.separacion)

    def rueda(self,e):
        ini,fin=self.texto.yview()
        if (e.delta>0 and ini<=0) or (e.delta<0 and fin>=1):
            self.master.yview_scroll(-int(e.delta/120) or (-1 if e.delta>0 else 1),"units")
            return "break"


class Figura(tk.Frame):
    def __init__(self,padre,imagen,pie,fuentes,px):
        super().__init__(padre,bg="white",highlightbackground=C["borde"],highlightthickness=1)
        self.imagen,self.px=imagen,px
        self.foto=None
        self.etiqueta=tk.Label(self,bg="white",borderwidth=0)
        self.etiqueta.pack(padx=px(6),pady=px(6))
        self.pie=tk.Label(self,text=pie,bg="white",fg=C["secundario"],font=fuentes["pie"],justify="left",anchor="w")
        self.pie.pack(fill="x",padx=px(10),pady=(0,px(6)))
        for w in (self.etiqueta,self.pie):
            w.bind("<MouseWheel>",lambda e: padre.yview_scroll(-int(e.delta/120),"units"))

    def ajustar(self,ancho):
        disponible=max(1,ancho-self.px(16))
        escala=min(1,disponible/self.imagen.width,self.px(380)/self.imagen.height)
        tam=max(1,round(self.imagen.width*escala)),max(1,round(self.imagen.height*escala))
        if self.foto is None or (self.foto.width(),self.foto.height())!=tam:
            self.foto=ImageTk.PhotoImage(self.imagen.resize(tam,Image.Resampling.LANCZOS),master=self)
            self.etiqueta.configure(image=self.foto)
        self.pie.configure(wraplength=disponible)


class FormatoChat:
    def __init__(self,log,fuentes,px,margen,abrir,cargar,abrir_archivo):
        self.t,self.f,self.px,self.margen=log,fuentes,px,margen
        self.abrir,self.cargar,self.abrir_archivo=abrir,cargar,abrir_archivo
        self.turno=0
        self.notas=[]
        self.widgets,self.links,self.estilos=[],{},set()
        self.figuras=set()
        self.pendiente=None
        self.ancho=0
        self.etiquetas()
        log.bind("<Configure>",self.programar,add="+")
        log.bind("<Map>",self.programar,add="+")

    def etiquetas(self):
        t,px=self.t,self.px
        for nombre,tam in (("h1",19),("h2",16),("h3",13)):
            t.tag_configure(nombre,font=(self.f["titulo"][0],tam,"bold"),foreground=C["texto"],
                            spacing1=px(13),spacing3=px(5))
        t.tag_configure("md-p",spacing1=px(3),spacing2=px(3),spacing3=px(6))
        t.tag_configure("md-lista",spacing1=px(1),spacing3=px(2))
        t.tag_configure("md-cita",foreground="#4C5E82",background="#EEF3FC",spacing1=px(3),spacing3=px(3))
        t.tag_configure("md-regla",foreground="#BDCBE1",spacing1=px(5),spacing3=px(5))
        t.tag_configure("md-ficha",spacing1=px(5),spacing3=px(7))
        t.tag_configure("md-mono",font=self.f["mono"],background="#E8EEF8",foreground="#1A386C")
        t.tag_configure("md-tachado",overstrike=True)
        t.tag_configure("md-enlace",foreground=C["enlace"],underline=True)
        t.tag_configure("md-marca",foreground="#315BAB")
        t.tag_raise("sel")

    def limpiar(self):
        for w,_ in self.widgets:
            if w.winfo_exists():
                w.destroy()
        self.widgets.clear()
        for tag in self.links.values():
            self.t.tag_delete(tag)
        self.links.clear()
        for marca in self.notas:
            self.t.mark_unset(marca)
            self.t.tag_delete(marca)
        self.notas.clear()
        self.figuras.clear()

    def programar(self,_=None):
        if self.pendiente is None:
            self.pendiente=self.t.after_idle(self.recolocar)

    def disponible(self):
        w=self.t.winfo_width()
        return (w-2*int(self.t.cget("padx"))-self.margen-self.px(17)) if w>5 else self.px(500)

    def recolocar(self):
        self.pendiente=None
        self.ancho=self.disponible()
        for w,sangria in self.widgets:
            w.ajustar(max(self.px(160),self.ancho-sangria))

    def sangria(self,nivel,cita=False,lista=False):
        n=min(nivel,8)
        tag=f"md-pos-{n}-{int(cita)}-{int(lista)}"
        if tag not in self.estilos:
            inicio=self.margen+self.px(18*n+12*int(cita))
            self.t.tag_configure(tag,lmargin1=inicio,lmargin2=inicio+self.px(18*int(lista)),rmargin=self.px(12))
            self.estilos.add(tag)
        return tag

    def ficha(self,widget,nivel=0,cita=False):
        tag=self.sangria(nivel,cita)
        extra=self.px(min(nivel,8)*18+12*int(cita))
        widget.ajustar(max(self.px(160),self.disponible()-extra))
        pos=self.t.index("end-1c")
        self.t.window_create("end",window=widget)
        self.t.tag_add(tag,pos)
        self.t.tag_add("md-ficha",pos)
        self.t.insert("end","\n",("md-ficha",tag))
        self.widgets.append((widget,extra))

    def seguir(self,url):
        if url_web(url):
            self.abrir(url)
        else:
            nombre=ruta_relativa(url,DOCUMENTOS)
            if nombre:
                self.abrir_archivo(nombre)

    def enlace(self,url):
        if url not in self.links:
            tag=f"md-url-{len(self.links)}"
            self.t.tag_bind(tag,"<Button-1>",lambda _,u=url:self.seguir(u))
            self.t.tag_bind(tag,"<Enter>",lambda _:self.t.configure(cursor="hand2"))
            self.t.tag_bind(tag,"<Leave>",lambda _:self.t.configure(cursor="xterm"))
            self.links[url]=tag
        return self.links[url]

    def figura(self,nombre,pie="",nivel=0,cita=False):
        if not nombre:
            return False
        imagen=self.cargar(nombre)
        if imagen is None:
            return False
        self.ficha(Figura(self.t,imagen,pie or nombre,self.f,self.px),nivel,cita)
        self.figuras.add(nombre.casefold())
        return True

    def inline(self,nodos,tags,negrita=False,cursiva=False):
        for n in nodos:
            tipo=n["type"]
            hijos=n.get("children",())
            if tipo in ("strong","emphasis","strikethrough","link"):
                extra=()
                if tipo=="strikethrough":
                    extra=("md-tachado",)
                url=n.get("attrs",{}).get("url","")
                if tipo=="link" and (url_web(url) or ruta_relativa(url,DOCUMENTOS)):
                    extra=("md-enlace",self.enlace(url))
                self.inline(hijos,tags+extra,negrita or tipo=="strong",cursiva or tipo=="emphasis")
            elif tipo=="footnote_ref":
                numero=n["attrs"]["index"]
                marca=f"md-nota-{self.turno}-{numero}"
                if marca not in self.notas:
                    self.notas.append(marca)
                    self.t.tag_bind(marca,"<Button-1>",lambda _,m=marca:self.t.see(m))
                self.t.insert("end",f"[{numero}]",tags+("md-enlace",marca))
            elif tipo=="codespan":
                self.t.insert("end",n.get("raw",""),tags+("md-mono",))
            else:
                texto=planos(n)
                if tipo=="softbreak":
                    texto=" "
                if tipo=="image":
                    url=n.get("attrs",{}).get("url","")
                    local=imagen_relativa(url)
                    if local and self.figura(local,texto):
                        continue
                    texto=texto or url
                    if url_web(url):
                        self.t.insert("end",texto,tags+("md-enlace",self.enlace(url)))
                        continue
                    if local and local!=texto:
                        texto+=f" ({local})"
                extra=()
                if negrita or cursiva:
                    encabezado=next((s for s in tags if s in ("h1","h2","h3")),"")
                    estilo=f"md-tipo-{encabezado}-{int(negrita)}-{int(cursiva)}"
                    if estilo not in self.estilos:
                        familia,tam=self.f["chat"]
                        if encabezado:
                            familia,tam=self.f["titulo"][0],{"h1":19,"h2":16,"h3":13}[encabezado]
                        peso=" ".join(x for x,activo in (("bold",negrita or encabezado),("italic",cursiva)) if activo)
                        self.t.tag_configure(estilo,font=(familia,tam,peso))
                        self.estilos.add(estilo)
                    extra=(estilo,)
                self.t.insert("end",texto,tags+extra)

    def escribir(self,texto):
        self.turno += 1
        inicio = self.t.index("end-1c")
        previos = len(self.widgets)
        figuras_previas = self.figuras.copy()
        try:
            for nodo in analizar(texto):
                self.bloque(nodo)
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError, OSError, tk.TclError):
            # El texto del modelo sigue disponible incluso si un bloque está dañado.
            self.t.delete(inicio,"end-1c")
            for w,_ in self.widgets[previos:]:
                if w.winfo_exists():
                    w.destroy()
            del self.widgets[previos:]
            self.figuras = figuras_previas
            self.t.insert("end",texto+"\n",("assistant","md-p"))

    def bloque(self,n,nivel=0,cita=False,prefijo=""):
        tipo=n["type"]
        hijos=n.get("children",())
        attrs=n.get("attrs",{})
        if tipo=="blank_line":
            return
        if tipo=="list":
            for i,item in enumerate(hijos,attrs.get("start",1)):
                marca=(f"{i}. " if attrs.get("ordered") else "• ")
                if item["type"]=="task_list_item":
                    marca="☑ " if item["attrs"]["checked"] else "☐ "
                for j,h in enumerate(item["children"]):
                    self.bloque(h,nivel+int(j>0),cita,marca if j==0 else "")
            return
        if tipo=="footnotes":
            for nota in hijos:
                indice=nota["attrs"]["index"]
                marca=f"md-nota-{self.turno}-{indice}"
                self.t.mark_set(marca,"end-1c")
                self.t.mark_gravity(marca,"left")
                for j,h in enumerate(nota["children"]):
                    self.bloque(h,nivel,cita,f"[{indice}] " if j==0 else "")
            return
        if tipo=="block_quote":
            for h in hijos:
                self.bloque(h,nivel+1,True)
            return
        if tipo=="block_code":
            info=str(attrs.get("info","")).split()
            self.ficha(Codigo(self.t,self.f,self.px,info[0][:32] if info else "",n.get("raw","")),nivel,cita)
            return
        if tipo=="table":
            self.ficha(Tabla(self.t,n,self.f,self.px,self.seguir),nivel,cita)
            return
        tags=("assistant",self.sangria(nivel,cita,bool(prefijo)))
        if tipo=="thematic_break":
            self.t.insert("end","────────────────────\n",tags+("md-regla",))
            return
        estilo="h"+str(min(3,attrs["level"])) if tipo=="heading" else ("md-lista" if prefijo else "md-p")
        tags+=(estilo,)
        if cita:
            tags+=("md-cita",)
        if prefijo:
            self.t.insert("end",prefijo,tags+("md-marca",))
        if len(hijos)==1 and hijos[0]["type"]=="image":
            imagen=hijos[0]
            if self.figura(imagen_relativa(imagen["attrs"]["url"]),planos(imagen),nivel,cita):
                return
        if hijos:
            self.inline(hijos,tags)
        else:
            self.t.insert("end",n.get("raw","").rstrip("\n"),tags)
        self.t.insert("end","\n",tags)
