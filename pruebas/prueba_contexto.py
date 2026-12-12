from pathlib import Path
import tempfile
import json
from quorum.motor import Engine
from quorum.agente import config
from pruebas.comparar import memory

def run(folder):
    folder.mkdir(exist_ok=True,parents=True)
    c=config()
    engine=Engine(c["model"],c["context"],folder)
    data={}
    try:
        engine.start()
        previous=engine.proc.pid
        engine.close()
        engine.start()
        data["restarted"]=engine.proc.pid!=previous
        text="Código inicial CNU75.\n"
        for i in range(950):
            if i==460:
                text+="Código intermedio LM94.\n"
            text+=f"Record {i}. Signal stable, nothing to report.\n"
        text+="Código final PO81. Dame los tres códigos por orden, solo los códigos."
        r=engine.chat([dict(role="user",content=text)],limit=250)
        answer=r["message"]["content"]
        data.update(answer=answer,recall=all(k in answer for k in ("CNU75","LM94","PO81")),
                    input=r["prompt_eval_count"],output=r["eval_count"],duration=r["total_duration"]/1e9,
                    total_free_MiB=memory(),resident=engine.call("ps")["models"][0]["size_vram"])
        engine.call("generate",dict(model=c["model"],keep_alive=0))
        data["unloaded"]=not engine.call("ps")["models"]
    finally:
        engine.close()
        print(data)
        (folder/"contexto.json").write_text(json.dumps(data,indent=2),encoding="utf8")

if __name__=="__main__":
    run(Path(tempfile.mkdtemp()))
