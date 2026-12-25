from comun import *
FICHERO='asesoria-nomada-digital-teletrabajo-espana.html'
TITULO='Nómada digital en España en 2027: impuestos y cotización'
DESC='Teletrabajas desde España: con 60.000 € de sueldo pagas 14.400 € con la Ley Beckham o 14.528 € sin ella (soltero, C. Valenciana). Cotización y plazos.'
C='contacto.html?pagina=asesoria-nomada-digital-teletrabajo-espana.html'
WA='https://wa.me/34614365547?text=Hola%2C%20quiero%20presupuesto%20como%20n%C3%B3mada%20digital%20o%20teletrabajador%20en%20Espa%C3%B1a.%20Pa%C3%ADs%20donde%20vivo%20ahora%3A%20__.%20Trabajo%20para%20%28empresa%20extranjera%20o%20clientes%20propios%29%3A%20__.%20Fecha%20de%20llegada%20a%20Espa%C3%B1a%3A%20__.'
CTA1=f'<a class="btn btn--primary" href="{C}">Pedir presupuesto</a><a class="btn btn--ghost" href="{WA}" target="_blank" rel="noopener">Escribir por WhatsApp</a>'
CTA2=f'<a class="btn btn--onnavy" href="{C}">Pedir presupuesto</a><a class="btn btn--onnavy-ghost" href="{WA}" target="_blank" rel="noopener">Escribir por WhatsApp</a>'
NAV=[('cuanto','Cuánto pagas'),('seguridad-social','Seguridad Social'),('plazos','Plazos'),('datos','Qué necesitamos'),('contacto','Contacto')]
LEAD='Si vives en España y trabajas en remoto para una empresa de fuera o para tus propios clientes, vemos en qué país te toca pagar impuestos y cotizar, si te conviene la Ley Beckham, y presentamos aquí tus altas y declaraciones. Grupo Avanza Consultores es una asesoría fiscal, contable y laboral de Paterna (Valencia). Trabajamos online con toda España, también antes de que llegues.'
HERO=['En 2027, un empleado soltero y sin hijos que gana 80.000 € paga 19.200 € con la Ley Beckham y unos 23.300 € con la Renta de siempre en la Comunitat Valenciana. Con 40.000 € sale mejor la Renta de siempre. A un autónomo sin gastos que factura 3.000 € al mes sin IVA le quedan unos 2.505 € al mes el primer año. Mira <a href="#cuanto">cuánto pagarías tú</a>.',
 'Atendemos por escrito en español, inglés, francés, alemán y ruso, y por teléfono en español en el <a href="tel:+34614365547">614 365 547</a>. En ruso, el contacto está en <a href="ru-usluga-tsifrovoy-kochevnik-ispaniya.html" hreflang="ru">nuestra página en ruso</a>.']
