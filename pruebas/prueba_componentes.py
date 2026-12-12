import tempfile
import json
from pathlib import Path
import shutil
from quorum.motor import BASE
from quorum.agente import config
from quorum.herramientas import Tools,mcp
from PIL import Image,ImageDraw,ImageFont

def run(folder):
    folder.mkdir(parents=True,exist_ok=True)
    results={}
    def check(name,fn):
        try:
            results[name]=fn()
        except Exception as exc:
            results[name]=str(exc)
    root=Path(tempfile.mkdtemp(dir=folder))
    t=Tools(root,True,config(),lambda _:False,None)
    def blocked(name,args):
        try:
            t.dispatch(name,args)
        except PermissionError:
            return True
        return False
    for name,args in [("web",{}),("browse",{}),("mcp",dict(server="exa")),("run",{})]:
        check("blocked_"+name,lambda:blocked(name,args))
    for n in ["../otro.txt","C:\\otro.txt","carpeta/.env","con.txt","copia.txt:extra"]:
        check(n,lambda:blocked("files",dict(path=n)))
    for suffix in ["docx","pptx","pdf","txt","json","py","xlsx","csv","sqlite"]:
        def file():
            path="prueba."+suffix
            t.save(path,text='"Ensayo 42"',rows=[["X","Y"],["Ensayo",42]],title="Ensayo")
            return "42" in t.files(path)
        check(suffix,file)
    image=Image.new("RGB",(900,160),"white")
    ImageDraw.Draw(image).text((40,35),"Prueba local 12345",font=ImageFont.truetype("arial.ttf",54),fill="black")
    for suffix in ["png","pdf"]:
        image.save(root/("scan."+suffix))
        check("ocr-"+suffix,lambda:"12345" in t.files("scan."+suffix))
    check("mcp-list",lambda:"tabla" in mcp({},"",{}))
    check("mcp-call",lambda:"Ensayo" in t.dispatch("mcp",dict(server="investigacion",tool="tabla",args=dict(csv=t.files("prueba.csv").split("\n",1)[1]))))
    t.offline=False
    t.approve=lambda _:True
    for argv in (["git","init"],["git","status","--short"],["python","-c","assert 7*6==42"]):
        check(" ".join(argv),lambda:t.dispatch("run",dict(argv=argv)).startswith("Salida 0"))
    (folder/"componentes.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")
    print(results)
if __name__=="__main__":
    run(Path(tempfile.mkdtemp()))
