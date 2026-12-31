"""Native contractor induction; immutable 13-page master and unsigned output.

Known data are real, selectable PDF text using the template's typefaces. Long
data wrap into native rows; no horizontal glyph scaling and no truncation.
Manual AcroForm widgets are preserved, relocated only with their original row.
"""
from datetime import date
from functools import lru_cache
from pathlib import Path
import re

import fitz

TEMPLATE = Path(__file__).with_name("templates") / "induccion_contratistas_2026.pdf"
FIELDS = {
    "name": "empresa_nombre", "rut": "empresa_rut",
    "representative_name": "representante_nombre", "representative_rut": "representante_rut",
    "address": "empresa_direccion", "email": "empresa_correo",
    "phone": "empresa_telefono", "specialty": "especialidad",
}
DATE_PARTS = {f"pts_{i:02d}_fecha_{part}" for i in range(1, 6)
              for part in ("dia", "mes", "anio_ultimo_digito")}
FONT_NAMES = {"serif": "LiberationSerif-Regular.ttf", "serifbold": "LiberationSerif-Bold.ttf",
              "sans": "LiberationSans-Regular.ttf", "bold": "LiberationSans-Bold.ttf"}
FONT_RESOURCES = {style: "Javiera" + style.title() for style in FONT_NAMES}
FONT_DIRS = (Path("/usr/share/fonts/truetype/liberation"),
             Path("/usr/share/fonts/truetype/liberation2"), Path("/usr/share/fonts/liberation"))
BLACK = (0, 0, 0)


class InductionDataError(ValueError):
    """Controlled validation error suitable for the public API."""


@lru_cache(maxsize=4)
def native_font(style):
    for folder in FONT_DIRS:
        path = folder / FONT_NAMES[style]
        if path.is_file():
            return path
    raise RuntimeError("Falta la fuente del formato maestro de inducción.")


@lru_cache(maxsize=4)
def font(style):
    return fitz.Font(fontfile=str(native_font(style)))


def wrapped(value, width, size, style="sans"):
    f = font(style)
    if any(ord(ch) < 32 or not f.has_glyph(ord(ch)) for ch in value):
        raise InductionDataError("Los datos contienen caracteres no compatibles con el formato.")
    # Wrap at spaces, and at glyph boundaries for a long unbroken identifier
    # such as an email. Do not insert hyphens or discard any characters.
    lines, line = [], ""
    for word in value.split(" "):
        candidate = (line + " " + word) if line else word
        if f.text_length(candidate, fontsize=size) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
            line = ""
        for ch in word:
            if line and f.text_length(line + ch, fontsize=size) > width:
                lines.append(line)
                line = ""
            line += ch
    if line or not lines:
        lines.append(line)
    return lines


def text(page, x, y, value, size, style="sans"):
    page.insert_text((x, y), value, fontsize=size, fontname=FONT_RESOURCES[style],
                     fontfile=str(native_font(style)), color=BLACK)


def lines(page, x, y, value, width, size, style="sans", *, center=False, leading=None):
    step = leading or size * 1.18
    for i, line in enumerate(wrapped(value, width, size, style)):
        offset = (width - font(style).text_length(line, fontsize=size)) / 2 if center else 0
        text(page, x + offset, y + i * step, line, size, style)
    return y + len(wrapped(value, width, size, style)) * step


def erase(page, rect, *, graphics=2):
    page.add_redact_annot(fitz.Rect(rect), fill=(1, 1, 1), cross_out=False)
    page.apply_redactions(images=0, graphics=graphics, text=0)


def line(page, a, b, width=.65):
    page.draw_line(a, b, color=BLACK, width=width)


def move_widget(page, widget, rect):
    # Updating the existing object retains its field identity and AcroForm root.
    # Rectangle edits must occur after redactions, which may reload annotations.
    widget.rect = fitz.Rect(rect)
    widget.update()


def native_region(page, source, top, bottom, offset):
    """Copy a clipped original vector region, translated, without rasterizing."""
    if offset:
        page.show_pdf_page(fitz.Rect(0, top + offset, page.rect.width, bottom + offset),
                           source, page.number, clip=fitz.Rect(0, top, page.rect.width, bottom),
                           keep_proportion=False, overlay=True)


