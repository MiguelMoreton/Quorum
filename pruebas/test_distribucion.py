"""Pruebas sin cuenta, descarga de modelos ni conexiones a servidores externos."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from quorum import agente, ajustes, multimedia, rutas
from quorum.herramientas import mcp
from quorum.marca import NOMBRE
from quorum.tema import imagen_quorum


class Distribucion(unittest.TestCase):
    def test_primera_ejecucion_y_ajustes_privados(self):
        with tempfile.TemporaryDirectory() as carpeta:
            base = Path(carpeta)
            ejemplo = base / "config.ejemplo.json"
            shutil.copyfile(rutas.BASE / ejemplo.name, ejemplo)
            original = ejemplo.read_bytes()
            with (patch.object(rutas, "BASE", base),
                  patch.object(ajustes, "BASE", base),
                  patch.object(ajustes, "DATA", base / "datos")):
                opciones = rutas.leer_config()
                self.assertFalse((base / "config.json").exists())
                opciones["model"] = "modelo-de-prueba"
                ajustes.store_settings(opciones)
                self.assertEqual(rutas.leer_config()["model"], "modelo-de-prueba")
                opciones["model"] = "segunda-eleccion"
                ajustes.store_settings(opciones)
                copias = list((base / "datos").glob("config-*.json"))
                self.assertEqual(len(copias), 1)
                self.assertEqual(json.loads(copias[0].read_text("utf8"))["model"], "modelo-de-prueba")
                self.assertEqual(rutas.leer_config()["model"], "segunda-eleccion")
            self.assertEqual(ejemplo.read_bytes(), original)

    def test_recursos_de_escritorio(self):
        self.assertEqual(NOMBRE, "Quórum")
        self.assertEqual(imagen_quorum(32).size, (32, 32))
        with Image.open(rutas.RECURSOS / "quorum.ico") as icono:
            self.assertIn((32, 32), icono.ico.sizes())
        for nombre in ("Inicio.html", "Manual.html"):
            self.assertTrue((rutas.DOCS / nombre).is_file())
        for nombre in ("browser.cjs", "voz.ps1", "ocr.ps1"):
            self.assertTrue((rutas.SCRIPTS / nombre).is_file())
        for nombre in ("Outfit-Bold.ttf", "WorkSans-Regular.ttf", "JetBrainsMono-Regular.ttf"):
            self.assertTrue((rutas.RECURSOS / "fuentes" / nombre).is_file())

    def test_manifiesto_de_audio(self):
        with patch.object(multimedia, "fetch") as descargar:
            multimedia.audio()
        esperados = {"config.json", "tokenizer.json", "vocabulary.txt", "model.bin"}
        self.assertEqual({llamada.args[1].name for llamada in descargar.call_args_list}, esperados)
        for llamada in descargar.call_args_list:
            url, destino, huella = llamada.args
            self.assertEqual(destino.parent, rutas.BASE / "whisper")
            self.assertEqual(url, multimedia.WHISPER + destino.name)
            self.assertEqual(len(huella), 64 if destino.name == "model.bin" else 40)

    def test_modelo_automatico_y_explicito_de_codex(self):
        with tempfile.TemporaryDirectory() as carpeta:
            cli = Path(carpeta) / "codex.exe"
            cli.touch()
            estado = subprocess.CompletedProcess([], 0, b"Logged in using ChatGPT", b"")
            evento = {"type": "item.completed", "item": {"type": "agent_message", "text": "Listo"}}
            cierre = {"type": "turn.completed", "usage": {}}
            flujo = "\n".join(json.dumps(x) for x in (evento, cierre)).encode()
            respuesta = subprocess.CompletedProcess([], 0, flujo, b"")
            for modelo in ("auto", "modelo-de-prueba"):
                with (self.subTest(modelo=modelo), patch.object(agente, "CLI", cli),
                      patch.object(agente, "quota", return_value={}),
                      patch.object(agente.sp, "run", side_effect=[estado, respuesta]) as ejecutar):
                    mensaje, _ = agente.advanced(modelo, "Prueba", "medium")
                    self.assertEqual(mensaje, "Listo")
                    argumentos = ejecutar.call_args.args[0]
                    if modelo == "auto":
                        self.assertNotIn("-m", argumentos)
                    else:
                        self.assertEqual(argumentos[argumentos.index("-m") + 1], modelo)

    def test_mcp_local_desde_otra_carpeta(self):
        original = Path.cwd()
        with tempfile.TemporaryDirectory() as carpeta:
            try:
                os.chdir(carpeta)
                tablas = json.loads(mcp({}, "tabla", {"csv": "mes,valor\nenero,2"}))
            finally:
                os.chdir(original)
        self.assertEqual(tablas, [{"mes": "enero", "valor": "2"}])


if __name__ == "__main__":
    unittest.main()
