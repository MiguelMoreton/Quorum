"""Tablas de Markdown y gráficas de barras locales para la conversación."""
import csv
import io
import math
import re
import tkinter as tk
from tkinter import font as tkfont, ttk

from quorum.tema import C


def planos(nodo):
    if nodo["type"] in ("softbreak", "linebreak"):
        return "\n"
    if nodo.get("raw", "").lower() in ("<br>", "<br/>", "<br />") and nodo["type"] == "inline_html":
        return "\n"
    return nodo.get("raw", "") + "".join(planos(h) for h in nodo.get("children", ()))


def enlaces(nodo):
    if nodo["type"] == "link":
        yield (planos(nodo), nodo.get("attrs", {}).get("url", ""))
    for hijo in nodo.get("children", ()):
        yield from enlaces(hijo)


def numero(texto):
    """Magnitud finita y unidad. La coma decimal tiene el sentido habitual en español."""
    patron = r"([€$£]|EUR|USD|GBP)?\s*([+−-]?\d[\d., \u00a0\u202f]*)\s*(%|€|\$|£|EUR|USD|GBP)?"
    m = re.fullmatch(patron, texto.strip(), re.I)
    if not m or (m[1] and m[3]):
        return None
    parte = m[2].strip()
    if re.search(r"\d\s+\d",parte) and not re.fullmatch(r"[+−-]?\d{1,3}(?:\s+\d{3})+(?:[,.]\d+)?",parte):
        return None
    n = re.sub(r"\s", "", parte).replace("−", "-")
    if "," in n and "." in n:
        decimal, miles = (",", ".") if n.rfind(",") > n.rfind(".") else (".", ",")
        if not re.fullmatch(r"[+-]?\d{1,3}(?:" + re.escape(miles) + r"\d{3})+" + re.escape(decimal) + r"\d+", n):
            return None
        n = n.replace(miles, "").replace(decimal, ".")
    elif re.fullmatch(r"[+-]?[1-9]\d{0,2}(?:\.\d{3})+", n):
        n = n.replace(".", "")
    elif n.count(",") > 1 and re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+", n):
        n = n.replace(",", "")
    else:
        n = n.replace(",", ".")
    try:
        valor = float(n)
    except ValueError:
        return None
    unidad = (m[1] or m[3] or "").upper()
    unidad = {"EUR": "€", "USD": "$", "GBP": "£"}.get(unidad, unidad)
    return (valor, unidad) if math.isfinite(valor) else None


def copiar(boton, valor):
    boton.clipboard_clear()
    boton.clipboard_append(valor)
    if boton.rearme is not None:
        boton.after_cancel(boton.rearme)
    boton.configure(text="Copiado")
    def restaurar():
        boton.rearme = None
        boton.configure(text=boton.etiqueta)
    boton.rearme = boton.after(1500, restaurar)


def boton_texto(padre, texto, accion, fondo="white", tinta=None):
    b = tk.Button(padre, text=texto, command=accion, bg=fondo, fg=tinta or C["enlace"],
                  activebackground=fondo, activeforeground=tinta or C["texto"], bd=0,
                  highlightthickness=0, relief="flat", cursor="hand2", padx=7, pady=3, takefocus=True)
    b.etiqueta = texto
    b.rearme = None
    b.bind("<Destroy>", lambda _: b.after_cancel(b.rearme) if b.rearme is not None else None)
    return b