def row(page, y, label, value, *, x=68, right=548, size=11.8, style="sans",
        label_style=None, gap=6, underline=False, minimum=18):
    # Label remains on its native baseline. The value gets the remainder of the
    # line, then the full width on continuation lines, not printer-condensed text.
    ls = label_style or style
    text(page, x, y, label, size, ls)
    start = x + font(ls).text_length(label, fontsize=size) + gap
    width = right - start
    if width < 110:
        start, y, width = x + 5, y + size * 1.25, right - x - 5
    # For long values, wrap consistently in a full-width indented block.
    if len(wrapped(value, width, size, style)) > 1:
        start, y, width = x + 7, y + size * 1.20, right - x - 7
    end = lines(page, start, y, value, width, size, style)
    if underline:
        line(page, (start, end - size * 1.18 + 2.5), (right, end - size * 1.18 + 2.5), .45)
    return max(y + minimum, end + 5)


def check_bottom(y, limit, name):
    if y > limit:
        raise InductionDataError(f"Los datos de {name} exceden el espacio disponible sin perder legibilidad.")


def registration(page, source, values):
    # Replace the placeholder in the header with a proper document description.
    # The exact worksite appears in its own full-width row below; do not force a
    # second tiny copy of a long worksite name into the document-control cell.
    erase(page, (332, 124, 440, 136), graphics=0)
    text(page, 340, 132.88, "Registro de Faena", 9.08, "serif")
    rows = [
        ("Nombre de la empresa", "empresa_nombre"),
        ("RUT", "empresa_rut"),
        ("Organismo Administrador\nde la ley N° 16.744", "empresa_mutualidad"),
        ("Nombre del encargado\n(representante)", "representante_nombre"),
        ("RUT (Encargado)", "representante_rut"),
        ("N° de trabajadores", "empresa_numero_trabajadores"),
        ("Fecha de inicio", "contrato_fecha_inicio"),
        ("Fecha de término", "contrato_fecha_termino"),
        ("Especialidad", "especialidad"),
        ("Correo Electrónico", "empresa_correo"),
        ("Número Telefónico", "empresa_telefono"),
        ("Dirección", "empresa_direccion"),
        ("Obra", "obra_nombre"),
        ("Dirección de obra", "obra_direccion"),
    ]
    # Maintain the two-column register, and shift the original schedule down
    # only when multiline fields require extra room. All manual cells follow.
    x0, split, right = 67.2, 230.0, 548.5
    size = 10.8
    padding,minimum,lead,top=6,19,1.16,249.5
    def heights(s):
        return [max(minimum, padding + max(len(label.split("\n")),
                    len(wrapped(values.get(key, ""), right-split-9, s, "serif"))) * s * lead)
                for label, key in rows]
    hs = heights(size)
    # Preserve comfortable size for all ordinary names; the extreme combined
    # values can use the source's compact table size but never width scaling.
    if sum(hs) > 385:
        size = 10
        hs = heights(size)
    if sum(hs)>404:
        split,size,padding,minimum,lead,top=202,9.5,4,16,1.12,235.5
        hs=heights(size)
    table_bottom = top + sum(hs)
    offset = max(0, table_bottom - 565.8)
    check_bottom(690 + offset, 779, "la ficha de registro")
    erase(page, (64, 248, 551, 567))
    if offset:
        erase(page, (62, 579, 551, 691))
        native_region(page, source, 579, 691, offset)
    y = top
    relocated = {}
    for (label, name), h in zip(rows, hs):
        page.draw_rect((x0, y, right, y+h), color=BLACK, width=.55)
        line(page, (split,y), (split,y+h), .55)
        for i, part in enumerate(label.split("\n")):
            text(page, x0+4, y+size+2+i*size*lead, part, size, "serif")
        if name in values:
            lines(page, split+5, y+size+2, values[name], right-split-9, size, "serif", leading=size*lead)
        else:
            relocated[name] = fitz.Rect(split+2,y+1,right-2,y+h-1)
        y += h
    for w in list(page.widgets()):
        if w.field_name in relocated:
            move_widget(page, w, relocated[w.field_name])
        elif offset and w.rect.y0 > 570:
            move_widget(page, w, w.rect + (0, offset, 0, offset))


