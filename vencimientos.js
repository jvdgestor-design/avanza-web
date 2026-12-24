/* Contador del próximo vencimiento fiscal.
   Se calcula en el navegador del visitante; no envía ni guarda nada.
   Las fechas son las de calendario-fiscal.html: si cambia una, se cambia en los dos sitios. */
(function () {
  var RULES = [
    { m: 0, d: 20,    items: ['Retenciones del 4.º trimestre (111 y 115)', 'Alquiler de no residentes con cuota cero (210)'] },
    { m: 0, d: 30,    items: ['IVA del 4.º trimestre (303)', 'Pago fraccionado de IRPF (130 o 131)', 'Resumen anual de IVA (390)'] },
    { m: 0, d: 31,    items: ['Resúmenes anuales de retenciones (190 y 180)'] },
    { m: 1, d: 'fin', items: ['Operaciones con terceros (347)'] },
    { m: 2, d: 31, solo: 2027, items: ['Opción por el IVA anual (036)'] },
    { m: 2, d: 31,    items: ['Bienes y criptomonedas en el extranjero (720 y 721)'] },
    { m: 3, d: 20,    items: ['IVA del 1.er trimestre (303)', 'Pago fraccionado de IRPF (130 o 131)', 'Retenciones (111 y 115)', 'Pago fraccionado de Sociedades (202)', 'Alquiler de no residentes (210)'] },
    { m: 3, d: 30,    items: ['Legalización de libros de sociedades'], fijo: true },
    { m: 5, d: 30,    items: ['Fin de la campaña de la Renta (100) y de Patrimonio (714)'] },
    { m: 6, d: 20,    items: ['IVA del 2.º trimestre (303)', 'Pago fraccionado de IRPF (130 o 131)', 'Retenciones (111 y 115)'] },
    { m: 6, d: 25,    items: ['Impuesto sobre Sociedades (200)'] },
    { m: 6, d: 30,    items: ['Depósito de cuentas, si la junta fue el 30 de junio'], fijo: true },
    { m: 9, d: 20,    items: ['IVA del 3.er trimestre (303)', 'Pago fraccionado de IRPF (130 o 131)', 'Retenciones (111 y 115)', 'Pago fraccionado de Sociedades (202)'] },
    { m: 10, d: 5,    items: ['Segundo plazo de la Renta'] },
    { m: 10, d: 30,   items: ['Operaciones vinculadas de sociedades (232)'] },
    { m: 11, d: 20,   items: ['Pago fraccionado de Sociedades (202)'] },
    { m: 11, d: 31, solo: 2027, items: ['Opción por el IVA anual de 2028 (036)'] },
    { m: 11, d: 31,   items: ['Vivienda sin alquilar de no residentes (210)', 'Renuncia a módulos (036)'] }
  ];
  var MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
               'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
  var FESTIVOS = ['01-01', '01-06', '05-01', '08-15', '10-12', '11-01', '12-06', '12-08', '12-25'];

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function inhabil(d) {
    var w = d.getDay();
    if (w === 0 || w === 6) return true;
    return FESTIVOS.indexOf(pad(d.getMonth() + 1) + '-' + pad(d.getDate())) !== -1;
  }
  function habil(d) {
    var out = new Date(d.getTime()), guard = 0;
    while (inhabil(out) && guard++ < 10) { out.setDate(out.getDate() + 1); }
    return out;
  }

  var nEl = document.getElementById('dl-days');
  if (!nEl) return;
  var uEl = document.getElementById('dl-unit');
  var dEl = document.getElementById('dl-date');
  var wEl = document.getElementById('dl-what');

  var now = new Date();
  var today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  var next = null;
  /* Se empieza por el año anterior: un 31 de diciembre inhábil pasa a enero.
     Si dos plazos acaban el mismo día hábil, se enseñan los dos.
     Los del Registro Mercantil (fijo) no se trasladan. */
  for (var y = -1; y < 2; y++) {
    for (var i = 0; i < RULES.length; i++) {
      var r = RULES[i];
      var yr = today.getFullYear() + y;
      if (r.solo && r.solo !== yr) continue;
      var day = r.d === 'fin' ? new Date(yr, r.m + 1, 0).getDate() : r.d;
      var dt = new Date(yr, r.m, day);
      if (!r.fijo) dt = habil(dt);
      if (dt < today) continue;
      if (!next || dt < next.date) { next = { date: dt, items: r.items }; }
      else if (dt.getTime() === next.date.getTime()) { next.items = next.items.concat(r.items); }
    }
  }
  if (!next) return;

  var days = Math.round((next.date - today) / 86400000);
  if (days === 0) {
    nEl.textContent = 'Hoy';
    nEl.style.fontSize = '42px';
    if (uEl) uEl.textContent = 'es el último día';
  } else {
    nEl.textContent = days;
    if (uEl) uEl.textContent = days === 1 ? 'día' : 'días';
  }
  if (dEl) {
    dEl.textContent = next.date.getDate() + ' de ' + MESES[next.date.getMonth()] +
                      ' de ' + next.date.getFullYear();
  }
  if (wEl) { wEl.textContent = next.items.join(' · '); }
})();