SEC=[
('cuanto','Cuánto pagarías en España en 2027',
 P('Las dos tablas son para una persona soltera, menor de 65 años, sin hijos ni otros ingresos, que vive todo el año en la Comunitat Valenciana y cotiza en España.')+'\n    <h3 id="empleado">Si trabajas por cuenta ajena</h3>\n'+
 tabla('es','t4','IRPF de un año de quien teletrabaja por cuenta ajena, según el sueldo',['Sueldo bruto al año','Ley Beckham','Renta general'],SUELDO)+'\n'+
 N(f'Con la Ley Beckham se paga {B(IRPF,"a93","el 24 % de todo el sueldo")}, hasta 600.000 €, el año en que te haces residente y los cinco siguientes. En la Renta general se restan las cotizaciones y 2.000 € de gastos, y se aplican {B(IRPF,"a63","la escala del Estado")} y {B(VAL,"a2","la valenciana de 2027")}. Las cotizaciones llevan {B(RDL46,"a3","las subidas ya aprobadas para 2027")}, también la de la base máxima; los demás tipos son {B(COT,"a4","los de 2026")}, porque la orden de 2027 aún no se ha publicado. En este ejemplo las dos cuestan lo mismo con unos 59.000 €.')+'\n'+
 P(f'Una empresa que no opera en España no tiene que retenerte IRPF solo porque trabajes desde tu casa de aquí (Dirección General de Tributos, consulta vinculante V1339-26). Entonces pagas el impuesto de todo el año con la declaración, en la primavera siguiente. Con 60.000 € y la Renta general son 14.528 €. {B(RIRPF,"a62","Si la presentas en plazo, puedes pagar el 60 % entonces y el 40 % más adelante")}, sin intereses. Te decimos cuánto conviene apartar cada mes.')+'\n    <h3 id="autonomo">Si eres autónomo</h3>\n'+
 tabla('es','t4','Lo que le queda al mes a un autónomo sin gastos, después de la cuota y el IRPF',['Facturas al mes, sin IVA','Te queda el primer año','Te queda desde el tercero'],AUTO)+'\n'+
 N(f'Son medias mensuales de 2027, con la Renta general y sin gastos. El primer año cuenta con la {B("BOE-A-2007-13409","a3-5","cuota reducida")}, 89,51 € al mes, y con {B(IRPF,"a32","la reducción del 20 % por inicio de actividad")}. Las cuotas de cada tramo están en la <a href="alta-de-autonomo-en-valencia.html#cuotas-2027">tabla de cuotas de autónomos de 2027</a>.')+'\n'+
 P('Con hijos, gastos, inversiones o una casa fuera, o si vives en otra comunidad, el resultado cambia. Hacemos la cuenta con tus números y te la damos por escrito antes de que decidas.')),
('seguridad-social','En qué país te toca cotizar',
 P('Lo decide el sitio desde el que trabajas, no el país de la empresa ni el de la cuenta donde cobras. Conviene aclararlo antes de venir, porque de ahí dependen el plazo de la Ley Beckham y las altas.')+'\n'+
 T('t2','Qué Seguridad Social te corresponde según cómo trabajas',['Cómo trabajas','Dónde cotizas, en general'],[
 ['Solo desde España, por cuenta ajena o como autónomo',f'<a href="{UE}">En España</a>, aunque tu empresa y todos tus clientes estén en otro país de la UE'],
 ['Tu empresa de la UE, el EEE o Suiza te envía aquí para 24 meses como mucho','En tu país, si se cumplen las condiciones. Lo acredita el certificado A1'],
 ['Parte en España y parte en el país de tu empresa, dentro de la UE, el EEE o Suiza',f'Con menos del 25 % de tu tiempo en España, en el país de la empresa. Del 25 % a menos del 50 %, puedes seguir allí {D("BOE-A-2023-17874","si lo pides y los dos países han firmado el acuerdo de teletrabajo")}. En los demás casos, en España'],
 ['Autónomo en España y en otro de esos países','En España, si vives aquí y haces aquí una parte sustancial de tu actividad; como referencia, el 25 % o más'],
 ['Tu empresa o tu negocio está en el Reino Unido, en Estados Unidos o en otro país con convenio','Si vienes por tu cuenta y trabajas solo desde aquí, normalmente en España. Si te envía la empresa por un tiempo, puede que sigas en tu país con un certificado. Miramos el convenio que toca'],
 ['El país no tiene convenio con España','En España por lo que trabajes aquí, y puede que también en el otro país'],
 ])+'\n'+
 P(f'Si trabajas por cuenta ajena y te toca España, tu empresa tiene que inscribirse en la Seguridad Social, {B(RGA,"a32","darte de alta antes del primer día")} y pagar las cuotas cada mes. No necesita oficina ni sociedad aquí. Podemos llevárselo todo: mira nuestro servicio de <a href="nominas-y-gestion-laboral.html">nóminas y gestión laboral</a>.')),
('plazos','Qué se presenta y cuándo',
 T('t3','Qué presenta en España quien trabaja en remoto, y cuándo',['Qué','Cuándo toca','Plazo'],[
 ['Alta en la Seguridad Social','Si te toca cotizar en España',f'{B(RGA,"a32","Antes de empezar, y como pronto 60 días antes")}. La pide tu empresa o, si eres autónomo, tú'],
 ['Modelo 036, el alta en Hacienda','Autónomos',f'{B(CENSO,"a9","Antes de empezar")}'],
 ['Modelo 149, para acogerte a la Ley Beckham','Si cumples las condiciones y te conviene',f'{B(RIRPF,"a116","Seis meses")} desde la fecha de inicio que figure en tu alta en España o, si sigues cotizando en tu país, en el A1 o certificado equivalente'],
 ['Modelos 303 (IVA) y 130 (IRPF)','Autónomos, según la actividad y los clientes','Del 1 al 20 de abril, julio y octubre, y del 1 al 30 de enero'],
 ['Declaración de la Renta','Cada año en que seas residente fiscal, si no aplicas la Ley Beckham','De abril a junio del año siguiente'],
 ['Modelo 151, la declaración con la Ley Beckham','Cada año que la apliques, en lugar de la Renta','Las mismas fechas que la Renta'],
 ])+'\n'+
 P(f'Eres residente fiscal todo el año si pasas en España {B(IRPF,"a9","más de 183 días")} de ese año, o si aquí está tu trabajo o negocio principal. Si lo eres ese año, la Renta general incluye lo que ganas en cualquier país, también lo de antes de venir. Unos pocos días pueden decidir en qué país pagas el impuesto de un año entero: mira <a href="servicio-residencia-fiscal-certificado.html">cómo revisamos tu residencia fiscal</a>. En el País Vasco y Navarra los modelos y los plazos son distintos.')),
('servicio','Situaciones habituales',
 T('t2','Tu situación y lo que hacemos',['Tu situación','Lo que hacemos'],[
 ['Todavía no has venido','Comparamos fechas de llegada, te decimos desde cuándo serías residente y calculamos lo que pagarías con la Ley Beckham y sin ella'],
 ['Trabajas por cuenta ajena y tu empresa no tiene oficina en España','Vemos quién tiene que cotizar por ti. Si toca España, le explicamos a tu empresa lo que tiene que hacer y, si nos contrata, lo hacemos nosotros'],
 ['Trabajas también algunos días en la sede de tu empresa, en otro país','Ese país puede, en general, gravar el sueldo de esos días. En tu Renta descontamos ese impuesto, con el límite legal. Si quieres la Ley Beckham por teletrabajo, dínoslo antes: la ley pide trabajar solo por medios telemáticos'],
 ['Tu empresa te propone que le factures','Una factura no convierte un empleo en un trabajo de autónomo. Miramos el contrato y cómo trabajas de verdad antes de dar de alta a nadie'],
 ['Eres autónomo','Te damos de alta, pedimos la cuota reducida y llevamos tus trimestrales. Mira nuestro <a href="alta-de-autonomo-en-valencia.html">servicio de alta de autónomo</a>'],
 ['Eres autónomo y quieres la Ley Beckham',f'Tener clientes fuera no basta. Hace falta {B(IRPF,"a93","una actividad calificada como emprendedora")}, o un trabajo muy cualificado para empresas emergentes, o en formación, investigación, desarrollo o innovación, que suponga más del 40 % de lo que ganas trabajando'],
 ['Tu pareja o tus hijos vienen contigo','Vemos si cada uno puede acogerse también. Mira nuestro <a href="servicio-regimen-impatriados-modelo-149.html">servicio de la Ley Beckham</a>'],
 ['Tu empresa te sigue reteniendo en su país','Si eres residente aquí y trabajas solo desde aquí, puede que tengas que pedir allí la devolución: España no descuenta un impuesto que el otro país no podía cobrar según el convenio. Preparamos la parte española y te decimos qué reclamar'],
 ['Tienes cuentas, inversiones o una casa fuera','Vemos si tienes que presentar el <a href="servicio-modelo-720-721.html">modelo 720</a>, hasta el 31 de marzo'],
 ])),
('visado','El visado de nómada digital y tus impuestos',
 P(f'Si eres ciudadano de la UE, del EEE o de Suiza, no lo necesitas; si te quedas más de tres meses, {B(RD240,"a7","pides la inscripción en el Registro Central de Extranjeros")} dentro de esos tres meses. Para los demás, {B(EMP,"a7-2","la residencia por teletrabajo internacional")} permite vivir en España y trabajar por internet para empresas de fuera. Por cuenta ajena, solo para empresas de fuera; como profesional, también para una empresa en España, hasta el 20 % de tu actividad.',
   f'Además de {B(EMP,"a62","los requisitos generales")}, como no tener antecedentes penales y contar con seguro médico y recursos suficientes, hace falta un título universitario, de formación profesional o de escuela de negocios de prestigio reconocido, o al menos tres años de experiencia. {B(EMP,"a7-3","La empresa tiene que llevar al menos un año de actividad y tú, al menos tres meses con ella")}. {B(EMP,"a7-4","El visado dura un año como máximo")}; la autorización de residencia, {B(EMP,"a7-5","hasta tres, y se renueva de dos en dos")}.',
   'El permiso no resuelve tu residencia fiscal, tu cotización ni la Ley Beckham. De eso nos ocupamos nosotros, y los plazos corren en los primeros meses.')),
('tarde','Si ya estás trabajando desde aquí',
 P(f'Dinos qué día llegaste y qué día empezaste a trabajar desde España. Si han pasado los seis meses de la Ley Beckham, ya no puedes acogerte y preparamos tu <a href="servicio-renta-extranjeros-residentes.html">declaración de la Renta</a>. Si falta un alta, la presentamos y calculamos lo que se debe.',
   f'También presentamos <a href="regularizar-situacion-fiscal-extranjero.html">declaraciones atrasadas</a>. Si sale a pagar y la presentas antes de que Hacienda te notifique una actuación de las del {B(LGT,"a27","artículo 27.1 de la Ley General Tributaria")}, pagas un recargo en lugar de una sanción: un 1 % más otro 1 % por cada mes completo o, pasados doce meses, un 15 % más intereses.')),
('como','Cómo trabajamos',
 L('ol',['Nos escribes con un resumen. Acordamos el trabajo y el presupuesto antes de empezar.',
 'Revisamos tu residencia fiscal, dónde cotizas y la Ley Beckham, y te damos las conclusiones y la cuenta por escrito.',
 'Te mandamos la autorización para Hacienda, que firmas y nos devuelves por correo electrónico, y te explicamos la que pide la Seguridad Social.',
 'Presentamos las altas y las declaraciones. Ves cada cifra antes de presentarla y recibes copia y justificante.'])),
('datos','Qué necesitamos para estudiar tu caso',
 L('ul',['tu nacionalidad, dónde vives ahora y la fecha en que llegas o llegaste a España;','si trabajas por cuenta ajena o como autónomo, y de qué países son tu empresa o tus clientes;','lo que ganas y los días que trabajas en cada país;','tu contrato o acuerdo de teletrabajo y, si lo tienes, el A1 o certificado equivalente;','quién viene contigo y dónde has sido residente fiscal los últimos cinco años.'])+'\n'+
 P('Para el primer mensaje basta un resumen. Los documentos de identidad, cuando te digamos cómo enviarlos. Si quieres leer las reglas con más detalle, está la guía sobre <a href="trabajar-remoto-espana-empresa-extranjera.html">trabajar desde España para una empresa extranjera</a>.')),
('quien','Quién lleva tu caso',
 P('<a href="quien-lleva-su-caso.html">Jose Vicente Díaz Madrid</a> dirige Grupo Avanza Consultores. Es diplomado en Ciencias Empresariales, lleva más de 20 años en contabilidad y administración y tiene despacho propio desde 2011.')),
]
IDFAQ='preguntas'; HFAQ='Preguntas sobre trabajar en remoto desde España'
FAQ=[
('¿Quién me lleva los impuestos si teletrabajo desde España?','Grupo Avanza Consultores, asesoría fiscal, contable y laboral de Paterna (Valencia). Vemos en qué país pagas impuestos y cotizas, revisamos la Ley Beckham, hacemos las altas que falten y presentamos tus declaraciones. Trabajamos online con toda España.'),
('¿Cuántos impuestos paga un nómada digital en España?','Un empleado con la Ley Beckham paga el 24 % del sueldo, hasta 600.000 € al año. Con la Renta general, una persona soltera y sin hijos de la Comunitat Valenciana paga en 2027 unos 7.567 € con un sueldo de 40.000 € y 23.341 € con 80.000 €. A un autónomo que factura 3.000 € al mes sin gastos le quedan unos 2.505 € al mes el primer año.'),
('¿Puedo acogerme a la Ley Beckham si teletrabajo para una empresa extranjera?','Por cuenta ajena, sí, si haces todo tu trabajo por internet, no has sido residente fiscal en España en los cinco años anteriores al del traslado, no tienes aquí un establecimiento permanente y presentas el modelo 149 en seis meses. No hace falta el visado: también puede un ciudadano de la UE que teletrabaja. Como autónomo, solo con una actividad calificada como emprendedora o con ciertos trabajos muy cualificados.'),
('Mi empresa no tiene oficina en España. ¿Quién paga la Seguridad Social?','Si trabajas solo desde España y has venido por tu cuenta, normalmente toca la española, y es tu empresa la que tiene que inscribirse aquí y pagar las cuotas. No necesita oficina. Si te envía ella por un tiempo, puede que sigas cotizando en tu país con el A1 o un certificado equivalente.'),
('Con el visado de teletrabajo, ¿ya tengo resueltos los impuestos?','No. Te permite vivir aquí y trabajar en remoto. La residencia fiscal, la Ley Beckham, la Seguridad Social y las declaraciones van aparte, cada una con su plazo.'),
('Voy a estar menos de 183 días en España. ¿Pago aquí?',f'Puede ser. Lo que cobras por trabajar desde España {B("BOE-A-2004-4527","a13","es renta obtenida aquí")} aunque no seas residente, si bien un convenio puede dejarlo exento. Y con menos de 183 días también puedes ser residente, si aquí está tu trabajo o negocio principal. Miramos las dos cosas con tus fechas.'),
('¿Cuánto cuesta el servicio?','Depende de si necesitas solo el estudio o también las altas y las declaraciones, y de cuántas personas venís. Te damos el presupuesto por escrito antes de empezar.'),
]
IDCTA='contacto'; HCTA='Cuéntanos tu traslado'
PCTA='Dinos dónde vives ahora, si trabajas por cuenta ajena o como autónomo, de dónde son tu empresa o tus clientes, cuándo vienes y cuánto ganas más o menos. Te contestamos por escrito con el presupuesto.'
