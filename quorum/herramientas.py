import base64
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from quorum.rutas import SCRIPTS
from quorum.motor import BASE,HIDE
from quorum import documentos
from quorum import explorador
from quorum import red

DATA=BASE/"datos"
PYTHON=str(Path(sys.executable).with_name("python.exe"))
VERSION=re.compile(r"(?<![\w.])v?\d+\.\d+\.\d+(?![\d])",re.I)
DATES=re.compile(r"\b(?:19|20)\d\d-\d{2}-\d{2}\b")
SENSITIVE=re.compile(r"(?i)(^\.|secret|token|credential|password|private|auth\.json|^id_(rsa|ed25519|ecdsa|dsa)|\.(pem|key|pfx|p12|kdbx)$|cookies|^AppData$|^__pycache__$)")
WRITE_EXT=set(".txt .md .json .pdf .xlsx .pptx .docx .csv .sqlite .py .js .ts .tsx .jsx .html .css .cpp .c .h .java .r .rs .sql .lua .jbeam .xml .yml .yaml .toml .ipynb .go .tex".split())


def spec(name,description,required="",**params):
    properties={}
    for key,t in params.items():
        properties[key]={"type":t} if isinstance(t,str) else t
    return dict(type="function",function=dict(name=name,description=description,parameters=dict(
        type="object",properties=properties,required=required.split())))


def selected(obj):
    return json.dumps(obj,ensure_ascii=False,default=str)


def mcp_python():
    return PYTHON


def mcp(config,tool,args,timeout=105):
    result=sp.run([mcp_python(),"-X","utf8","-m","quorum.puente"],cwd=BASE,creationflags=HIDE,
                  input=selected([config,tool,args]).encode(),capture_output=True,timeout=timeout)
    if result.returncode:
        if config.get("bearer_env"):
            raise RuntimeError("Revisa el acceso al servidor y la variable "+config["bearer_env"])
        details=result.stderr.decode(errors="replace")
        errors=[line.strip() for line in details.splitlines() if "Error:" in line]
        raise RuntimeError("MCP: "+(errors[-1][:320] if errors else "falló la comunicación"))
    return json.loads(result.stdout)


class Browser:
    def __init__(self,test=False):
        pw=BASE/"node_modules/playwright"
        self.p=sp.Popen([shutil.which("node"),str(SCRIPTS/"browser.cjs"),str(pw),"test" if test else "live"],
                        cwd=BASE,creationflags=HIDE,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL)
        self.lines=queue.Queue()
        def pump():
            for line in self.p.stdout:
                self.lines.put(line)
            self.lines.put(b"")
        threading.Thread(target=pump,daemon=True).start()

    def call(self,args):
        self.p.stdin.write((selected(args)+"\n").encode())
        self.p.stdin.flush()
        try:
            raw=self.lines.get(timeout=55)
        except queue.Empty:
            self.close()
            raise TimeoutError("El navegador agotó el tiempo de arranque")
        if not raw:
            raise RuntimeError("Revisa Playwright y la instalación de Edge o Chrome.")
        reply=json.loads(raw)
        if "error" in reply:
            raise ValueError(reply["error"])
        return reply["result"]

    def close(self):
        self.p.stdin.close()
        try:
            self.p.wait(timeout=5)
        except sp.TimeoutExpired:
            self.p.terminate()


class OperationDeclined(PermissionError):
    """El usuario rechazó una operación durante este turno."""


class PermissionRequest(str):
    """El texto se puede mostrar con cualquier cliente. Solo la aplicación asigna el alcance."""
    def __new__(cls, text, scope, description):
        request = super().__new__(cls, text)
        request.scope = scope
        request.description = description
        return request


