"""Regresiones para turnos de edición, lectura y verificación locales."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from quorum import herramientas, revision
from quorum.agente import Agent, MODES, native_tests_passed
from quorum.herramientas import Tools


def llamada(nombre, **params):
    return {"tool_calls": [{"function": {"name": nombre, "arguments": params}}]}


class ProgresoLocal(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "proyecto"
        self.root.mkdir()
        self.agent = Agent(Path(temp.name) / "estado")
        self.addCleanup(self.agent.db.close)
        self.agent.cfg["steps"] = 20
        self.enterContext(patch.object(herramientas, "DATA", Path(temp.name) / "estado"))
        self.engine = self.agent.engine
        self.review = self.enterContext(patch.object(revision, "review", return_value=("listo", "Correcto")))

    def turno(self, responder, query="Revisa el módulo y comprueba el resultado."):
        def chat(messages, tools, **kwargs):
            names = {tool["function"]["name"] for tool in tools}
            return {"model": "local", "message": responder(messages, names)}
        self.engine.chat = chat
        return self.agent.task(self.root, "prueba", MODES[1], "Automático", query,
                               lambda _: None, lambda _: False)

    def test_ciclo_intercalado_termina_con_respuesta(self):
        (self.root / "modulo.py").write_text("x=4\n" * 1900, encoding="utf8")
        ciclo = [llamada("locate", query="modulo"), llamada("files", path="modulo.py"),
                 llamada("files", path="modulo.py", offset=3400),
                 llamada("files", path="modulo.py", page=1, offset=6800)]
        pasos = []
        def responder(messages, names):
            pasos.append(names)
            if not names:
                return {"content": "Confirmado en el módulo."}
            return ciclo[(len(pasos)-1) % len(ciclo)]
        self.assertEqual(self.turno(responder), "Confirmado en el módulo.")
        self.assertLessEqual(len(pasos), 10)
        self.assertNotIn("locate", pasos[-2])
        self.assertNotIn("files", pasos[-2])
        self.assertIn("test_python", pasos[-2])
        self.review.assert_called_once()

    def test_paginacion_avanza_y_admite_cambios(self):
        path = self.root / "datos.txt"
        path.write_text("x" * 28000, encoding="utf8")
        pasos = []
        def responder(messages, names):
            self.assertIn("files", names)
            pasos.append(messages[-1]["content"].split("\n")[0])
            if len(pasos) == 10:
                path.write_text("versión nueva", encoding="utf8")
            if len(pasos) == 11:
                self.assertIn("versión nueva", messages[-1]["content"])
                return {"content": "Listo"}
            return llamada("files", path="datos.txt")
        self.assertEqual(self.turno(responder), "Listo")
        for i in range(9):
            self.assertIn("Desde " + str(i * 3400) + " ·", pasos[i+1])

    def test_repeticiones_no_impiden_un_cambio_util(self):
        (self.root / "fuente.txt").write_text("valor", encoding="utf8")
        def responder(messages, names):
            if (self.root / "resultado.txt").exists():
                return {"content": "Guardado."}
            if "files" in names:
                return llamada("files", path="fuente.txt")
            return llamada("save", path="resultado.txt", text="valor")
        answer = self.turno(responder, "Lee fuente.txt y crea resultado.txt con su valor.")
        self.assertEqual(answer, "Guardado.")
        self.assertEqual((self.root / "resultado.txt").read_text(encoding="utf8"), "valor")

    def test_auxiliar_retirado_no_impide_verificar_el_modulo(self):
        modulo = self.root / "total.py"
        auxiliar = self.root / "_tmp_test.py"
        pasos = iter([
            llamada("save", path=modulo.name, text="def total(n): return 2*n"),
            llamada("save", path=auxiliar.name, text="import tkinter"),
            llamada("test_python", path=auxiliar.name),
            {"content":"Primera revisión"},
            llamada("test_python", path=modulo.name, code="from total import total\nassert total(0)==0\nassert total(7)==14"),
            {"content":"Verificado"}
        ])
        def responder(messages, names):
            msg = next(pasos)
            if msg.get("content") == "Primera revisión":
                auxiliar.unlink()
            return msg
        self.assertEqual(self.turno(responder), "Verificado")
        self.assertEqual(list(self.root.iterdir()), [modulo])
        self.assertEqual([row["file"] for row in self.review.call_args.args[-1]], [modulo.name])
        dictamen = [v for k,v in self.agent.recent("prueba") if k == "revision"]
        self.assertEqual([v["estado"] for v in dictamen], ["corregir", "listo"])
        self.assertNotIn("WinError", dictamen[0]["motivo"])

    def test_entregable_perdido_no_se_da_por_correcto(self):
        def responder(messages, names):
            if not self.agent.db.execute("SELECT 1 FROM events WHERE kind='action'").fetchone():
                return llamada("save", path="entrega.txt", text="prueba")
            (self.root / "entrega.txt").unlink(missing_ok=True)
            return {"content":"Hecho"}
        answer = self.turno(responder, "Crea entrega.txt")
        self.assertIn("pendiente", answer.lower())
        self.review.assert_not_called()

    def test_se_respetan_los_archivos_existentes(self):
        pasos = iter([llamada("save", path="_aux.py", text="print(42)"), {"content":"Fin"}])
        self.turno(lambda *_: next(pasos), "Usa los mismos archivos. No crees nuevos.")
        self.assertFalse((self.root / "_aux.py").exists())
        actions = [v for k, v in self.agent.recent("prueba") if k == "action"]
        self.assertEqual(len(actions), 1)
        self.assertFalse(actions[0]["ok"])
        self.assertIn("test_python", actions[0]["result"])

    def test_native_unittest_requiere_resultados(self):
        args = ["python", "-c", "import unittest; unittest.main()"]
        self.assertFalse(native_tests_passed(args, "Salida 0\nimportado"))
        self.assertFalse(native_tests_passed(args, "Salida 0\nRan 0 tests in 0.0s\n\nOK"))
        self.assertTrue(native_tests_passed(args, "Salida 0\nRan 2 tests in 0.1s\r\n\r\nOK\r\n"))

    def test_borrar_auxiliar_no_oculta_asercion_fallida(self):
        fallo = self.root / "_aux.py"
        pasos = iter([llamada("save", path="suma.py", text="def f(): return 1"),
                      llamada("save", path=fallo.name, text="from suma import f\nassert f()==2"),
                      llamada("test_python", path=fallo.name),
                      llamada("test_python", path="suma.py", code="from suma import f\nassert f()==1")])
        def responder(messages, names):
            msg = next(pasos, None)
            if msg is None:
                fallo.unlink(missing_ok=True)
                return {"content":"Todo correcto"}
            return msg
        answer = self.turno(responder)
        self.assertIn("pendiente", answer.lower())
        self.assertIn("AssertionError", answer)
        self.review.assert_not_called()

    def test_codigo_en_memoria_y_busqueda_por_linea(self):
        folder = self.root / "src"
        folder.mkdir()
        module = folder / "numeros.py"
        module.write_text("x=0\ndef doble(n): return 2*n", encoding="utf8")
        tools = Tools(self.root, True, {}, lambda _: False, None)
        line = tools.files("src/numeros.py", find="DOBLE")
        self.assertIn("2: def doble", line)
        self.assertNotIn("x=0", line)
        for code in ("print(42)", "from numeros import doble\nassert doble(7)==0"):
            tools.test_python("src/numeros.py", code=code)
            self.assertFalse(tools.last_tested)
        result = tools.test_python("src/numeros.py", code="from numeros import doble\nassert doble(7)==14")
        self.assertIn("Comprobaciones ejecutadas · 1", result)
        self.assertTrue(tools.last_tested)
        self.assertNotIn(module, tools.verified_scripts)
        self.assertEqual(list(folder.iterdir()), [module])


if __name__ == "__main__":
    unittest.main()
