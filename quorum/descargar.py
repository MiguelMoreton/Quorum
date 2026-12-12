"""Instala pesos explícitos de Ollama sin cambiar el servicio de Windows."""
import json
import sys
from quorum.rutas import leer_config
from quorum.motor import BASE, Engine, LOCAL, http

def pull(name):
    folder = BASE / "datos" / "descargas"
    folder.mkdir(parents=True, exist_ok=True)
    engine = Engine(name, 16384, folder)
    try:
        engine.start()
        payload = json.dumps({"model":name, "stream":True}).encode()
        req = http.Request(engine.url + "pull", payload, {"Content-Type":"application/json"})
        last = None
        with LOCAL.open(req, timeout=320) as stream:
            for line in stream:
                event = json.loads(line)
                if "error" in event:
                    raise RuntimeError(event["error"])
                progress = (event["status"], event.get("completed", 0) // (512 * 1024**2))
                if progress != last:
                    print(progress[0], progress[1]*512, "MiB", flush=True)
                    last = progress
        if not any(t["name"] == name for t in engine.call("tags")["models"]):
            raise RuntimeError("Faltan los pesos")
    finally:
        engine.close()

if __name__ == "__main__":
    if sys.argv[1:]==["--configurados"]:
        cfg=leer_config()
        for model in dict.fromkeys(cfg.get(key) for key in ("model","reserve","vision")):
            if model:
                pull(model)
    else:
        pull(sys.argv[1])
