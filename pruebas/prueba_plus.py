"""Ensayo real y optativo de dos proveedores en una carpeta nueva."""
import json
import tempfile
from pathlib import Path
from quorum.agente import Agent,MODES
from quorum.herramientas import BASE,DATA,Tools

def run():
    base=BASE/"Proyectos"
    base.mkdir(exist_ok=True)
    folder=Path(tempfile.mkdtemp(prefix="Plus-",dir=base))
    a=Agent(DATA/folder.name)
    def approve(message):
        if message.startswith("Compartir con Codex"):
            print(message)
            return input("¿Enviar a Codex con tu suscripción? [s/N] ").strip().lower()=="s"
        return False
    checks={}
    try:
        ask="Crea en esta carpeta vacía coste.py y uso.md. Implementa coste(km, litros, precio), donde litros es consumo por 100 km. Rechaza cada argumento negativo con ValueError. Verifica al menos un caso con test_python. Lee los cambios. El banco externo repetirá los casos. No uses comandos nativos, web ni MCP."
        print(a.task(folder,"plus",MODES[2],"Programación",ask,print,approve))
        t=Tools(folder,True,a.cfg,lambda _:False,a.engine)
        t.save("aceptacion.py",text="""from coste import coste
assert abs(coste(200,7,1.5)-21)<1e-6
assert coste(0,7,1.5)==0
for datos in [(-1,1,1),(1,-1,1),(1,1,-1)]:
    try:
        coste(*datos)
    except ValueError:
        continue
    raise AssertionError(datos)
print('5 pruebas correctas')
""")
        checks["pruebas"]=t.test_python("aceptacion.py",["coste.py"])
    finally:
        a.engine.close()
        events=a.recent("plus",500)
        a.db.close()
        checks['plan_review']=sum(k=="codex" for k,v in events)>=2
        checks['local']=any(k=="ollama" for k,v in events)
        checks['files']=all((folder/n).exists() for n in ("coste.py","uso.md"))
        (folder/"registro.json").write_text(json.dumps(dict(checks=checks,events=events),ensure_ascii=False,indent=2),encoding="utf8")
        print(checks,folder)

if __name__=="__main__":
    run()