def induction_header(page, source, values):
    x0, split, col3, col4, right = 66.3, 184, 409, 445, 551.2
    rows = [("OBRA", "obra_nombre", "Fecha", "fecha_induccion"),
            ("EMPRESA CONTRATISTA","empresa_nombre","RUT","empresa_rut"),
            ("REPRESENTANTE LEGAL","representante_nombre","RUT","representante_rut")]
    size=10
    compact=max(len(wrapped(values[k],col3-split-8,size)) for _,k,_,_ in rows)<=3
    if compact:
        hs=[max(14,4+len(wrapped(values[k],col3-split-8,size))*11.8) for _,k,_,_ in rows]
    else:
        size=9.5
        hs=[max(15,4+len(wrapped(values[k],right-split-8,size))*11.2) for _,k,_,_ in rows]
        hs.append(16)
    start=192
    end=start+sum(hs)
    offset=max(0,end-229)
    check_bottom(700+offset,782,"el encabezado de inducción")
    erase(page,(65,191,552,230))
    if offset:
        erase(page,(63,231,567,701))
        native_region(page,source,231,701,offset)
    y=start
    for (label,key,l2,k2),h in zip(rows,hs):
        page.draw_rect((x0,y,right,y+h),color=BLACK,width=.6)
        line(page,(split,y),(split,y+h),.6)
        text(page,x0+4,y+11,label,9,"bold")
        if compact:
            for x in (col3,col4): line(page,(x,y),(x,y+h),.6)
            lines(page,split+4,y+11,values[key],col3-split-8,size)
            text(page,col3+3,y+11,l2,9,"bold")
            lines(page,col4+4,y+11,values[k2],right-col4-7,size)
        else:
            lines(page,split+4,y+11,values[key],right-split-8,size,leading=11.2)
        y+=h
    if not compact:
        page.draw_rect((x0,y,right,y+16),color=BLACK,width=.6)
        for x in (214,369): line(page,(x,y),(x,y+16),.6)
        text(page,x0+4,y+11,"Fecha: "+values["fecha_induccion"],9.5)
        text(page,218,y+11,"RUT empresa: "+values["empresa_rut"],9.5)
        text(page,373,y+11,"RUT representante: "+values["representante_rut"],9.5)


def reception_regulation(page, values):
    erase(page,(65,250,550,543))
    y=266
    y=lines(page,68,y,"Declaro recibir por parte de la empresa mandante, CONSTRUCTORA PEHUENCHE LTDA. Un ejemplar para mi empresa contratista",480,11.8)
    y=lines(page,68,y+3,values["empresa_nombre"]+", del",480,11.8)
    y=lines(page,68,y+3,"“REGLAMENTO DE SEGURIDAD ESPECIAL PARA EMPRESAS CONTRATISTAS Y SUBCONTRATISTAS”.",480,11.8,"bold")
    y=lines(page,68,y+3,"y manifiesto estar conforme con su contenido y aceptar todas las disposiciones reglamentadas, no pudiendo alegar desconocimiento a partir de esta fecha.",480,11.8)
    y=row(page,max(427,y+22),"Nombre Representante:",values["representante_nombre"],underline=True)
    y=row(page,y+5,"Rut:",values["representante_rut"],underline=True)
    y=row(page,y+5,"Fecha de Recepción:",values["fecha_recepcion_reglamento"],underline=True)
    check_bottom(y,566,"acuse del reglamento")


