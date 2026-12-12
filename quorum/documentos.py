import csv
import io
import json
import os
import re
from urllib.parse import urlsplit
import sqlite3
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape
from quorum.rutas import SCRIPTS
from quorum.motor import BASE, HIDE

def public_link(url):
    try:
        parts=urlsplit(url)
        return parts.scheme=="https" and parts.hostname and "." in parts.hostname and parts.username is None
    except ValueError:
        return False

def word_line(paragraph,text):
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    for piece in re.split(r"(https://[^\s<>\])]+)",text):
        url=piece.rstrip(".,")
        if not public_link(url):
            paragraph.add_run(piece)
            continue
        anchor=OxmlElement("w:hyperlink")
        anchor.set(qn("r:id"),paragraph.part.relate_to(url,RT.HYPERLINK,is_external=True))
        r=OxmlElement("w:r")
        style=OxmlElement("w:rPr")
        for key,val in (("color","14655F"),("u","single")):
            el=OxmlElement("w:"+key)
            el.set(qn("w:val"),val)
            style.append(el)
        r.append(style)
        t=OxmlElement("w:t")
        t.text=url
        r.append(t)
        anchor.append(r)
        paragraph._p.append(anchor)
        if piece!=url:
            paragraph.add_run(piece[len(url):])


def ocr(path):
    code=(SCRIPTS/"ocr.ps1").read_text(encoding="utf8")
    from PIL import Image
    with tempfile.TemporaryDirectory() as d:
        local=Path(d)/"image.png"
        with Image.open(path) as image:
            image.thumbnail((3600,3600))
            image.convert("RGB").save(local)
        r=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",code],
                         env={**os.environ,"OCR_FILE":str(local)},capture_output=True,timeout=40,creationflags=HIDE)
    if r.returncode:
        raise RuntimeError("Windows OCR no disponible. Comprueba el paquete de idioma.")
    return r.stdout.decode("utf8").strip()


def read(path,page=1):
    kind=path.suffix.lower()
    if kind==".pdf":
        from pypdf import PdfReader
        reader=PdfReader(path)
        p=reader.pages[page-1]
        text=p.extract_text(extraction_mode="layout").strip()
        if not text:
            import pypdfium2 as pdf
            with tempfile.TemporaryDirectory() as d:
                png=Path(d)/"scan.png"
                with pdf.PdfDocument(path) as doc:
                    doc[page-1].render(scale=2).to_pil().save(png)
                text=ocr(png)
        return f"Página {page} de {len(reader.pages)}\n{text}"
    if kind in (".png",".jpg",".jpeg",".bmp",".tiff"):
        return ocr(path)
    if kind==".docx":
        from docx import Document
        doc=Document(path)
        return "\n".join([p.text for p in doc.paragraphs]+[" | ".join(c.text for c in r.cells) for t in doc.tables for r in t.rows])
    if kind==".pptx":
        from pptx import Presentation
        slides=Presentation(path).slides
        parts=[f"Diapositiva {page} de {len(slides)}"]
        for s in slides[page-1].shapes:
            if s.has_text_frame:
                parts.append(s.text)
            if s.has_table:
                parts.extend(" | ".join(c.text for c in r.cells) for r in s.table.rows)
        return "\n".join(parts)
    if kind==".xlsx":
        from openpyxl import load_workbook
        book=load_workbook(path,read_only=True,keep_links=False)
        try:
            sheet=book.worksheets[page-1]
            return str(book.sheetnames)+"\n"+ "\n".join(" | ".join(map(str,r)) for r in sheet.iter_rows(max_row=min(sheet.max_row or 5000,5000),max_col=min(sheet.max_column or 60,60),values_only=True))
        finally:
            book.close()
    if kind in (".db",".sqlite",".sqlite3"):
        conn=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
        try:
            conn.execute("PRAGMA trusted_schema=OFF")
            tables=conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            name=tables[page-1][0].replace('"','""')
            rows=conn.execute('SELECT * FROM "'+name+'" LIMIT 200')
            return str(tables)+"\n"+str([d[0] for d in rows.description])+"\n"+str(rows.fetchall())
        finally:
            conn.close()
    return path.read_text(encoding="utf-8-sig")


