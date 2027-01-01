/*
 * Calculadora orientativa del modelo 210 (IRNR, persona física sin establecimiento permanente).
 * Funciones puras, sin dependencias, sin acceso al DOM, a la red ni a cookies.
 * Norma aplicada (texto consolidado del BOE, leído el 16/11/2026):
 *   TRLIRNR (RDLeg 5/2004) arts. 24.1, 24.5, 24.6 y 25.1.a
 *   LIRPF (Ley 35/2006) art. 85 (redacción vigente a 16/11/2026), disposición adicional 55.ª
 *     (redacción del RDL 29/2026, convalidado el 12/11/2026; períodos 2023 a 2026) y art. 11.3
 *   Ley 36/2006 DA 10.ª.3, añadida por la Ley 11/2021 (Liechtenstein, desde el 11/07/2021)
 *   Orden EHA/3316/2010, art. 5: redacción de la Orden HAC/623/2026 solo para devengos de 2026;
 *     para años anteriores, la redacción entonces vigente (2011 hasta 2023; 01/02/2024 para 2024 y 2025)
 * Aritmética exacta en céntimos con BigInt; redondeo a céntimos, medio céntimo hacia arriba: renta imputada del
 * titular con un solo redondeo (sin redondear antes la del inmueble entero), rendimiento del alquiler, base del titular y cuota.
 */