def designation(page, source, values):
    erase(page,(94,252,520,475))
    erase(page,(95,505,520,621))
    total=sum(len(values.get(k,"")) for k in ("empresa_nombre","representante_nombre","especialidad","representante_especial_nombre"))
    shift=110 if total>280 else 66
    extreme=total>500
    if extreme:
        line(page,(113,701),(245,701),.7)
        line(page,(367,701),(500,701),.7)
        lines(page,113,714,"Firma Contratista",132,11.8,"serif",center=True)
        lines(page,367,714,"Firma Representante",133,11.8,"serif",center=True)
        line(page,(206,746),(405,746),.7)
        lines(page,206,759,"V°B° Depto. de Prevención de Riesgo",199,10.9,"serif",center=True)
    else:
        native_region(page,source,505,621,shift)
    x0,right=95.8,518.0
    # A flexible two-column table keeps the legal company name and RUT aligned.
    split=399
    company_lines=wrapped(values["empresa_nombre"],split-x0-8,11,"sans")
    bottom=278+len(company_lines)*13+4
    page.draw_rect((x0,255,right,bottom),color=BLACK,width=.6)
    line(page,(split,255),(split,bottom),.6)
    line(page,(x0,273),(right,273),.6)
    text(page,x0+4,268,"NOMBRE EMPRESA CONTRATISTA",10,"sans")
    text(page,split+4,268,"RUT",10,"sans")
    lines(page,x0+4,285,values["empresa_nombre"],split-x0-8,11,"sans",leading=13)
    text(page,split+4,285,values["empresa_rut"],11,"sans")
    y=max(bottom+17,319)
    y=row(page,y,"El que suscribe:",values["representante_nombre"],x=x0,right=right,size=11.4,style="serif",minimum=16)
    y=row(page,y,"Rut:",values["representante_rut"]+",",x=x0,right=right,size=11.4,style="serif",minimum=16)
    y=row(page,y,"contratista del área de:",values["especialidad"]+",",x=x0,right=right,size=11.4,style="serif",minimum=16)
    y=lines(page,x0,y+1,"Designa como representante especial para los efectos del reglamento especial para empresas contratista y subcontratista al Don.",right-x0,11.4,"serif")
    if values.get("representante_especial_nombre"):
        y=row(page,y+1,"Nombre:",values["representante_especial_nombre"],x=x0,right=right,size=11.4,style="serif",underline=True,minimum=16)
        y=row(page,y,"Rut.",values["representante_especial_rut"],x=x0,right=right,size=11.4,style="serif",underline=True,minimum=16)
    else:
        fields={"representante_especial_nombre":fitz.Rect(x0+49,y-9,right,y+5),
                "representante_especial_rut":fitz.Rect(x0+28,y+12,right,y+26)}
        text(page,x0,y+1,"Nombre:",11.4,"serif")
        text(page,x0,y+22,"Rut.",11.4,"serif")
        for w in list(page.widgets()):
            if w.field_name in fields:
                r=fields[w.field_name]
                line(page,(r.x0,r.y1),(r.x1,r.y1),.45)
                move_widget(page,w,r)
        y+=41
    y=lines(page,x0,y+1,"el cual me representará en todo lo relacionado al área de Prevención de Riesgos.",right-x0,11.4,"serif")
    check_bottom(y,688 if extreme else 496+shift,"designación del representante especial")


def program(page, source, values):
    erase(page,(66,286,550,555))
    erase(page,(66,587,550,628))
    shift=105 if len(values["representante_nombre"])*2+len(values["especialidad"])>265 else 42
    native_region(page,source,587,628,shift)
    y=row(page,305,"El que suscribe:",values["representante_nombre"],size=12.5,label_style="bold")
    y=row(page,y+6,"Contratista del área de:",values["especialidad"],size=12.5,label_style="bold")
    y=lines(page,68,y+9,"Declaro recibir por parte de la Constructora Pehuenche Limitada, el siguiente Programa de Prevención de Riesgos, comprometiéndome a cumplir con todas las actividades estipuladas.",480,11.8)
    y=row(page,max(y+20,430),"Nombre Representante empresa contratistas:",values["representante_nombre"],label_style="bold")
    y=row(page,y+5,"Rut Representante empresa contratistas:",values["representante_rut"],label_style="bold")
    y=row(page,y+9,"Fecha Recepción:",values["fecha_recepcion_programa"],label_style="bold")
    check_bottom(y,576+shift,"recepción del programa")


