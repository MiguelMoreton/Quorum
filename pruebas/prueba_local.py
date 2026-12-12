import ast
import json
import tempfile
import sys
from pathlib import Path
from quorum.agente import Agent,MODES
from quorum.herramientas import Tools,DATA,selected


def safe_calc(code):
    tree=ast.parse(code)
    allowed=(ast.Module,ast.Assign,ast.Store,ast.FunctionDef,ast.arguments,ast.arg,ast.Return,ast.Constant,ast.Name,ast.Load,
             ast.BinOp,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Compare,ast.Lt,ast.LtE,ast.Gt,ast.GtE,ast.If,
             ast.Raise,ast.Call,ast.BoolOp,ast.Or,ast.Expr,ast.UnaryOp,ast.USub)
    for node in ast.walk(tree):
        if not isinstance(node,allowed):
            raise ValueError(type(node).__name__)
        if isinstance(node,ast.Call) and not (isinstance(node.func,ast.Name) and node.func.id=="ValueError"):
            raise ValueError("Llamada inesperada")
        if isinstance(node,ast.FunctionDef) and (node.name!="coste" or node.decorator_list):
            raise ValueError("Función inesperada")
    namespace={"__builtins__":{"float":float,"int":int,"ValueError":ValueError}}
    exec(compile(tree,"coste.py","exec"),namespace)
    return namespace["coste"]


def test(folder):
    a=Agent(folder)
    root=folder/"ejemplo"
    root.mkdir(exist_ok=True)
    results={}
    try:
        def down(*args):
            raise RuntimeError("Simulación controlada de cuota agotada")
        a.provider=down
        def approve(msg):
            return msg.startswith(("Compartir con Codex","Cambiar "))
        def task(q,mode):
            print(a.task(root,"test",mode,"Automático",q,print,approve),flush=True)
        if not (root/"uso.md").exists():
            task("Proyecto de consumo. Crea coste.py con una sola función coste(km, litros, precio) que devuelve el coste total del viaje. litros es consumo por 100 km. Sin imports. Crea uso.md con ejemplo y unidades. Verifica ambos con files. No uses run.",MODES[0])
        src=(root/"coste.py").read_text(encoding="utf8")
        results['original']=src
        f=safe_calc(src)
        results['calculo']=abs(f(200,7,1.5)-21)<1e-6 and (root/"uso.md").exists()
        results['negativo_antes']=str(f(-20,7,1.5))
        task("Revisión del proyecto anterior. Falta validar los datos. Corrige coste.py con if y raise ValueError para cualquiera de los tres argumentos negativos. Actualiza uso.md e inspecciona ambos archivos. No uses run.",MODES[3])
        src=(root/"coste.py").read_text(encoding="utf8")
        f=safe_calc(src)
        results["corregido"]=src
        cases=[abs(f(200,7,1.5)-21)<1e-6,f(0,7,1.5)==0]
        for args in [(-1,7,1.5),(1,-1,1.5),(1,7,-1)]:
            try:
                f(*args)
                cases.append(False)
            except ValueError:
                cases.append(True)
        results["tests"]=cases
        task('Usa obligatoriamente mcp servidor investigacion herramienta tabla con args {"csv":"Mes,Ventas\\nEnero,17\\nFebrero,42"}. Crea ventas.xlsx con cabecera y las dos filas numéricas devueltas, chart=true. Relee el archivo.',MODES[3])
        import openpyxl
        book=openpyxl.load_workbook(root/"ventas.xlsx")
        results["excel"]=list(book.active.values)[1:]==[("Enero",17),("Febrero",42)]
        results["chart"]=len(book.active._charts)
        book.close()
    finally:
        a.engine.close()
        a.db.close()
        opened=Agent(folder)
        results["events"]=opened.recent("test",500)
        opened.db.close()
        (folder/"local.json").write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf8")

if __name__=="__main__":
    test(Path(tempfile.mkdtemp(prefix="prueba-")))
