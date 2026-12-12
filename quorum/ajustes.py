from quorum.marca import NOMBRE
"""Edición central de modelos y herramientas. Las claves se referencian por nombre."""
import copy
import json
import os
import re
import shutil
import tkinter as tk
import uuid
from pathlib import Path
from tkinter import ttk, messagebox
from urllib.parse import urlsplit
from quorum.herramientas import BASE,DATA
from quorum.tema import C, barra_oscura

def installed_ollama_models():
    root=Path(os.environ.get("OLLAMA_MODELS") or (Path.home()/".ollama"/"models"))/"manifests"
    if not root.is_dir():
        return []
    names=[]
    for manifest in sorted(root.rglob("*")):
        if manifest.is_file():
            rel=manifest.relative_to(root).parts
            if len(rel)>=2:
                names.append(f"{rel[-2]}:{rel[-1]}")
    return list(dict.fromkeys(names))

def store_settings(config):
    DATA.mkdir(parents=True,exist_ok=True)
    current=BASE/"config.json"
    temp=DATA/("config-"+uuid.uuid4().hex+".tmp")
    temp.write_text(json.dumps(config,indent=2,ensure_ascii=False),encoding="utf8")
    if current.is_file():
        shutil.copyfile(current,temp.with_suffix(".json"))
    temp.replace(current)

def server_config(transport,target,arguments,names,variable,local):
    result=dict(allow=[x for x in re.split(r"[\s,]+",names.strip()) if x],local_ok=local)
    if variable and not re.fullmatch(r"[A-Za-z_]\w*",variable):
        raise ValueError("Indica el nombre de la variable de entorno.")
    if transport=="HTTPS":
        u=urlsplit(target)
        if u.scheme!="https" or not u.hostname or u.username is not None or u.query or u.fragment:
            raise ValueError("Indica una URL HTTPS pública sin claves ni parámetros.")
        result["url"]=target
        if variable:
            result["bearer_env"]=variable
    else:
        argv=json.loads(arguments or "[]")
        if not target or not isinstance(argv,list) or not all(isinstance(v,str) for v in argv):
            raise ValueError("Indica un ejecutable y una lista JSON de argumentos de texto.")
        result.update(command=target,args=argv)
        if variable:
            result["pass_env"]=[variable]
    return result

