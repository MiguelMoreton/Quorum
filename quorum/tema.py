"""Tema «Cobalto» de la ventana del asistente.

Reproduce el diseño de referencia: barra lateral azul cobalto con el historial agrupado por días,
zona principal en blanco cálido, símbolo Quórum con ondas de líneas finas en la pantalla de inicio,
titular en azul marino con la última palabra resaltada, redactor blanco con sombra suave e ideas en
tarjetas. Tipografía Outfit (títulos) con Work Sans (texto); las fuentes están en la carpeta «fuentes»
con su licencia OFL y solo se cargan para este programa.
Solo cambia la apariencia: los controles se comportan igual que antes.
"""
import ctypes
from functools import lru_cache
import math
import re
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from quorum.rutas import RECURSOS
from quorum.marca import NOMBRE
from tkinter import ttk

CARPETA_FUENTES = RECURSOS / "fuentes"
FUENTES_WINDOWS = Path(r"C:\Windows\Fonts")

C = {
    "fondo": "#FBF9F7",        # zona principal: blanco cálido
    "superficie": "#FFFFFF",   # redactor, tarjetas y hoja de autorización
    "elevado": "#FFFFFF",      # listas desplegables
    "relleno": "#F3F6FC",      # detalle de la autorización y código
    "chat": "#FBF9F7",         # fondo de la conversación
    "separador": "#E3E7F0",
    "borde": "#D4DBEA",
    "texto": "#0B1B5E",        # azul marino de los titulares
    "suave": "#1F2A52",        # texto de las respuestas
    "secundario": "#586380",
    "marcador": "#6B7385",     # texto de ayuda del campo vacío
    "desactivado": "#A3AABD",
    "acento": "#2563EB",
    "acento_claro": "#1D4ED8",
    "burbuja": "#2563EB",      # tus mensajes
    "fucsia": "#7C3AED",
    "cian": "#0284C7",
    "enlace": "#1D4ED8",
    "peligro": "#DC2626",
    "exito": "#059669",
    "aviso": "#D97706",
    "seleccion": "#DBEAFE",
    # Barra lateral
    "lateral": "#1539A3",
    "lateral_sobre": "#1E45B5",
    "lateral_activo": "#2B56C9",
    "lateral_texto": "#FFFFFF",
    "lateral_item": "#E4ECFF",
    "lateral_suave": "#BFD0FA",
    "lateral_apagado": "#8FA6E6",
    "lateral_linea": "#3A60D0",
    "nuevo": "#EAF0FE",
    "marino": "#0A1A78",
}
AURORA = ("#2563EB", "#3B82F6", "#7C3AED")      # puntos de «pensando»
TEXTO_AURORA = ("#1D5FE0", "#2F86FF")           # palabra resaltada del titular
ENVIAR = ("#2463F0", "#1440CF")
ANILLO = (37, 99, 235, 120)                     # anillo de foco
ANILLO_LATERAL = (255, 255, 255, 190)           # anillo de foco sobre la barra azul
PAD_BURBUJA = 15                                # margen interior lateral de tus mensajes


_fuentes_cargadas = False