class Tools:
    def __init__(self,root,offline,cfg,approve,engine):
        self.root=Path(root).resolve()
        self.approval_seconds=0
        self.offline,self.cfg,self.approve,self.engine=offline,cfg,approve,engine
        self.browser=None
        self.auth=False
        self.private=False
        self.memo=""
        self.pages={}
        self.sources={}
        self.versions=set()
        self.seen={}
        self.written=set()
        self.edited_existing=set()
        self.original_python={}
        self.verified_scripts=set()
        self.locations=explorador.locations()
        self.stop=lambda:False
        self.next_read=None
        s="string"
        self.last_tested=False
        self.specs=[
            spec("locate","Find names recursively using fragments or *.pdf. kind may be file, folder or an extension. Scope defaults to proyecto; also Escritorio, Descargas, Documentos. Use returned path in files.","query",query=s,scope=s,kind=s,offset="integer"),
            spec("files","Read a file or list a folder. Use find for matching lines in code or to locate PDF pages. Follow the next cursor until Fin. Never restart a completed read without a change.","path",path=s,page="integer",end_page="integer",offset="integer",find=s),
            spec("save","Create file. text for code/Word/PDF/PPT (# headings, --- between slides). Excel/CSV/SQLite require rows (array of arrays including header) OR text in CSV format. Use old and text for unique replacement.","path",path=s,text=s,title=s,old=s,rows={"type":"array","items":{"type":"array","items":{}}},chart="boolean"),
            spec("checkpoint","Replace project notes. Save plan, sources, completed and next steps.","notes",notes=s),
            spec("table","Call the built-in investigacion.tabla MCP tool over stdio. Supply CSV text including header and newlines. Returns JSON rows.","csv",csv=s),
            spec("media","Describe image or PDF page using Ollama vision model (with OCR fallback). Transcribe audio with local Whisper.","path",path=s,question=s),
            spec("draw","Generate a local 512 px PNG image using Ollama prompt refinement, SD-Turbo rendering, and Ollama vision verification.","path prompt",path=s,prompt=s),
            spec("calculate","Verify arithmetic, schedules, logical cases or alternatives by executing short Python locally. Print the result. No project files or network.","code",code=s),
            spec("test_python","Run path in isolated Python. With code, run these temporary assertions instead: import the module at path by name, then assert its behavior. No test file is saved. Files are under /project. No Tkinter. Use include for dependencies, stdin for input, plt.show() and figure for charts.","path",path=s,code=s,include={"type":"array","items":{"type":"string"}},figure=s,stdin=s),
            spec("mcp","List tools of a server by omitting tool. investigacion: tabla(csv), buscar(query,kind=web/news/papers), leer(url,offset). Servers: "+("investigacion.tabla only" if offline else ", ".join(cfg["mcp"])),"server",server=s,tool=s,args="object")]
        if not offline:
            self.specs.extend([
                spec("web","Read HTTPS page. find jumps to literal words. Download PDF, CSV, TXT, JSON with path, then read with files.","url",url=s,path=s,offset="integer",find=s),
                spec("search","MCP public search, kind web, news or papers. Returns titles and URLs. Open relevant sources with web.","query",query=s,kind=s),
                spec("sources","List sources actually opened, dates and extracts. Set path to export them automatically as an Excel or CSV bibliography.","",path=s),
                spec("browse","Playwright actions go(url), read, click(target exact text), fill(target label,value), shot(path.png), download(target,path), login(url), close.","action",action=s,url=s,target=s,value=s,path=s,offset="integer"),
                spec("run","Execute python, git, node or gh after user approval in project. argv includes executable.","argv",argv={"type":"array","items":{"type":"string"}})])

    def require(self,reason,scope=None,description=""):
        request = PermissionRequest(reason,scope,description) if scope else reason
        start=time.monotonic()
        try:
            allowed=self.approve(request)
        finally:
            self.approval_seconds+=time.monotonic()-start
        if not allowed:
            raise OperationDeclined("Operación rechazada por el usuario.")

    def require_url(self,reason,address):
        parsed=urlsplit(address)
        if parsed.scheme=="https" and parsed.hostname and not parsed.username and not parsed.password:
            origin=parsed.netloc.lower()
            self.require(reason,("web",origin),"abrir páginas públicas de "+origin)
        else:
            self.require(reason)

    def path(self,name):
        if isinstance(name,str) and name.startswith("@"):
            raise PermissionError("Esa ubicación es de lectura. Guarda el resultado con una ruta del proyecto.")
        return explorador.checked_path(self.root,name,BASE,SENSITIVE)

    def scope(self,label):
        if explorador.fold(label) in ("proyecto","project",".",""):
            return self.root,""
        name=next((k for k in self.locations if explorador.fold(k)==explorador.fold(label.lstrip("@"))),None)
        if not name:
            raise ValueError("Ubicaciones disponibles: proyecto, "+", ".join(self.locations))
        root=self.locations[name]
        if root!=self.root:
            self.require("Buscar o leer archivos en "+str(root)+". Los cambios se guardan en el proyecto seleccionado.",
                         ("lectura",str(root)),"leer archivos de "+str(root))
        self.private=True
        return root,"@"+name+"/"

    def locate(self,query,scope="proyecto",kind="all",offset=0):
        root,prefix=self.scope(scope)
        self.private=True
        found,limited=explorador.matches(root,query,kind,BASE,SENSITIVE,self.stop)
        start=max(0,int(offset))
        rows=[prefix+r for _,_,r in found[start:start+30]]
        header=f"{len(found)} coincidencias en {root.name}"
        if limited:
            header+=". Se alcanzó el límite de exploración. Selecciona una subcarpeta para ampliar."
        if start+len(rows)<len(found):
            header+=f". Siguiente offset {start+len(rows)}"
        return header+"\n"+"\n".join(rows)

    def read_path(self,name):
        root,prefix=self.root,""
        relative=name
        if name.startswith("@"):
            label,_,relative=name.replace("\\","/").partition("/")
            root,prefix=self.scope(label)
        elif Path(name).is_absolute() and not Path(name).is_relative_to(root):
            for label,known in self.locations.items():
                if Path(name).is_relative_to(known):
                    root,prefix=self.scope(label)
                    relative=str(Path(name).relative_to(root))
                    break
        path=explorador.checked_path(root,relative,BASE,SENSITIVE)
        if path.exists():
            return path,prefix+path.relative_to(root).as_posix()
        matches,limited=explorador.matches(root,Path(relative).name,"all",BASE,SENSITIVE,self.stop)
        exact=[r for _,_,r in matches if Path(r).name.casefold()==Path(relative).name.casefold()]
        if len(exact)==1 and not limited:
            return explorador.checked_path(root,exact[0],BASE,SENSITIVE),prefix+exact[0]
        options=", ".join(prefix+r for _,_,r in matches[:8])
        raise FileNotFoundError("No se encontró esa ruta. "+("Coincidencias: "+options if options else
                                "Usa locate con un fragmento o cambia scope a Descargas, Documentos o Escritorio."))

    def close(self):
        if self.browser:
            self.browser.close()
            self.browser=None
        self.auth=False

    def remember_source(self,url,body):
        self.versions.update(n.lstrip("vV") for n in VERSION.findall(body))
        lines=[s for s in body.splitlines() if s and not s.startswith(("Consulta ","https://","[]"))]
        dates=[s for s in lines if DATES.search(s) and len(s)<120]
        versions=[s for s in lines if VERSION.search(s) and len(s)<160]
        annotated=sorted(dates,key=lambda s:not bool(VERSION.search(s)))[:2]+versions[:2]
        old=self.sources.get(url,"").split(" · ") if url in self.sources else []
        evidence=(old[:1] or lines[:1])+list(dict.fromkeys(annotated))+old[1:]
        self.sources[url]=" · ".join(dict.fromkeys(evidence))[:320]

    def unsupported_versions(self,value):
        if not self.sources:
            return set()
        claims={n.lstrip("vV") for n in VERSION.findall(value)}
        return claims-self.versions

    def files(self,path,page=1,offset=0,find="",end_page=None):
        p,resolved=self.read_path(path)
        self.next_read=None
        page=max(1,int(page))
        offset=max(0,int(offset))
        end_page=int(end_page) if end_page is not None else None
        if end_page is not None and end_page<page:
            raise ValueError("La página final precede a la inicial.")
        if p not in self.written:
            self.private=True
        if p.is_file() and p.suffix.lower()==".pdf" and find:
            content,next_page=explorador.pdf_search(p,find,page,end_page,self.stop)
            if next_page:
                self.next_read=dict(path=resolved,find=find,page=next_page)
        elif p.is_dir() and find:
            hits=[]
            examined=0
            for folder,dirs,names in os.walk(p):
                dirs[:]=[d for d in dirs if not SENSITIVE.search(d) and d.casefold() not in explorador.OMIT and
                         (Path(folder)/d)!=BASE and (Path(folder)/d).resolve()==Path(folder)/d]
                if self.stop():
                    raise InterruptedError("Búsqueda detenida.")
                for name in names:
                    candidate=Path(folder)/name
                    try:
                        target=explorador.checked_path(p,str(candidate.relative_to(p)),BASE,SENSITIVE)
                        relative=(resolved.rstrip("/")+"/"+candidate.relative_to(p).as_posix()).removeprefix("./")
                        if target.suffix.lower() not in WRITE_EXT or target.stat().st_size>800000:
                            continue
                        examined+=1
                        for i,line in enumerate(target.read_text(encoding="utf8").splitlines(),1):
                            if find.casefold() in line.casefold():
                                hits.append(f"{relative}:{i} {line[:155]}")
                                if len(hits)>=80: break
                    except (OSError,UnicodeError):
                        continue
                    if len(hits)>=80 or examined>=3000: break
                if len(hits)>=80 or examined>=3000: break
            content=f"{examined} archivos examinados (límite 3000)\n"+"\n".join(hits)
        elif p.is_dir():
            content="\n".join(sorted(f.name+("/" if f.is_dir() else "") for f in p.iterdir()
                                     if not SENSITIVE.search(f.name) and f.name.casefold() not in explorador.OMIT
                                     and not f.is_symlink() and not f.is_junction()))
        else:
            self.seen[p]=hashlib.sha256(p.read_bytes()).digest()
            content=self._read_document(p,page)
            if find and p.suffix.lower() in WRITE_EXT - {".xlsx",".docx",".pptx",".db",".sqlite"}:
                needle=find.casefold()
                matches=[f"{i}: {line}" for i,line in enumerate(content.splitlines(),1) if needle in line.casefold()]
                content="\n".join(matches) or "Sin coincidencias."
            info=re.match(r"(?:Página|Diapositiva) (\d+) de (\d+)",content)
            if info:
                last=int(info.group(2))
                end=min(end_page or page,last,page+11)
                for n in range(page+1,end+1):
                    if self.stop():
                        raise InterruptedError("Lectura detenida.")
                    content+="\n\n"+self._read_document(p,n)
                if end<last:
                    self.next_read=dict(path=resolved,page=end+1)
        length=len(content)
        if offset+3400<length:
            self.next_read=dict(path=resolved,page=page,offset=offset+3400)
            if end_page: self.next_read["end_page"]=end_page
            if find: self.next_read["find"]=find
        content=content[offset:offset+3400]
        self.versions.update(n.lstrip("vV") for n in VERSION.findall(content))
        more=" · Siguiente files "+selected(self.next_read) if self.next_read else " · Fin"
        return f"Ruta {resolved} · Desde {offset} · {length} caracteres"+more+"\n"+content

    def save(self,path,text="",rows=None,title="",old="",chart=False):
        p=self.path(path)
        if p.suffix.lower() in (".docx",".pdf",".pptx",".xlsx",".csv",".txt",".md"):
            missing=self.unsupported_versions(str(text)+str(rows))
            if missing:
                raise ValueError("Versión sin respaldo en los extractos: "+selected(sorted(missing))+
                                 ". Corrige usando sources, abre la fuente o deja el dato pendiente.")
        if p.suffix.lower() not in WRITE_EXT or (not text and rows is None and not old):
            raise ValueError("Tipo o contenido no válido")
        original=p.read_bytes() if p.exists() else None
        if original is not None:
            if hashlib.sha256(original).digest()!=self.seen.get(p):
                raise ValueError("Lee primero la versión actual.")
            if p not in self.written or p in self.edited_existing:
                self.require("Cambiar "+str(p)+"\nSe guarda copia. Los documentos se reconstruyen y pueden perder formato.\n"+selected([old,text,rows]),
                             ("edicion",str(self.root)),"editar los archivos existentes de "+str(self.root))
                self.edited_existing.add(p)
            backup=DATA/"copias"/uuid.uuid4().hex
            backup.mkdir(parents=True)
            (backup/"origen.txt").write_text(str(p),encoding="utf8")
            (backup/"original").write_bytes(original)
        office=bool(old) and p.suffix.lower() in (".xlsx",".docx",".pptx")
        if old and original is None:
            raise ValueError("El reemplazo necesita un archivo existente.")
        if old and not office:
            source=original.decode("utf-8").replace("\r\n","\n")
            if source.count(old)!=1:
                raise ValueError("old debe aparecer exactamente una vez")
            text=source.replace(old,text)
        p.parent.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=p.parent) as d:
            tmp=Path(d)/p.name
            if office:
                documentos.edit_office(tmp,original,old,text)
            else:
                documentos.write(tmp,text,rows,title or p.stem,chart)
            if original is None:
                tmp.rename(p)
            else:
                if p.read_bytes()!=original:
                    raise ValueError("El archivo cambió durante la edición")
                tmp.replace(p)
        if p.suffix.lower()==".py" and p not in self.written and original is not None and len(original)<=350000:
            self.original_python[p]=original.decode("utf-8-sig",errors="replace")
        self.written.add(p)
        self.seen[p]=hashlib.sha256(p.read_bytes()).digest()
        extra=""
        if p.suffix.lower() in {".txt",".md"} and p.stat().st_size<=8192:
            extra="\nTexto vuelto a leer del archivo:\n"+p.read_text(encoding="utf8")[:1200]
        if p.suffix==".py":
            try:
                compile(text,str(p),"exec")
                extra=" · sintaxis verificada. Falta ejecutar las pruebas."
            except SyntaxError as exc:
                extra=" · revisa la sintaxis: "+str(exc)
        return f"Guardado {path} ({p.stat().st_size} bytes)"+extra

    def _installed_models(self):
        if not self.engine:
            return {}
        self.engine.start()
        tags=self.engine.call("tags")["models"]
        return {m["name"]:m for m in tags if not m.get("remote_host") and m.get("size",0)>10000000}

    def _vision_model(self):
        installed=self._installed_models()
        for candidate in (self.cfg.get("vision"),self.cfg.get("model"),self.cfg.get("reserve")):
            if not candidate or candidate not in installed:
                continue
            if candidate==self.cfg.get("vision") or "vision" in installed[candidate].get("capabilities",[]):
                return candidate
        return None

    def _describe_image(self,image_path,question="Describe la imagen en español."):
        model=self._vision_model()
        if not model:
            return None
        from PIL import Image
        import io
        with Image.open(image_path) as src:
            img=src.convert("RGB")
        img.thumbnail((1280,1280))
        buf=io.BytesIO()
        img.save(buf,format="JPEG")
        msg=dict(role="user",content=question,images=[base64.b64encode(buf.getvalue()).decode()])
        return self.engine.chat([msg],model=model,reasoning="low")["message"]["content"]

    def _describe_pdf_page(self,pdf_path,page,question):
        import pypdfium2 as pdf
        with tempfile.TemporaryDirectory() as d:
            png=Path(d)/"page.png"
            with pdf.PdfDocument(pdf_path) as doc:
                if not 1<=page<=len(doc):
                    raise ValueError(f"El PDF tiene {len(doc)} páginas.")
                doc[page-1].render(scale=2).to_pil().save(png)
            return self._describe_image(png,question)

    def _read_document(self,p,page):
        kind=p.suffix.lower()
        try:
            content=documentos.read(p,page)
        except RuntimeError:
            if not self.engine:
                raise
            content=""
        if kind in (".png",".jpg",".jpeg",".bmp",".tiff") and not content.strip() and self.engine:
            try:
                vision_text=self._describe_image(p,"Extrae todo el texto visible y describe brevemente la imagen en español.")
                if vision_text:
                    return "Visión local (Ollama)\n"+vision_text
            except (OSError,ValueError,RuntimeError):
                pass
        if kind==".pdf" and self.engine:
            body=content.partition("\n")[2].strip() if content.startswith("Página ") else content.strip()
            if not body:
                try:
                    vision_text=self._describe_pdf_page(p,page,"Extrae todo el texto visible y describe el contenido visual de esta página en español.")
                    if vision_text:
                        from pypdf import PdfReader
                        total=len(PdfReader(p).pages)
                        return f"Página {page} de {total} (Visión local Ollama)\n{vision_text}"
                except (OSError,ValueError,RuntimeError):
                    pass
        return content

    def _refine_image_prompt(self,prompt):
        if not self.engine:
            return prompt
        try:
            installed=self._installed_models()
            model=next((c for c in (self.cfg.get("model"),self.cfg.get("reserve")) if c and c in installed),None)
            if not model:
                return prompt
            messages=[
                dict(role="system",content=(
                    "Rewrite or translate the image description into one concise, vivid English prompt "
                    "for SD-Turbo (max 60 words). Preserve all requested subjects, style, colors, and composition. "
                    "Output only the prompt text, without quotes, markdown, or explanations.")),
                dict(role="user",content=prompt[:1000])]
            reply=self.engine.chat(messages,model=model,limit=180,reasoning=False)["message"]["content"].strip()
            cleaned=reply.strip("\"'` ")
            if len(cleaned)>=6:
                return cleaned[:1400]
        except (OSError,ValueError,RuntimeError):
            pass
        return prompt

    def media(self,path,question="Describe la imagen en español."):
        self.private=True
        p,_=self.read_path(path)
        if p.suffix.lower() in (".mp3",".wav",".flac",".m4a",".ogg"):
            return transcribe(str(p))
        if p.suffix.lower()==".pdf":
            if self.engine:
                try:
                    description=self._describe_pdf_page(p,1,question)
                    if description:
                        return description
                except (OSError,ValueError,RuntimeError):
                    pass
            return documentos.read(p,1)
        if self.engine:
            try:
                description=self._describe_image(p,question)
                if description:
                    return description
            except (OSError,ValueError,RuntimeError):
                pass
        return "Solo OCR de Windows. "+documentos.ocr(p)

    def draw(self,path,prompt):
        p=self.path(path)
        if p.exists() or p.suffix.lower()!=".png":
            raise ValueError("Usa un nombre nuevo con extensión .png.")
        folder=BASE/"imagen"
        model=folder/"sd_turbo.safetensors"
        if not model.exists():
            raise ValueError("Prepara SD-Turbo en Preparar.cmd.")
        used_prompt=self._refine_image_prompt(prompt)
        if self.engine:
            self.engine.close()
        p.parent.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=p.parent) as d:
            output=Path(d)/"imagen.png"
            r=sp.run([str(folder/"sd-cli.exe"),"-m",str(model),"-p",used_prompt[:1400],
                      "-W","512","-H","512","--steps","2","--cfg-scale","1.0",
                      "--sampling-method","euler_a","--type","f16","-s","-1","-o",str(output)],
                     creationflags=HIDE,capture_output=True,cwd=folder,timeout=300)
            if r.returncode or not output.is_file():
                raise RuntimeError("SD-Turbo: "+(r.stdout+r.stderr)[-600:].decode(errors="replace"))
            output.rename(p)
        self.written.add(p)
        result=f"Imagen local creada · {path}\nPrompt SD-Turbo: {used_prompt}"
        if self.engine:
            try:
                inspection=self._describe_image(p,"Describe brevemente en español qué muestra esta imagen generada y señala si hay defectos visuales.")
                if inspection:
                    result+=f"\nVerificación visual (Ollama): {inspection.strip()}"
            except (OSError,ValueError,RuntimeError):
                pass
        return result

    def calculate(self,code):
        from wasi_python import run
        if not isinstance(code,str) or len(code)>18000:
            raise ValueError("Usa un cálculo de hasta 18.000 caracteres.")
        result=run(["-c",code],root=False,grants=[],deadline_s=35,memory_bytes=256*1024**2,
                   output_bytes=6000,cache_dir=DATA/"wasi-cache")
        if result.trapped:
            raise ValueError("El cálculo alcanzó su límite. Divide las alternativas en grupos.")
        return f"Salida {result.exit_code}\n"+(result.stdout+result.stderr).decode("utf8",errors="replace")[-4000:]

    def test_python(self,path,include=None,figure=None,stdin="",code=None):
        from wasi_python import Grant, run
        from quorum.pruebas_python import local_dependencies,runner
        self.last_tested=False
        main=self.path(path)
        if main.suffix.lower()!=".py" or len(include or [])>100:
            raise ValueError("Indica un script .py y hasta 100 archivos de apoyo.")
        total=0
        with tempfile.TemporaryDirectory() as stage, tempfile.TemporaryDirectory() as scratch:
            peers=[str(p.relative_to(self.root)) for p in sorted(self.written) if p!=main and p.suffix==".py" and p.parent==main.parent and p.is_file()]
            for file in local_dependencies(self.root,[path,*(include or []),*peers],self.path):
                if file not in self.written:
                    self.private=True
                total+=file.stat().st_size
                if total>64000000:
                    raise ValueError("Límite de 64 MB por ensayo.")
                copy=Path(stage)/file.relative_to(self.root)
                copy.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(file,copy)
            relative=main.relative_to(self.root)
            if code is not None:
                if not isinstance(code,str) or not code.strip() or len(code)>64000:
                    raise ValueError("Indica el código de prueba con un máximo de 64.000 caracteres.")
                relative=relative.with_name("test_"+uuid.uuid4().hex+".py")
                (Path(stage)/relative).write_text(code,encoding="utf8")
            script="/project/"+relative.as_posix()
            imports=list(dict.fromkeys([script.rsplit("/",1)[0],"/project"]))
            wrapper=runner(Path(stage)/relative,script)
            if wrapper:
                wrapper_name="revision_"+uuid.uuid4().hex+".py"
                (Path(stage)/wrapper_name).write_text(wrapper,encoding="utf8")
                script="/project/"+wrapper_name
            grants=[Grant(stage,"/project")]
            if figure:
                grants.append(Grant(scratch,"/scratch",writable=True))
            result=run([script],import_path=imports,stdin=stdin.encode("utf8"),results=bool(figure),figures=bool(figure),
                       env={"MPLCONFIGDIR":"/scratch"} if figure else {},grants=grants,deadline_s=70,
                       memory_bytes=512*1024**2,output_bytes=4000000 if figure else 16000,cache_dir=DATA/"wasi-cache")
            if result.trapped:
                raise RuntimeError("Límite WASI · "+str(result.trapped))
            output=(result.stdout+result.stderr)[-3000:].decode(errors="replace")
            if result.exit_code and "ModuleNotFoundError" in output and "tkinter" in output.lower():
                output+="\nTkinter no está disponible en el entorno aislado. Prueba la lógica con code."
                if not self.offline:
                    output+=" Para la interfaz real usa run con python -c y unittest.main(), previa autorización."
            elif result.exit_code and ("ModuleNotFoundError" in output or "FileNotFoundError" in output):
                output+="\nUsa importaciones locales o rutas absolutas /project/subcarpeta/archivo. Añade los archivos de datos en include."
            self.last_tested=result.exit_code==0 and bool(re.search(r"Comprobaciones ejecutadas · [1-9]\d*|Ran [1-9]\d* tests?\b",output))
            if self.last_tested and code is None:
                self.verified_scripts.add(main)
            if not result.exit_code and not self.last_tested and not figure:
                output+="\nEl script terminó sin aserciones comprobadas. Para verificar cambios usa test_python con code y assert."
            if figure and not result.exit_code:
                dest=self.path(figure)
                plots=[item.data["image/png"] for item in result.displays if "image/png" in item.data]
                if dest.suffix.lower()!=".png" or not plots or not plots[0].startswith(b"\x89PNG"):
                    raise ValueError("Usa .png y plt.show() al final del script.")
                with dest.open("xb") as f:
                    f.write(plots[0])
                self.written.add(dest)
                output+="\nGráfico guardado · "+figure
            return f"Salida {result.exit_code}\n"+output

    def dispatch(self,name,a):
        if name in ("locate","files","save","media","draw","test_python","calculate"):
            return getattr(self,name)(**a)
        if name=="checkpoint":
            self.memo=a["notes"][:4200]
            return "Plan guardado"
        if name=="search":
            return self.dispatch("mcp",dict(server="investigacion",tool="buscar",args=a))
        if name=="table":
            return self.dispatch("mcp",dict(server="investigacion",tool="tabla",args=a))
        if name=="mcp":
            server,tool=a["server"],a.get("tool","")
            params=a.get("args",{})
            if isinstance(params,str):
                if server=="investigacion" and tool=="tabla" and not params.lstrip().startswith("{"):
                    params={"csv":params}
                else:
                    params=json.loads(params)
            if server=="investigacion" and tool=="tabla":
                if not isinstance(params,dict):
                    params={"csv":params}
                if "csv" not in params:
                    params={"csv":a.get("csv") or params.get("data") or ""}
                if not isinstance(params["csv"],str) or not params["csv"].strip():
                    raise ValueError("Usa table con csv como texto, por ejemplo Mes,Ventas seguido de una nueva línea.")
                return mcp({},tool,params)
            if self.offline:
                if server=="investigacion" and not tool:
                    return "tabla(csv: string)"
                raise PermissionError("Sin conexión")
            if server=="investigacion":
                if self.private and tool:
                    prompt="Consulta pública · Exa, DuckDuckGo, Bing, Google News, Crossref o página indicada\n"+selected(a)
                    if tool=="buscar":
                        self.require(prompt,("busqueda",),"enviar nuevas consultas a los buscadores públicos")
                    elif tool=="leer" and isinstance(params.get("url"),str):
                        self.require_url(prompt,params["url"])
                    else:
                        self.require(prompt)
                exa=self.cfg["mcp"].get("exa",{})
                if (tool=="buscar" and params.get("kind","web")=="web"
                    and exa.get("url")=="https://mcp.exa.ai/mcp"
                    and "web_search_exa" in exa.get("allow",[])):
                    try:
                        from quorum.noticias import exa_rows
                        raw=mcp({"url":exa["url"]},"web_search_exa",dict(query=params["query"][:450],numResults=7,
                            objective="Find directly relevant original sources. Return titles, publication dates and factual excerpts."),timeout=25)
                        hits=exa_rows(raw)
                        if hits:
                            return "Exa · título, URL, publicación y extracto\n"+selected(hits)
                    except (OSError,RuntimeError,sp.TimeoutExpired):
                        pass
                result=mcp({},tool,params,timeout=55 if tool=="buscar" else 105)
                if tool=="leer" and params.get("url"):
                    self.remember_source(params["url"],result)
                return result
            conf=self.cfg["mcp"][server]
            if tool and tool not in conf.get("allow",[]):
                raise PermissionError("Añade la herramienta a allow en Configuración.")
            builtin=(conf.get("url"),tool) in {
                ("https://mcp.exa.ai/mcp","web_search_exa"),
                ("https://mcp.context7.com/mcp","resolve-library-id"),
                ("https://mcp.context7.com/mcp","query-docs")}
            if self.private or not builtin or conf.get("bearer_env"):
                prompt="Autorizar servidor MCP. Puede transmitir datos o ejecutar acciones con tus permisos.\n"+selected([conf,a])
                if builtin and not (conf.get("bearer_env") or conf.get("command") or conf.get("headers")):
                    self.require(prompt,("mcp",conf["url"],tool),"usar "+tool+" en "+conf["url"])
                else:
                    self.require(prompt)
                self.private=True
            return mcp(conf,tool,params)
        if self.offline:
            raise PermissionError("Sin conexión")
        if name=="sources":
            path=a.get("path")
            if not path:
                return self.sources
            if Path(path).suffix.lower() not in (".xlsx",".csv") or not self.sources:
                raise ValueError("Usa .xlsx o .csv tras consultar las páginas.")
            from datetime import date
            from urllib.parse import urlsplit
            rows=[["Dominio","URL","Consulta","Extracto de la página"]]
            rows.extend([urlsplit(u).hostname,u,str(date.today()),excerpt] for u,excerpt in self.sources.items())
            return self.save(path,rows=rows)
        if name=="web":
            address=a["url"]
            if self.private and address not in self.pages:
                self.require_url("Abrir URL pública\n"+address,address)
            if a.get("path"):
                p=self.path(a["path"])
                if p.suffix.lower() not in (".pdf",".csv",".json",".txt"):
                    raise ValueError("Formato de descarga no permitido")
                data,final,_=red.fetch(address)
                if p.suffix.lower()==".pdf" and not data.startswith(b"%PDF"):
                    raise ValueError("No es un PDF")
                p.parent.mkdir(exist_ok=True,parents=True)
                with p.open("xb") as file:
                    file.write(data)
                self.written.add(p)
                self.sources[final]=p.name+" · descarga"
                return f"{final} → {p.name}, {len(data)} bytes"
            if address not in self.pages:
                self.pages[address]=red.page_text(address)[:400000]
            content=self.pages[address]
            start=content.casefold().find(a["find"].casefold()) if a.get("find") else 0
            offset=max(0,start-140)+max(0,int(a.get("offset",0)))
            self.remember_source(content.splitlines()[0],content[:270]+"\n"+content[offset:offset+3400])
            return ("No aparece esa frase.\n" if start<0 else "")+f"{offset}/{len(content)}\n"+content[offset:offset+3400]
        if name=="browse":
            act=a["action"]
            if act=="close":
                self.close()
                return "Cerrado"
            if act not in ("login","go","click","fill","read","shot","download"):
                raise ValueError("Acción inválida")
            if self.auth or act in ("login","click","fill","download") or (act=="go" and self.private):
                prompt="Interacción con página. Revisa el destino y el efecto externo.\n"+selected(a)
                if act=="go" and not self.auth:
                    self.require_url(prompt,a["url"])
                else:
                    self.require(prompt)
            if act=="shot":
                p=self.path(a["path"])
                if p.suffix!=".png":
                    raise ValueError("Usa .png")
                a={**a,"path":str(p)}
            if act=="download":
                p=self.path(a["path"])
                if p.suffix not in (".pdf",".csv",".json",".txt"):
                    raise ValueError("Formato de descarga restringido")
                a={**a,"path":str(p)}
            if act=="login":
                self.auth = True
                self.private = True
            if not self.browser or self.browser.p.poll() is not None:
                self.browser=Browser()
            result=self.browser.call(a)
            if act in ("go","click","read") and not self.auth and result.startswith("https://"):
                self.remember_source(result.splitlines()[0],result)
            if act in ("shot","download"):
                self.written.add(p)
            if act=="login":
                self.require("Inicia sesión tú en la ventana del navegador. Confirma al terminar y ocultar datos sensibles.")
            return result
        if name=="run":
            args=a["argv"]
            programs={"python":PYTHON,"git":shutil.which("git.exe"),"node":shutil.which("node.exe"),"gh":shutil.which("gh.exe")}
            executable=programs.get(args[0])
            if not executable:
                raise ValueError("Programa no disponible")
            prompt="Ejecutar con los permisos de tu cuenta, incluida red y otras carpetas. Revisa el código antes de aceptar.\n"+str(self.root)+"\n"+selected(args)
            script=None
            if len(args)==2 and not args[1].startswith("-") and (
                (args[0]=="python" and Path(args[1]).suffix.lower()==".py") or
                (args[0]=="node" and Path(args[1]).suffix.lower() in (".js",".cjs",".mjs"))):
                try:
                    candidate=self.path(args[1])
                    if candidate.is_file():
                        digest=hashlib.sha256(candidate.read_bytes()).digest()
                        script=candidate
                except (OSError,ValueError):
                    pass
            if script is None:
                self.require(prompt)
            else:
                self.require(prompt,("programa",str(script),tuple(args),digest),
                             "repetir este comando con la misma versión de "+script.name+
                             ". El programa podrá acceder a la red y a otros archivos, aunque estos cambien")
                if self.path(args[1])!=script or hashlib.sha256(script.read_bytes()).digest()!=digest:
                    raise PermissionError("El programa ha cambiado. Revisa la nueva versión antes de ejecutarla.")
            self.private=True
            env={k:v for k,v in os.environ.items() if not re.search("KEY|TOKEN|SECRET|PASS|CREDENTIAL",k,re.I)}
            env={k:v for k,v in env.items() if not k.startswith(("GIT_CONFIG_","GIT_DIR","GIT_WORK_TREE","GIT_INDEX_FILE"))}
            r=sp.run([executable,*args[1:]],cwd=self.root,env={**env,"PYTHONUTF8":"1"},
                     capture_output=True,timeout=300,creationflags=HIDE)
            return f"Salida {r.returncode}\n"+(r.stdout+r.stderr)[-4000:].decode(errors="replace")
        raise ValueError("Herramienta desconocida")


def transcribe(audio):
    from faster_whisper import WhisperModel
    model=WhisperModel(str(BASE/"whisper"),device="cpu",compute_type="int8",local_files_only=True,cpu_threads=6)
    segments,_=model.transcribe(audio,beam_size=3)
    return " ".join(x.text.strip() for x in segments)