def edit_office(output,original,old,new):
    """Modifica un texto localizable y único. Los cambios ambiguos se rechazan."""
    stream=io.BytesIO(original)
    kind=output.suffix.lower()
    if kind==".xlsx":
        from openpyxl import load_workbook
        book=load_workbook(stream)
        matches=[cell for sheet in book for row in sheet for cell in row
                 if cell.value is not None and str(cell.value)==old and cell.data_type!="f"]
        if len(matches)!=1:
            raise ValueError("Indica el texto exacto de una sola celda que no sea fórmula.")
        cell=matches[0]
        value=new
        if cell.data_type=="n" and re.fullmatch(r"-?\d+(?:\.\d+)?",new):
            value=float(new) if "." in new else int(new)
        cell.value=value
        if cell.data_type=="f":
            cell.data_type="s"
        book.save(output)
        book.close()
        return
    if kind==".docx":
        from docx import Document
        doc=Document(stream)
        paragraphs=list(doc.paragraphs)
        for table in doc.tables:
            paragraphs.extend(p for r in table.rows for c in r.cells for p in c.paragraphs)
    else:
        from pptx import Presentation
        doc=Presentation(stream)
        paragraphs=[]
        for slide in doc.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    paragraphs.extend(shape.text_frame.paragraphs)
                if shape.has_table:
                    paragraphs.extend(p for row in shape.table.rows for cell in row.cells for p in cell.text_frame.paragraphs)
    hits=[run for p in paragraphs for run in p.runs if old in run.text]
    if len(hits)!=1 or hits[0].text.count(old)!=1:
        raise ValueError("old debe estar en un único fragmento de texto con el mismo estilo.")
    hits[0].text=hits[0].text.replace(old,new)
    doc.save(output)

def table_rows(text,rows):
    content=rows or text
    if isinstance(content,str):
        body=content.strip()
        if body.startswith("["):
            content=json.loads(body)
        elif "|" in body.split("\n",1)[0]:
            content=[[v.strip() for v in line.strip().strip("|").split("|")]
                     for line in body.splitlines() if line.strip() and not re.fullmatch(r"[|\-:\s]+",line)]
        else:
            header=body.split("\n",1)[0]
            sep=max(("\t",";",","),key=header.count)
            content=list(csv.reader(io.StringIO(body),delimiter=sep))
    if isinstance(content,list) and content and all(isinstance(x,dict) for x in content):
        keys=list(dict.fromkeys(k for x in content for k in x))
        content=[keys]+[[x.get(k,"") for k in keys] for x in content]
    if not content or not isinstance(content,list) or not all(isinstance(r,list) and r for r in content):
        raise ValueError('Usa rows=[["Nombre","Valor"],["Enero",12]] o text con CSV.')
    if any(len(r)!=len(content[0]) for r in content):
        raise ValueError('Columnas desiguales. Usa rows como lista de listas de la misma longitud.')
    if all(str(row[0]).startswith("https://") for row in content):
        names=["URL","Descripción"]+[f"Campo {i}" for i in range(3,len(content[0])+1)]
        content=[names[:len(content[0])],*content]
    return content