(function (raiz, fabrica) {
  'use strict';
  var api = fabrica();
  if (typeof module === 'object' && module.exports) { module.exports = api; }
  else { raiz.Calculadora210 = api; }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var ANIO_MIN = 2016; // 2015 queda fuera: el tipo del 19 % era del 20 % o del 19,5 % según la fecha de devengo (DA 9.ª del TRLIRNR)
  var ANIO_MAX = 2026; // el art. 85 cambia desde 01/01/2027 (escala): fuera de esta calculadora
  var NORMA_LEIDA = '16/11/2026';
  var MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto',
    'septiembre', 'octubre', 'noviembre', 'diciembre'];

  // Criterio del 1,1 % según el año de devengo (art. 85.1 y disposición adicional 55.ª de la Ley 35/2006).
  function desde2012(a) { return a >= 2023 && a <= 2026; } // DA 55.ª: revisiones en vigor desde el 01/01/2012
  // Pregunta al usuario sobre el 1,1 %, con el texto que corresponde al año de devengo.
  function preguntaRevision(a) {
    return desde2012(a)
      ? '¿Se han revisado, modificado o determinado los valores catastrales del municipio mediante un procedimiento de valoración colectiva de carácter general que haya entrado en vigor a partir del 1 de enero de 2012?'
      : '¿Se han revisado, modificado o determinado los valores catastrales del municipio mediante un procedimiento de valoración colectiva de carácter general que haya entrado en vigor en el año de devengo o en los diez anteriores?';
  }
  // ¿Corresponde el 1,1 % a un municipio cuya revisión entró en vigor en 'anioRevision'? (solo ayuda para las pruebas y la ayuda de la página)
  function aplica11(anioDevengo, anioRevision) {
    if (anioRevision > anioDevengo) { return false; }
    return desde2012(anioDevengo) ? anioRevision >= 2012 : anioRevision >= anioDevengo - 10;
  }
  var LI_DESDE = 2021; // Liechtenstein: 19 % desde el 11/07/2021 (la renta imputada devenga el 31 de diciembre)

  function esBisiesto(a) { return (a % 4 === 0 && a % 100 !== 0) || a % 400 === 0; }
  function diasDelAnio(a) { return esBisiesto(a) ? 366 : 365; }

  // División entera con redondeo de medio hacia arriba (solo no negativos).
  function divRedondeo(num, den) { return (num * 2n + den) / (2n * den); }

  // Convierte texto o número a un entero escalado (céntimos si decimales = 2).
  // Acepta coma o punto decimal; si hay ambos, el último es el decimal y el otro es de miles.
  function leeDecimal(valor, decimales) {
    if (valor === null || valor === undefined) { return { vacio: true }; }
    var t = String(valor).replace(/[\s €%]/g, '');
    if (t === '') { return { vacio: true }; }
    var signo = 1;
    if (t.charAt(0) === '-') { signo = -1; t = t.slice(1); }
    else if (t.charAt(0) === '+') { t = t.slice(1); }
    var uc = t.lastIndexOf(','), up = t.lastIndexOf('.');
    var sep = Math.max(uc, up), ent, dec;
    if (uc >= 0 && up >= 0) {
      ent = t.slice(0, sep).replace(/[.,]/g, ''); dec = t.slice(sep + 1);
    } else if (sep >= 0) {
      if (t.indexOf(t.charAt(sep)) !== sep) { return { malo: true }; } // dos separadores iguales
      ent = t.slice(0, sep); dec = t.slice(sep + 1);
    } else { ent = t; dec = ''; }
    if (!/^\d*$/.test(ent) || !/^\d*$/.test(dec) || (ent === '' && dec === '')) { return { malo: true }; }
    if (dec.length > decimales) { return { demasiadosDecimales: true }; }
    while (dec.length < decimales) { dec += '0'; }
    return { n: BigInt(ent === '' ? '0' : ent) * (10n ** BigInt(decimales)) + BigInt(dec === '' ? '0' : dec), signo: signo };
  }

  function importe(valor, etiqueta, errores, campo, opciones) {
    var r = leeDecimal(valor, 2);
    if (r.vacio) {
      if (opciones && opciones.opcional) { return 0n; }
      errores.push({ campo: campo, mensaje: 'Indica ' + etiqueta + '.', codigo: 'vacio' }); return null;
    }
    if (r.malo) { errores.push({ campo: campo, mensaje: etiqueta.charAt(0).toUpperCase() + etiqueta.slice(1) + ': escribe solo números (coma o punto decimal).', codigo: 'malo' }); return null; }
    if (r.demasiadosDecimales) { errores.push({ campo: campo, mensaje: etiqueta.charAt(0).toUpperCase() + etiqueta.slice(1) + ': como máximo dos decimales. Si has escrito los miles con punto (100.000), escríbelos sin él (100000) o añade los decimales (100.000,00).', codigo: 'decimales' }); return null; }
    if (r.signo < 0 && r.n !== 0n) { errores.push({ campo: campo, mensaje: etiqueta.charAt(0).toUpperCase() + etiqueta.slice(1) + ': no se admiten valores negativos.', codigo: 'negativo' }); return null; }
    if (opciones && opciones.positivo && r.n === 0n) { errores.push({ campo: campo, mensaje: 'Indica ' + etiqueta + ' (mayor que cero).', codigo: 'cero' }); return null; }
    return r.n;
  }

  function anioValido(v, errores) {
    var s = String(v === null || v === undefined ? '' : v).trim();
    if (s === '') { errores.push({ campo: 'anio', mensaje: 'Indica el año de devengo.', codigo: 'anioVacio' }); return null; }
    if (!/^\d{4}$/.test(s)) { errores.push({ campo: 'anio', mensaje: 'El año de devengo debe tener cuatro cifras.', codigo: 'anioCifras' }); return null; }
    var a = parseInt(s, 10);
    if (a > ANIO_MAX) {
      errores.push({ campo: 'anio', mensaje: 'Esta calculadora solo recoge devengos hasta ' + ANIO_MAX + '.', codigo: 'anioMax', datos: { max: ANIO_MAX } });
      return null;
    }
    if (a < ANIO_MIN) {
      errores.push({ campo: 'anio', mensaje: 'Esta calculadora solo recoge años de devengo desde ' + ANIO_MIN + ' (redacción vigente de las normas leídas).', codigo: 'anioMin', datos: { min: ANIO_MIN } });
      return null;
    }
    return a;
  }

  function titularidadValida(v, errores) {
    var r = leeDecimal(v, 2);
    if (r.vacio) { errores.push({ campo: 'titularidad', mensaje: 'Indica el porcentaje de titularidad (de 0 a 100).', codigo: 'vacio' }); return null; }
    if (r.malo) { errores.push({ campo: 'titularidad', mensaje: 'Porcentaje de titularidad: escribe solo números (coma o punto decimal).', codigo: 'malo' }); return null; }
    if (r.demasiadosDecimales) { errores.push({ campo: 'titularidad', mensaje: 'Porcentaje de titularidad: como máximo dos decimales.', codigo: 'decimales' }); return null; }
    if ((r.signo < 0 && r.n !== 0n) || r.n > 10000n) { errores.push({ campo: 'titularidad', mensaje: 'El porcentaje de titularidad debe estar entre 0 y 100.', codigo: 'titRango' }); return null; }
    return r.n; // centésimas de por ciento: 0..10000
  }

  function residenciaValida(v, errores) {
    if (v === 'UE' || v === 'EEE' || v === 'LI' || v === 'UK' || v === 'OTRO') { return v; }
    errores.push({ campo: 'residencia', mensaje: 'Indica el país de residencia fiscal (UE, Islandia o Noruega, Liechtenstein, u otro).', codigo: 'residencia' });
    return null;
  }

  function tipoGravamen(res) { return res === 'OTRO' ? 24 : 19; } // art. 25.1.a

  function fechaTexto(d, m, a) { return d + ' de ' + MESES[m - 1] + ' de ' + a; }

  // Orden EHA/3316/2010, art. 5, según el año de devengo (el plazo nuevo de la Orden HAC/623/2026 rige desde los devengos de 2026).
  // 'hasta' es una fecha general PROVISIONAL (para plazos trimestrales, la del cuarto trimestre), pendiente de festivos autonómicos y locales.
  // Si el último día es inhábil, el plazo acaba el primer día hábil siguiente (Ley 39/2015, art. 30.5). Solo fines de semana y
  // festivos nacionales de fecha fija; los autonómicos y locales, y los de fecha variable, no están.
  var FESTIVOS = ['01-01', '01-06', '05-01', '08-15', '10-12', '11-01', '12-06', '12-08', '12-25'];
  function primerHabil(iso) {
    var d = new Date(iso + 'T12:00:00Z');
    while (d.getUTCDay() === 0 || d.getUTCDay() === 6 || FESTIVOS.indexOf(d.toISOString().slice(5, 10)) >= 0) { d.setUTCDate(d.getUTCDate() + 1); }
    return d.toISOString().slice(0, 10);
  }
  function plazo(supuesto, anio, cuotaCents) {
    var p = plazoNominal(supuesto, anio, cuotaCents), h = primerHabil(p.hasta);
    if (h !== p.hasta) {
      p.texto += '. Ajustando sábados, domingos y festivos nacionales de fecha fija: ' + fechaTexto(Number(h.slice(8, 10)), Number(h.slice(5, 7)), Number(h.slice(0, 4)));
      p.hasta = h;
    }
    p.provisional = true; p.texto += '. Fecha orientativa: falta comprobar los festivos autonómicos y locales'; return p;
  }
  function plazoNominal(supuesto, anio, cuotaCents) {
    var s = anio + 1;
    if (supuesto === 'imputada') { // art. 5.b)
      if (anio >= 2026) {
        return { desde: s + '-04-01', hasta: s + '-12-31', clave: 'impNuevo', anioSiguiente: s,
          texto: 'del 1 de abril al 31 de diciembre de ' + s + ' (presentación e ingreso)',
          articulo: 'artículo 5.b) de la Orden EHA/3316/2010, redacción de la Orden HAC/623/2026 (devengos de 2026)' };
      }
      return { desde: s + '-01-01', hasta: s + '-12-31', clave: 'impAnt', anioSiguiente: s,
        texto: 'del 1 de enero al 31 de diciembre de ' + s + ' (presentación e ingreso)',
        articulo: 'artículo 5.b) de la Orden EHA/3316/2010, redacción anterior a la Orden HAC/623/2026 (el año natural siguiente al devengo)' };
    }
    if (cuotaCents === 0n) { // art. 5.c).2.º, cuota cero (igual en todas las redacciones)
      return { desde: s + '-01-01', hasta: s + '-01-20', clave: 'cero', anioSiguiente: s,
        texto: 'del 1 al 20 de enero de ' + s + ' (autoliquidación de cuota cero)',
        articulo: 'artículo 5.c).2.º de la Orden EHA/3316/2010' };
    }
    if (anio >= 2026) { // art. 5.c).1.º, redacción HAC/623/2026 (DF única 2.b)
      return { desde: s + '-04-01', hasta: s + '-04-20', clave: 'alq2026', anioSiguiente: s,
        texto: 'del 1 al 20 de abril de ' + s + ' (presentación e ingreso), si declara agrupadas las rentas de 2026 o si declara por separado las del cuarto trimestre de 2026. Las de los trimestres primero a tercero de 2026 declaradas por separado tenían el plazo trimestral (abril, julio y octubre de 2026)',
        articulo: 'artículo 5.c).1.º de la Orden EHA/3316/2010, redacción de la Orden HAC/623/2026 (devengos de 2026)' };
    }
    if (anio >= 2024) { // art. 5.c).1.º, redacción HAC/56/2024
      return { desde: anio + '-04-01', hasta: s + '-01-20', clave: 'alq2024', anioSiguiente: s,
        texto: 'del 1 al 20 de enero de ' + s + ' si se agrupa el año; si se declara por separado, los veinte primeros días de abril, julio, octubre y enero siguientes a cada trimestre',
        articulo: 'artículo 5.c).1.º de la Orden EHA/3316/2010, redacción de la Orden HAC/56/2024' };
    }
    return { desde: anio + '-04-01', hasta: s + '-01-20', clave: 'alqTrim', anioSiguiente: s, // 2016-2023: art. 5.c).1.º, redacción original
      texto: 'por trimestres: los veinte primeros días de abril, julio, octubre y enero siguientes a cada trimestre natural',
      articulo: 'artículo 5.c).1.º de la Orden EHA/3316/2010, redacción original (vigente desde 2011)' };
  }

  // Reino Unido: Estado miembro hasta el 31/01/2020 y periodo transitorio hasta el 31/12/2020; tercer país desde el 01/01/2021
  // (información de la Agencia Tributaria sobre las consecuencias del Brexit en el IRNR).
  var UK_HASTA = 2020;
  function residenciaEfectiva(res, anio) { return res === 'UK' ? (anio <= UK_HASTA ? 'UE' : 'OTRO') : res; }
  var AVISO_UK_UE = 'Reino Unido: hasta el 31/12/2020 (salida de la Unión Europea y periodo transitorio) se aplica el régimen de los residentes en la Unión Europea, con el 19 %; desde 2021, el de cualquier otro país.';
  var AVISO_UK_OTRO = 'Reino Unido: desde el 01/01/2021 se trata como cualquier otro país que no es de la Unión Europea ni del Espacio Económico Europeo. Este cálculo sigue el criterio publicado por la Agencia Tributaria y aplica el 24 % (en el alquiler, sobre los ingresos íntegros); la posible deducción de gastos en su caso requiere una revisión específica.';
  var AVISO_EEE_IMP = 'Islandia, Noruega y Liechtenstein (este, desde el 11/07/2021) tributan al 19 %, según el criterio publicado por la Agencia Tributaria sobre el efectivo intercambio de información del artículo 25.1.a). En la renta imputada no hay gastos que deducir.';
  var AVISO_EEE = 'Islandia, Noruega y Liechtenstein (este, desde el 11/07/2021) tributan al 19 % y pueden deducir gastos, según el criterio publicado por la Agencia Tributaria sobre el efectivo intercambio de información del artículo 25.1.a).';
  var AVISO_LI_ANTES = 'Liechtenstein tributa al 19 % y puede deducir gastos solo desde el 11/07/2021: para este año se ha aplicado el 24 % y no se deducen gastos, como a un residente de cualquier otro país.';
  var ERROR_LI_2021 = 'Para este caso la calculadora no da resultado: en 2021 los residentes en Liechtenstein tributan al 24 % y sin gastos por las rentas devengadas antes del 11/07/2021, y al 19 % y con gastos por las posteriores, y la calculadora no separa los ingresos por fecha de devengo.';

  function calculaImputada(e) {
    e = e || {};
    var errores = [], avisos = [], cods = [];
    var anio = anioValido(e.anio, errores);
    var residencia = residenciaValida(e.residencia, errores);
    var caso = e.caso;
    if (caso !== 'normal' && caso !== 'revisado' && caso !== 'sinCatastral') {
      errores.push({ campo: 'caso', mensaje: 'Indica si los valores catastrales del municipio se revisaron en la fecha que corresponde a ese año (mira la pregunta), o si el inmueble no tiene valor catastral notificado.', codigo: 'caso' });
      caso = null;
    }
    var valor = importe(e.valor, caso === 'sinCatastral'
      ? 'el mayor entre el valor comprobado por la Administración a efectos de otros tributos y el precio o valor de adquisición'
      : 'el valor catastral', errores, 'valor', { positivo: true });
    var tit = titularidadValida(e.titularidad, errores);
    var dias = null, dAnio = anio ? diasDelAnio(anio) : null;
    var sd = String(e.dias === null || e.dias === undefined ? '' : e.dias).trim();
    if (sd === '') { errores.push({ campo: 'dias', mensaje: 'Indica los días del año en que el inmueble estuvo a tu disposición.', codigo: 'diasVacio' }); }
    else if (!/^\d+$/.test(sd)) { errores.push({ campo: 'dias', mensaje: 'Los días deben ser un número entero (sin decimales ni signo).', codigo: 'diasEntero' }); }
    else {
      dias = parseInt(sd, 10);
      if (dias < 1) { errores.push({ campo: 'dias', mensaje: 'Los días deben ser al menos 1.', codigo: 'diasMin' }); dias = null; }
      else if (dAnio !== null && dias > dAnio) {
        errores.push({ campo: 'dias', mensaje: 'El año ' + anio + ' tiene ' + dAnio + ' días: no puedes indicar ' + dias + '.', codigo: 'diasMax', datos: { anio: anio, diasAnio: dAnio, dias: dias } }); dias = null;
      }
    }
    if (errores.length) { return { ok: false, errores: errores }; }

    var sin = caso === 'sinCatastral';
    var pctBp = caso === 'normal' ? 200n : 110n; // art. 85.1: 2 % o 1,1 %, en centésimas de por ciento
    var den = 10000n * BigInt(dAnio) * (sin ? 2n : 1n); // en el caso sin valor catastral se toma el 50 %
    var renta = divRedondeo(valor * pctBp * BigInt(dias), den); // renta del inmueble entero, solo para mostrarla
    var base = divRedondeo(valor * pctBp * BigInt(dias) * tit, den * 10000n); // base del titular, con un solo redondeo
    var liAntes = residencia === 'LI' && anio < LI_DESDE;
    var tipo = tipoGravamen(liAntes ? 'OTRO' : residenciaEfectiva(residencia, anio));
    var cuota = divRedondeo(base * BigInt(tipo), 100n);
    if (liAntes) { avisos.push(AVISO_LI_ANTES); cods.push('liAntes'); }
    else if (residencia === 'EEE' || residencia === 'LI') { avisos.push(AVISO_EEE_IMP); cods.push('eeeImp'); }
    if (residencia === 'UK') { if (anio <= UK_HASTA) { avisos.push(AVISO_UK_UE); cods.push('ukUE'); } else { avisos.push(AVISO_UK_OTRO); cods.push('ukOtro'); } }
    if (tit === 0n) { avisos.push('Con una titularidad del 0 % no hay renta que imputar.'); cods.push('tit0imp'); }
    if (e.anio !== undefined && anio === ANIO_MAX) {
      avisos.push('El año ' + ANIO_MAX + ' es el ejercicio en curso a la fecha de la norma leída; compruebe que el resultado final de los días coincide con la realidad.'); cods.push('anioCurso');
    }
    return {
      ok: true, supuesto: 'imputada', anio: anio, caso: caso, porcentaje: caso === 'normal' ? '2' : '1,1',
      valorCents: valor, dias: dias, diasAnio: dAnio, rentaCents: renta, titularidadCentesimas: tit,
      baseCents: base, tipo: tipo, cuotaCents: cuota, plazo: plazo('imputada', anio, cuota), avisos: avisos, avisosCod: cods
    };
  }

  function calculaHorquillaImputada(entradas) {
    var minimo = calculaImputada(Object.assign({}, entradas, { caso: 'revisado' }));
    if (!minimo.ok) { return minimo; }
    var maximo = calculaImputada(Object.assign({}, entradas, { caso: 'normal' }));
    return {
      ok: true, supuesto: 'imputada', minimoCents: minimo.cuotaCents, maximoCents: maximo.cuotaCents
    };
  }

  function redondeaDecenas(centimos) {
    return divRedondeo(centimos, 1000n) * 10n;
  }

  function calculaAlquiler(e) {
    e = e || {};
    var errores = [], avisos = [], cods = [];
    var anio = anioValido(e.anio, errores);
    var residencia = residenciaValida(e.residencia, errores);
    var ingresos = importe(e.ingresos, 'los ingresos íntegros', errores, 'ingresos', { positivo: true });
    var gastosVacios = (e.gastos === undefined || e.gastos === null || String(e.gastos).trim() === '');
    var gastos = importe(e.gastos, 'los gastos deducibles', errores, 'gastos', { opcional: true });
    var tit = titularidadValida(e.titularidad, errores);
    if (errores.length) { return { ok: false, errores: errores }; }
    if (residencia === 'LI' && anio === LI_DESDE) { return { ok: false, errores: [{ campo: 'residencia', mensaje: ERROR_LI_2021, codigo: 'li2021' }] }; }

    var liAntes = residencia === 'LI' && anio < LI_DESDE;
    var resEf = residenciaEfectiva(residencia, anio);
    var deduce = resEf === 'UE' || resEf === 'EEE' || (resEf === 'LI' && !liAntes); // art. 24.6; resto, art. 24.1 sin gastos
    var gastosAplicados = deduce ? gastos : 0n;
    if (!deduce && gastos > 0n) {
      avisos.push(liAntes
        ? 'Los gastos que has indicado no se han deducido: hasta el 10/07/2021 el residente en Liechtenstein se trata como el de cualquier otro país (importe íntegro, artículo 24.1).'
        : 'Los gastos indicados no se han deducido. Este cálculo sigue el criterio publicado por la Agencia Tributaria para residentes fuera de la UE/EEE: aplica el tipo general sobre los ingresos íntegros. La posible deducción de gastos en su caso requiere una revisión específica.');
      cods.push(liAntes ? 'gastosNoLI' : 'gastosNo241');
    }
    if (deduce && gastosVacios) { avisos.push('No has indicado gastos: se calcula sin deducir ninguno.'); cods.push('sinGastos'); }
    var neto = ingresos - gastosAplicados;
    if (neto < 0n) {
      neto = 0n;
      avisos.push('Los gastos indicados superan a los ingresos: la base resulta cero. La calculadora no traslada excesos a otros años ni a otros inmuebles; si los gastos de intereses y reparación exceden de los ingresos, el artículo 23.1.a).1.º de la Ley 35/2006 prevé su aplicación en los cuatro años siguientes y aquí no se calcula.'); cods.push('excesoGastos');
    }
    var base = divRedondeo(neto * tit, 10000n);
    var tipo = tipoGravamen(liAntes ? 'OTRO' : resEf);
    var cuota = divRedondeo(base * BigInt(tipo), 100n);
    if (liAntes) { avisos.push(AVISO_LI_ANTES); cods.push('liAntes'); }
    else if (residencia === 'EEE' || residencia === 'LI') { avisos.push(AVISO_EEE); cods.push('eee'); }
    if (residencia === 'UK') { if (anio <= UK_HASTA) { avisos.push(AVISO_UK_UE); cods.push('ukUE'); } else { avisos.push(AVISO_UK_OTRO); cods.push('ukOtro'); } }
    if (tit === 0n) { avisos.push('Con una titularidad del 0 % no hay renta que declarar.'); cods.push('tit0alq'); }
    return {
      ok: true, supuesto: 'alquiler', anio: anio, ingresosCents: ingresos, gastosAplicadosCents: gastosAplicados,
      rendimientoCents: neto, titularidadCentesimas: tit, baseCents: base, tipo: tipo, cuotaCents: cuota,
      plazo: plazo('alquiler', anio, cuota), avisos: avisos, avisosCod: cods
    };
  }

  // 123456 -> "1.234,56 €" (solo enteros no negativos en céntimos).
  function formatoEuros(c) {
    var n = BigInt(c), ent = (n / 100n).toString(), dec = (n % 100n).toString();
    if (dec.length < 2) { dec = '0' + dec; }
    ent = ent.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    return ent + ',' + dec + ' €';
  }
  function formatoPorcentaje(centesimas) {
    var n = BigInt(centesimas), ent = (n / 100n).toString(), dec = (n % 100n).toString();
    if (dec.length < 2) { dec = '0' + dec; }
    dec = dec.replace(/0+$/, '');
    return ent + (dec ? ',' + dec : '') + ' %';
  }

  return {
    residenciaEfectiva: residenciaEfectiva,
    ANIO_MIN: ANIO_MIN, ANIO_MAX: ANIO_MAX, NORMA_LEIDA: NORMA_LEIDA,
    desde2012: desde2012, preguntaRevision: preguntaRevision, aplica11: aplica11, LI_DESDE: LI_DESDE, esBisiesto: esBisiesto, diasDelAnio: diasDelAnio, leeDecimal: leeDecimal,
    calculaImputada: calculaImputada, calculaHorquillaImputada: calculaHorquillaImputada,
    calculaAlquiler: calculaAlquiler, redondeaDecenas: redondeaDecenas,
    formatoEuros: formatoEuros, formatoPorcentaje: formatoPorcentaje
  };
});
