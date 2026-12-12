"""Instrumentación de pruebas dentro del intérprete WebAssembly."""
import ast
import json
from pathlib import Path


def local_dependencies(root,files,checked):
    """Resuelve importaciones de archivos del proyecto para copiarlas solo en lectura."""
    unique=dict.fromkeys(checked(name) for name in files)
    if len(unique)>101:
        raise ValueError("La prueba supera 100 archivos de apoyo. Divide la suite.")
    pending=list(unique)
    for path in pending:
        if not path.is_file():
            raise ValueError("Falta el archivo "+str(path.relative_to(root)))
        if path.suffix.casefold()!=".py" or path.stat().st_size>1_000_000:
            continue
        try:
            tree=ast.parse(path.read_text(encoding="utf-8-sig"))
        except (SyntaxError,UnicodeError):
            continue
        modules=[]
        for node in ast.walk(tree):
            if isinstance(node,ast.Import):
                modules.extend((0,name.name) for name in node.names)
            elif isinstance(node,ast.ImportFrom):
                module=node.module or ""
                if module:
                    modules.append((node.level,module))
                modules.extend((node.level,".".join(filter(None,(module,name.name)))) for name in node.names if name.name!="*")
        for level,module in modules:
            parts=module.split(".")
            if not all(s.isidentifier() for s in parts):
                continue
            local=path.parent
            if level:
                for _ in range(level-1):
                    local=local.parent
                bases=[local] if local.is_relative_to(root) else []
            else:
                bases=list(dict.fromkeys((path.parent,root)))
            for base in bases:
                item=base.joinpath(*parts)
                candidates=[item.with_suffix(".py"),item/"__init__.py"]
                targets=[p for p in candidates if p.is_file()]
                if not targets:
                    continue
                targets.extend(base.joinpath(*parts[:n],"__init__.py") for n in range(1,len(parts)))
                for candidate in targets:
                    if not candidate.is_file():
                        continue
                    target=checked(str(candidate.relative_to(root)))
                    if target not in unique:
                        unique[target]=None
                        pending.append(target)
                        if len(unique)>101:
                            raise ValueError("La prueba supera 100 archivos de apoyo. Divide la suite.")
                break
    return list(unique)


def example_calls(module,root,scripts):
    """Extrae llamadas literales a la API del módulo de las pruebas ya ejecutadas."""
    examples={}
    qualified=".".join(module.relative_to(root).with_suffix("").parts)
    for script in sorted(scripts)[:10]:
        if not script.is_file() or script.stat().st_size>100000:
            continue
        try:
            tree=ast.parse(script.read_text("utf-8-sig"))
        except (UnicodeError,SyntaxError):
            continue
        names={qualified}
        if script.parent==module.parent or module.parent==root:
            names.add(module.stem)
        functions={}
        imports={}
        for node in ast.walk(tree):
            if isinstance(node,ast.ImportFrom) and node.module in names:
                functions.update((a.asname or a.name,a.name) for a in node.names)
            elif isinstance(node,ast.Import):
                imports.update((a.asname or a.name,a.name) for a in node.names if a.name in names)
        for call in ast.walk(tree):
            if not isinstance(call,ast.Call) or call.keywords or not 1<=len(call.args)<=5:
                continue
            func=call.func
            name=functions.get(func.id) if isinstance(func,ast.Name) else None
            if isinstance(func,ast.Attribute) and ast.unparse(func.value) in imports:
                name=func.attr
            if not name or name in examples or name.startswith("_"):
                continue
            try:
                args=[ast.literal_eval(arg) for arg in call.args]
            except (ValueError,TypeError,SyntaxError):
                continue
            if len(repr(args))<250:
                examples[name]=args
            if len(examples)>=4:
                return examples
    return examples


def compare_examples(tools,module,before,after):
    """Sondeo opcional de módulos pequeños en el mismo intérprete WASI sin red ni archivos."""
    if len(before)+len(after)>12000 or not tools.verified_scripts:
        return ""
    examples=example_calls(module,tools.root,tools.verified_scripts)
    if not examples:
        return ""
    program=f"""old={{'__name__':'_previous_'}}
new={{'__name__':'_revised_'}}
exec({before!r},old)
exec({after!r},new)
examples={examples!r}
"""
    program+='''
import copy, json
def outcome(f,args):
    try:
        value=f(*copy.deepcopy(args))
        if type(value) not in (type(None),bool,int,float,str,list,tuple,dict):
            return None
        return "devuelve "+repr(value)[:90]
    except Exception as e:
        return "lanza "+type(e).__name__
def alternatives(value):
    if type(value) in (int,float):
        return [0,-1,True,False,0.5,None]
    if type(value) in (list,tuple):
        make=type(value)
        return [make(),make([0]),make([True,*value[1:]]),make([None,*value[1:]]),None]
    if type(value) is str:
        return ["",None,0]
    return [None]
changes=[]
for name,seed in examples.items():
    if not callable(old.get(name)) or not callable(new.get(name)):
        continue
    cases=[seed]
    for i,value in enumerate(seed):
        cases.extend(seed[:i]+[v]+seed[i+1:] for v in alternatives(value))
    for args in cases:
        previous=outcome(old[name],args)
        current=outcome(new[name],args)
        if previous is not None and current is not None and previous!=current:
            change=f"{name}{tuple(args)!r} · {previous} → {current}"
            if change not in changes:
                changes.append(change)
print("COMPARACION_LOCAL="+json.dumps(changes[:18],ensure_ascii=False))
'''
    try:
        result=tools.calculate(program)
        if result.startswith("Salida 0\n"):
            return "\n".join(json.loads(result.rsplit("COMPARACION_LOCAL=",1)[1]))[:1800]
    except (OSError,ValueError,RuntimeError,IndexError):
        pass
    return ""


def runner(path,script):
    try:
        tree=ast.parse(path.read_text(encoding="utf-8-sig"))
    except (OSError,ValueError,SyntaxError):
        return ""
    lines={n.lineno for n in ast.walk(tree) if isinstance(n,ast.Assert)}
    discover=path.stem.startswith(("test_","prueba_")) or path.stem.endswith("_test")
    functions=[n.name for n in tree.body if discover and isinstance(n,ast.FunctionDef) and n.name.startswith("test_")]
    if not lines and not functions:
        return ""
    return f"""import runpy, sys
path={script!r}
assert_lines={lines!r}
functions={functions!r}
calls=set()
reached=set()
def trace(frame,event,arg):
    if frame.f_code.co_filename!=path:
        return None
    if event=="call":
        calls.add(frame.f_code.co_name)
    if event=="line" and frame.f_lineno in assert_lines:
        reached.add(frame.f_lineno)
    return trace
sys.argv=[path]
sys.settrace(trace)
try:
    scope=runpy.run_path(path,run_name="__main__")
    for name in functions:
        if name not in calls:
            scope[name]()
finally:
    sys.settrace(None)
if reached:
    print("Comprobaciones ejecutadas ·",len(reached))
"""
