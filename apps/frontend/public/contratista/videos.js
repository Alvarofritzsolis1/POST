// Cada escena dura cinco segundos. El mismo texto permite leer el video sin reproducirlo.
const videos = {
  inicio: ["Tu primera obra", [
    ["helmet","Tu trabajo","¿Vas a pintar una casa? Acuerda el precio","y quién comprará la pintura."],
    ["id","Tu RUT","Elige si cobrarás con tu propio RUT","o con el de una empresa."],
    ["list","Tus trámites","Sigue los pasos de tu lista. Marca","cada trámite cuando lo termines."],
    ["folder","Tu ingreso","Entrega los documentos y espera el permiso","del encargado antes de entrar a la obra."]
  ]],
  claves: ["Tus dos claves", [
    ["id","Cédula y correo","Ten a mano tu cédula y un correo","que puedas abrir desde tu teléfono."],
    ["key","ClaveÚnica","Pide el código al Registro Civil.","En ClaveÚnica, elige «Activa» y úsalo."],
    ["screen","Clave Tributaria","En el sitio del SII, usa tu RUT para","solicitar tu Clave Tributaria."],
    ["lock","Solo para ti","Prueba tus claves en los portales oficiales.","Nunca las envíes por mensaje."]
  ]],
  empresa: ["Crear una empresa", [
    ["id","¿Otro RUT?","Si cobrarás con tu RUT personal,","puedes saltarte la creación de empresa."],
    ["screen","Constituir","En Tu Empresa en un Día, entra con","ClaveÚnica y elige «Constituir»."],
    ["list","Antes de firmar","Revisa el nombre, la dirección, el trabajo,","los aportes y quién podrá firmar."],
    ["folder","RUT y estatuto","Firma en línea o en notaría. Guarda el RUT","y el Estatuto Actualizado de la empresa."]
  ]],
  domicilio: ["El domicilio del negocio", [
    ["house","Dirección y rol","Anota la dirección de tu negocio y el rol,","el número que identifica la propiedad."],
    ["list","Si arriendas","Revisa si tu contrato te permite usar","el lugar para tu trabajo."],
    ["folder","Si te lo prestan","Pide al dueño un permiso escrito con","los nombres, la dirección y el uso."],
    ["house","Municipalidad","Antes de arrendar, consulta si puedes","trabajar allí y qué patente necesitas."]
  ]],
  sii: ["Inicio de actividades", [
    ["screen","Iniciar actividades","Entra al SII. Elige «Iniciar actividades»","y el RUT con el que cobrarás."],
    ["helmet","Ejemplo · Pintura","Indica la fecha de inicio. Si pintas casas,","busca el giro que describa ese trabajo."],
    ["house","Tu domicilio","Agrega la dirección del negocio y tu correo.","Adjunta lo que te solicite el SII."],
    ["folder","Certificado","Revisa y envía. Si te piden cambios,","corrige los datos y guarda el certificado."]
  ]],
  factura: ["Cómo cobrar", [
    ["list","Antes de cotizar","Pregunta qué documento te pedirán","para pagarte y si el precio incluye IVA."],
    ["coins","$100.000 + IVA","Ejemplo con IVA del 19 % sobre $100.000.","Suma $19.000. El total es $119.000."],
    ["screen","Verificación","Si necesitas emitir facturas, consulta al SII","si debes verificar tu actividad."],
    ["key","Certificado digital","Para facturar en el sistema gratuito del SII,","revisa el certificado digital y la inscripción."]
  ]],
  seguro: ["El seguro laboral", [
    ["helmet","Antes de ir","Consulta en tu mutualidad o en el ISL","si estás cubierto ante accidentes."],
    ["id","Si trabajas solo","Si emites boletas de honorarios, revisa","si la declaración de renta te dio cobertura."],
    ["list","Con trabajadores","Confirma el seguro del equipo y el tuyo.","Pregunta qué porcentaje debes pagar."],
    ["folder","Comprobante","Pide el comprobante y revisa las fechas.","¿Ya estás cubierto el día en que empiezas?"]
  ]],
  f30: ["Qué certificado pedir", [
    ["list","Pregunta en la obra","Antes de hacer el trámite, confirma","qué documento te piden y para qué mes."],
    ["id","Sin personal","Si trabajas solo, pide el formato de","declaración para independientes."],
    ["screen","F30","Si eres empleador, busca el F30 en Mi DT.","Muestra multas y deudas previsionales."],
    ["folder","F30-1","El F30-1 acredita el cumplimiento laboral","y previsional de una obra y un período."]
  ]],
  contratos: ["Contratar personal", [
    ["list","Por cada persona","Escribe la tarea, el lugar, la fecha","de inicio, el horario y el sueldo."],
    ["folder","Dos copias","Revisa el plazo de firma según el contrato.","Firmen y guarden una copia cada uno."],
    ["screen","Mi DT","Entra como empleador. Abre el Registro","Electrónico Laboral y registra el contrato."],
    ["coins","Cada mes","Guarda el comprobante del registro.","Paga los sueldos y las cotizaciones."]
  ]],
  seguridad: ["Seguridad en obra", [
    ["helmet","Antes de trabajar","Pregunta qué peligros tiene tu tarea","y cómo prevenir un accidente."],
    ["list","Si tienes personal","Anota los riesgos y las medidas. Define","quién las aplicará y en qué fecha."],
    ["folder","Protección","Si eres empleador, entrega los equipos,","enseña a usarlos y guarda el registro."],
    ["house","Inducción","Asiste a la charla de la obra. Ubica","las salidas y el punto de encuentro."]
  ]],
  ingreso: ["Entrar a la obra", [
    ["list","El acuerdo","Deja por escrito qué harás, el precio,","los materiales y la fecha de pago."],
    ["folder","Tu carpeta","Pide la lista a la obra. Envía los papeles","por el canal que te indiquen."],
    ["screen","Correcciones","Pregunta si falta algo. Corrige los datos","y vuelve a enviar lo que te pidieron."],
    ["helmet","Autorización","Espera el permiso del encargado.","Marcar la lista no te autoriza a entrar."]
  ]],
  costos: ["Cuánto reservar", [
    ["coins","Ejemplo · $30.000","Si compras equipos por $30.000, anota","ese monto en gastos iniciales."],
    ["list","Cada mes","Anota por separado lo que pagarás","cada mes, como tu seguro laboral."],
    ["screen","¿Aún no sabes?","Deja el monto vacío si falta cotizar.","Escribe cero si el gasto no corresponde."],
    ["coins","Dos totales","Revisa cuánto necesitas para empezar","y cuánto debes reservar cada mes."]
  ]]
};
