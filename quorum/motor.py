import json
import os
import socket
import subprocess as sp
import time
import urllib.error
import urllib.request as http
from pathlib import Path
from pywintypes import error as WindowsAPIError

from quorum.rutas import BASE
HIDE = sp.CREATE_NO_WINDOW
LOCAL = http.build_opener(http.ProxyHandler({}))


def own_process_tree(process):
    """Windows cierra este servidor privado y sus hijos si desaparece su propietario."""
    import win32api,win32con,win32job
    job=win32job.CreateJobObject(None,"")
    try:
        kind=win32job.JobObjectExtendedLimitInformation
        limits=win32job.QueryInformationJobObject(job,kind)
        limits["BasicLimitInformation"]["LimitFlags"]|=win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        win32job.SetInformationJobObject(job,kind,limits)
        handle=win32api.OpenProcess(win32con.PROCESS_SET_QUOTA|win32con.PROCESS_TERMINATE,False,process.pid)
        try:
            win32job.AssignProcessToJobObject(job,handle)
        finally:
            handle.Close()
        return job
    except BaseException:
        job.Close()
        raise


class Engine:
    def __init__(self, model, context, folder):
        self.model, self.context = model, context
        self.folder = folder
        self.proc = None
        self.job = None

    def call(self, path, data=None, timeout=900):
        payload = json.dumps(data).encode() if data else None
        request = http.Request(self.url + path, payload, {"Content-Type": "application/json"})
        try:
            with LOCAL.open(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            body=exc.read(3000).decode("utf8",errors="replace")
            try:
                detail=json.loads(body).get("error",exc.reason)
            except (ValueError,AttributeError):
                detail=exc.reason
            raise OSError(f"Ollama devolvió {exc.code}. {str(detail)[:450]}") from exc

    def start(self):
        if self.proc and self.proc.poll() is None:
            return
        if self.job is not None:
            self.job.Close()
            self.job=None
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            host = "127.0.0.1:" + str(sock.getsockname()[1])
        self.url = "http://" + host + "/api/"
        env = {k:v for k,v in os.environ.items() if not k.startswith("OLLAMA_") or k=="OLLAMA_MODELS"}
        env.update(OLLAMA_HOST=host, OLLAMA_NOPRUNE="1", OLLAMA_NO_CLOUD="1",
                   OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1",
                   OLLAMA_CONTEXT_LENGTH=str(self.context), OLLAMA_FLASH_ATTENTION="1",
                   OLLAMA_KV_CACHE_TYPE="q8_0")
        with (self.folder / "motor.log").open("wb") as log:
            self.proc = sp.Popen(["ollama", "serve"], env=env, stdout=log, stderr=log,
                                 creationflags=HIDE)
            try:
                self.job=own_process_tree(self.proc)
            except (OSError,WindowsAPIError) as exc:
                # Algunos entornos administrados prohíben los trabajos anidados. Entonces se usa el cierre normal.
                log.write(f"No se pudo asociar el servidor a la sesión de Windows: {exc}\n".encode("utf8"))
            except Exception:
                self.proc.terminate()
                self.proc.wait(timeout=5)
                self.proc=None
                raise
        for _ in range(120):
            if self.proc.poll() is not None:
                break
            try:
                self.call("version", timeout=1)
                return
            except OSError:
                time.sleep(.35)
        self.close()
        raise RuntimeError("Ollama no arranca. Revisa motor.log.")

    def chat(self, messages, tools=None, model=None, limit=None, reasoning=None, schema=None, timeout=900):
        self.start()
        name = model or self.model
        tags = self.call("tags")["models"]
        if not any(t["name"] == name and not t.get("remote_host") and t["size"] > 10000000 for t in tags):
            raise ValueError("Faltan los pesos locales de " + name)
        if limit is None:
            limit=min(8192,self.context//2)
        payload = dict(model=name, messages=messages, stream=False, keep_alive="5m",
                       options=dict(num_ctx=self.context,num_predict=limit,temperature=0.2))
        if tools:
            payload["tools"] = tools
        if schema:
            payload["format"]=schema
        if name.startswith("gpt-oss"):
            payload["think"] = reasoning or "medium"
        elif name.partition(":")[0].startswith("qwen4"):
            payload["think"] = reasoning if reasoning is not None else "low"
            # En Windows Ollama desactiva mmap al repartir capas. La tabla de n-gramas
            # de Qwen4 se consulta por filas y puede permanecer en el SSD.
            payload["options"]["use_mmap"]=True
        elif name.partition(":")[0]=="qwen3.8":
            payload["think"]="xhigh" if reasoning=="high" else (reasoning or "low")
        elif name.startswith("qwen3"):
            payload["think"] = reasoning in ("medium","high") and not any(m.get("images") for m in messages)
        return self.call("chat", payload, timeout=timeout)

    def close(self):
        try:
            if self.proc and self.proc.poll() is None:
                try:
                    for m in self.call("ps",timeout=3)["models"]:
                        self.call("generate", dict(model=m["name"],keep_alive=0),timeout=5)
                except (OSError,ValueError):
                    pass
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=10)
                except sp.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=5)
        finally:
            if self.job is not None:
                self.job.Close()
                self.job=None
            self.proc=None
