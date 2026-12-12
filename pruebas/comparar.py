from quorum.motor import Engine, BASE, sp, HIDE
import ctypes
import json
import threading
import time
import sys


def memory():
    buf = ctypes.create_string_buffer(64)
    ctypes.c_uint32.from_buffer(buf).value = 64
    ctypes.windll.kernel32.GlobalMemoryStatusEx(buf)
    return [int.from_bytes(buf[i:i+8],"little") // 1048576 for i in (8,16)]


def run(model, folder):
    folder.mkdir(parents=True,exist_ok=True)
    results=[]
    for ctx in (8192,16384):
        stop=threading.Event()
        peak=[0,0]
        def sample():
            while not stop.is_set():
                total,available=memory()
                peak[0]=max(peak[0],total-available)
                value=sp.check_output(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits"],creationflags=HIDE)
                peak[1]=max(peak[1],int(value.splitlines()[0]))
                stop.wait(.8)
        thread=threading.Thread(target=sample,daemon=True)
        engine=Engine(model,ctx,folder)
        info=dict(ctx=ctx,model=model,total_free_MiB=memory(),peak_MiB=peak,cases=[])
        results.append(info)
        thread.start()
        tool=[dict(type="function",function=dict(name="producto",description="Multiplicar",parameters=dict(type="object",properties={k:dict(type="integer") for k in "ab"},required=["a","b"])))]
        history=[dict(role="user",content="My reference is K27. Remember it."),dict(role="assistant",content="OK.")]
        for i in range(60):
            history.extend([dict(role="user",content=f"Registro {i}. El sensor funciona."),dict(role="assistant",content="Anotado.")])
        try:
            for q,expected,prior in [
                ("Traduce al inglés: Hace frío. Solo la traducción.","cold",[]),
                ("Resume en español en una frase: Luca lives in Rome and works as a teacher.","roma",[]),
                ("What is my reference? Just the reference.","k27",history),
                ("Usa producto con a=71 y b=82.",None,[]),
                ("Planifica una app de gastos offline en tres etapas. Incluye una dependencia y qué hacer si falla la migración.","migr",[])]:
                t=time.monotonic()
                r=engine.chat(prior+[dict(role="user",content=q)],tool if expected is None else None,limit=650)
                m=r['message']
                f=(m.get("tool_calls") or [{}])[0].get("function",{})
                ok=expected in m["content"].lower() if expected else f.get("name")=="producto" and f.get("arguments")==dict(a=71,b=82)
                row=dict(q=q,answer=m["content"] or f,ok=ok,seconds=round(time.monotonic()-t,2),input=r['prompt_eval_count'],tokens=r['eval_count'],tps=round(r['eval_count']*1e9/r['eval_duration'],2))
                info['cases'].append(row)
                print(ctx,ok,row["seconds"],row["tps"],flush=True)
            info["resident"]=engine.call("ps")["models"][0]["size_vram"]
        finally:
            stop.set()
            thread.join()
            engine.close()
            (folder/"comparativa.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")

if __name__=="__main__":
    from quorum.agente import config
    run(sys.argv[1] if len(sys.argv)>1 else config()["model"],BASE/"datos"/"benchmark")