def preparar():
    """Antes de crear la ventana: nitidez en pantallas con escala y fuentes propias del asistente."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass
    _carga_fuentes()


def _carga_fuentes():
    global _fuentes_cargadas
    if _fuentes_cargadas:
        return
    _fuentes_cargadas = True
    try:
        agrega = ctypes.windll.gdi32.AddFontResourceExW
    except (AttributeError, OSError):
        return
    agrega.argtypes = (ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p)
    for archivo in sorted(CARPETA_FUENTES.glob("*.ttf")):
        agrega(str(archivo), 0x10, None)  # FR_PRIVATE: no se instalan en Windows


def escala(root):
    return max(1.0, root.winfo_fpixels("1i") / 96.0)


def _fuentes(root):
    familias = set(tkfont.families(root))

    def elige(*nombres):
        return next((n for n in nombres if n in familias), nombres[-1])

    titulo = elige("Outfit", "Segoe UI Variable Display", "Segoe UI")
    texto = elige("Work Sans", "Segoe UI Variable Text", "Segoe UI")
    mono = elige("JetBrains Mono", "Cascadia Mono", "Consolas")
    return {
        "cuerpo": (texto, 10), "negrita": (texto, 10, "bold"), "pie": (texto, 9), "aviso": (texto, 9),
        "chat": (texto, 11), "chat_negrita": (texto, 11, "bold"), "entrada": (texto, 11), "mono": (mono, 10),
        "nombre": (titulo, 10, "bold"), "titulo": (titulo, 15, "bold"), "hoja": (titulo, 17, "bold"),
        "grande": (titulo, 24, "bold"), "diminuta": ("Arial", 1),
        "marca": (titulo, 17, "bold"), "seccion": (titulo, 12), "grupo": (texto, 10, "bold"),
        "lateral": (texto, 10), "idea": (texto, 10), "nuevo": (texto, 11, "bold"), "boton": (texto, 10),
        "enviar": (titulo, 11, "bold"), "conversacion": (titulo, 12, "bold"),
    }


# ---------------------------------------------------------------- colores y dibujo

def _rgba(color, alfa=None):
    if isinstance(color, tuple):
        return color if len(color) == 4 else (*color, 255 if alfa is None else alfa)
    color = color.lstrip("#")
    return (int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16), 255 if alfa is None else alfa)


def _mezcla(colores, t):
    cs = [_rgba(c) for c in colores]
    if len(cs) == 1:
        return cs[0]
    t = min(1.0, max(0.0, t)) * (len(cs) - 1)
    i = min(int(t), len(cs) - 2)
    f = t - i
    a, b = cs[i], cs[i + 1]
    return tuple(int(round(a[j] + (b[j] - a[j]) * f)) for j in range(4))


def _hex(color):
    r, g, b, _ = _rgba(color)
    return f"#{r:02X}{g:02X}{b:02X}"


def _sobre(fondo, capa):
    """Color resultante de una capa translúcida sobre un fondo opaco."""
    f, c = _rgba(fondo), _rgba(capa)
    a = c[3] / 255
    return _hex(tuple(int(round(f[i] * (1 - a) + c[i] * a)) for i in range(3)))


def _degradado(ancho, alto, colores, modo="h"):
    """Degradado horizontal (h), vertical (v) o diagonal (d)."""
    from PIL import Image, ImageChops
    base = Image.linear_gradient("L")
    hor = base.transpose(Image.Transpose.TRANSPOSE).resize((max(1, ancho), max(1, alto)), Image.BILINEAR)
    ver = base.resize((max(1, ancho), max(1, alto)), Image.BILINEAR)
    rampa = hor if modo == "h" else ver if modo == "v" else ImageChops.add(hor, ver, scale=2.0)
    tabla = [_mezcla(colores, i / 255) for i in range(256)]
    return Image.merge("RGBA", [rampa.point([t[j] for t in tabla]) for j in range(4)])


class _Pintor:
    """Dibuja a escala 4 y reduce, para curvas suaves. Conserva las imágenes creadas."""

    def __init__(self, root, S):
        self.root, self.S = root, S
        self.imagenes = []

    def px(self, n):
        return max(1, int(round(n * self.S)))

    def foto(self, im):
        from PIL import ImageTk
        foto = ImageTk.PhotoImage(im, master=self.root)
        self.imagenes.append(foto)
        return foto

    def lienzo(self, ancho, alto, dibujar, k=4):
        from PIL import Image
        im = Image.new("RGBA", (ancho * k, alto * k), (0, 0, 0, 0))
        im = dibujar(im, k) or im
        return im.resize((ancho, alto), Image.LANCZOS)

    def ampliar(self, im, borde, ancho, alto):
        """Estira la franja central (uniforme) de una imagen de nueve partes hasta ancho x alto."""
        from PIL import Image
        bx, by = (borde, borde) if isinstance(borde, int) else (borde[0], borde[1])
        w, h = im.size
        bx, by = max(1, min(bx, w // 2 - 1)), max(1, min(by, h // 2 - 1))
        ancho, alto = max(ancho, w), max(alto, h)
        fila = Image.new("RGBA", (ancho, h), (0, 0, 0, 0))
        fila.paste(im.crop((0, 0, bx, h)), (0, 0))
        fila.paste(im.crop((bx, 0, w - bx, h)).resize((ancho - 2 * bx, h), Image.NEAREST), (bx, 0))
        fila.paste(im.crop((w - bx, 0, w, h)), (ancho - bx, 0))
        salida = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
        salida.paste(fila.crop((0, 0, ancho, by)), (0, 0))
        salida.paste(fila.crop((0, by, ancho, h - by)).resize((ancho, alto - 2 * by), Image.NEAREST), (0, by))
        salida.paste(fila.crop((0, h - by, ancho, h)), (0, alto - by))
        return salida

    def forma(self, r, relleno, linea=None, anillo=None, margen=0, brillo=None, ancho=None, alto=None,
              modo="v", grosor=1):
        """Rectángulo redondeado (medidas lógicas). relleno: color o lista de colores para un degradado."""
        R, M = self.px(r), (self.px(margen) if margen else 0)
        lado = 2 * (R + M) + 4
        W, H = (self.px(ancho) if ancho else lado), (self.px(alto) if alto else lado)

        def dibujar(im, k):
            from PIL import Image, ImageDraw, ImageFilter
            caja = (M * k, M * k, (W - M) * k - 1, (H - M) * k - 1)
            if brillo:
                capa = Image.new("RGBA", im.size, (0, 0, 0, 0))
                ImageDraw.Draw(capa).rounded_rectangle(caja, radius=R * k, fill=_rgba(brillo))
                im = Image.alpha_composite(im, capa.filter(ImageFilter.GaussianBlur(max(1, M) * k * 0.55)))
            d = ImageDraw.Draw(im)
            if anillo:
                a = self.px(3) * k
                d.rounded_rectangle((caja[0] - a, caja[1] - a, caja[2] + a, caja[3] + a), radius=R * k + a,
                                    outline=_rgba(anillo), width=a)
            ancho_linea = max(1, int(round(grosor * self.S * k)))
            if isinstance(relleno, list):
                mascara = Image.new("L", im.size, 0)
                ImageDraw.Draw(mascara).rounded_rectangle(caja, radius=R * k, fill=255)
                lleno = Image.new("RGBA", im.size, (0, 0, 0, 0))
                lleno.paste(_degradado(caja[2] - caja[0] + 1, caja[3] - caja[1] + 1, relleno, modo), (caja[0], caja[1]))
                im.paste(lleno, (0, 0), mascara)
                if linea:
                    ImageDraw.Draw(im).rounded_rectangle(caja, radius=R * k, outline=_rgba(linea), width=ancho_linea)
            else:
                d.rounded_rectangle(caja, radius=R * k, fill=_rgba(relleno),
                                    outline=_rgba(linea) if linea else None, width=ancho_linea if linea else 0)
            return im
        return self.lienzo(W, H, dibujar)


# ---------------------------------------------------------------- piezas gráficas

def _ruta_iconos():
    return next((p for p in (FUENTES_WINDOWS / "SegoeIcons.ttf", FUENTES_WINDOWS / "segmdl2.ttf") if p.exists()), None)


def _ruta_titulos():
    propia = CARPETA_FUENTES / "Outfit-Bold.ttf"
    return propia if propia.exists() else FUENTES_WINDOWS / "segoeuib.ttf"


def _glifo(P, ruta, codigo, color, tam=15, hueco=7):
    """Icono de Segoe Fluent Icons con un hueco a la derecha para separarlo del texto."""
    from PIL import Image, ImageDraw, ImageFont
    n = P.px(tam)
    W, H = n + (P.px(hueco) if hueco else 0) + P.px(1), n + P.px(2)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fuente = ImageFont.truetype(str(ruta), n)
    ImageDraw.Draw(im).text((n / 2 + P.px(1), H / 2), chr(codigo), font=fuente, fill=_rgba(color), anchor="mm")
    return im


@lru_cache(maxsize=1)
def _simbolo_quorum():
    from PIL import Image
    with Image.open(RECURSOS / "quorum.png") as archivo:
        return archivo.convert("RGBA")


def imagen_quorum(lado, placa=True):
    """Adapta el mismo símbolo a fondos claros, a la barra lateral y a Windows."""
    from PIL import Image, ImageDraw
    simbolo = _simbolo_quorum()
    if not placa:
        return simbolo.resize((lado, lado), Image.Resampling.LANCZOS)
    # El recuadro celeste conserva el contraste en las barras claras y oscuras.
    dimension = max(256, lado)
    imagen = Image.new("RGBA", (dimension, dimension))
    ImageDraw.Draw(imagen).rounded_rectangle(
        (0, 0, dimension - 1, dimension - 1), radius=round(dimension * 0.23), fill="#C9E5FE")
    margen = round(dimension * 0.078)
    ancho = dimension - 2 * margen
    imagen.alpha_composite(simbolo.resize((ancho, ancho), Image.Resampling.LANCZOS), (margen, margen))
    return imagen.resize((lado, lado), Image.Resampling.LANCZOS)


def _insignia(P, ruta, codigo, tam=42):
    """Círculo con degradado y un icono blanco (hoja de autorización)."""
    from PIL import Image, ImageDraw, ImageFont
    D = P.px(tam)

    def dibujar(im, k):
        lado = D * k
        cuerpo = _degradado(lado, lado, V["insignia"], "d")
        mascara = Image.new("L", cuerpo.size, 0)
        ImageDraw.Draw(mascara).ellipse((0, 0, lado - 1, lado - 1), fill=255)
        im.paste(cuerpo, (0, 0), mascara)
        fuente = ImageFont.truetype(str(ruta), int(lado * 0.46))
        ImageDraw.Draw(im).text((lado / 2, lado / 2), chr(codigo), font=fuente, fill=(255, 255, 255, 255), anchor="mm")
        return im
    return P.lienzo(D, D, dibujar)


def _punto(P, color, tam=8, hueco=6, brillo=False):
    D, G = P.px(tam), P.px(hueco)
    H = D + (P.px(6) if brillo else 0)

    def dibujar(im, k):
        from PIL import Image, ImageDraw, ImageFilter
        y0 = (H - D) * k / 2
        if brillo:
            capa = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(capa).ellipse((0, y0, D * k, y0 + D * k), fill=_rgba(color, 170))
            im = Image.alpha_composite(im, capa.filter(ImageFilter.GaussianBlur(D * k * 0.35)))
        ImageDraw.Draw(im).ellipse((0, y0, D * k - 1, y0 + D * k - 1), fill=_rgba(color))
        return im
    return P.lienzo(D + G, H, dibujar)


def _texto_degradado(P, texto, puntos, colores, prefijo="", brillo=False):
    """Texto con degradado aurora; el prefijo, si lo hay, va en blanco."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    tam = int(round(puntos * 96 / 72 * P.S))
    fuente = ImageFont.truetype(str(_ruta_titulos()), tam)
    asc, desc = fuente.getmetrics()
    margen = int(tam * 0.55) if brillo else P.px(2)
    wp, wt = fuente.getlength(prefijo), fuente.getlength(texto)
    W, H = int(math.ceil(wp + wt)) + 2 * margen, asc + desc + 2 * margen
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    mascara = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mascara).text((margen + wp, margen), texto, font=fuente, fill=255)
    if brillo:
        halo = _degradado(W, H, colores, "h")
        halo.putalpha(mascara.filter(ImageFilter.GaussianBlur(tam * 0.4)).point(lambda v: int(v * V["brillo_texto"])))
        im = Image.alpha_composite(im, halo)
    color = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    color.paste(_degradado(max(1, int(math.ceil(wt))), H, colores, "h"), (int(margen + wp), 0))
    im.paste(color, (0, 0), mascara)
    if prefijo:
        ImageDraw.Draw(im).text((margen, margen), prefijo, font=fuente, fill=_rgba(C["texto"]))
    return im


