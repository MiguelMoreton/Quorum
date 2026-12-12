"""Búsqueda local por nombre y lectura paginada sin salir de las carpetas autorizadas."""
import fnmatch
import os
import re
import unicodedata
import winreg
from pathlib import Path

OMIT={"node_modules","venv","__pycache__","dist","build","$recycle.bin","system volume information"}

def fold(value):
    return "".join(c for c in unicodedata.normalize("NFKD",str(value).casefold()) if not unicodedata.combining(c))

def locations():
    result={}
    values={"Escritorio":("Desktop","Desktop"),"Descargas":("{374DE290-123F-4565-9164-39C4925E467B}","Downloads"),
            "Documentos":("Personal","Documents")}
    for label,(key,fallback) in values.items():
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as reg:
                path=Path(os.path.expandvars(winreg.QueryValueEx(reg,key)[0]))
        except OSError:
            path=Path.home()/fallback
        if path.is_absolute() and not str(path).startswith("\\\\") and path.is_dir():
            result[label]=path.resolve()
    return result

def checked_path(root,name,base,sensitive):
    if not isinstance(name,str):
        raise ValueError("Indica la ruta como texto.")
    p=Path(name)
    if p.is_absolute() and p.is_relative_to(root):
        p=p.relative_to(root)
    if p.anchor or ":" in str(p) or any(x==".." or sensitive.search(x) or x.endswith(("."," ")) or Path(x).is_reserved() for x in p.parts):
        raise PermissionError("Ruta ajena al proyecto o restringida. Usa locate para buscar por nombre.")
    p=root/p
    if p.resolve()!=p or not p.is_relative_to(root):
        raise PermissionError("Ruta fuera de la carpeta o enlace")
    if p.is_relative_to(base) and not p.is_relative_to(base/"Proyectos"):
        raise PermissionError("Carpeta de Quórum protegida")
    if p.is_file() and (p.stat().st_nlink>1 or p.stat().st_size>40000000):
        raise PermissionError("Archivo enlazado o mayor de 40 MB")
    return p

def matches(root,query,kind,base,sensitive,stop):
    q=fold(query.strip()).replace("\\","/")
    kind=fold(kind or "all").strip().lstrip(".")
    kind={"archivo":"file","archivos":"file","files":"file","carpeta":"folder","carpetas":"folder",
          "directory":"folder","directories":"folder","folders":"folder","todos":"all","any":"all"}.get(kind,kind)
    extension="" if kind in {"all","file","folder",""} else "."+kind
    if not q:
        q="*"
    wildcard=any(c in q for c in "*?[")
    tokens=re.findall(r"[^\W_]+",q)
    found=[]
    total=0
    for folder,dirs,files in os.walk(root,followlinks=False):
        if stop():
            raise InterruptedError("Búsqueda detenida.")
        parent=Path(folder)
        valid=[]
        for name in dirs:
            p=parent/name
            if name.casefold() in OMIT or sensitive.search(name) or p==base or p.is_symlink() or p.is_junction():
                continue
            valid.append(name)
        dirs[:]=sorted(valid,key=str.casefold)
        for name,is_dir in [(n,True) for n in dirs]+[(n,False) for n in sorted(files,key=str.casefold)]:
            total+=1
            if total>75000:
                return sorted(found),True
            if sensitive.search(name) or (kind=="file" and is_dir) or (kind=="folder" and not is_dir):
                continue
            if extension and (is_dir or Path(name).suffix.casefold()!=extension):
                continue
            p=parent/name
            rel=p.relative_to(root).as_posix()
            leaf,path=fold(name),fold(rel)
            if wildcard:
                hit=fnmatch.fnmatchcase(leaf,q) or fnmatch.fnmatchcase(path,q)
            else:
                hit=bool(tokens) and all(t in path for t in tokens)
            if hit and not p.is_symlink() and not p.is_junction():
                rank=0 if leaf==q or path==q else 1 if q in leaf else 2 if all(t in leaf for t in tokens) else 3
                found.append((rank,path.count("/"),rel+("/" if is_dir else "")))
    return sorted(found),False

def pdf_search(path,query,page,end_page,stop):
    from pypdf import PdfReader
    reader=PdfReader(path)
    count=len(reader.pages)
    if not 1<=page<=count:
        raise ValueError(f"El PDF tiene {count} páginas. Elige una entre 1 y {count}.")
    end=min(count,end_page or page+29,page+59)
    if end<page:
        raise ValueError("La página final precede a la inicial.")
    hits=[]
    scanned=[]
    for i in range(page-1,end):
        if stop():
            raise InterruptedError("Lectura detenida.")
        body=" ".join((reader.pages[i].extract_text() or "").split())
        if not body:
            scanned.append(str(i+1))
            continue
        pos=fold(body).find(fold(query))
        if pos>=0:
            hits.append(f"Página {i+1} · "+body[max(0,pos-65):pos+len(query)+115])
        if len(hits)==12:
            end=i+1
            break
    lines=[f"Búsqueda en páginas {page}–{end} de {count}",*hits]
    if not hits:
        lines.append("Sin coincidencias en el texto extraíble de este tramo.")
    if scanned:
        lines.append("Páginas sin texto extraíble. Léelas por número para aplicar OCR: "+", ".join(scanned))
    return "\n".join(lines),end+1 if end<count else None