def open_settings(app):
    cfg=copy.deepcopy(app.agent.cfg)
    w=tk.Toplevel(app)
    w.title(f"Configuración de {NOMBRE}")
    w.configure(bg=C["fondo"])
    w.transient(app)
    w.grab_set()
    tabs=ttk.Notebook(w)
    tabs.pack(padx=18,pady=15,fill="both",expand=True)
    models,servers=(ttk.Frame(tabs,padding=18) for _ in range(2))
    tabs.add(models,text=" Modelos ")
    tabs.add(servers,text=" Servidores MCP ")
    def field(frame,row,label,value="",values=None,readonly=True):
        ttk.Label(frame,text=label).grid(column=0,row=row,sticky="w",padx=(0,15),pady=5)
        var=tk.StringVar(value=value)
        options=dict(width=46,textvariable=var)
        if values is None:
            widget=ttk.Entry(frame,**options)
        else:
            widget=ttk.Combobox(frame,values=values,state="readonly" if readonly else "normal",**options)
        widget.grid(column=1,row=row,sticky="ew")
        frame.columnconfigure(1,weight=1)
        return var
    ollama_tags=installed_ollama_models()
    fields={}
    for i,(key,label) in enumerate([("model","Local"),("reserve","Respaldo"),("vision","Visión"),
                                     ("advanced","Codex"),("context","Contexto local"),("steps","Pasos por turno")]):
        choices=(["",*ollama_tags] if key=="reserve" else ollama_tags) if key in ("model","reserve","vision") and ollama_tags else None
        fields[key]=field(models,i,label,str(cfg.get(key,"")),choices,readonly=False)
    ttk.Label(models,text="Usa etiquetas de modelos ya descargados en Ollama.",style="Caption.TLabel").grid(row=6,columnspan=2,pady=12,sticky="w")
    saved=cfg["mcp"]
    choice=ttk.Combobox(servers,state="readonly")
    choice.grid(row=0,columnspan=2,sticky="ew",pady=(0,10))
    name=field(servers,1,"Nombre")
    transport=field(servers,2,"Transporte","HTTPS",["HTTPS","STDIO"])
    target=field(servers,3,"URL o ejecutable")
    args=field(servers,4,"Argumentos STDIO (JSON)")
    allowed=field(servers,5,"Herramientas, con comas")
    env=field(servers,6,"Variable de acceso opcional")
    local=tk.BooleanVar(value=False)
    ttk.Checkbutton(servers,text="Permitir en Local conectado · herramientas sin inferencia externa",variable=local).grid(row=7,columnspan=2,sticky="w",pady=6)
    ttk.Label(servers,text="Deja las herramientas vacías para permitir solo el listado. Usa variables para las claves.\nEl MCP de investigación está integrado.",style="Caption.TLabel").grid(row=8,columnspan=2,sticky="w",pady=4)
    def load(event=None):
        key=choice.get() if choice.current()>0 else ""
        conf=saved.get(key,{})
        name.set(key)
        transport.set("STDIO" if "command" in conf else "HTTPS")
        target.set(conf.get("url",conf.get("command","")))
        args.set(json.dumps(conf.get("args",[])))
        allowed.set(", ".join(conf.get("allow",[])))
        env.set(conf.get("bearer_env",",".join(conf.get("pass_env",[]))))
        local.set(bool(conf.get("local_ok")))
    choice.bind("<<ComboboxSelected>>",load)
    def reset():
        choice["values"]=["Añadir servidor…"]+[k for k in saved if k!="investigacion"]
        choice.current(0)
        load()
    def remove():
        if choice.current()>0 and messagebox.askyesno("Quitar MCP","¿Quitar "+choice.get()+" de la configuración?",parent=w):
            del saved[choice.get()]
            reset()
    reset()
    ttk.Button(servers,text="Quitar servidor",command=remove).grid(row=9,column=0,sticky="w",pady=5)
    def save():
        try:
            for key,var in fields.items():
                val=var.get().strip()
                if key in ("context","steps"):
                    cfg[key]=int(val)
                elif re.fullmatch(r"[A-Za-z0-9_./:-]+",val) or (not val and key=="reserve"):
                    cfg[key]=val
                else:
                    raise ValueError("Revisa el nombre del modelo.")
            if not (8192<=cfg["context"]<=65536 and 1<=cfg["steps"]<=480):
                raise ValueError("El contexto debe estar entre 8192 y 65536 y los pasos entre 1 y 480.")
            key=name.get().strip()
            if key or target.get():
                if not re.fullmatch(r"[a-zA-Z][\w-]{0,35}",key) or key=="investigacion":
                    raise ValueError("Elige un nombre de servidor válido.")
                if key in saved and key!=choice.get():
                    raise ValueError("Ya existe. Selecciónalo para editarlo.")
                server=server_config(transport.get(),target.get().strip(),args.get(),allowed.get(),env.get().strip(),local.get())
                if choice.current()>0 and choice.get()!=key:
                    del saved[choice.get()]
                saved[key]=server
            previous_context=app.agent.cfg.get("context")
            store_settings(cfg)
            app.agent.cfg=cfg
            app.agent.engine.model=cfg["model"]
            app.agent.engine.context=cfg["context"]
            if previous_context!=cfg["context"]:
                app.agent.engine.close()
            app.mode_info()
            w.destroy()
        except Exception as exc:
            messagebox.showerror("Configuración",str(exc),parent=w)
    ttk.Button(w,text="Guardar y aplicar",style="Dialog.Main.TButton",command=save).pack(side="right",padx=18,pady=(0,16))
    ttk.Button(w,text="Cancelar",command=w.destroy).pack(side="right",pady=(0,16))
    barra_oscura(w)