class Tabla(tk.Frame):
    por_pagina = 8

    def __init__(self, padre, nodo, fuentes, px, abrir):
        super().__init__(padre, bg="white", highlightthickness=1, highlightbackground=C["borde"])
        self.px, self.abrir = px, abrir
        cabecera, cuerpo = nodo["children"]
        self.celdas = [cabecera["children"], *(fila["children"] for fila in cuerpo["children"])]
        self.filas = [[planos(celda) for celda in fila] for fila in self.celdas]
        self.alinear = [c["attrs"].get("align") for c in self.celdas[0]]
        self.normal = tkfont.Font(root=self, font=fuentes["cuerpo"])
        self.negrita = tkfont.Font(root=self, font=fuentes["negrita"])
        self.pagina = 0
        self.grafica = False
        self.ancho = 0
        self.series = {}
        for col in range(1, len(self.alinear)):
            valores = [numero(fila[col]) for fila in self.filas[1:]]
            if len(valores) >= 2 and all(v is not None for v in valores) and len({v[1] for v in valores}) == 1:
                self.series[col] = [v[0] for v in valores]
        self.columnas = list(self.series)
        self.col = self.columnas[0] if self.columnas else None
        self.barra = tk.Frame(self, bg="white", padx=px(6), pady=px(3))
        self.barra.grid(row=0, column=0, sticky="ew")
        self.copiar = boton_texto(self.barra, "Copiar tabla", self.copiar_tabla)
        self.copiar.pack(side="right")
        if self.columnas:
            self.alternar = boton_texto(self.barra, "Ver gráfica", self.cambiar)
            self.alternar.pack(side="left")
        if len(self.columnas) > 1:
            self.selector = ttk.Combobox(self.barra, state="readonly", width=14,
                                         values=[self.filas[0][j] for j in self.columnas])
            self.selector.current(0)
            self.selector.bind("<<ComboboxSelected>>", self.cambiar_serie)
        self.lienzo = tk.Canvas(self, width=1, height=1, background="white", bd=0, highlightthickness=0)
        self.lienzo.grid(row=1, column=0, sticky="ew")
        self.scroll = ttk.Scrollbar(self, orient="horizontal", command=self.lienzo.xview)
        self.lienzo.configure(xscrollcommand=self.scroll.set)
        self.links_celdas = {}
        self.lienzo.tag_bind("enlace","<Button-1>",self.enlace_actual)
        self.lienzo.tag_bind("enlace","<Enter>",lambda _:self.lienzo.configure(cursor="hand2"))
        self.lienzo.tag_bind("enlace","<Leave>",lambda _:self.lienzo.configure(cursor=""))
        self.lienzo.bind("<MouseWheel>", self.rueda)
        self.lienzo.bind("<Shift-MouseWheel>", self.rueda_horizontal)
        self.pie = tk.Frame(self, bg="white", padx=px(6))
        if len(self.filas)-1 > self.por_pagina:
            self.pie.grid(row=3, column=0, sticky="ew")
            self.sig = boton_texto(self.pie, "Siguiente", lambda: self.avanzar(1))
            self.sig.pack(side="right")
            self.npag = tk.Label(self.pie, bg="white", fg=C["secundario"], font=fuentes["pie"])
            self.npag.pack(side="right", padx=4)
            self.ant = boton_texto(self.pie, "Anterior", lambda: self.avanzar(-1))
            self.ant.pack(side="right")
        self.minimos, self.ideales = [], []
        for j, titulo in enumerate(self.filas[0]):
            margen = px(24)
            minimo = max(px(74), min(px(135), self.negrita.measure(titulo[:80]) + margen))
            medida = max((self.normal.measure(f[j][:120]) for f in self.filas[1:41]), default=0)
            ideal = min(px(320), max(medida, self.negrita.measure(titulo[:120])) + margen)
            self.minimos.append(minimo)
            self.ideales.append(max(minimo, ideal))

    def rueda(self, evento):
        self.master.yview_scroll(-int(evento.delta/120) or (-1 if evento.delta > 0 else 1), "units")
        return "break"

    def rueda_horizontal(self, evento):
        self.lienzo.xview_scroll(-int(evento.delta/120), "units")
        return "break"

    def copiar_tabla(self):
        archivo = io.StringIO(newline="")
        csv.writer(archivo, delimiter="\t", lineterminator="\r\n").writerows(self.filas)
        copiar(self.copiar, archivo.getvalue().removesuffix("\r\n"))

    def avanzar(self, paso):
        self.pagina = min(self.paginas()-1, max(0, self.pagina + paso))
        self.dibujar()

    def paginas(self):
        return max(1, math.ceil((len(self.filas)-1)/self.por_pagina))

    def cambiar(self):
        self.grafica = not self.grafica
        self.alternar.configure(text="Ver tabla" if self.grafica else "Ver gráfica")
        if len(self.columnas) > 1:
            if self.grafica:
                self.selector.pack(side="left", padx=4)
            else:
                self.selector.pack_forget()
        self.lienzo.xview_moveto(0)
        self.dibujar()

    def cambiar_serie(self, _):
        self.col = self.columnas[self.selector.current()]
        self.dibujar()

    def ajustar(self, ancho):
        if self.ancho != ancho:
            self.ancho = ancho
            self.columnconfigure(0, minsize=ancho - 2)
            self.dibujar()

    def dibujar(self):
        self.links_celdas.clear()
        self.lienzo.delete("all")
        inicio = 1 + self.pagina*self.por_pagina
        indices = range(inicio, min(inicio+self.por_pagina, len(self.filas)))
        ancho = max(self.px(140), self.ancho - 2)
        total, alto = self.barras(ancho, indices) if self.grafica else self.cuadricula(ancho, indices)
        self.lienzo.configure(height=alto, scrollregion=(0, 0, total, alto))
        if total > ancho + 2:
            self.scroll.grid(row=2, column=0, sticky="ew")
        else:
            self.scroll.grid_remove()
        if self.paginas() > 1:
            self.npag.configure(text=f"{self.pagina+1} / {self.paginas()}")
            self.ant.configure(state="normal" if self.pagina else "disabled")
            self.sig.configure(state="normal" if self.pagina+1 < self.paginas() else "disabled")

    def cuadricula(self, ancho, indices):
        margen = self.px(10)
        base = sum(self.minimos)
        resto = max(0, ancho-base)
        pesos = [max(self.px(12), ideal-minimo) for ideal,minimo in zip(self.ideales,self.minimos)]
        suma = sum(pesos)
        anchos = [m + int(resto*p/suma) for m,p in zip(self.minimos,pesos)]
        anchos[-1] += max(base,ancho) - sum(anchos)
        total = sum(anchos)
        y = 0
        for i in [0, *indices]:
            x, fin = 0, y + self.normal.metrics("linespace") + 2*margen
            for j, w in enumerate(anchos):
                celda = self.celdas[i][j]
                links = list(enlaces(celda))
                alineado = self.alinear[j] or ("right" if j in self.series else "left")
                ancla, pos = {"right": ("ne",x+w-margen), "center": ("n",x+w/2),
                              "left": ("nw",x+margen)}[alineado]
                item = self.lienzo.create_text(pos,y+margen,anchor=ancla,justify=alineado,
                    width=max(1,w-2*margen),font=self.negrita if i==0 else self.normal,
                    fill=C["enlace"] if links else C["texto"],text=self.filas[i][j])
                caja = self.lienzo.bbox(item)
                if caja:
                    fin = max(fin,caja[3]+margen)
                if links:
                    self.lienzo.addtag_withtag("enlace",item)
                    self.links_celdas[item] = links
                x += w
            fondo = "#E9F0FE" if i==0 else ("#F7F9FD" if i%2==0 else "white")
            rect = self.lienzo.create_rectangle(0,y,total,fin,fill=fondo,outline="")
            self.lienzo.tag_lower(rect)
            self.lienzo.create_line(0,fin-1,total,fin-1,fill="#DFE6F2")
            y = fin
        return total,y

    def enlace_actual(self, evento):
        item = self.lienzo.find_withtag("current")
        if item and item[0] in self.links_celdas:
            self.seguir(evento,self.links_celdas[item[0]])

    def seguir(self, evento, links):
        if len(links)==1:
            self.abrir(links[0][1])
            return
        menu = tk.Menu(self, tearoff=False)
        for titulo,url in links:
            menu.add_command(label=titulo or url,command=lambda u=url:self.abrir(u))
        try:
            menu.tk_popup(evento.x_root,evento.y_root)
        finally:
            menu.destroy()

    def barras(self, ancho, indices):
        c, px = self.lienzo, self.px
        datos = self.series[self.col]
        mn, mx = min(0,min(datos)), max(0,max(datos))
        # Normalizar primero evita desbordamientos con magnitudes de signos opuestos.
        escala = max(abs(mn),abs(mx)) or 1
        mn,mx = mn/escala,mx/escala
        izq, der = int(ancho*.31), int(ancho*.79)
        def pos(v):
            return izq+(v/escala-mn)*(der-izq)/(mx-mn or 1)
        cero = pos(0)
        titulo = self.filas[0][self.col]
        cab = c.create_text(px(10),px(9),text=titulo,font=self.negrita,fill=C["texto"],
                            anchor="nw",width=ancho-2*px(10))
        y = c.bbox(cab)[3]+px(10)
        arriba = y
        for i in indices:
            label = c.create_text(px(10),y+px(8),text=self.filas[i][0],anchor="nw",font=self.normal,
                                  fill=C["suave"],width=max(px(25),izq-px(22)))
            valor = c.create_text(ancho-px(10),y+px(8),text=self.filas[i][self.col],anchor="ne",
                                  justify="right",font=self.negrita,fill=C["texto"],width=ancho-der-px(12))
            fin = max(c.bbox(label)[3],c.bbox(valor)[3],y+px(25))+px(7)
            medio = (y+fin)/2
            extremo = pos(datos[i-1])
            if extremo != cero:
                c.create_rectangle(min(cero,extremo),medio-px(5),max(cero,extremo),medio+px(5),
                                   fill="#2964DB" if extremo>cero else "#7863A5",outline="")
            c.create_line(px(10),fin-1,ancho-px(10),fin-1,fill="#E8EDF6")
            y = fin
        c.create_line(cero,arriba,cero,y,fill="#A8B5CB")
        return ancho,y+px(3)