def write(path,text,rows,title,chart=False):
    kind=path.suffix.lower()
    if kind in (".xlsx",".csv",".sqlite"):
        rows=table_rows(text,rows)
    if kind==".xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font,PatternFill,Alignment
        from openpyxl.utils import get_column_letter
        book=Workbook()
        s=book.active
        s.title="Datos"
        for r in rows:
            s.append(r)
        for line in s:
            for cell in line:
                if cell.data_type=="f":
                    cell.data_type="s"
                if isinstance(cell.value,str) and cell.value.startswith("https://") and " " not in cell.value and public_link(cell.value):
                    cell.hyperlink=cell.value
                    cell.font=Font(color="14655F",underline="single")
                if chart and cell.row>1 and cell.column>1 and isinstance(cell.value,str):
                    v=cell.value.strip()
                    if re.fullmatch(r"-?(?:0|[1-9]\d*)(?:\.\d+)?",v) and len(v)<=15:
                        cell.value=float(v) if "." in v else int(v)
                cell.alignment=Alignment(vertical="top",wrap_text=True)
                if cell.row==1:
                    cell.font=Font(bold=True,color="FFFFFF")
                    cell.fill=PatternFill("solid",fgColor="174E61")
        for col in s.columns:
            s.column_dimensions[col[0].column_letter].width=min(68,max(16,max(len(str(c.value)) for c in col)+3))
        import textwrap
        for row in s:
            height=1
            for c in row:
                width=int(s.column_dimensions[c.column_letter].width*.86)
                height=max(height,sum(max(1,len(textwrap.wrap(line,width))) for line in str(c.value).splitlines()))
            s.row_dimensions[row[0].row].height=min(405,16*height+10)
        s.freeze_panes="A2"
        s.auto_filter.ref=s.dimensions
        if chart:
            if not any(c.data_type=="n" and c.value is not None for line in s.iter_rows(min_row=2,min_col=2) for c in line):
                raise ValueError("El gráfico requiere datos numéricos desde la columna B")
            from openpyxl.chart import BarChart,Reference
            b=BarChart()
            b.title=title
            b.add_data(Reference(s,min_col=2,max_col=s.max_column,min_row=1,max_row=s.max_row),titles_from_data=True)
            b.set_categories(Reference(s,min_col=1,min_row=2,max_row=s.max_row))
            s.add_chart(b,get_column_letter(s.max_column+2)+"2")
        book.save(path)
    elif kind==".csv":
        with path.open("w",newline="",encoding="utf-8-sig") as file:
            for row in rows:
                csv.writer(file).writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for v in row])
    elif kind==".sqlite":
        db=sqlite3.connect(path)
        try:
            columns=','.join('"'+str(x).replace('"','""')+'"' for x in rows[0])
            db.execute(f"CREATE TABLE datos ({columns})")
            db.executemany("INSERT INTO datos VALUES ("+",".join("?" for _ in rows[0])+")",rows[1:])
            db.commit()
        finally:
            db.close()
    elif kind==".docx":
        from docx import Document
        from docx.shared import Cm,Pt,RGBColor
        doc=Document()
        section=doc.sections[0]
        section.page_width,section.page_height=Cm(21),Cm(29.7)
        section.left_margin=section.right_margin=Cm(2.6)
        section.top_margin,section.bottom_margin=Cm(2.25),Cm(2.2)
        body=doc.styles["Normal"]
        body.font.name="Calibri"
        body.font.size=Pt(11)
        body.font.color.rgb=RGBColor.from_string("1C303A")
        body.paragraph_format.line_spacing=1.16
        body.paragraph_format.space_after=Pt(6)
        for style_name,size in (("Title",24),("Heading 1",16),("Heading 2",13)):
            style=doc.styles[style_name]
            style.font.name="Calibri"
            style.font.size=Pt(size)
            style.font.bold=True
            style.font.color.rgb=RGBColor.from_string("145B5C")
        doc.core_properties.title=title
        doc.add_heading(title,0)
        lines=text.splitlines()
        for index,p in enumerate(lines):
            if p.startswith("#"):
                level=2 if p.startswith("##") else 1
                doc.add_heading(p.strip("# "),level)
            elif p:
                para=doc.add_paragraph()
                word_line(para,p)
                if re.match(r"^\[\d+\]\s+https://",p):
                    para.paragraph_format.keep_with_next=index+1<len(lines)
                    para.paragraph_format.space_before=Pt(5)
                    para.paragraph_format.space_after=Pt(2)
        doc.save(path)
    elif kind==".pptx":
        from pptx import Presentation
        deck=Presentation()
        for chunk in text.split("\n---\n"):
            head,_,body=chunk.partition("\n")
            slide=deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text=head
            slide.placeholders[1].text=body
        deck.save(path)
    elif kind==".pdf":
        from reportlab.platypus import SimpleDocTemplate,Paragraph
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.pagesizes import A4
        styles=getSampleStyleSheet()
        parts=[Paragraph(escape(title),styles["Title"])]
        for p in text.splitlines():
            if p.strip():
                parts.append(Paragraph(escape(p.lstrip("# ")),styles["Heading2" if p.startswith("#") else "BodyText"]))
        SimpleDocTemplate(str(path),pagesize=A4,title=title).build(parts)
    else:
        if kind==".json":
            json.loads(text)
        path.write_text(text,encoding="utf8")
