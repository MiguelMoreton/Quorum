from collections import deque
from concurrent.futures import Future, TimeoutError
import os
import queue
import json
import re
import shutil
import webbrowser
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import tkinter.font as tkfont
import uuid
from pathlib import Path
from quorum.agente import Agent,MODES,PROFILES,config
from quorum.herramientas import BASE,DATA,HIDE,Tools,transcribe
from quorum.formato_chat import FormatoChat, imagen_relativa
from quorum.ajustes import open_settings
from quorum.rutas import DOCS, RECURSOS, SCRIPTS
from quorum.ventana_windows import TITULO, aplicar_icono_ventana, identificar_proceso, instancia_principal
from quorum.tema import Adaptable, Ayuda, C, Conversacion, Puntos, aplicar as aplicar_tema, barra_discreta, barra_oscura, heroe, marcador, preparar as preparar_tema

# Ideas de la pantalla de inicio: solo rellenan el campo de texto.
IDEAS=[("Resumir un PDF","pdf","Busca en Descargas el PDF de "),
       ("Investigar un tema","buscar","Investiga y contrasta fuentes sobre "),
       ("Crear un Word","word","Crea un informe en Word sobre "),
       ("Dibujar una idea","dibujar","Dibuja una ilustración de ")]
# Grupos del historial según la fecha de la última pregunta.
GRUPOS=("Hoy","Ayer","Esta semana","Este mes","Anteriores")
ANCHO_LATERAL=256   # barra lateral, en píxeles lógicos
ANCHO_COLUMNA=860   # ancho máximo de la conversación y del redactor


class Estado(ttk.Label):
    """Etiqueta de estado que avisa al cambiar de texto: en la pantalla de inicio solo se ve si hay algo que contar."""
    aviso=None

    def configure(self,cnf=None,**kw):
        resultado=super().configure(cnf,**kw)
        if "text" in kw and self.aviso:
            self.aviso()
        return resultado

    config=configure


def recorta(texto,fuente,ancho):
    """Acorta un texto con puntos suspensivos al final para que quepa en el ancho dado (píxeles)."""
    if fuente.measure(texto)<=ancho:
        return texto
    bajo,alto=0,len(texto)
    while bajo<alto:
        medio=(bajo+alto+1)//2
        if fuente.measure(texto[:medio].rstrip()+"…")<=ancho:
            bajo=medio
        else:
            alto=medio-1
    return texto[:bajo].rstrip()+"…"


def recorta_ruta(texto,fuente,ancho):
    """Acorta una ruta por el centro (C:\\…\\Proyectos\\Personal) para que quepa en el ancho dado."""
    if fuente.measure(texto)<=ancho:
        return texto
    partes=Path(texto).parts
    unidad=partes[0].rstrip("\\/") if partes else ""
    for n in range(len(partes)-2,0,-1):
        prueba=unidad+os.sep+"…"+os.sep+os.sep.join(partes[-n:])
        if fuente.measure(prueba)<=ancho:
            return prueba
    return "…"+recorta(texto[::-1],fuente,ancho)[::-1].lstrip("…")


