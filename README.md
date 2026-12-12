# Quórum

<img src="recursos/quorum.png" alt="Símbolo de Quórum" width="64" height="64">

Quórum es un asistente de escritorio para Windows. Usa Ollama para trabajar con modelos locales y permite delegar tareas en Codex. Desde el mismo chat puedes investigar en la web, consultar documentos, programar y ver tablas y gráficas. Cada proyecto tiene su propio historial.

## Primer arranque

1. En **Windows x64**, instala Python 3.13 con Tcl/Tk, [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org/) 20 o posterior con npm y [Ollama](https://ollama.com/). La navegación usa Microsoft Edge o, si falta, Google Chrome.
2. Descarga o clona este repositorio en una carpeta donde puedas escribir. Ejecuta `Preparar.cmd` y elige **2** para instalar las dependencias de Python y Node fijadas en el proyecto.
3. Ejecuta `Abrir.cmd`. En **Ajustes** elige las etiquetas de los modelos que tengas en Ollama. Si necesitas descargarlos, la opción **3** de `Preparar.cmd` recupera las etiquetas que hayas configurado. El modelo se carga al enviar el primer mensaje.
4. Si quieres un acceso de escritorio y menú Inicio, elige la opción **1**. Las opciones **4** y **5** preparan el dictado y la generación de imágenes. La opción **6** abre el inicio de sesión oficial de Codex para usar los modos híbridos con tu cuenta.

## Modos

| Modo | Cómo trabaja |
| --- | --- |
| Híbrido automático | El modelo local responde y puede pedir a Codex un plan o una revisión con tu autorización. |
| Local conectado | La inferencia se hace en Ollama. El chat conserva búsqueda, navegación y los MCP autorizados. |
| Máxima inteligencia | Prioriza la planificación y revisión con Codex y utiliza el modelo local para ejecutar los pasos. |
| Sin conexión | Usa modelos y herramientas locales. Puedes trabajar con archivos y con los modelos previamente descargados. |

## Configuración y datos

La primera ejecución lee `config.ejemplo.json`. Al guardar en **Ajustes**, Quórum crea un `config.json` privado. El valor `auto` del modelo avanzado deja que Codex elija su modelo predeterminado. Si un MCP requiere un token, indica el nombre de la variable de entorno donde lo guardas.

| Carpeta | Contenido |
| --- | --- |
| `quorum/` | Aplicación, interfaz, agente, herramientas y clientes MCP. |
| `recursos/` | Logotipo, tipografías con sus licencias e instrucciones del modelo. |
| `scripts/` | Integración con el navegador, OCR, voz y accesos de Windows. |
| `docs/` | Guía de uso y manual de configuración y recuperación. |
| `pruebas/` | Pruebas de la distribución, componentes e integraciones. |

Al usar Quórum se crean `datos/` para el historial y las copias de configuración, y `Proyectos/` para tus archivos. Git ignora ambas carpetas, la configuración privada, los entornos y los modelos descargados.

## Comprobaciones

Con las dependencias instaladas, ejecuta este comando desde la raíz.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest pruebas.test_distribucion
```

Las comprobaciones con servicios reales se lanzan por separado. `pruebas\Verificar_Internet.cmd` realiza consultas públicas y `pruebas\Verificar_Plus.cmd` solicita autorización para usar tu cuenta de Codex.

La interfaz abre la [guía de uso](docs/Inicio.html). El [manual](docs/Manual.html) explica cómo configurar los modelos y MCP, localizar el historial y preparar una copia de seguridad.