def risk(page, source, values):
    erase(page,(66,374,550,550))
    erase(page,(66,599,550,640))
    shift=95 if len(values["empresa_nombre"])+len(values["representante_nombre"])>240 else 40
    native_region(page,source,599,640,shift)
    y=392
    for lab,key in (("Nombre Empresa Contratista:","empresa_nombre"),
                    ("Rut de la Empresa Contratista:","empresa_rut"),
                    ("Nombre Representante Empresa Contratista:","representante_nombre"),
                    ("Rut Representante Empresa Contratista:","representante_rut"),
                    ("Fecha Recepción:","fecha_recepcion_evaluacion")):
        y=row(page,y,lab,values[key],size=12.26,underline=True)
    check_bottom(y,586+shift,"recepción de evaluación de riesgos")


def pts(page, source, values, current_date):
    p=f"pts_{page.number-5:02d}_"
    # Relocate the lower original PTS procedure/signature block to create
    # additional writing space above when long names/specialties are entered.
    fields=[("NOMBRE:",p+"trabajador_nombre"),("RUT:",p+"trabajador_rut"),
            ("ESPECIALIDAD:",p+"especialidad")]
    count=sum(max(0,len(wrapped(values[k],468,10.38))-1) for _,k in fields)
    offset=min(60,count*15)
    erase(page,(66,335,549,445))
    if offset:
        erase(page,(65,450,550,657))
        native_region(page,source,450,657,offset)
        for w in list(page.widgets()):
            if w.field_name.endswith("_procedimiento_manual"):
                move_widget(page,w,w.rect+(0,offset,0,offset))
    y=352.4
    for label,key in fields:
        y=row(page,y,label,values[key],size=10.38,underline=True,minimum=24)+4
    check_bottom(y,460+offset,"PTS")
    erase(page,(178.8,547+offset,374,570.5+offset))
    line(page,(180.7,566.75+offset),(327.8,566.75+offset),.8)
    text(page,183.3,564.03+offset,current_date,9.84)


def evaluation_header(page, source, values):
    erase(page,(487,90,528,102),graphics=0)
    text(page,482,98.82,"N° Pág.: 1 de 2",9.08,"serif")
    erase(page,(94,182,522,222))
    y=197
    name_lines=wrapped(values["test_nombre"],371,10)
    second=y+len(name_lines)*11.8+5
    score_y=second+17
    offset=max(0,score_y+10-240)
    check_bottom(685+offset,778,"evaluación de aprendizaje")
    if offset:
        erase(page,(92,241,523,685))
        native_region(page,source,241,685,offset)
    text(page,95.3,y,"NOMBRE:",10,"bold")
    lines(page,147,y,values["test_nombre"],371,10)
    text(page,95.3,second,"RUT:",10,"bold")
    text(page,125,second,values["test_rut"],10)
    text(page,287,second,"FECHA:",10,"bold")
    text(page,329,second,values["test_fecha"],10)
    text(page,95.3,score_y,"PUNTAJE:",10,"bold")
    score=fitz.Rect(149,score_y-12,260,score_y+3)
    line(page,(score.x0,score.y1),(score.x1,score.y1),.5)
    for w in list(page.widgets()):
        if w.field_name=="test_puntaje_manual":
            move_widget(page,w,score)
        elif offset and w.rect.y0>240:
            move_widget(page,w,w.rect+(0,offset,0,offset))


def evaluation_final(page, values):
    erase(page,(487,90,528,102),graphics=0)
    text(page,482,98.82,"N° Pág.: 2 de 2",9.08,"serif")
    value=values["test_nombre"]
    size=11.99
    ls=wrapped(value,206,size,"serif")
    # Use the full depth of the signature table, extending it downward only
    # when a genuinely long personal name needs another native line.
    bottom=max(668.48,617+len(ls)*size*1.18+9)
    check_bottom(bottom,773,"nombre final")
    if bottom>668.48:
        erase(page,(94,599,523,670))
        page.draw_rect((96.25,601.27,521.2,bottom),color=BLACK,width=.65)
        line(page,(96.25,615.8),(521.2,615.8),.65)
        line(page,(314,601.27),(314,bottom),.65)
        lines(page,96.25,613.1,"NOMBRE",217.75,12,"serifbold",center=True)
        lines(page,314,613.1,"FIRMA",207.2,12,"serifbold",center=True)
    first=616+(bottom-616-len(ls)*size*1.18)/2+size
    lines(page,101,first,value,206,size,"serif",center=True)


