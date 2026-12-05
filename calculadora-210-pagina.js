/* Interfaz de la calculadora del modelo 210. Todo el cálculo está en calculadora-210.js.
   No hace llamadas externas, no guarda nada y no usa cookies. */
(function () {
  'use strict';
  var C = window.Calculadora210;
  var f = document.getElementById('calc210');
  if (!C || !f) { return; }
  var $ = function (id) { return document.getElementById(id); };
  var salida = $('calc-resultado');
  var radios = f.querySelectorAll('input[name="supuesto"]');
  var campos = ['anio', 'residencia', 'caso', 'valor', 'dias', 'titularidad', 'ingresos', 'gastos'];

  function supuesto() { var r = f.querySelector('input[name="supuesto"]:checked'); return r ? r.value : 'A'; }

  function muestra() {
    var a = supuesto() === 'A';
    $('bloque-A').hidden = !a; $('bloque-B').hidden = a;
    salida.innerHTML = ''; limpiaMarcas();
    $('lbl-valor').textContent = etiquetaValor();
    actualizaPregunta();
  }
  function actualizaPregunta() { var a = parseInt($('anio').value, 10); if (a) { $('lbl-caso').textContent = C.preguntaRevision(a); } }
  function etiquetaValor() {
    return $('caso').value === 'sinCatastral'
      ? 'El mayor entre el valor comprobado por la Administración a efectos de otros tributos y el precio o valor de adquisición (euros)'
      : 'Valor catastral del inmueble (euros)';
  }
  function limpiaMarcas() { campos.forEach(function (c) { var e = $(c); if (e) { e.removeAttribute('aria-invalid'); } }); }
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function fila(k, v) { return '<div><dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd></div>'; }

  function pinta(r) {
    limpiaMarcas();
    if (!r.ok) {
      var h = '<div class="calc-err" role="alert"><p><strong>Revise estos datos:</strong></p><ul>';
      r.errores.forEach(function (e) {
        h += '<li><a href="#' + esc(e.campo) + '">' + esc(e.mensaje) + '</a></li>';
        var el = $(e.campo); if (el) { el.setAttribute('aria-invalid', 'true'); }
      });
      salida.innerHTML = h + '</ul></div>';
      var primero = $(r.errores[0].campo); if (primero) { primero.focus(); }
      return;
    }
    var redondeo = Math.round(Number(r.cuotaCents) / 1000) * 10;
    var aprox = redondeo < 10 ? 'menos de 10 €' : 'unos ' + String(redondeo).replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ' €';
    var d = '<dl class="calc-dl"><div class="calc-total"><dt>Cuota aproximada de este titular para ese año</dt><dd>' + esc(aprox) + '</dd></div></dl>';
    d += '<p><strong>Plazo de presentación:</strong> ' + esc(r.plazo.texto) + '. <span class="calc-pe">Según el ' + esc(r.plazo.articulo) + '.</span></p>';
    d += '<p class="calc-pe">La fecha indicada es la del plazo general. Consulte el calendario de la Agencia Tributaria para confirmar el último día de presentación.</p>';
    if (r.avisos.length) {
      d += '<ul class="calc-av">'; r.avisos.forEach(function (a) { d += '<li>' + esc(a) + '</li>'; }); d += '</ul>';
    }
    d += '<p><strong>Esta estimación no incluye:</strong></p><ul class="calc-av">'
      + '<li>el recargo y los intereses si la declaración se presenta fuera de plazo;</li>'
      + '<li>qué años siguen abiertos y cuáles ya no se le pueden exigir;</li>'
      + '<li>las declaraciones de los demás titulares, si los hay;</li>'
      + '<li>los cambios del valor catastral de un año a otro.</li></ul>';
    d += '<p class="calc-pe">Estimación orientativa, calculada en su navegador con la norma leída el ' + esc(C.NORMA_LEIDA) + '. No sustituye a la declaración.</p>';
    salida.innerHTML = d;
    var presupuesto = $('calc-presupuesto-imputada');
    if (r.supuesto === 'imputada' && presupuesto) {
      salida.appendChild(presupuesto.content.cloneNode(true));
    }
    salida.setAttribute('tabindex', '-1'); salida.focus();
  }

  function entradas() {
    var v = function (id) { return $(id).value; };
    if (supuesto() === 'A') {
      return { anio: v('anio'), residencia: v('residencia'), caso: v('caso'), valor: v('valor'), dias: v('dias'), titularidad: v('titularidad') };
    }
    return { anio: v('anio'), residencia: v('residencia'), ingresos: v('ingresos'), gastos: v('gastos'), titularidad: v('titularidad') };
  }

  f.addEventListener('submit', function (ev) {
    ev.preventDefault();
    pinta(supuesto() === 'A' ? C.calculaImputada(entradas()) : C.calculaAlquiler(entradas()));
  });
  f.addEventListener('reset', function () { setTimeout(muestra, 0); });
  Array.prototype.forEach.call(radios, function (r) { r.addEventListener('change', muestra); });
  $('anio').addEventListener('change', actualizaPregunta);
  $('caso').addEventListener('change', function () { $('lbl-valor').textContent = etiquetaValor(); });
  muestra();
})();
