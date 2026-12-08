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
