"""Recuperación explícita de audio e imagen. Se comprueba cada descarga."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request,urlopen
import time

from quorum.rutas import BASE, RECURSOS
WHISPER = "https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/"
SD = "https://huggingface.co/stabilityai/sd-turbo/resolve/b261bac6fd2cf515557d5d0707481eafa0485ec2/"
RELEASE = "https://github.com/leejet/stable-diffusion.cpp/releases/download/master-1171-f93d45b/sd-master-f93d45b-bin-win-vulkan-x64.zip"

def valid(path, digest):
    if not path.exists():
        return False
    with path.open("rb") as src:
        if len(digest) == 40:
            sha = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
            sha.update(src.read())
        else:
            sha = hashlib.file_digest(src, "sha256")
    return sha.hexdigest() == digest

def download_large(url, path, size):
    """Descarga por bloques ordenados. Si se corta, continúa sin reiniciar el archivo."""
    chunk = 8 * 1024**2
    def part(start):
        end = min(start+chunk, size)-1
        for attempt in range(5):
            try:
                req = Request(url,headers={"Range":f"bytes={start}-{end}"})
                with urlopen(req,timeout=70) as f:
                    if f.status!=206 or f.headers["Content-Range"]!=f"bytes {start}-{end}/{size}":
                        raise ValueError("El servidor no respetó el intervalo")
                    data = f.read(chunk)
                    if len(data)!=end-start+1:
                        raise OSError("Bloque incompleto")
                    return data
            except OSError:
                if attempt==4:
                    raise
                time.sleep(2**attempt)
    with path.open("ab") as out, ThreadPoolExecutor(max_workers=6) as workers:
        for start in range(out.tell(),size,chunk*12):
            for data in workers.map(part,range(start,min(size,start+chunk*12),chunk)):
                out.write(data)
            print(out.tell()//1048576,"MiB",flush=True)

def fetch(url, target, digest, size=0):
    print(target.name, flush=True)
    if valid(target, digest):
        return
    if target.exists():
        raise ValueError("Verifica el archivo existente. Su huella ha cambiado.")
    target.parent.mkdir(parents=True,exist_ok=True)
    temp = target.with_suffix(".part")
    if size:
        download_large(url,temp,size)
    elif not valid(temp, digest):
        curl = Path(os.environ["SystemRoot"]) / "System32" / "curl.exe"
        subprocess.run([curl,"-fLsS","--proto","=https","--proto-redir","=https",
                        "--connect-timeout","25","--retry","2","-C","-",
                        "-o",str(temp),url],check=True)
    if not valid(temp, digest):
        raise ValueError("Huella incorrecta")
    temp.rename(target)

def audio():
    # Las huellas de Git identifican archivos de texto, SHA-256 identifica los pesos.
    manifiesto = (RECURSOS / "whisper-checksums.txt").read_text(encoding="ascii")
    for linea in manifiesto.splitlines():
        huella, nombre = linea.split()
        fetch(WHISPER + nombre, BASE / "whisper" / nombre, huella)


def imagen():
    dest = BASE/"imagen"
    if not (dest/"sd-cli.exe").exists():
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)/"sd.zip"
            fetch(RELEASE,archive,"9373dc79588d8c251dd7d775ec2b75008515f354b4de836b33b64bf3848f3a96")
            dest.mkdir(exist_ok=True)
            with zipfile.ZipFile(archive) as z:
                for name in z.namelist():
                    file = Path(name).name
                    if file.endswith(".dll") or file == "sd-cli.exe" or "license" in file.lower():
                        (dest/file).write_bytes(z.read(name))
    name = "sd_turbo.safetensors"
    fetch(SD+name,dest/name,"3f067a1b943cf162f2b8f8588f6cf5824bd5b4c7d1d88d87164b9ca123616549",5214561328)

if __name__ == "__main__":
    {"audio":audio, "imagen":imagen}[sys.argv[1]]()