def _tapa(P, ancho, radio, arriba):
    """Parte superior o inferior redondeada de una burbuja (medidas en píxeles reales)."""
    color = _rgba(C["burbuja"])

    def dibujar(im, k):
        from PIL import ImageDraw
        d = ImageDraw.Draw(im)
        W, H = ancho * k, radio * k
        if arriba:
            d.rounded_rectangle((0, 0, W - 1, 2 * H), radius=H, fill=color)
        else:
            d.rounded_rectangle((0, -H, W - 1, H - 1), radius=H, fill=color)
            cola = max(2, H // 3)  # esquina inferior derecha casi recta, como una cola de mensaje
            d.rounded_rectangle((W - H - cola, -H, W - 1, H - 1), radius=cola, fill=color)
    return P.lienzo(ancho, radio, dibujar)


def _interruptor(P, encendido, activo=True, foco=False):
    W, H, G = P.px(42), P.px(26), P.px(8)

    def dibujar(im, k):
        from PIL import Image, ImageDraw
        m = P.px(3) * k
        caja = (m, m, W * k - m - 1, H * k - m - 1)
        alto = caja[3] - caja[1]
        d = ImageDraw.Draw(im)
        if foco:
            a = P.px(2) * k
            d.rounded_rectangle((caja[0] - a, caja[1] - a, caja[2] + a, caja[3] + a), radius=alto / 2 + a,
                                outline=ANILLO, width=a)
        if encendido:
            mascara = Image.new("L", im.size, 0)
            ImageDraw.Draw(mascara).rounded_rectangle(caja, radius=alto / 2, fill=255 if activo else 110)
            lleno = Image.new("RGBA", im.size, (0, 0, 0, 0))
            lleno.paste(_degradado(caja[2] - caja[0] + 1, alto + 1, list(V["interruptor"]), "h"), (caja[0], caja[1]))
            im.paste(lleno, (0, 0), mascara)
            d = ImageDraw.Draw(im)
        else:
            d.rounded_rectangle(caja, radius=alto / 2, fill=V["pista"][0] if activo else V["pista"][1],
                                outline=V["pista"][2] if activo else V["pista"][3], width=k)
        b = P.px(3) * k
        diam = alto - 2 * b
        x = caja[2] - b - diam if encendido else caja[0] + b
        perilla = (255, 255, 255, 255 if activo else 130) if encendido else _rgba(V["perilla"], 255 if activo else 150)
        if not encendido:
            d.ellipse((x, caja[1] + b + k, x + diam, caja[1] + b + diam + k), fill=(11, 27, 94, 40 if activo else 18))
        d.ellipse((x, caja[1] + b, x + diam, caja[1] + b + diam), fill=perilla)
        return im
    from PIL import Image
    base = P.lienzo(W, H, dibujar)
    con_hueco = Image.new("RGBA", (W + G, H), (0, 0, 0, 0))
    con_hueco.paste(base, (0, 0))
    return con_hueco


def _parar(P, color, tam=15, hueco=7):
    """Icono de detener: círculo con un cuadrado redondeado dentro."""
    n = P.px(tam)
    W, H = n + P.px(hueco) + P.px(1), n + P.px(2)

    def dibujar(im, k):
        from PIL import ImageDraw
        d = ImageDraw.Draw(im)
        x0, y0 = P.px(1) * k, (H - n) * k / 2
        lado = n * k
        d.ellipse((x0 + k, y0 + k, x0 + lado - k, y0 + lado - k), outline=_rgba(color), width=max(k, int(1.5 * P.S * k)))
        c = lado * 0.3
        d.rounded_rectangle((x0 + c, y0 + c, x0 + lado - c, y0 + lado - c), radius=lado * 0.07, fill=_rgba(color))
    return P.lienzo(W, H, dibujar)


def _chevron(P, color):
    def dibujar(im, k):
        from PIL import ImageDraw
        s = P.S * k
        ImageDraw.Draw(im).line([(8 * s, 7 * s), (12 * s, 11 * s), (16 * s, 7 * s)], fill=_rgba(color),
                                width=max(1, int(1.8 * s)), joint="curve")
    return P.lienzo(P.px(24), P.px(18), dibujar)


def _pulgar(P, color):
    def dibujar(im, k):
        from PIL import ImageDraw
        s = P.S * k
        ImageDraw.Draw(im).rounded_rectangle((3 * s, 0, 7 * s - 1, 30 * s - 1), radius=2 * s, fill=_rgba(color))
    return P.lienzo(P.px(10), P.px(30), dibujar)


def _suave(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def _marca(P):
    """Dibuja el nombre de la aplicación junto al símbolo de la barra lateral."""
    from PIL import Image, ImageDraw, ImageFont
    tam = int(round(19 * 96 / 72 * P.S))
    fuente = ImageFont.truetype(str(_ruta_titulos()), tam)
    x0, y0, x1, y1 = fuente.getbbox(NOMBRE)
    margen = P.px(2)
    im = Image.new("RGBA", (x1-x0+2*margen, y1-y0+2*margen))
    ImageDraw.Draw(im).text((margen-x0, margen-y0), NOMBRE, font=fuente, fill=C["lateral_texto"])
    return im


def _titular(P, normal, resaltado, puntos=28):
    """Titular de la pantalla de inicio: azul marino con la última palabra en azul brillante."""
    from PIL import Image, ImageDraw, ImageFont
    tam = int(round(puntos * 96 / 72 * P.S))
    fuente = ImageFont.truetype(str(_ruta_titulos()), tam)
    asc, desc = fuente.getmetrics()
    m = P.px(2)
    wn, wr = fuente.getlength(normal), fuente.getlength(resaltado)
    W, H = int(math.ceil(wn + wr)) + 2 * m, asc + desc + 2 * m
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((m, m), normal, font=fuente, fill=_rgba(C["texto"]))
    mascara = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mascara).text((m + wn, m), resaltado, font=fuente, fill=255)
    color = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    color.paste(_degradado(max(1, int(math.ceil(wr))), H, TEXTO_AURORA, "h"), (int(m + wn), 0))
    im.paste(color, (0, 0), mascara)
    return im


def _avatar(P, tam=26, hueco=10):
    """Logotipo pequeño que acompaña a las respuestas del asistente."""
    from PIL import Image
    logo = imagen_quorum(P.px(tam))
    im = Image.new("RGBA", (logo.width + P.px(hueco), logo.height), (0, 0, 0, 0))
    im.paste(logo, (0, 0))
    return im


def _flecha_grupo(P, color, abierta):
    """Flecha de los grupos del historial: hacia abajo si el grupo está abierto."""
    def dibujar(im, k):
        from PIL import ImageDraw
        s = P.S * k
        if abierta:
            puntos = [(5 * s, 7.5 * s), (9.5 * s, 12 * s), (14 * s, 7.5 * s)]
        else:
            puntos = [(7.5 * s, 5 * s), (12 * s, 9.5 * s), (7.5 * s, 14 * s)]
        ImageDraw.Draw(im).line(puntos, fill=_rgba(color), width=max(1, int(1.8 * s)), joint="curve")
    return P.lienzo(P.px(22), P.px(19), dibujar)


def _ondas(ancho, alto, S):
    """Dos cintas de líneas finas que se retuercen; devuelve la máscara (L) ya desvanecida por los lados."""
    from PIL import Image, ImageChops, ImageDraw
    k = 2
    W, H = ancho * k, alto * k
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    grosor = max(1, int(round(0.5 * S * k)))
    pasos = max(90, ancho // 5)
    # centro, amplitud, frecuencia, fase, ancho de la cinta, frecuencia y fase del giro, líneas, intensidad
    cintas = ((0.56, 0.19, 0.85, 3.5, 0.5, 0.9, 0.5, 20, 210),
              (0.50, 0.15, 1.2, 0.8, 0.36, 1.3, 2.1, 16, 150))
    for cy, amp, f, fase, ancho_cinta, f2, fase2, n, intensidad in cintas:
        for i in range(n):
            s = i / (n - 1) * 2 - 1
            puntos = []
            for j in range(pasos + 1):
                t = j / pasos
                y = (cy + amp * math.sin(2 * math.pi * f * t + fase)
                     + s * ancho_cinta * 0.5 * math.sin(2 * math.pi * f2 * t + fase2))
                puntos.append((t * W, y * H))
            d.line(puntos, fill=int(intensidad * (0.45 + 0.55 * (1 - s * s))), width=grosor)
    m = m.resize((ancho, alto), Image.LANCZOS)
    perfil = Image.new("L", (ancho, 1))
    borde = max(1.0, ancho * 0.22)
    perfil.putdata([int(255 * _suave(min(x, ancho - 1 - x) / borde)) for x in range(ancho)])
    return ImageChops.multiply(m, perfil.resize((ancho, alto)))


def _heroe(ancho, alto, S):
    """Ilustración de la pantalla de inicio (píxeles reales) sobre el color de fondo."""
    from PIL import Image
    base = Image.new("RGB", (ancho, alto), _rgba(C["fondo"])[:3])
    color = _degradado(ancho, alto, ("#9FC0FF", "#5E92FF", "#7FA9FF", "#A7C5FF"), "h").convert("RGB")
    base.paste(color, (0, 0), _ondas(ancho, alto, S))
    lado = max(1, round(min(alto, ancho) * 0.89))
    simbolo = imagen_quorum(lado, placa=False)
    base.paste(simbolo, ((ancho - lado) // 2, (alto - lado) // 2), simbolo)
    return base


def heroe(root, ancho, alto):
    """Imagen de Quórum con ondas a la medida pedida. None si falta Pillow."""
    if not getattr(root, "_pintor", None) or ancho < 2 or alto < 2:
        return None
    try:
        from PIL import ImageTk
        return ImageTk.PhotoImage(_heroe(int(ancho), int(alto), root._escala), master=root)
    except (ImportError, OSError, ValueError, tk.TclError):
        return None


# ---------------------------------------------------------------- tema ttk

def _elementos(s, P):
    """Elementos gráficos del tema.

    Tk repite en mosaico la franja central de cada imagen para cubrir el control y, con imágenes
    translúcidas, mezcla cada copia por separado (miles de mezclas por ventana). Por eso cada imagen
    se genera ya ampliada, con su centro uniforme estirado: el control se pinta en una sola pasada.
    Las opciones width y height conservan el tamaño natural pequeño de cada control.
    """
    px = P.px
    BOTON, TARJETA, REDACTOR, HUNDIDO = (px(560), px(80)), (px(1600), px(1000)), (px(1600), px(420)), (px(1400), px(800))

    def crea(nombre, imagenes, borde, grande, especificos=(), **opciones):
        """imagenes: estado -> imagen PIL pequeña. especificos: tuplas (estados..., clave) en orden de prioridad."""
        natural = imagenes["normal"].size
        fotos = {clave: P.foto(P.ampliar(im, borde, *grande) if grande else im) for clave, im in imagenes.items()}
        estados = [tuple(e[:-1]) + (fotos[e[-1]],) for e in especificos]
        s.element_create(nombre, "image", fotos["normal"], *estados, border=borde, width=natural[0],
                         height=natural[1], sticky="nsew", **opciones)

    PULSABLE = (("disabled", "inactivo"), ("pressed", "pulsado"), ("active", "focus", "sobre_foco"),
                ("focus", "foco"), ("active", "sobre"))

    def boton(nombre, estados, r=10, margen=3, anillo=ANILLO, grande=BOTON):
        imgs = {clave: P.forma(r=r, margen=margen, **op) for clave, op in estados.items()}
        imgs["foco"] = P.forma(r=r, margen=margen, anillo=anillo, **estados["normal"])
        imgs["sobre_foco"] = P.forma(r=r, margen=margen, anillo=anillo, **estados["sobre"])
        crea(nombre, imgs, px(r + margen) + 1, grande, PULSABLE, padding=px(margen + 2))

    boton("Asis.Boton", V["boton"])
    boton("Asis.Principal", V["principal"], margen=5)
    boton("Asis.Plano", V["plano"], r=9)
    boton("Asis.Peligro", V["peligro"], r=9)
    boton("Asis.Chip", V["chip"], r=15)
    boton("Asis.Idea", V["idea"], r=16, margen=6, grande=(px(700), px(160)))
    boton("Asis.Nuevo", V["nuevo"], r=13, margen=3, anillo=ANILLO_LATERAL)
    boton("Asis.Lateral", V["lateral"], r=10, margen=2, anillo=ANILLO_LATERAL)

    # Enviar: tamaño fijo con degradado; su centro mide dos píxeles y no llega a repetirse.
    W, H = px(118), px(44)
    enviar = V["enviar"]
    medida = dict(r=13, margen=4, ancho=118, alto=44, modo="v")
    imgs = {clave: P.forma(**medida, **op) for clave, op in enviar.items()}
    imgs["foco"] = P.forma(anillo=ANILLO, **medida, **enviar["normal"])
    imgs["sobre_foco"] = P.forma(anillo=ANILLO, **medida, **enviar["sobre"])
    crea("Asis.Enviar", imgs, (W // 2 - 1, H // 2 - 1, W - W // 2 - 1, H - H // 2 - 1), None, PULSABLE,
         padding=px(6))

    crea("Asis.Campo", {clave: P.forma(r=10, margen=3, **op) for clave, op in V["campo"].items()}, px(13) + 1, BOTON,
         (("disabled", "inactivo"), ("readonly", "focus", "fijo"), ("focus", "foco"), ("hover", "sobre")),
         padding=px(5))
    flecha, flecha_inactiva = P.foto(_chevron(P, C["secundario"])), P.foto(_chevron(P, C["desactivado"]))
    s.element_create("Asis.Flecha", "image", flecha, ("disabled", flecha_inactiva), sticky="")

    crea("Asis.Tarjeta", {"normal": P.forma(r=18, margen=8, relleno=C["superficie"], linea=V["borde_tarjeta"],
                                            brillo=V["sombra"])}, px(26) + 1, TARJETA)
    crea("Asis.Redactor", {"normal": P.forma(r=18, margen=9, relleno=C["superficie"], linea=V["borde_redactor"],
                                             brillo=V["sombra"])}, px(27) + 1, REDACTOR)
    crea("Asis.RedactorFoco", {"normal": P.forma(r=18, margen=9, relleno=C["superficie"], linea=V["borde_foco"],
                                                 grosor=1.4, brillo=V["brillo_foco"])}, px(27) + 1, REDACTOR)
    crea("Asis.Hundido", {"normal": P.forma(r=12, relleno=C["relleno"], linea=V["borde_hundido"])}, px(12) + 1,
         HUNDIDO)
    crea("Asis.Pastilla", {"normal": P.forma(r=13, **V["pastilla"])}, px(13) + 1, BOTON, padding=0)

    off, on, off_i, on_i, off_f, on_f = (P.foto(_interruptor(P, *a)) for a in (
        (False,), (True,), (False, False), (True, False), (False, True, True), (True, True, True)))
    s.element_create("Asis.Interruptor", "image", off, ("disabled", "selected", on_i), ("disabled", off_i),
                     ("selected", "focus", on_f), ("selected", on), ("focus", off_f), sticky="")

    from PIL import Image
    alto_barra = px(1600)
    vacio = tk.PhotoImage(master=P.root, width=px(10), height=alto_barra)
    P.imagenes.append(vacio)
    s.element_create("Asis.Vertical.Scrollbar.trough", "image", vacio, width=px(10), height=px(10), sticky="nsew")
    oculto = Image.new("RGBA", (px(10), px(30)), (0, 0, 0, 0))
    crea("Asis.Vertical.Scrollbar.thumb", {"normal": _pulgar(P, V["pulgar"]), "activo": _pulgar(P, V["pulgar_activo"]),
                                           "oculto": oculto},
         (px(4), px(6)), (px(10), alto_barra), (("disabled", "oculto"), ("pressed", "activo"), ("active", "activo")))
    crea("Asis.Lateral.Vertical.Scrollbar.thumb",
         {"normal": _pulgar(P, V["pulgar_lateral"]), "activo": _pulgar(P, V["pulgar_lateral_activo"]), "oculto": oculto},
         (px(4), px(6)), (px(10), alto_barra), (("disabled", "oculto"), ("pressed", "activo"), ("active", "activo")))

    crea("Asis.Pestana", {clave: P.forma(r=10, margen=2, **op) for clave, op in V["pestana"].items()}, px(12) + 1,
         BOTON, (("selected", "activa"), ("active", "sobre")), padding=px(4))

    # Historial: sin indicador propio; la flecha de cada grupo es la imagen del elemento (ver app.py).
    hueco = P.foto(Image.new("RGBA", (px(2), px(19)), (0, 0, 0, 0)))
    s.element_create("Historial.Treeitem.indicator", "image", hueco, sticky="")


def _disposicion(s):
    def sobre_fondo(elemento, hijos=None, base="Button"):
        nodo = {"sticky": "nsew"}
        if hijos:
            nodo["children"] = hijos
        return [(base + ".background", {"sticky": "nsew", "children": [(elemento, nodo)]})]

    etiqueta = [("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]
    for estilo, elemento in (("TButton", "Asis.Boton"), ("Main.TButton", "Asis.Principal"),
                             ("Send.TButton", "Asis.Enviar"), ("Toolbar.TButton", "Asis.Plano"),
                             ("Header.TButton", "Asis.Plano"), ("Stop.TButton", "Asis.Peligro"),
                             ("Chip.TButton", "Asis.Chip"), ("Idea.TButton", "Asis.Idea"),
                             ("Nuevo.TButton", "Asis.Nuevo"), ("Lateral.TButton", "Asis.Lateral")):
        s.layout(estilo, sobre_fondo(elemento, etiqueta))
    s.layout("TCombobox", sobre_fondo("Asis.Campo", [
        ("Asis.Flecha", {"side": "right", "sticky": ""}),
        ("Combobox.padding", {"expand": "1", "sticky": "nsew",
                              "children": [("Combobox.textarea", {"sticky": "nsew"})]})], "Combobox"))
    s.layout("TEntry", sobre_fondo("Asis.Campo", [
        ("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", {"sticky": "nsew"})]})], "Entry"))
    interruptor = [("Checkbutton.background", {"sticky": "nsew", "children": [
        ("Checkbutton.padding", {"sticky": "nsew", "children": [
            ("Asis.Interruptor", {"side": "left", "sticky": ""}),
            ("Checkbutton.label", {"side": "left", "sticky": "nsew"})]})]})]
    s.layout("TCheckbutton", interruptor)
    s.layout("Composer.TCheckbutton", interruptor)
    for estilo, pulgar in (("Vertical.TScrollbar", "Asis.Vertical.Scrollbar.thumb"),
                           ("Lateral.Vertical.TScrollbar", "Asis.Lateral.Vertical.Scrollbar.thumb")):
        s.layout(estilo, [("Vertical.Scrollbar.background", {"sticky": "nsew", "children": [
            ("Asis.Vertical.Scrollbar.trough", {"sticky": "nsew", "children": [
                (pulgar, {"expand": "1", "sticky": "nsew"})]})]})])
    for estilo, elemento in (("Card.TFrame", "Asis.Tarjeta"), ("Composer.TFrame", "Asis.Redactor"),
                             ("ComposerFocus.TFrame", "Asis.RedactorFoco"), ("Inset.TFrame", "Asis.Hundido")):
        s.layout(estilo, sobre_fondo(elemento, base="Frame"))
    s.layout("Pill.TLabel", sobre_fondo("Asis.Pastilla", [
        ("Label.padding", {"sticky": "nsew", "children": [("Label.label", {"sticky": "nsew"})]})], "Label"))
    # Sin Notebook.background: en clam ese elemento impide que se dibujen las pestañas no seleccionadas.
    s.layout("TNotebook.Tab", [("Asis.Pestana", {"sticky": "nsew", "children": [
        ("Notebook.padding", {"side": "top", "sticky": "nsew", "children": [
            ("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    # Historial de la barra lateral: sin marco y con la flecha propia de los grupos.
    s.layout("Historial.Treeview", [("Treeview.field", {"sticky": "nswe", "border": "0", "children": [
        ("Treeview.padding", {"sticky": "nswe", "children": [("Treeview.treearea", {"sticky": "nswe"})]})]})])
    s.layout("Historial.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
        ("Historial.Treeitem.indicator", {"side": "left", "sticky": ""}),
        ("Treeitem.image", {"side": "left", "sticky": ""}),
        ("Treeitem.text", {"sticky": "nswe"})]})])


def _estilos(s, F, px):
    fondo, sup, lat = C["fondo"], C["superficie"], C["lateral"]

    def fija(estilo, color, **opciones):
        # El fondo no cambia con el estado: así las esquinas redondeadas se funden con su contenedor.
        s.configure(estilo, background=color, **opciones)
        s.map(estilo, background=[("disabled", color), ("!disabled", color)])

    s.configure(".", background=fondo, foreground=C["texto"], font=F["cuerpo"], bordercolor=C["borde"],
                lightcolor=fondo, darkcolor=fondo, troughcolor=fondo, fieldbackground=C["elevado"],
                selectbackground=C["seleccion"], selectforeground=C["texto"], insertcolor=C["texto"],
                focuscolor=C["acento"], arrowcolor=C["secundario"])
    s.map(".", foreground=[("disabled", C["desactivado"])], selectbackground=[("!focus", C["seleccion"])],
          selectforeground=[("!focus", C["texto"])])
    for estilo in ("TFrame", "Card.TFrame", "Composer.TFrame", "ComposerFocus.TFrame"):
        fija(estilo, fondo)
    for estilo in ("Surface.TFrame", "Inset.TFrame"):
        fija(estilo, sup)
    fija("Lateral.TFrame", lat)

    fija("TLabel", fondo, foreground=C["texto"], font=F["cuerpo"])
    fija("Brand.TLabel", lat, padding=0)
    fija("BrandText.TLabel", lat, foreground=C["lateral_texto"], font=F["marca"])
    fija("Section.TLabel", lat, foreground=C["lateral_texto"], font=F["seccion"])
    fija("Subtitle.TLabel", lat, foreground=C["lateral_suave"], font=F["pie"])
    fija("Hero.TLabel", fondo, foreground=C["texto"], font=F["grande"], padding=0)
    fija("Caption.TLabel", fondo, foreground=C["secundario"], font=F["pie"])
    fija("Status.TLabel", fondo, foreground=C["secundario"], font=F["pie"])
    fija("Title.TLabel", fondo, foreground=C["texto"], font=F["titulo"])
    fija("Conversation.TLabel", fondo, foreground=C["texto"], font=F["conversacion"])
    fija("Pill.TLabel", fondo, foreground=C["suave"], font=F["pie"], padding=(px(11), px(5)))
    fija("Sheet.TLabel", sup, padding=0)
    fija("SheetTitle.TLabel", sup, foreground=C["texto"], font=F["hoja"])
    fija("SheetBody.TLabel", sup, foreground=C["secundario"], font=F["cuerpo"])

    fija("TButton", fondo, foreground=C["texto"], font=F["cuerpo"], padding=(px(12), px(5)), anchor="center")
    fija("Surface.TButton", sup)
    fija("Header.TButton", fondo, foreground=C["suave"], font=F["cuerpo"], padding=(px(8), px(5)))
    fija("Toolbar.TButton", sup, foreground=C["texto"], font=F["boton"], padding=(px(8), px(5)))
    fija("Stop.TButton", sup, foreground=C["peligro"], font=F["boton"], padding=(px(9), px(5)))
    fija("Chip.TButton", sup, foreground=C["suave"], font=F["pie"], padding=(px(9), px(4)))
    fija("Idea.TButton", fondo, foreground=C["texto"], font=F["idea"], padding=(px(8), px(11)), anchor="center")
    fija("Nuevo.TButton", lat, foreground=C["marino"], font=F["nuevo"], padding=(px(12), px(8)), anchor="w")
    fija("Lateral.TButton", lat, foreground=C["lateral_texto"], font=F["lateral"], padding=(px(8), px(6)), anchor="w")
    fija("Main.TButton", sup, foreground=V["texto_boton"], font=F["negrita"], padding=(px(16), px(5)))
    fija("Dialog.Main.TButton", fondo)
    fija("Send.TButton", sup, foreground=V["texto_boton"], font=F["enviar"], padding=(px(12), px(4)))
    for estilo in ("TButton", "Header.TButton", "Toolbar.TButton", "Chip.TButton", "Idea.TButton"):
        s.map(estilo, foreground=[("disabled", C["desactivado"]), ("active", C["texto"])])
    s.map("Stop.TButton", foreground=[("disabled", C["desactivado"])])
    s.map("Nuevo.TButton", foreground=[("disabled", "#D4DEFA"), ("!disabled", C["marino"])])
    s.map("Lateral.TButton", foreground=[("disabled", C["lateral_apagado"]), ("!disabled", C["lateral_texto"])])
    for estilo in ("Main.TButton", "Send.TButton"):
        s.map(estilo, foreground=[("disabled", V["texto_boton_off"]), ("!disabled", V["texto_boton"])])

    campo = V["campo_fondo"]
    fija("TCombobox", fondo, foreground=C["texto"], padding=(px(10), px(5), 0, px(5)), fieldbackground=campo)
    s.map("TCombobox", fieldbackground=[("readonly", campo)], foreground=[("disabled", C["desactivado"])],
          selectbackground=[("readonly", campo), ("!readonly", C["seleccion"])],
          selectforeground=[("disabled", C["desactivado"]), ("!disabled", C["texto"])])
    fija("TEntry", fondo, foreground=C["texto"], padding=(px(10), px(6)), fieldbackground=campo)
    fija("TCheckbutton", fondo, foreground=C["suave"], font=F["pie"], padding=(0, px(2)))
    s.map("TCheckbutton", foreground=[("disabled", C["desactivado"]), ("active", C["texto"])])
    fija("Composer.TCheckbutton", sup, foreground=C["texto"], font=F["boton"], padding=(0, px(2)))
    s.map("Composer.TCheckbutton", foreground=[("disabled", C["desactivado"]), ("active", C["texto"])])
    fija("Vertical.TScrollbar", C["chat"])
    fija("Inset.Vertical.TScrollbar", C["relleno"])
    fija("Lateral.Vertical.TScrollbar", lat)

    s.configure("Historial.Treeview", background=lat, fieldbackground=lat, foreground=C["lateral_item"],
                bordercolor=lat, lightcolor=lat, darkcolor=lat, borderwidth=0, relief="flat", font=F["lateral"],
                rowheight=px(32), indent=px(10), padding=0)
    s.map("Historial.Treeview", background=[("selected", C["lateral_activo"])],
          foreground=[("disabled", C["lateral_apagado"]), ("selected", "#FFFFFF")])
    s.configure("Historial.Treeview.Item", padding=(px(4), 0, 0, 0))

    s.configure("TNotebook", background=fondo, bordercolor=fondo, lightcolor=fondo, darkcolor=fondo,
                tabmargins=(0, 0, 0, px(12)))
    s.configure("TNotebook.Tab", background=fondo, foreground=C["secundario"], padding=(px(14), px(5)),
                font=F["negrita"])
    s.map("TNotebook.Tab", background=[("selected", fondo), ("!selected", fondo)],
          foreground=[("selected", C["texto"]), ("active", C["texto"])], expand=[("selected", (0, 0, 0, 0))])
    s.configure("ComboboxPopdownFrame", background=C["elevado"], bordercolor=C["borde"], relief="solid", borderwidth=1)


def _recursos(root, P):
    """Iconos, logotipo, titulares y piezas de la conversación. Si falta algo, la ventana usa solo texto."""
    R = {}
    ruta = _ruta_iconos()
    if ruta:
        blanco, apagado_lateral = C["lateral_texto"], C["lateral_apagado"]
        # nombre: (código, color, color inactivo, tamaño)
        iconos = {"proyecto": (0xE8B7, blanco, apagado_lateral, 16), "abrir": (0xE8A7, blanco, apagado_lateral, 16),
                  "ajustes": (0xE713, blanco, apagado_lateral, 17), "guia": (0xE897, blanco, apagado_lateral, 16),
                  "nuevo": (0xE710, C["marino"], "#D4DEFA", 17),
                  "adjuntar": (0xE723, C["texto"], C["desactivado"], 16),
                  "dictar": (0xE720, C["texto"], C["desactivado"], 16),
                  "escuchar": (0xE767, C["suave"], C["desactivado"], 16),
                  "copiar": (0xE8C8, C["suave"], C["desactivado"], 16),
                  "enviar": (0xE724, V["texto_boton"], V["icono_enviar_off"], 17),
                  "pdf": (0xE8A5, C["acento_claro"], C["desactivado"], 20),
                  "buscar": (0xE721, C["cian"], C["desactivado"], 20),
                  "word": (0xE70F, C["fucsia"], C["desactivado"], 20),
                  "dibujar": (0xE790, "#F2A20C", C["desactivado"], 20)}
        for nombre, (codigo, color, apagado, tam) in iconos.items():
            hueco = 10 if tam >= 20 else 8
            R["i_" + nombre] = P.foto(_glifo(P, ruta, codigo, color, tam=tam, hueco=hueco))
            R["i_" + nombre + "_off"] = P.foto(_glifo(P, ruta, codigo, apagado, tam=tam, hueco=hueco))
            # Variante sin hueco, centrada, para los botones que solo muestran el icono.
            R["s_" + nombre] = P.foto(_glifo(P, ruta, codigo, color, tam=tam, hueco=0))
            R["s_" + nombre + "_off"] = P.foto(_glifo(P, ruta, codigo, apagado, tam=tam, hueco=0))
        R["conversacion"] = P.foto(_glifo(P, ruta, 0xE90A, C["lateral_item"], tam=16, hueco=9))
        R["escudo"] = P.foto(_insignia(P, ruta, 0xEA18))
    R["i_detener"], R["i_detener_off"] = P.foto(_parar(P, C["peligro"])), P.foto(_parar(P, C["desactivado"]))
    R["s_detener"] = P.foto(_parar(P, C["peligro"], hueco=0))
    R["s_detener_off"] = P.foto(_parar(P, C["desactivado"], hueco=0))
    R["logo"] = P.foto(imagen_quorum(P.px(42)))
    R["grupo_abierto"] = P.foto(_flecha_grupo(P, C["lateral_texto"], True))
    R["grupo_cerrado"] = P.foto(_flecha_grupo(P, C["lateral_texto"], False))
    R["marca"] = P.foto(_marca(P))
    R["titular"] = P.foto(_titular(P, "¿En qué trabajamos ", "hoy?", 28))
    R["titular_peq"] = P.foto(_titular(P, "¿En qué trabajamos ", "hoy?", 21))
    R["avatar"] = P.foto(_avatar(P))
    R["vineta"] = P.foto(_punto(P, C["acento"], tam=6, hueco=8, brillo=True))
    R["punto"] = P.foto(_punto(P, C["exito"]))
    R["punto_aviso"] = P.foto(_punto(P, C["aviso"]))
    hueco = tk.PhotoImage(master=root, width=P.px(PAD_BURBUJA), height=1)
    P.imagenes.append(hueco)
    R["hueco"] = hueco
    return R


def aplicar(root):
    """Activa el tema en esta ventana y devuelve las fuentes para los widgets de texto de Tk."""
    _carga_fuentes()
    S = escala(root)
    root._escala = S

    def px(n):
        return int(round(n * S))

    s = ttk.Style(root)
    F = _fuentes(root)
    P = _Pintor(root, S)
    root._pintor = None
    if "quorum" not in s.theme_names():
        s.theme_create("quorum", parent="clam")
        s.theme_use("quorum")
        try:
            _elementos(s, P)
            _disposicion(s)
            root._pintor = P
        except (ImportError, OSError, tk.TclError):
            pass  # Sin Pillow se mantienen los controles planos de clam con estos colores.
    else:
        s.theme_use("quorum")
    _estilos(s, F, px)
    root.recursos = {}
    if root._pintor:
        try:
            root.recursos = _recursos(root, P)
        except (ImportError, OSError, ValueError, tk.TclError):
            root.recursos = {}
    root._tema_imagenes = P.imagenes
    lista = {"font": F["cuerpo"], "background": C["elevado"], "foreground": C["texto"],
             "selectBackground": C["seleccion"], "selectForeground": C["texto"], "relief": "flat",
             "highlightThickness": 0, "borderWidth": 0, "activeStyle": "none"}
    for clave, valor in lista.items():
        root.option_add("*TCombobox*Listbox." + clave, valor)
    root.option_add("*TCombobox.font", F["cuerpo"])
    root.option_add("*TEntry.font", F["cuerpo"])
    for clase in ("TButton", "TCheckbutton", "TCombobox"):
        root.option_add("*%s.cursor" % clase, "hand2")
    return F


def barra_oscura(ventana):
    """Barra de título clara, del mismo color que el fondo (Windows 11). Conserva su nombre por compatibilidad."""
    try:
        ventana.update_idletasks()
        hwnd = int(ventana.wm_frame(), 16)
        dwm = ctypes.windll.dwmapi
        for atributo, valor in ((20, 0), (35, _rgba(C["fondo"])), (36, _rgba(C["texto"]))):
            if isinstance(valor, tuple):
                valor = valor[0] | (valor[1] << 8) | (valor[2] << 16)
            dato = ctypes.c_int(valor)
            dwm.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(dato), ctypes.sizeof(dato))
    except (AttributeError, OSError, ValueError, tk.TclError):
        pass


def _animaciones():
    """Respeta la opción de Windows «Mostrar animaciones»."""
    try:
        valor = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(valor), 0)
        return bool(valor.value)
    except (AttributeError, OSError):
        return True


# ---------------------------------------------------------------- piezas de la ventana

class Puntos(tk.Canvas):
    """Indicador de «pensando»: tres puntos que laten. Se usa igual que una barra de progreso."""

    def __init__(self, master, S, fondo):
        self.d, self.g = max(4, int(round(7 * S))), max(3, int(round(5 * S)))
        alto = self.d + max(4, int(round(8 * S)))
        super().__init__(master, width=3 * self.d + 2 * self.g + 2, height=alto, bg=fondo,
                         highlightthickness=0, bd=0)
        self.alto = alto
        self.puntos = [self.create_oval(0, 0, 0, 0, outline="") for _ in range(3)]
        self._tarea = None
        self._t = 0.0
        self.quieto = not _animaciones()
        self._dibuja(None)

    def _dibuja(self, t):
        amplitud = (self.alto - self.d) / 2
        for i, punto in enumerate(self.puntos):
            fase = 0.55 if t is None else (math.sin(t - i * 0.9) + 1) / 2
            x = 1 + i * (self.d + self.g)
            y = amplitud * (1.6 - fase * 1.2)
            self.coords(punto, x, y, x + self.d, y + self.d)
            self.itemconfigure(punto, fill=_hex(_mezcla((C["borde"], AURORA[i]), 0.35 + 0.65 * fase)))

    def _paso(self):
        self._t += 0.42
        self._dibuja(self._t)
        self._tarea = self.after(70, self._paso)

    def start(self, intervalo=None):
        if self.quieto:
            self._dibuja(math.pi / 2)
        elif self._tarea is None:
            self._paso()

    def stop(self):
        if self._tarea is not None:
            self.after_cancel(self._tarea)
            self._tarea = None
        self._dibuja(None)

    def destroy(self):
        if self._tarea is not None:
            self.after_cancel(self._tarea)
            self._tarea = None
        super().destroy()


def linea_aurora(padre, S):
    """Línea de luz con el degradado aurora bajo la cabecera."""
    alto = max(1, int(round(2 * S)))
    lienzo = tk.Canvas(padre, height=alto, bg=C["fondo"], highlightthickness=0, bd=0)
    colores = (C["fondo"], *V["linea"], C["fondo"])

    def dibuja(_=None):
        lienzo.delete("all")
        ancho, n = lienzo.winfo_width(), 96
        for i in range(n):
            lienzo.create_rectangle(ancho * i / n, 0, ancho * (i + 1) / n + 1, alto, width=0,
                                    fill=_hex(_mezcla(colores, i / (n - 1))))
    lienzo.bind("<Configure>", dibuja)
    return lienzo


def barra_discreta(barra):
    """La barra de desplazamiento solo se ve cuando hay algo que desplazar."""
    def fija(primero, ultimo):
        barra.set(primero, ultimo)
        barra.state(["disabled"] if float(primero) <= 0 and float(ultimo) >= 1 else ["!disabled"])
    return fija


def marcador(campo, texto, fuente, S):
    """Texto de ayuda dentro del campo vacío. No forma parte del mensaje."""
    etiqueta = tk.Label(campo, text=texto, font=fuente, fg=C["marcador"], bg=str(campo.cget("background")), bd=0,
                        padx=0, pady=0, cursor="xterm")
    x = int(campo.cget("padx")) + max(3, int(round(4 * S)))
    y = int(campo.cget("pady"))

    def cambio(_=None):
        if campo.get("1.0", "end-1c"):
            etiqueta.place_forget()
        else:
            etiqueta.place(x=x, y=y)
        if campo.edit_modified():
            campo.edit_modified(False)
    campo.bind("<<Modified>>", cambio, add="+")
    etiqueta.bind("<Button-1>", lambda _: campo.focus_set())
    cambio()
    return etiqueta


class Ayuda:
    """Ayuda emergente: el texto de un control que solo muestra su icono, o un texto fijo."""

    def __init__(self, control, fuente, S, texto=None):
        self.control, self.fuente, self.S, self.texto = control, fuente, S, texto
        self.ventana = self.espera = None
        for evento in ("<Leave>", "<ButtonPress>", "<Destroy>"):
            control.bind(evento, self.oculta, add="+")
        control.bind("<Enter>", self._programa, add="+")
        control.bind("<FocusIn>", self._programa, add="+")
        control.bind("<FocusOut>", self.oculta, add="+")

    def _texto(self):
        if self.texto:
            return self.texto
        try:
            compuesto = str(self.control.cget("compound"))
        except tk.TclError:
            return ""
        return str(self.control.cget("text")).strip() if compuesto == "image" else ""

    def _programa(self, _=None):
        self.oculta()
        if self._texto():
            self.espera = self.control.after(450, self._muestra)

    def _muestra(self):
        self.espera = None
        c = self.control
        texto = self._texto()
        if not texto or not c.winfo_viewable():
            return
        px = lambda n: int(round(n * self.S))  # noqa: E731
        v = self.ventana = tk.Toplevel(c, bg=C["texto"])
        v.wm_overrideredirect(True)
        v.attributes("-topmost", True)
        tk.Label(v, text=texto, font=self.fuente, bg=C["texto"], fg="#FFFFFF", bd=0,
                 padx=px(10), pady=px(5)).pack()
        v.update_idletasks()
        x = c.winfo_rootx() + (c.winfo_width() - v.winfo_reqwidth()) // 2
        x = max(0, min(x, c.winfo_screenwidth() - v.winfo_reqwidth()))
        y = c.winfo_rooty() + c.winfo_height() + px(6)
        if y + v.winfo_reqheight() > c.winfo_screenheight():
            y = c.winfo_rooty() - v.winfo_reqheight() - px(6)
        v.geometry(f"+{x}+{y}")

    def oculta(self, _=None):
        if self.espera:
            self.control.after_cancel(self.espera)
            self.espera = None
        if self.ventana:
            self.ventana.destroy()
            self.ventana = None


class Adaptable:
    """Fila adaptable: si no cabe con texto, sus controles pasan a mostrar solo el icono, por niveles.

    fila: marco cuyos hijos se colocan con pack. niveles: listas de (control, opciones_compactas, opciones_completas),
    del primero que se compacta al último. minimos: ancho que cuenta para los hijos que se estiran. Los controles
    compactos muestran su texto como ayuda emergente al pasar el ratón o al recibir el foco.
    """

    def __init__(self, fila, niveles, fuente, S, minimos=None):
        self.fila, self.niveles, self.minimos = fila, niveles, minimos or {}
        self.nivel = 0
        self.ayudas = [Ayuda(control, fuente, S) for nivel in niveles for control, _, _ in nivel]
        fila.bind("<Configure>", self.ajusta, add="+")

    @staticmethod
    def _separacion(valor):
        partes = [int(float(str(x))) for x in (valor if isinstance(valor, (tuple, list)) else str(valor).split())]
        return sum(partes) if len(partes) > 1 else 2 * (partes[0] if partes else 0)

    def _pon(self, nivel):
        for i, grupo in enumerate(self.niveles):
            for control, compacto, completo in grupo:
                control.configure(**(compacto if i < nivel else completo))

    def _necesario(self):
        total = 0
        for hijo in self.fila.pack_slaves():
            if hijo.winfo_manager() != "pack":
                continue
            total += self.minimos.get(hijo, hijo.winfo_reqwidth()) + self._separacion(hijo.pack_info().get("padx", 0))
        return total

    def ajusta(self, _=None):
        """Elige el primer nivel en el que todo cabe. Se puede llamar también cuando cambia un texto."""
        relleno = self.fila.cget("padding") if "padding" in self.fila.keys() else 0
        partes = [int(float(str(x))) for x in (relleno if isinstance(relleno, (tuple, list)) else str(relleno).split())]
        margen = (partes[0] + (partes[2] if len(partes) > 2 else partes[0])) if partes else 0
        disponible = self.fila.winfo_width() - margen
        if disponible <= 1:
            return
        elegido = len(self.niveles)
        for nivel in range(len(self.niveles) + 1):
            self._pon(nivel)
            if self._necesario() <= disponible:
                elegido = nivel
                break
        if elegido != nivel:
            self._pon(elegido)
        self.nivel = elegido


class Conversacion:
    """Da forma al historial: burbujas redondeadas para tus mensajes, avatar del asistente y sugerencias."""

    def __init__(self, log, F, S):
        self.t, self.F, self.S = log, F, S
        raiz = log.winfo_toplevel()
        self.R = getattr(raiz, "recursos", {})
        self.P = getattr(raiz, "_pintor", None)
        self.pad, self.radio, self.der = self.px(PAD_BURBUJA), self.px(13), self.px(2)
        self.max_texto, self.min_izq = self.px(430), self.px(64)
        self.sangria = self.R["avatar"].width() if "avatar" in self.R else 0
        self.burbujas = self.P is not None and "hueco" in self.R
        self.fuentes = {"": tkfont.Font(root=log, font=F["chat"]), "bold": tkfont.Font(root=log, font=F["chat_negrita"]),
                        "code": tkfont.Font(root=log, font=F["mono"])}
        self.registro, self.tapas, self.titulares = {}, {}, {}
        self.n = 0
        self.ultimo_ancho = None
        log.bind("<Configure>", lambda _: self.recoloca(), add="+")

    def px(self, n):
        return int(round(n * self.S))

    def etiquetas(self):
        t, F, px = self.t, self.F, self.px
        vineta = self.R["vineta"].width() if "vineta" in self.R else 0
        t.tag_configure("title", font=F["nombre"], foreground=C["acento_claro"], spacing1=px(6), spacing3=px(6))
        t.tag_configure("title_user", font=F["aviso"], foreground=C["secundario"], justify="right",
                        rmargin=self.der + px(6), spacing1=px(6), spacing3=px(5))
        t.tag_configure("notice", font=F["aviso"], foreground=C["secundario"], lmargin1=self.sangria,
                        lmargin2=self.sangria + vineta, rmargin=px(28), spacing1=px(1), spacing3=px(1))
        if self.burbujas:
            # Los márgenes conservan el color de la conversación: solo la burbuja va en azul.
            t.tag_configure("user", background=C["burbuja"], foreground=V["texto_burbuja"], rmargin=self.der,
                            lmargincolor=C["chat"], rmargincolor=C["chat"],
                            spacing1=0, spacing2=0, spacing3=px(2))
        else:
            t.tag_configure("user", foreground=C["texto"], justify="right", lmargin1=self.min_izq,
                            lmargin2=self.min_izq, rmargin=self.der + px(6))
        t.tag_configure("assistant", foreground=C["suave"], lmargin1=self.sangria, lmargin2=self.sangria, rmargin=px(28))
        t.tag_configure("welcome", font=F["grande"], foreground=C["texto"], justify="center", spacing1=0,
                        spacing3=px(2))
        t.tag_configure("welcome_txt", justify="center", spacing1=0, spacing3=px(2))
        t.tag_configure("hint", font=F["cuerpo"], foreground=C["secundario"], justify="center", spacing2=px(4))
        t.tag_configure("chips", justify="center", spacing1=px(2), lmargin1=px(16), lmargin2=px(16), rmargin=px(16))
        t.tag_configure("ub_tapa", font=F["diminuta"], spacing1=0, spacing2=0, spacing3=0)
        t.tag_configure("code", font=F["mono"], background=V["codigo"][0], foreground=V["codigo"][1])
        t.tag_configure("bold", font=F["chat_negrita"], foreground=C["texto"])

    def limpiar(self):
        for etiqueta in self.registro:
            self.t.tag_delete(etiqueta)
        self.registro.clear()
        self.ultimo_ancho = None

    def _imagen(self, imagen, etiquetas):
        indice = self.t.index("end-1c")
        self.t.image_create("end", image=imagen)
        for etiqueta in etiquetas:
            self.t.tag_add(etiqueta, indice)

    def titulo_asistente(self):
        if "avatar" in self.R:
            self._imagen(self.R["avatar"], ("title",))
        self.t.insert("end", NOMBRE+"\n", "title")

    def vineta(self):
        if "vineta" in self.R:
            self._imagen(self.R["vineta"], ("notice",))

    def bienvenida(self, texto):
        """Quórum y titular con degradado. Devuelve False si no se pueden dibujar."""
        if not (self.P and "logo" in self.R):
            return False
        imagen = self.titulares.get(texto)
        if imagen is None:
            try:
                imagen = self.titulares[texto] = self.P.foto(_texto_degradado(self.P, texto, 24, TEXTO_AURORA, brillo=True))
            except (ImportError, OSError, ValueError):
                return False
        self._imagen(self.R["logo"], ("welcome",))
        self.t.insert("end", "\n", "welcome")
        self._imagen(imagen, ("welcome_txt",))
        self.t.insert("end", "\n", "welcome_txt")
        return True

    def sugerencias(self, ideas, elegir):
        """Ideas para empezar. Solo rellenan el campo de texto: nada se envía sin que pulses Enviar."""
        t = self.t
        t.configure(state="normal")
        for texto, icono, propuesta in ideas:
            extra = dict(image=self.R["i_" + icono], compound="left") if "i_" + icono in self.R else {}
            boton = ttk.Button(t, text=texto, style="Chip.TButton", takefocus=0,
                               command=lambda p=propuesta: elegir(p), **extra)
            indice = t.index("end-1c")
            t.window_create("end", window=boton, padx=self.px(4), pady=self.px(4))
            t.tag_add("chips", indice)
        t.insert("end", "\n", "chips")
        t.configure(state="disabled")

    # Burbujas: el texto se reparte en líneas a mano para dejar margen interior a ambos lados;
    # las tapas superior e inferior son imágenes con las esquinas redondeadas.
    def burbuja(self, partes):
        t = self.t
        lineas, interior = self._reparte(partes)
        exterior = interior + 2 * self.pad
        etiqueta = "ub-%d" % self.n
        self.n += 1
        self.registro[etiqueta] = exterior
        arriba, abajo = self._tapas(exterior)
        self._imagen(arriba, (etiqueta,))
        t.insert("end", "\n", ("ub_tapa", etiqueta))
        for linea in lineas:
            self._imagen(self.R["hueco"], ("user", etiqueta))
            for texto, etiquetas in linea:
                t.insert("end", texto, tuple(etiquetas) + (etiqueta,))
            t.insert("end", "\n", ("user", etiqueta))
        self._imagen(abajo, (etiqueta,))
        t.insert("end", "\n", ("ub_tapa", etiqueta))
        self._coloca(etiqueta, exterior, self._ancho())

    def _reparte(self, partes):
        maximo = self.max_texto
        lineas, anchos, ancho = [[]], [0], 0
        for texto, etiquetas in partes:
            f = self.fuentes["code" if "code" in etiquetas else "bold" if "bold" in etiquetas else ""]
            for i, trozo in enumerate(texto.split("\n")):
                if i:
                    lineas.append([])
                    anchos.append(0)
                    ancho = 0
                for palabra in re.findall(r"\S+\s*|\s+", trozo):
                    visible = palabra.rstrip()
                    if ancho and ancho + f.measure(visible) > maximo:
                        lineas.append([])
                        anchos.append(0)
                        ancho = 0
                        if not visible:
                            continue
                    while len(palabra.rstrip()) > 1 and f.measure(palabra.rstrip()) > maximo - ancho:
                        corte = len(palabra.rstrip())
                        while corte > 1 and f.measure(palabra[:corte]) > maximo - ancho:
                            corte -= 1
                        lineas[-1].append((palabra[:corte], etiquetas))
                        anchos[-1] = ancho + f.measure(palabra[:corte])
                        lineas.append([])
                        anchos.append(0)
                        ancho = 0
                        palabra = palabra[corte:]
                    lineas[-1].append((palabra, etiquetas))
                    anchos[-1] = ancho + f.measure(palabra.rstrip())
                    ancho += f.measure(palabra)
        for linea in lineas:
            if linea:
                texto, etiquetas = linea[-1]
                linea[-1] = (texto.rstrip(" \t"), etiquetas)
        return lineas, min(maximo, max(max(anchos), self.pad))

    def _tapas(self, ancho):
        if ancho not in self.tapas:
            self.tapas[ancho] = (self.P.foto(_tapa(self.P, ancho, self.radio, True)),
                                 self.P.foto(_tapa(self.P, ancho, self.radio, False)))
        return self.tapas[ancho]

    def _ancho(self):
        t = self.t
        return t.winfo_width() - 2 * (int(t.cget("padx")) + int(t.cget("borderwidth")) + int(t.cget("highlightthickness")))

    def _coloca(self, etiqueta, exterior, ancho):
        x = max(self.min_izq, ancho - self.der - exterior)
        self.t.tag_configure(etiqueta, lmargin1=x, lmargin2=x)

    def recoloca(self):
        ancho = self._ancho()
        if not self.registro or ancho == self.ultimo_ancho:
            return
        self.ultimo_ancho = ancho
        for etiqueta, exterior in self.registro.items():
            self._coloca(etiqueta, exterior, ancho)


# ---------------------------------------------------------------- estados de los controles
# Valores que dependen de la paleta: rellenos, bordes y brillos de cada estado de los controles.

def _tono(color, f):
    """Aclara (f > 0) u oscurece (f < 0) un color mezclándolo con blanco o negro."""
    r, g, b, _ = _rgba(color)
    destino = 255 if f > 0 else 0
    f = abs(f)
    return _hex((int(round(r + (destino - r) * f)), int(round(g + (destino - g) * f)),
                 int(round(b + (destino - b) * f)), 255))


def _variables():
    tinta, prim, pel = _rgba(C["texto"])[:3], _rgba(C["acento"])[:3], _rgba(C["peligro"])[:3]
    lat = _rgba(C["lateral"])

    def w(a=255):
        return (255, 255, 255, a)

    def t(a):
        return tinta + (a,)

    def q(a):
        return prim + (a,)
    return {
        "oscuro": False,
        "boton": {"normal": dict(relleno=w(), linea=t(42)), "sobre": dict(relleno=w(), linea=q(160)),
                  "pulsado": dict(relleno=q(20), linea=q(160)), "inactivo": dict(relleno=w(150), linea=t(22))},
        "principal": {"normal": dict(relleno=list(ENVIAR), brillo=q(70)),
                      "sobre": dict(relleno=[_tono(c, 0.1) for c in ENVIAR], brillo=q(100)),
                      "pulsado": dict(relleno=[_tono(c, -0.15) for c in ENVIAR]),
                      "inactivo": dict(relleno=[t(26), t(26)])},
        "plano": {"normal": dict(relleno=w(0)), "sobre": dict(relleno=t(10)), "pulsado": dict(relleno=t(20)),
                  "inactivo": dict(relleno=w(0))},
        "peligro": {"normal": dict(relleno=pel + (16,), linea=pel + (90,)),
                    "sobre": dict(relleno=pel + (30,), linea=pel + (150,)),
                    "pulsado": dict(relleno=pel + (46,), linea=pel + (150,)), "inactivo": dict(relleno=w(0))},
        "chip": {"normal": dict(relleno=w(), linea=t(40)), "sobre": dict(relleno=q(14), linea=q(170)),
                 "pulsado": dict(relleno=q(30), linea=q(200)), "inactivo": dict(relleno=w(150), linea=t(18))},
        # Tarjetas de ideas: blancas con sombra suave; al pasar el ratón, borde azul.
        "idea": {"normal": dict(relleno=w(), linea=t(24), brillo=t(13)),
                 "sobre": dict(relleno="#F7FAFF", linea=q(130), brillo=q(34)),
                 "pulsado": dict(relleno="#EBF2FF", linea=q(170), brillo=q(24)),
                 "inactivo": dict(relleno=w(), linea=t(14))},
        # Botón «Nuevo chat» de la barra lateral.
        "nuevo": {"normal": dict(relleno=C["nuevo"]), "sobre": dict(relleno=w()), "pulsado": dict(relleno="#D7E3FD"),
                  "inactivo": dict(relleno=w(46))},
        # Botones planos de la barra lateral.
        "lateral": {"normal": dict(relleno=lat), "sobre": dict(relleno=C["lateral_sobre"]),
                    "pulsado": dict(relleno=C["lateral_activo"]), "inactivo": dict(relleno=lat)},
        "enviar": {"normal": dict(relleno=list(ENVIAR), brillo=q(80)),
                   "sobre": dict(relleno=[_tono(c, 0.1) for c in ENVIAR], brillo=q(120)),
                   "pulsado": dict(relleno=[_tono(c, -0.15) for c in ENVIAR]),
                   "inactivo": dict(relleno=["#E2E6EF", "#D9DEEA"])},
        "campo": {"normal": dict(relleno=w(), linea=t(42)), "sobre": dict(relleno=w(), linea=t(80)),
                  "foco": dict(relleno=w(), linea=C["acento"], anillo=q(90)),
                  "fijo": dict(relleno=w(), linea=C["acento"]), "inactivo": dict(relleno=w(150), linea=t(20))},
        "borde_tarjeta": t(24), "borde_redactor": "#C6D0E5", "borde_foco": "#6C9BF7", "sombra": t(15),
        "brillo_foco": q(55), "borde_hundido": t(16),
        "pastilla": dict(relleno=w(), linea=t(32)),
        "pulgar": t(60), "pulgar_activo": q(200), "pulgar_lateral": w(80), "pulgar_lateral_activo": w(170),
        "pestana": {"normal": dict(relleno=w(), linea=t(30)), "sobre": dict(relleno=t(10), linea=t(40)),
                    "activa": dict(relleno=q(22), linea=q(150))},
        "interruptor": ("#3B82F6", "#1D4ED8"), "pista": ((218, 221, 231, 255), (232, 234, 240, 255),
                                                         (201, 205, 218, 255), (222, 225, 233, 255)),
        "perilla": (255, 255, 255),
        "insignia": ("#2563EB", "#7C3AED"), "linea": ("#2563EB", "#7C3AED", "#0EA5E9"),
        "codigo": ("#EAF0FD", "#1E3A8A"), "texto_boton": "#FFFFFF", "texto_boton_off": "#8A93AB",
        "icono_enviar_off": "#8A93AB", "texto_burbuja": "#FFFFFF", "brillo_texto": 0.2,
        "campo_fondo": "#FFFFFF",
    }


V = _variables()
