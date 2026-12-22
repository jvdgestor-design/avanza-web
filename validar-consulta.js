function motivoConsulta_(nombre, caso, trampa, tiempo) {
  function normalizar(valor) {
    return String(valor == null ? '' : valor).normalize('NFKC').replace(/\s+/g, ' ').trim();
  }
  var n = normalizar(nombre), c = normalizar(caso);
  if (normalizar(trampa)) return 'trampa';
  if (tiempo != null && (!/^\d{1,15}$/.test(String(tiempo)) || Number(tiempo) < 3000)) return 'tiempo';
  // Excluye el dominio de un correo precedido por @. El contacto no se examina.
  var url = /\bhttps?:\/\/|(?:^|[^\p{L}\d._@-])(?:www\.|(?:[\p{L}\d-]+\.)+(?:[\p{L}]{2,63}|xn--[a-z\d-]{2,59})(?=\/\S))/giu;
  function tieneUrl(valor) {
    return Array.from(valor.matchAll(url)).some(function(enlace) {
      // En un caso fiscal estas abreviaturas son frecuentes y no identifican un enlace.
      return !/^(?:ee\.uu|rr\.hh|cc\.aa)$/i.test(enlace[0].trim());
    });
  }
  if (tieneUrl(n) || tieneUrl(c)) return 'enlace';
  if (n && n.toLowerCase() === c.toLowerCase()) return 'iguales';
  if (Array.from(c).length < 20) return 'corto';
  return '';
}

(function(){
  'use strict';
  var inicio = performance.now();
  var mensajes = {
    es: { corto: 'Describe el caso con al menos 20 caracteres.', enlace: 'Quita los enlaces del nombre y del caso.', iguales: 'Escribe tu nombre y describe el caso en campos distintos.', tiempo: 'Revisa tu consulta y vuelve a enviarla.', rechazo: 'No se ha enviado la consulta. Revisa los campos o escríbenos por WhatsApp o correo.' },
    en: { corto: 'Describe your case in at least 20 characters.', enlace: 'Remove links from your name and case description.', iguales: 'Enter your name and describe your case in separate fields.', tiempo: 'Review your enquiry and try sending it again.', rechazo: 'Your enquiry was not sent. Check the fields or contact us by WhatsApp or email.' },
    de: { corto: 'Beschreiben Sie Ihr Anliegen mit mindestens 20 Zeichen.', enlace: 'Entfernen Sie Links aus dem Namen und der Beschreibung.', iguales: 'Geben Sie Ihren Namen und Ihr Anliegen in getrennten Feldern ein.', tiempo: 'Prüfen Sie Ihre Anfrage und senden Sie sie erneut.', rechazo: 'Ihre Anfrage wurde nicht gesendet. Prüfen Sie die Felder oder schreiben Sie uns per WhatsApp oder E-Mail.' },
    fr: { corto: 'Décrivez votre demande en au moins 20 caractères.', enlace: 'Retirez les liens du nom et de la description.', iguales: 'Saisissez votre nom et décrivez votre demande dans des champs différents.', tiempo: 'Vérifiez votre demande puis envoyez-la de nouveau.', rechazo: 'Votre demande n’a pas été envoyée. Vérifiez les champs ou contactez-nous par WhatsApp ou par courriel.' }
  };
  var idioma = document.documentElement.lang.split('-')[0];
  var texto = mensajes[idioma] || mensajes.es;

  function avisar(formulario, motivo) {
    var aviso = formulario.querySelector('[data-validacion-error]');
    aviso.hidden = !motivo;
    if (motivo) {
      aviso.textContent = texto[motivo] || texto.rechazo;
      aviso.focus();
    }
  }

  window.avanzaValidacion = {
    preparar: function(formulario, datos) {
      var tiempo = Math.floor(performance.now() - inicio);
      var motivo = motivoConsulta_(datos.get('nombre'), datos.get('caso'), datos.get('empresa-web'), tiempo);
      avisar(formulario, motivo);
      if (motivo) return false;
      datos.set('relleno_ms', String(tiempo));
      return true;
    },
    rechazar: function(formulario) { avisar(formulario, 'rechazo'); }
  };
})();

// Desde qué página de esta web se llega al formulario. Primero, la página anterior que da el propio navegador; si no la da,
// la que nombra el enlace (?pagina=), que se apunta como dicha por el enlace. No guarda nada en el dispositivo.
window.avanzaProcedencia = function() {
  var res = { desde: '', visto: false };
  var valida = /^[a-z0-9-]+\.html$/;
  try {
    var sitio = function(h) { return h.replace(/^www\./, ''); };
    var previa = null;
    try { previa = document.referrer ? new URL(document.referrer) : null; } catch (err) {}
    if (previa && sitio(previa.hostname) === sitio(window.location.hostname)) {
      var actual = window.location.pathname.split('/').pop() || 'index.html';
      var nombre = previa.pathname.split('/').pop() || 'index.html';
      if (nombre.indexOf('.') === -1) nombre += '.html';
      if (valida.test(nombre) && nombre !== actual) { res.desde = nombre; res.visto = true; }
    }
    if (!res.visto) {
      var dicha = new URLSearchParams(window.location.search).get('pagina') || '';
      if (valida.test(dicha)) res.desde = dicha;
    }
  } catch (err) {}
  return res;
};
window.avanzaVieneDe = function() {
  var p = window.avanzaProcedencia();
  return p.desde ? ' · Viene de: ' + p.desde + (p.visto ? '' : ' (según el enlace)') : '';
};

// Quien entra por un enlace que un asistente de IA marca como suyo (ChatGPT añade utm_source=chatgpt.com) encuentra elegida
// esa respuesta en «¿Cómo nos has conocido?». La ve antes de enviar y puede cambiarla; si ya hay una respuesta, no se toca.
(function() {
  try {
    var campo = document.getElementById('f-origen');
    if (!campo || campo.value) return;
    var IA = /^(chatgpt\.com|perplexity|perplexity\.ai|copilot\.com|copilot\.microsoft\.com|gemini|gemini\.google\.com)$/i;
    var sitio = function(h) { return h.replace(/^www\./, ''); };
    var deAnuncio = function(p) {
      return p.get('origen') === 'anuncio' || ['gclid', 'gbraid', 'wbraid', 'msclkid'].some(function(k) { return p.has(k); }) ||
        p.getAll('utm_medium').some(function(m) { return /^(cpc|ppc|paidsearch|paid-search|paid|paid_social|display|cpm)$/i.test(m.trim()); });
    };
    var marcas = [new URLSearchParams(window.location.search)], previa = null;
    try { previa = document.referrer ? new URL(document.referrer) : null; } catch (err) {}
    if (previa && sitio(previa.hostname) === sitio(window.location.hostname)) marcas.push(previa.searchParams);
    if (marcas.some(deAnuncio)) return;
    if (!marcas.some(function(p) { var f = p.getAll('utm_source'); return f.length === 1 && IA.test(f[0].trim()); })) return;
    var opcion = Array.from(campo.options).filter(function(o) { return o.value === 'ChatGPT u otro asistente de IA'; })[0];
    if (opcion) campo.value = opcion.value;
  } catch (err) {}
})();