class Chat(tk.Tk):
    def __init__(self,activation=None):
        identificar_proceso()
        preparar_tema()
        super().__init__()
        self.style=ttk.Style()
        F=aplicar_tema(self)
        self.F=F
        S=self._escala
        def px(n):
            return int(round(n*S))
        self.px=px
        R=self.recursos
        self.title(TITULO)
        icono = RECURSOS / "quorum.ico"
        if icono.is_file():
            self.iconbitmap(default=str(icono))
            self.iconbitmap(str(icono))
            self.after_idle(lambda: aplicar_icono_ventana(self, icono))
        self.geometry(f"{min(px(1120),self.winfo_screenwidth()-px(60))}x{min(px(780),self.winfo_screenheight()-px(110))}")
        self.minsize(px(780),px(540))
        self.agent=Agent()
        self.busy=False
        self.activation=activation
        self.ui_thread=threading.get_ident()
        self.ui_queue=queue.SimpleQueue()
        self.closing=threading.Event()
        self.permissions=deque()
        self.remembered=set()
        self.last=""
        self.mic=None
        self.welcoming=False
        self.rooms,self.titles,self.current=[],[],0
        self.hovered=""
        self.hero_photo=self.hero_job=self.hero_size=None
        self.idea_cols=0
        self._colocando=False
        self.configure(bg=C["fondo"])
        self.fuente_lateral=tkfont.Font(root=self,font=F["lateral"])
        self.fuente_ruta=tkfont.Font(root=self,font=F["pie"])
        self.fuente_titulo=tkfont.Font(root=self,font=F["conversacion"])
        self.titulo_actual=""
        def icon(name):
            if "i_"+name not in R:
                return {}
            return dict(image=(R["i_"+name],"disabled",R["i_"+name+"_off"]),compound="left")
        def solo(name):
            if "s_"+name not in R:
                return {}
            return dict(image=(R["s_"+name],"disabled",R["s_"+name+"_off"]),compound="image")
        def divisor(padre):
            return tk.Frame(padre,width=max(1,px(1)),height=px(20),bg=C["separador"])

        # ---------------------------------------------------------------- barra lateral azul
        side=ttk.Frame(self,style="Lateral.TFrame",width=px(ANCHO_LATERAL),padding=(px(12),px(20),px(12),px(12)))
        side.pack(side="left",fill="y")
        side.pack_propagate(False)
        self.lateral=side
        brand=ttk.Frame(side,style="Lateral.TFrame")
        brand.pack(fill="x",padx=(px(6),0))
        if "logo" in R:
            ttk.Label(brand,image=R["logo"],style="Brand.TLabel").pack(side="left")
        if "marca" in R:
            ttk.Label(brand,image=R["marca"],style="Brand.TLabel").pack(side="left",padx=(px(12),0))
        else:
            ttk.Label(brand,text=TITULO,style="BrandText.TLabel").pack(side="left",padx=(px(12),0))
        self.new=ttk.Button(side,text="Nuevo chat",style="Nuevo.TButton",command=lambda:self.refresh(new=True),**icon("nuevo"))
        self.new.pack(fill="x",pady=(px(24),px(20)))
        ttk.Label(side,text="Historial",style="Section.TLabel").pack(anchor="w",padx=(px(8),0),pady=(0,px(6)))
        # Pie: proyecto y su ruta, guía y ajustes. Se coloca antes que el historial para que nunca se recorte.
        foot=ttk.Frame(side,style="Lateral.TFrame")
        foot.pack(side="bottom",fill="x")
        tk.Frame(foot,height=max(1,px(1)),bg=C["lateral_linea"]).pack(fill="x",padx=px(8),pady=(px(10),px(8)))
        fila=ttk.Frame(foot,style="Lateral.TFrame")
        fila.pack(fill="x")
        self.project=ttk.Button(fila,text="Proyecto…",style="Lateral.TButton",command=self.folder,**icon("proyecto"))
        folder=ttk.Button(fila,text="Abrir carpeta",style="Lateral.TButton",command=lambda:os.startfile(self.root),**solo("abrir"))
        folder.pack(side="right")
        self.project.pack(side="left",fill="x",expand=True)
        self.path=ttk.Label(foot,style="Subtitle.TLabel",anchor="w")
        self.path.pack(fill="x",padx=(px(12),px(8)),pady=(0,px(6)))
        self.path_help=Ayuda(self.path,F["pie"],S,texto="")
        self.path.bind("<Configure>",lambda _:self.show_path(),add="+")
        fila=ttk.Frame(foot,style="Lateral.TFrame")
        fila.pack(fill="x")
        self.options=ttk.Button(fila,text="Ajustes",style="Lateral.TButton",command=lambda:open_settings(self),**icon("ajustes"))
        guide=ttk.Button(fila,text="Guía",style="Lateral.TButton",command=lambda:os.startfile(DOCS/"Inicio.html"),**solo("guia"))
        guide.pack(side="right")
        self.options.pack(side="left",fill="x",expand=True)
        self.revoke=ttk.Button(foot,text="Volver a preguntar",style="Lateral.TButton",command=self.forget_permissions)
        for b in (folder,guide):
            Ayuda(b,F["pie"],S)
        # Historial agrupado por días; al elegir una conversación se carga.
        hist=ttk.Frame(side,style="Lateral.TFrame")
        hist.pack(fill="both",expand=True)
        self.history=ttk.Treeview(hist,style="Historial.Treeview",show="tree",selectmode="browse",cursor="hand2")
        hscroll=ttk.Scrollbar(hist,style="Lateral.Vertical.TScrollbar",command=self.history.yview)
        self.history.configure(yscrollcommand=barra_discreta(hscroll))
        hscroll.pack(side="right",fill="y")
        self.history.pack(side="left",fill="both",expand=True)
        self.history.tag_configure("grupo",font=F["grupo"],foreground=C["lateral_texto"])
        self.history.tag_configure("chat",foreground=C["lateral_item"])
        self.history.tag_configure("sobre",background=C["lateral_sobre"])
        self.history.bind("<<TreeviewSelect>>",self.pick)
        for evento in ("<<TreeviewOpen>>","<<TreeviewClose>>"):
            self.history.bind(evento,lambda _:self.after_idle(self.chevrons),add="+")
        self.history.bind("<ButtonRelease-1>",self.toggle_group,add="+")
        self.history.bind("<Motion>",self.hover_history,add="+")
        self.history.bind("<Leave>",lambda _:self.hover_history(None),add="+")

        # ---------------------------------------------------------------- zona principal
        main=ttk.Frame(self)
        main.pack(side="left",fill="both",expand=True)
        self.principal=main
        # Barra superior: conversación actual a la izquierda; estado del modelo, modo y perfil a la derecha.
        top=ttk.Frame(main,padding=(px(28),px(14),px(20),px(4)))
        top.pack(fill="x")
        self.conversation=ttk.Label(top,style="Conversation.TLabel",anchor="w")
        self.info=ttk.Label(top,style="Pill.TLabel",compound="left")
        self.mode=ttk.Combobox(top,values=MODES,width=19,state="readonly")
        self.mode.bind("<<ComboboxSelected>>",self.change_mode)
        self.mode.current(0)
        self.profile=ttk.Combobox(top,values=list(PROFILES),width=13,state="readonly")
        self.profile.current(0)
        self.profile.pack(side="right")
        self.mode.pack(side="right",padx=(px(8),px(6)))
        self.info.pack(side="right")
        self.conversation.pack(side="left",fill="x",expand=True)
        self.adapta_cabecera=None
        if "punto" in R:
            punto=px(6)
            self.adapta_cabecera=Adaptable(top,[[(self.info,dict(compound="image",padding=(px(11)+punto,px(5),px(11),px(5))),
                                                  dict(compound="left",padding=""))]],F["pie"],S,minimos={self.conversation:0})
        top.bind("<Configure>",lambda _:self.after_idle(self.fit_title),add="+")
        body=ttk.Frame(main)
        body.pack(fill="both",expand=True)
        self.body=body
        # Pantalla de inicio: Quórum con ondas, titular, redactor e ideas.
        self.welcome=ttk.Frame(body)
        self.hero=tk.Canvas(self.welcome,height=1,bg=C["fondo"],highlightthickness=0,bd=0)
        self.column=ttk.Frame(self.welcome)
        if "titular" in R:
            self.headline=ttk.Label(self.column,image=R["titular"],style="Hero.TLabel",anchor="center")
        else:
            self.headline=ttk.Label(self.column,text="¿En qué trabajamos hoy?",style="Hero.TLabel",anchor="center")
        self.headline.pack(fill="x",pady=(0,px(6)))
        self.ideas=ttk.Frame(self.column)
        self.ideas.pack(fill="x",pady=(px(22),px(4)))
        self.idea_buttons=[ttk.Button(self.ideas,text=t,style="Idea.TButton",command=lambda p=p:self.use_idea(p),**icon(n))
                           for t,n,p in IDEAS]
        self.welcome.bind("<Configure>",self.place_welcome)
        # Conversación: historial a todo el ancho con el texto centrado; abajo, estado y redactor.
        self.chatzone=ttk.Frame(body)
        self.dock=ttk.Frame(self.chatzone,padding=(px(28),px(4),px(28),px(18)))
        self.dock.pack(side="bottom",fill="x")
        self.panel=ttk.Frame(self.chatzone)
        self.panel.pack(fill="both",expand=True)
        self.log=tk.Text(self.panel,height=5,width=1,padx=px(28),pady=px(10),wrap="word",relief="flat",bd=0,highlightthickness=0,
                         background=C["chat"],foreground=C["suave"],font=F["chat"],spacing1=0,spacing2=px(3),spacing3=0,
                         selectbackground=C["seleccion"],selectforeground=C["texto"],
                         inactiveselectbackground=C["seleccion"],insertbackground=C["texto"],state="disabled")
        self.log.bind("<Configure>",self.center_log)
        self.chat=Conversacion(self.log,F,S)
        self.chat.etiquetas()
        self.formato=FormatoChat(self.log,F,px,self.chat.sangria,self.open_link,self.cargar_figura,self.abrir_archivo_chat)
        scroll=ttk.Scrollbar(self.panel,command=self.log.yview)
        self.log.configure(yscrollcommand=barra_discreta(scroll))
        scroll.pack(side="right",fill="y",pady=px(6))
        self.log.pack(side="left",fill="both",expand=True)
        self.scroll=scroll
        # Hoja de autorización: cubre la conversación hasta que decides.
        self.permission_panel=ttk.Frame(body,padding=(px(28),px(8),px(28),px(12)))
        sheet=ttk.Frame(self.permission_panel,style="Card.TFrame",padding=px(9))
        sheet.pack(fill="both",expand=True)
        inner=ttk.Frame(sheet,style="Surface.TFrame",padding=(px(22),px(18),px(22),px(14)))
        inner.pack(fill="both",expand=True)
        inner.columnconfigure(1,weight=1)
        inner.rowconfigure(2,weight=1)
        if "escudo" in R:
            ttk.Label(inner,image=R["escudo"],style="Sheet.TLabel").grid(row=0,column=0,rowspan=2,sticky="w",padx=(0,px(14)))
        ttk.Label(inner,text="Revisar autorización",style="SheetTitle.TLabel").grid(row=0,column=1,sticky="sw")
        ttk.Label(inner,text=f"{TITULO} necesita tu permiso para continuar.",style="SheetBody.TLabel").grid(row=1,column=1,sticky="nw")
        detail=ttk.Frame(inner,style="Inset.TFrame",padding=(px(14),px(12),px(8),px(12)))
        detail.grid(row=2,column=0,columnspan=2,sticky="nsew",pady=(px(16),0))
        self.permission_text=tk.Text(detail,height=2,width=1,wrap="word",font=F["cuerpo"],state="disabled",relief="flat",
                                    bd=0,highlightthickness=0,padx=px(4),pady=px(2),spacing2=px(2),spacing3=px(3),background=C["relleno"],
                                    foreground=C["texto"],selectbackground=C["seleccion"],selectforeground=C["texto"])
        permission_scroll=ttk.Scrollbar(detail,style="Inset.Vertical.TScrollbar",command=self.permission_text.yview)
        self.permission_text.configure(yscrollcommand=barra_discreta(permission_scroll))
        permission_scroll.pack(side="right",fill="y")
        self.permission_text.pack(side="left",fill="both",expand=True)
        choices=ttk.Frame(inner,style="Surface.TFrame")
        choices.grid(row=3,column=0,columnspan=2,sticky="ew",pady=(px(16),0))
        choices.columnconfigure(1,weight=1)
        self.reject=ttk.Button(choices,text="Rechazar",style="Surface.TButton")
        self.allow=ttk.Button(choices,text="Autorizar una vez",style="Main.TButton")
        self.allow_next=ttk.Button(choices,text="Autorizar las siguientes",style="Surface.TButton")
        self.reject.grid(row=0,column=0,sticky="w")
        self.allow.grid(row=0,column=3,sticky="e")
        choices.bind("<Configure>",self.arrange_permission_buttons)

        # Estado y redactor: hijos de la zona principal para moverlos entre la pantalla de inicio y la conversación.
        self.strip=ttk.Frame(main)
        self.status=Estado(self.strip,text="Listo",style="Status.TLabel")
        self.progress=Puntos(self.strip,S,C["fondo"])
        self.status.pack(side="left",fill="x",expand=True,padx=(px(10),0))
        self.composer=ttk.Frame(main,style="Composer.TFrame",padding=(px(22),px(16),px(20),px(15)))
        self.input=tk.Text(self.composer,height=2,wrap="word",relief="flat",bd=0,highlightthickness=0,font=F["entrada"],
                           padx=px(4),pady=px(4),background=C["superficie"],foreground=C["texto"],insertbackground=C["acento"],
                           insertwidth=px(2),selectbackground=C["seleccion"],selectforeground=C["texto"],
                           inactiveselectbackground=C["seleccion"],spacing2=px(2),undo=True)
        self.input.pack(fill="x")
        self.input.bind("<Return>",self.enter)
        self.input.bind("<Shift-Return>",lambda event:None)
        self.input.bind("<FocusIn>",lambda _:self.composer.configure(style="ComposerFocus.TFrame"),add="+")
        self.input.bind("<FocusOut>",lambda _:self.composer.configure(style="Composer.TFrame"),add="+")
        self.placeholder=marcador(self.input,"Escribe tu mensaje…",F["entrada"],S)
        buttons=ttk.Frame(self.composer,style="Surface.TFrame")
        buttons.pack(fill="x",pady=(px(10),0))
        self.attach=ttk.Button(buttons,text="Adjuntar",style="Toolbar.TButton",command=self.add_files,**icon("adjuntar"))
        self.attach.pack(side="left")
        divisor(buttons).pack(side="left",padx=px(6))
        self.record=ttk.Button(buttons,text="Dictar",style="Toolbar.TButton",command=self.dictate,**icon("dictar"))
        self.record.pack(side="left")
        divisor(buttons).pack(side="left",padx=px(6))
        listen=ttk.Button(buttons,text="Escuchar",style="Toolbar.TButton",command=self.speak,**solo("escuchar"))
        listen.pack(side="left")
        copy=ttk.Button(buttons,text="Copiar",style="Toolbar.TButton",command=self.copy_answer,**solo("copiar"))
        copy.pack(side="left")
        for b in (listen,copy):
            Ayuda(b,F["pie"],S)
        self.send=ttk.Button(buttons,text="Enviar",style="Send.TButton" if "i_enviar" in R else "Main.TButton",
                             command=self.start,**icon("enviar"))
        self.send.pack(side="right")
        divisor(buttons).pack(side="right",padx=(px(12),px(14)))
        self.public=tk.BooleanVar(value=False)
        self.public_button=ttk.Checkbutton(buttons,text="Web en este turno",style="Composer.TCheckbutton",variable=self.public)
        self.public_button.pack(side="right")
        # Detener solo aparece durante un turno, junto a Enviar.
        self.cancel=ttk.Button(buttons,text="Detener",style="Stop.TButton",command=self.halt,state="disabled",**icon("detener"))
        self.adapta_redactor=None
        ayuda_web="Autoriza búsquedas y lectura web solo en este turno"
        if "s_adjuntar" in R:
            self.adapta_redactor=Adaptable(buttons,[[(self.attach,solo("adjuntar"),icon("adjuntar")),
                                                     (self.record,solo("dictar"),icon("dictar"))],
                                                    [(self.public_button,dict(text="Web"),dict(text="Web en este turno"))],
                                                    [(self.cancel,solo("detener"),icon("detener"))]],F["pie"],S)
            for ayuda in self.adapta_redactor.ayudas:
                if ayuda.control is self.public_button:
                    ayuda.texto=ayuda_web
        else:
            Ayuda(self.public_button,F["pie"],S,texto=ayuda_web)
        self.status.aviso=self.status_changed
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.root=BASE/"Proyectos"/"Personal"
        self.root.mkdir(exist_ok=True,parents=True)
        bookmark=DATA/"proyecto.txt"
        if bookmark.exists():
            p=Path(bookmark.read_text(encoding="utf8"))
            if p.is_dir(): self.root=p
        self.refresh()
        barra_oscura(self)
        self.input.focus_set()
        self.ui_timer=self.after(35,self.drain_ui)

    # ---------------------------------------------------------------- disposición de la ventana
    def show_welcome(self,on):
        """Pantalla de inicio (sin conversación) o conversación con el redactor abajo."""
        self.welcoming=on
        if on:
            self.chatzone.pack_forget()
            self.welcome.pack(fill="both",expand=True)
        else:
            self.welcome.pack_forget()
            self.chatzone.pack(fill="both",expand=True)
        self.input.configure(height=2 if on else 3)
        self.set_title("" if on or not self.titles else self.titles[self.current])
        self.dock_composer()

    def set_title(self,texto):
        """Título de la conversación en la barra superior. Si no cabe, el estado del modelo se queda en un punto."""
        self.titulo_actual=texto
        if self.adapta_cabecera:
            self.adapta_cabecera.minimos[self.conversation]=self.px(170) if texto else 0
            self.adapta_cabecera.ajusta()
        self.fit_title()

    def fit_title(self):
        top=self.conversation.master
        ocupado=sum(w.winfo_reqwidth() for w in (self.info,self.mode,self.profile))+self.px(28+20+14+16)
        disponible=top.winfo_width()-ocupado
        texto=recorta(self.titulo_actual,self.fuente_titulo,disponible) if disponible>self.px(40) else ""
        if str(self.conversation.cget("text"))!=texto:
            self.conversation.configure(text=texto)

    def dock_composer(self):
        self.strip.pack_forget()
        self.composer.pack_forget()
        if self.welcoming:
            if self.status.cget("text") not in ("","Listo"):
                self.strip.pack(in_=self.column,fill="x",before=self.ideas,pady=(self.px(10),self.px(2)))
            self.composer.pack(in_=self.column,fill="x",before=self.ideas,pady=(self.px(14),0))
        else:
            self.strip.pack(in_=self.dock,fill="x",pady=(0,self.px(6)))
            self.composer.pack(in_=self.dock,fill="x")
        self.strip.lift()
        self.composer.lift()
        if self.adapta_redactor:
            self.adapta_redactor.ajusta()
        self.place_welcome()

    def status_changed(self):
        if self.welcoming and (self.strip.winfo_manager()!="")!=(self.status.cget("text") not in ("","Listo")):
            self.dock_composer()

    def place_welcome(self,_=None):
        """Centra la columna de inicio; el símbolo ocupa el alto que sobra y desaparece si no cabe."""
        if not self.welcoming or self._colocando:
            return
        self._colocando=True
        try:
            # En Windows, actualizar la geometría puede volver a llamar aquí con el tamaño nuevo: se lee después.
            self.welcome.update_idletasks()
            self._coloca_inicio()
        finally:
            self._colocando=False

    def _coloca_inicio(self):
        px=self.px
        W,H=self.welcome.winfo_width(),self.welcome.winfo_height()
        if W<=1 or H<=1:
            return
        ancho=min(W-2*px(28),px(ANCHO_COLUMNA))
        R=self.recursos
        if "titular" in R:
            grande=R["titular"].width()<=ancho-px(16)
            imagen=R["titular" if grande else "titular_peq"]
            if str(self.headline.cget("image"))!=str(imagen):
                self.headline.configure(image=imagen)
        self.arrange_ideas(ancho)
        self.column.update_idletasks()
        alto=self.column.winfo_reqheight()
        alto_heroe=min(px(230),int((H-alto-px(28))*0.92))
        if alto_heroe<px(90) or not getattr(self,"_pintor",None):
            alto_heroe=0
        y=max(px(6),(H-alto-alto_heroe)//2-px(6))
        if alto_heroe:
            self.hero.place(x=0,y=y,width=W,height=alto_heroe)
            self.draw_hero(W,alto_heroe)
        else:
            self.hero.place_forget()
        self.column.place(x=(W-ancho)//2,y=y+alto_heroe,width=ancho)

    def arrange_ideas(self,ancho):
        """Cuatro ideas en una fila si caben; si no, en dos filas de dos."""
        hueco=self.px(12)
        necesario=sum(b.winfo_reqwidth() for b in self.idea_buttons)+hueco*4
        columnas=4 if necesario<=ancho else 2
        if columnas==self.idea_cols:
            return
        self.idea_cols=columnas
        for i,b in enumerate(self.idea_buttons):
            b.grid(row=i//columnas,column=i%columnas,sticky="ew",padx=hueco//2,pady=(0 if i<columnas else hueco,0))
        # Cada tarjeta conserva su ancho natural y el espacio sobrante se reparte por igual.
        for c in range(4):
            self.ideas.columnconfigure(c,weight=1 if c<columnas else 0)

    def draw_hero(self,W,H):
        if (W,H)==self.hero_size:
            return
        self.hero_size=(W,H)
        if self.hero_job:
            self.after_cancel(self.hero_job)
        # La primera vez se dibuja enseguida; al redimensionar, cuando la ventana se queda quieta.
        self.hero_job=self.after(10 if self.hero_photo is None else 70,self.render_hero)

    def render_hero(self):
        self.hero_job=None
        W,H=self.hero_size
        foto=heroe(self,W,H)
        if foto is None:
            return
        self.hero_photo=foto
        self.hero.delete("all")
        self.hero.create_image(W//2,H//2,image=foto)

    def center_log(self,_=None):
        """Mantiene la conversación y el redactor en una columna centrada en ventanas anchas."""
        px=self.px
        lado=max(px(28),(self.log.winfo_width()-px(ANCHO_COLUMNA))//2)
        if int(str(self.log.cget("padx")))!=lado:
            self.log.configure(padx=lado)
        barra=self.scroll.winfo_width() if self.scroll.winfo_ismapped() else 0
        self.dock.configure(padding=(max(px(16),lado-px(10)),px(4),max(px(16),lado-px(10)+barra),px(18)))

    def show_path(self):
        ancho=self.path.winfo_width() if self.path.winfo_width()>1 else self.px(ANCHO_LATERAL-56)
        ruta=str(self.root)
        texto=recorta_ruta(ruta,self.fuente_ruta,ancho-self.px(2))
        if str(self.path.cget("text"))!=texto:
            self.path.configure(text=texto)
        self.path_help.texto=ruta if texto!=ruta else ""

    # ---------------------------------------------------------------- historial de la barra lateral
    def fill_history(self,days):
        from datetime import date
        t=self.history
        cerrados={g for g in t.get_children() if not t.item(g,"open")}
        t.delete(*t.get_children())
        self.hovered=""
        hoy=date.today()
        imagen=self.recursos.get("conversacion","")
        # Espacio del texto: margen del elemento, sangría, indicador, icono y un pequeño respiro a la derecha.
        sangria=self.px(4+10+2+6)+(imagen.width() if imagen else 0)
        ancho=(t.winfo_width() if t.winfo_width()>1 else self.px(ANCHO_LATERAL-34))-sangria
        grupos={}
        for i,(titulo,dia) in enumerate(zip(self.titles,days)):
            try:
                n=(hoy-date.fromisoformat(dia)).days
            except ValueError:
                n=0
            g=0 if n<=0 else 1 if n==1 else 2 if n<7 else 3 if n<31 else 4
            if g not in grupos:
                grupos[g]=t.insert("","end",iid=f"g{g}",text=GRUPOS[g],tags=("grupo",),
                                   open=f"g{g}" not in cerrados or i==self.current)
            elif i==self.current:
                t.item(grupos[g],open=True)
            t.insert(grupos[g],"end",iid=f"r{i}",text=recorta(titulo,self.fuente_lateral,ancho),image=imagen,tags=("chat",))
        self.chevrons()
        actual=f"r{self.current}"
        t.selection_set(actual)
        t.focus(actual)
        t.see(actual)
        if not self.welcoming:
            self.set_title(self.titles[self.current])

    def pick(self,_=None):
        sel=self.history.selection()
        actual=f"r{self.current}"
        if not sel or sel[0]==actual:
            return
        if not sel[0].startswith("r") or self.busy:
            # Los grupos no se abren como conversación; el foco se queda donde está para seguir con el teclado.
            self.history.selection_set(actual)
            return
        self.current=int(sel[0][1:])
        self.load()

    def chevrons(self):
        """Flecha de cada grupo: hacia abajo si está abierto."""
        R=self.recursos
        if "grupo_abierto" not in R:
            return
        for g in self.history.get_children():
            self.history.item(g,image=R["grupo_abierto" if self.history.item(g,"open") else "grupo_cerrado"])

    def toggle_group(self,event):
        """Un clic en el nombre del grupo lo abre o lo cierra."""
        t=self.history
        item=t.identify_row(event.y)
        if item.startswith("g") and not t.identify_element(event.x,event.y).endswith("indicator"):
            t.item(item,open=not t.item(item,"open"))
            self.chevrons()

    def hover_history(self,event):
        t=self.history
        item=t.identify_row(event.y) if event is not None else ""
        if not item.startswith("r") or self.busy:
            item=""
        if item==self.hovered:
            return
        if self.hovered and t.exists(self.hovered):
            t.item(self.hovered,tags=("chat",))
        if item:
            t.item(item,tags=("chat","sobre"))
        self.hovered=item

    def post_ui(self,callback,*args):
        self.ui_queue.put((callback,args))

    def drain_ui(self):
        # Los hilos de trabajo nunca llaman a Tcl. Entre tandas, Windows puede pintar y restaurar la ventana.
        if self.activation and self.activation():
            if self.state() in ("iconic","withdrawn"):
                self.deiconify()
            self.lift()
            modal=self.grab_current()
            if modal is not None:
                modal.winfo_toplevel().lift()
                modal.focus_set()
        until=time.monotonic()+0.012
        while not self.closing.is_set() and time.monotonic()<until:
            try:
                callback,args=self.ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                callback(*args)
            except Exception as exc:
                self.report_callback_exception(type(exc),exc,exc.__traceback__)
        if not self.closing.is_set():
            self.ui_timer=self.after(35,self.drain_ui)

    def enter(self,event):
        self.start()
        return "break"

    def folder(self):
        choice=filedialog.askdirectory(initialdir=self.root,title="Autoriza la lectura y creación de archivos en este proyecto")
        if choice:
            root=Path(choice).resolve()
            if root==Path.home() or root==Path(root.anchor) or root==BASE or str(root).startswith("\\\\"):
                messagebox.showinfo("Proyecto","Elige una carpeta local específica.")
                return
            self.root=root
            (DATA/"proyecto.txt").write_text(str(root),encoding="utf8")
            self.refresh()

    def mode_info(self):
        cfg=self.agent.cfg
        mode=self.mode.current()
        text=[cfg["model"]+"  /  Codex con permiso",cfg["model"]+"  ·  Internet disponible",
              cfg["advanced"]+"  /  "+cfg["model"],cfg["model"]+"  ·  Sin conexión"][mode]
        self.info.configure(text=text)
        dot=self.recursos.get("punto_aviso" if mode==3 else "punto")
        if dot:
            self.info.configure(image=dot)
        if getattr(self,"adapta_cabecera",None):
            self.adapta_cabecera.ajusta()
        if mode==3:
            self.public.set(False)
        self.public_button.configure(state="disabled" if mode==3 or self.busy else "normal")

    def change_mode(self,event=None):
        self.forget_permissions()
        self.mode_info()

    def add_files(self):
        names=filedialog.askopenfilenames(title="Los archivos externos se copiarán a la carpeta del proyecto")
        t=Tools(self.root,True,self.agent.cfg,self.permit,self.agent.engine)
        for name in names:
            try:
                src=Path(name)
                if src.stat().st_size>40000000:
                    raise ValueError("Límite de 40 MB por archivo.")
                if src.is_relative_to(self.root):
                    dest=t.path(str(src.relative_to(self.root)))
                else:
                    dest=t.path(src.name)
                    if dest.exists():
                        dest=t.path(f"{src.stem}-{uuid.uuid4().hex[:5]}{src.suffix}")
                    with src.open("rb") as f, dest.open("xb") as out:
                        shutil.copyfileobj(f,out)
                self.input.insert("end",'"'+str(dest.relative_to(self.root))+'" ')
            except (OSError,ValueError) as exc:
                messagebox.showerror("Adjuntar",str(exc))
        self.public.set(False)
        self.input.focus_set()

    def copy_answer(self):
        if self.last:
            self.clipboard_clear()
            self.clipboard_append(self.last)

    def dictate(self):
        if not self.mic:
            try:
                import sounddevice as sd
                self.frames=[]
                self.mic=sd.InputStream(channels=1,dtype="float32",callback=lambda audio,*args:self.frames.append(audio.copy()))
                self.mic.start()
            except Exception as exc:
                if self.mic:
                    self.mic.close()
                    self.mic=None
                messagebox.showerror("Micrófono",str(exc))
                return
            self.lock(True)
            self.cancel.configure(state="disabled")
            self.status.configure(text="Grabando · vuelve a pulsar para terminar")
            self.record.configure(text="Terminar",state="normal")
            self.record_timer=self.after(90000,self.dictate)
            return
        self.after_cancel(self.record_timer)
        rate=self.mic.samplerate
        self.mic.close()
        self.mic=None
        self.record.configure(text="Dictar",state="disabled")
        self.status.configure(text="Transcribiendo en local…")
        def finish(text,error):
            self.frames=[]
            self.lock(False)
            self.input.insert("end",text)
            self.status.configure(text=error or "Revisa el texto antes de enviarlo.")
            self.input.focus_set()
        def work():
            try:
                import numpy as np
                frames=np.concatenate(self.frames).ravel()
                y=np.interp(np.arange(0,len(frames),rate/16000),np.arange(len(frames)),frames)
                self.post_ui(finish,transcribe(y.astype("float32")),"")
            except Exception as exc:
                self.post_ui(finish,"","No se pudo transcribir · "+str(exc))
        threading.Thread(target=work,daemon=True).start()

    def refresh(self,new=False):
        self.refresh_titles(new=new)
        self.load()

    def refresh_titles(self,selected=None,new=False):
        prefix=str(self.root).lower()+"|"
        self.show_path()
        rows=self.agent.db.execute("""
            SELECT t.room,t.day,first.value FROM (
                SELECT room,MAX(date) AS day,MIN(id) AS first_id,MAX(id) AS last_id
                FROM events WHERE kind='user' AND instr(room,?)=1 GROUP BY room
            ) AS t JOIN events AS first ON first.id=t.first_id ORDER BY t.last_id DESC
        """,(prefix,))
        self.rooms=[]
        self.titles=[]
        days=[]
        for room,day,first in rows:
            self.titles.append(" ".join(json.loads(first).split())[:160])
            days.append(day[:10])
            self.rooms.append(room)
        if new or not self.titles or selected and selected not in self.rooms:
            self.rooms.insert(0,selected or prefix+uuid.uuid4().hex)
            self.titles.insert(0,"Nueva conversación")
            days.insert(0,time.strftime("%Y-%m-%d"))
        self.current=self.rooms.index(selected) if selected else 0
        self.fill_history(days)

    def load(self):
        self.forget_permissions()
        self.room=self.rooms[self.current]
        self.log.configure(state="normal")
        self.log.delete("1.0","end")
        for tag in self.log.tag_names():
            if tag.startswith("link-"):
                self.log.tag_delete(tag)
        self.chat.limpiar()
        self.formato.limpiar()
        self.log.configure(state="disabled")
        self.last=""
        self.public.set(False)
        prior=self.agent.historial_visual(self.room)
        # Sin conversación: pantalla de inicio. Con conversación: historial y redactor abajo.
        self.show_welcome(not prior)
        figuras=[]
        ultimo_tipo=""
        for k,v in prior:
            if k=="figura":
                figuras.append(v)
                continue
            if k=="user":
                self.mostrar_figuras(figuras)
                figuras.clear()
            self.line(k,v)
            ultimo_tipo=k
        self.mostrar_figuras(figuras)
        if prior:
            prev=self.agent.db.execute("SELECT value FROM events WHERE room=? AND kind='mode' ORDER BY id DESC LIMIT 1",(self.room,)).fetchone()
            if prev:
                self.mode.set(json.loads(prev[0]))
            if ultimo_tipo!="assistant":
                self.line("notice","El turno anterior quedó abierto. Escribe «continúa» para revisar el estado del proyecto.")
        self.mode_info()

    def abrir_archivo_chat(self,nombre):
        try:
            ruta=Tools(self.root,True,self.agent.cfg,self.permit,self.agent.engine).path(nombre)
            if not ruta.is_file():
                raise FileNotFoundError(nombre)
            os.startfile(ruta)
        except (OSError,ValueError):
            messagebox.showinfo("Archivo del proyecto","No se ha podido abrir "+nombre,parent=self)

    def cargar_figura(self,nombre):
        from PIL import Image, ImageOps
        try:
            nombre=imagen_relativa(nombre)
            if not nombre:
                return None
            path=Tools(self.root,True,self.agent.cfg,self.permit,self.agent.engine).path(nombre)
            if path.stat().st_size>32*1024*1024:
                return None
            with Image.open(path) as im:
                if im.width*im.height>32_000_000:
                    return None
                im.thumbnail((1200,800),Image.Resampling.LANCZOS)
                return ImageOps.exif_transpose(im).convert("RGBA")
        except (ValueError,OSError,Image.DecompressionBombError):
            return None

    def mostrar_figuras(self,nombres):
        if not nombres:
            return
        self.log.configure(state="normal")
        try:
            for nombre in list(dict.fromkeys(nombres))[-3:]:
                ruta=imagen_relativa(nombre)
                if ruta and ruta.casefold() not in self.formato.figuras:
                    self.formato.figura(ruta)
        finally:
            self.log.configure(state="disabled")
        self.log.see("end")

    def load_previews(self):
        self.mostrar_figuras([nombre for _,nombre in self.agent.figuras_guardadas(self.room)])

    def line(self,kind,value):
        self.log.configure(state="normal")
        if kind=="assistant":
            self.last=value
            self.chat.titulo_asistente()
            try:
                self.formato.escribir(value)
                self.log.insert("end","\n")
            finally:
                self.log.configure(state="disabled")
            self.log.see("end")
            return
        elif kind=="user":
            self.formato.figuras.clear()
            self.log.insert("end","Tú\n","title_user")
        elif kind=="notice":
            self.chat.vineta()
        pattern=r"(https://[^\s<>\]\)]+|\*\*[^*\n]+\*\*|\x60{3}[\s\S]*?\x60{3}|\x60[^\x60\n]+\x60)"
        parts=[]
        for part in re.split(pattern,value):
            if not part:
                continue
            if part.startswith("https://"):
                url=part.rstrip(".,")
                tag="link-"+uuid.uuid4().hex
                self.log.tag_configure(tag,foreground=C["enlace"],underline=True)
                self.log.tag_bind(tag,"<Button-1>",lambda e,u=url:self.open_link(u))
                self.log.tag_bind(tag,"<Enter>",lambda e:self.log.configure(cursor="hand2"))
                self.log.tag_bind(tag,"<Leave>",lambda e:self.log.configure(cursor="xterm"))
                parts.append((part,(kind,tag)))
            elif part.startswith("**") and part.endswith("**"):
                parts.append((part[2:-2],(kind,"bold")))
            elif part.startswith(chr(96)) and part.endswith(chr(96)):
                parts.append((part.strip(chr(96)),(kind,"code")))
            else:
                parts.append((part,(kind,)))
        if kind=="user" and self.chat.burbujas:
            self.chat.burbuja(parts)
            self.log.insert("end","\n")
        else:
            for text,tags in parts:
                self.log.insert("end",text,tags)
            self.log.insert("end","\n\n")
        self.log.configure(state="disabled")
        self.log.see("end")

    def use_idea(self,text):
        self.input.delete("1.0","end")
        self.input.insert("1.0",text)
        self.input.mark_set("insert","end-1c")
        self.input.focus_set()

    def open_link(self,url):
        if self.mode.current()==3:
            messagebox.showinfo("Sin conexión","Selecciona un modo conectado para abrir enlaces.")
        elif messagebox.askyesno("Abrir en tu navegador",url):
            webbrowser.open(url)

    def permit(self,text):
        if self.agent.stop.is_set() or self.closing.is_set():
            return False
        decision=Future()
        if threading.get_ident()==self.ui_thread:
            changed=tk.BooleanVar(master=self)
            decision.add_done_callback(lambda _:changed.set(True))
            self.request_permission(text,decision)
            if not decision.done():
                self.wait_variable(changed)
            return decision.result()
        self.post_ui(self.request_permission,text,decision)
        while not (self.agent.stop.is_set() or self.closing.is_set()):
            try:
                return decision.result(timeout=0.25)
            except TimeoutError:
                continue
        return False

    def request_permission(self,text,decision):
        if self.agent.stop.is_set() or self.closing.is_set():
            decision.set_result(False)
            return
        if getattr(text,"scope",None) in self.remembered:
            decision.set_result(True)
            return
        self.permissions.append((text,decision))
        if len(self.permissions)==1:
            try:
                self.display_permission()
            except Exception:
                self.cancel_permissions()
                raise

    def arrange_permission_buttons(self,event=None):
        if not self.permissions or not getattr(self.permissions[0][0],"scope",None):
            self.allow_next.grid_remove()
            return
        gap=self.px(8)
        required=sum(b.winfo_reqwidth() for b in (self.reject,self.allow_next,self.allow))+2*gap
        if self.allow_next.master.winfo_width()>=required:
            self.allow_next.grid(row=0,column=2,columnspan=1,sticky="e",padx=(gap,gap),pady=0)
        else:
            self.allow_next.grid(row=1,column=0,columnspan=4,sticky="e",padx=0,pady=(gap,0))

    def display_permission(self):
        text,decision=self.permissions[0]
        self.permission_text.configure(state="normal")
        self.permission_text.delete("1.0","end")
        if getattr(text,"scope",None):
            self.permission_text.insert("end","«Autorizar las siguientes» permitirá "+text.description+
                                        " en este chat hasta que pulses «Volver a preguntar».\n\n")
            self.allow_next.configure(command=lambda:self.resolve_permission(decision,True,remember=True))
        self.arrange_permission_buttons()
        self.permission_text.insert("end",text)
        self.permission_text.configure(state="disabled")
        self.permission_text.yview_moveto(0)
        self.reject.configure(command=lambda:self.resolve_permission(decision,False))
        self.allow.configure(command=lambda:self.resolve_permission(decision,True))
        # Cubre la conversación (o la pantalla de inicio) y deja el redactor a la vista.
        target=self.body if self.welcoming else self.panel
        self.permission_panel.place(in_=target,x=0,y=0,relwidth=1,relheight=1)
        self.permission_panel.lift()
        self.progress.stop()
        self.status.configure(text="Esperando tu autorización")

    def resolve_permission(self,decision,allowed,remember=False):
        if not self.permissions or self.permissions[0][1] is not decision:
            return
        text,_=self.permissions.popleft()
        allowed=allowed and not self.agent.stop.is_set() and not self.closing.is_set()
        scope=getattr(text,"scope",None)
        if allowed and remember and scope:
            self.remembered.add(scope)
            self.revoke.pack(fill="x",pady=(self.px(4),0))
        decision.set_result(allowed)
        while self.permissions and getattr(self.permissions[0][0],"scope",None) in self.remembered:
            _,following=self.permissions.popleft()
            following.set_result(True)
        if self.permissions:
            try:
                self.display_permission()
            except Exception:
                self.cancel_permissions()
                raise
        else:
            self.hide_permission()
            self.status.configure(text="Continuando…" if self.busy else "Listo")
            if self.busy and not self.agent.stop.is_set():
                self.progress.start(35)

    def cancel_permissions(self):
        while self.permissions:
            _,decision=self.permissions.popleft()
            decision.set_result(False)
        self.hide_permission()

    def forget_permissions(self):
        self.remembered.clear()
        self.revoke.pack_forget()

    def hide_permission(self):
        self.permission_panel.place_forget()
        self.permission_text.configure(state="normal")
        self.permission_text.delete("1.0","end")
        self.permission_text.configure(state="disabled")

    def lock(self,on):
        self.busy=on
        for c in (self.mode,self.profile):
            c.configure(state="disabled" if on else "readonly")
        self.history.configure(selectmode="none" if on else "browse")
        self.history.state(["disabled"] if on else ["!disabled"])
        self.hover_history(None)
        for c in (self.send,self.project,self.new,self.public_button,self.attach,self.record,self.options):
            c.configure(state="disabled" if on else "normal")
        self.cancel.configure(state="normal" if on else "disabled")
        if on:
            self.cancel.pack(side="right",before=self.public_button,padx=(self.px(10),0))
        else:
            self.cancel.pack_forget()
        if self.adapta_redactor:
            self.adapta_redactor.ajusta()
        self.mode_info()
        if on:
            self.progress.pack(side="left",before=self.status,padx=(0,8))
            self.progress.start(35)
        else:
            self.progress.stop()
            self.progress.pack_forget()

    def start(self):
        q=self.input.get("1.0","end").strip()
        if self.busy or not q: return
        if not self.agent.recent(self.room,1):
            self.log.configure(state="normal")
            self.log.delete("1.0","end")
            self.log.configure(state="disabled")
        if len(q)>6000:
            messagebox.showinfo("Texto largo","Guarda el texto en un archivo del proyecto e indica su nombre.")
            return
        if self.welcoming:
            self.show_welcome(False)
        self.line("user",q)
        self.log.mark_set("avance_actual","end-1c")
        self.log.mark_gravity("avance_actual","left")
        self.input.delete("1.0","end")
        self.lock(True)
        self.agent.stop.clear()
        args=(self.root,self.room,self.mode.get(),self.profile.get(),q)
        public=self.public.get()
        def show(value):
            self.post_ui(self.show_progress,value)
        def work():
            answer=""
            error=""
            try:
                answer=self.agent.task(*args,show,self.permit,public)
            except Exception as e:
                error="Se interrumpió el turno. "+str(e)
                self.agent.log("notice",error)
            finally:
                self.post_ui(self.finish,answer,error)
        threading.Thread(target=work,daemon=True).start()

    def show_progress(self,value):
        self.status.configure(text=value.partition("\n")[0][:110])
        if not value.startswith("Ollama"):
            self.line("notice",value)

    def finish(self,answer,error):
        self.lock(False)
        self.public.set(False)
        self.refresh_titles(self.room)
        # Sustituye solo los avisos transitorios de este turno. Conserva el historial ya dibujado.
        self.log.configure(state="normal")
        self.log.delete("avance_actual","end-1c")
        self.log.mark_unset("avance_actual")
        self.log.configure(state="disabled")
        records=self.agent.db.execute("""SELECT value FROM events WHERE room=? AND kind='notice' AND id>(
            SELECT COALESCE(MAX(id),0) FROM events WHERE room=? AND kind='user') ORDER BY id""",(self.room,self.room))
        for (notice,) in records:
            self.line("notice",json.loads(notice))
        if answer:
            self.line("assistant",answer)
        self.load_previews()
        self.status.configure(text="Turno interrumpido" if error else "Listo")
        self.input.focus_set()

    def halt(self):
        self.agent.stop.set()
        self.forget_permissions()
        self.cancel_permissions()
        self.status.configure(text="Deteniendo al terminar el paso actual…")

    def speak(self):
        if self.last:
            command=(SCRIPTS/"voz.ps1").read_text(encoding="utf8")
            subprocess.Popen(["powershell.exe","-NoProfile","-Command",command],
                             creationflags=HIDE,env={**os.environ,"LECTURA":self.last[:8000]})

    def close(self):
        if self.mic:
            self.mic.close()
            self.after_cancel(self.record_timer)
            self.mic=None
            self.busy=False
        if self.busy:
            self.halt()
            return
        self.closing.set()
        self.cancel_permissions()
        self.after_cancel(self.ui_timer)
        if self.hero_job:
            self.after_cancel(self.hero_job)
        self.agent.engine.close()
        self.agent.db.close()
        self.destroy()


if __name__=="__main__":
    try:
        with instancia_principal() as activation:
            if activation is not None:
                Chat(activation).mainloop()
    except Exception as exc:
        messagebox.showerror(f"{TITULO} · Inicio",str(exc))