def render_contractor_induction(company, site_name, site_address, today: date, *,
                                special_name="", special_rut="", contract_start: date | None = None) -> bytes:
    values={widget:company[key].strip() for key,widget in FIELDS.items()}
    current_date=today.strftime("%d-%m-%Y")
    if not site_name.strip() or not site_address.strip() or not all(values.values()):
        raise InductionDataError("Completa los datos obligatorios y la dirección de obra en Configuración de JAVIERA.")
    values.update(obra_nombre=site_name.strip(),obra_direccion=site_address.strip(),
                  fecha_induccion=current_date,fecha_recepcion_reglamento=current_date,
                  fecha_recepcion_programa=current_date,fecha_recepcion_evaluacion=current_date,
                  test_nombre=values["representante_nombre"],test_rut=values["representante_rut"],
                  test_fecha=current_date)
    if contract_start:
        values["contrato_fecha_inicio"]=contract_start.strftime("%d-%m-%Y")
    if bool(special_name.strip()) != bool(special_rut.strip()):
        raise InductionDataError("Completa nombre y RUT del representante especial o déjalo para completar manualmente.")
    if special_name.strip():
        values.update(representante_especial_nombre=special_name.strip(),representante_especial_rut=special_rut.strip())
    for idx in range(1,6):
        p=f"pts_{idx:02d}_"
        values.update({p+"trabajador_nombre":values["representante_nombre"],
                       p+"trabajador_rut":values["representante_rut"],p+"especialidad":values["especialidad"]})
    automated=set(values)|DATE_PARTS
    with fitz.open(TEMPLATE) as source, fitz.open(TEMPLATE) as doc:
        if doc.page_count!=13:
            raise RuntimeError("El formato maestro de inducción no tiene 13 páginas.")
        roots_kind,roots_raw=doc.xref_get_key(doc.pdf_catalog(),"AcroForm/Fields")
        if roots_kind!="array":
            raise RuntimeError("Falta el árbol del formulario maestro.")
        roots=[int(x) for x in re.findall(r"(\d+)\s+0\s+R",roots_raw)]
        names={xref:doc.xref_get_key(xref,"T")[1] for xref in roots}
        if not automated.issubset(set(names.values())):
            raise RuntimeError("Faltan campos esperados en el formato maestro de inducción.")
        seen=set()
        for page in doc:
            for w in list(page.widgets()):
                if w.field_name in automated:
                    seen.add(w.field_name)
                    page.delete_widget(w)
            pi=page.number
            if pi==0: registration(page,source,values)
            elif pi==1: induction_header(page,source,values)
            elif pi==2: reception_regulation(page,values)
            elif pi==3: designation(page,source,values)
            elif pi==4: program(page,source,values)
            elif pi==5: risk(page,source,values)
            elif 6<=pi<=10: pts(page,source,values,current_date)
            elif pi==11: evaluation_header(page,source,values)
            elif pi==12: evaluation_final(page,values)
        if seen!=automated:
            raise RuntimeError("Faltan campos esperados en las páginas de inducción.")
        manual_roots=" ".join(f"{xref} 0 R" for xref in roots if names[xref] not in automated)
        doc.xref_set_key(doc.pdf_catalog(),"AcroForm/Fields",f"[{manual_roots}]")
        doc.xref_set_key(doc.pdf_catalog(),"AcroForm/NeedAppearances","false")
        from .javiera_paper import normalize_letter_pages
        normalize_letter_pages(doc)
        return doc.tobytes(garbage=3,deflate=True)
