/* Atribución de anuncios sin cookies ni almacenamiento: si la visita llega con
   ?origen=anuncio, se pasa ese dato
   a los enlaces de los cuatro formularios de contacto (ES, EN, FR y DE), junto con el nombre
   de la campaña: utm_source, utm_medium, utm_campaign y utm_content, y se añade «(ref. Ads)» al texto
   precargado de WhatsApp (Avanza y Anna; solo a los enlaces que ya traen texto)
   y al asunto de los enlaces de correo. Para Bing Ads, basta con pasar al formulario inglés
   la fuente de la campaña; no se reenvía el identificador de clic de Microsoft.
   El origen intermedio del servicio EN del 210 a su guía de venta solo llega al formulario inglés. */
(function () {
  function esBing(q) {
    var fuente = (q.get('utm_source') || '').toLowerCase();
    var medio = (q.get('utm_medium') || '').toLowerCase();
    return !!q.get('msclkid') || /^(bing|microsoft)$/.test(fuente) &&
      (q.get('origen') === 'anuncio' || /^(cpc|ppc|paidsearch|paid-search)$/.test(medio));
  }
  window.avanzaAnuncioBing = esBing;
  try {
    var q = new URLSearchParams(window.location.search);
    var marcado = q.get('origen') === 'anuncio';
    var pasoGuiaVenta = window.location.pathname === '/selling-property-spain-non-resident.html' &&
      q.get('origen') === 'anuncio-guia';
    var bing = esBing(q) || pasoGuiaVenta && q.get('utm_source') === 'bing';
    // Solo se conserva la etiqueta del enlace en el salto directo del servicio 210 al formulario inglés.
    if (!marcado && !bing && /^\/modelo-210-filing-service-spain(?:\.html)?$/.test(window.location.pathname) &&
        q.getAll('utm_source').length === 1 && q.get('utm_source') === 'chatgpt.com') {
      Array.prototype.forEach.call(document.querySelectorAll('a[href]'), function (a) {
        var h = a.getAttribute('href');
        if (!/^en-contact\.html(?:[?#]|$)/.test(h)) return;
        var enlace = new URL(h, window.location.href);
        if (enlace.searchParams.get('pagina') !== 'modelo-210-filing-service-spain.html') return;
        enlace.searchParams.set('utm_source', 'chatgpt.com');
        a.setAttribute('href', 'en-contact.html' + enlace.search + enlace.hash);
      });
      return;
    }
    // Enlace de Compare Expat Money: la marca pasa de un formulario de contacto a otro al cambiar de idioma
    // o volver a pulsar «contacto». Solo entre los cuatro formularios y solo en la dirección: no se guarda nada.
    if (!marcado && !bing && /^\/(?:contacto|en-contact|fr-contact|de-kontakt)(?:\.html)?$/.test(window.location.pathname) &&
        q.getAll('utm_source').length === 1 && q.get('utm_source') === 'compareexpatmoney') {
      Array.prototype.forEach.call(document.querySelectorAll('a[href]'), function (a) {
        var h = a.getAttribute('href');
        if (!/^(?:contacto|en-contact|fr-contact|de-kontakt)\.html(?:[?#]|$)/.test(h)) return;
        var enlace = new URL(h, window.location.href);
        enlace.searchParams.set('utm_source', 'compareexpatmoney');
        a.setAttribute('href', enlace.pathname.split('/').pop() + enlace.search + enlace.hash);
      });
      return;
    }
    if (!marcado && !bing && !pasoGuiaVenta) return;
    var utm = [];
    ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content'].forEach(function (k) {
      var v = q.get(k); if (v && /^[A-Za-z0-9_.-]{1,60}$/.test(v)) utm.push([k, v]);
    });
    var contacto = /^(contacto|en-contact|fr-contact|de-kontakt)\.html/;
    var marca = encodeURIComponent(' (ref. Ads)');
    Array.prototype.forEach.call(document.querySelectorAll('a[href]'), function (a) {
      var h = a.getAttribute('href');
      if (contacto.test(h)) {
        var u = new URL(h, window.location.href);
        var contactoIngles = u.pathname.split('/').pop() === 'en-contact.html';
        if (!marcado && !contactoIngles) return;
        u.searchParams.set('origen', 'anuncio');
        utm.forEach(function (kv) { u.searchParams.set(kv[0], kv[1]); });
        if (bing && contactoIngles) u.searchParams.set('utm_source', 'bing');
        a.setAttribute('href', u.pathname.split('/').pop() + u.search + u.hash);
      } else if (window.location.pathname === '/modelo-210-filing-service-spain.html' &&
                 /^selling-property-spain-non-resident\.html(?:[?#]|$)/.test(h)) {
        var guia = new URL(h, window.location.href);
        guia.searchParams.set('origen', 'anuncio-guia');
        utm.forEach(function (kv) { guia.searchParams.set(kv[0], kv[1]); });
        if (bing) guia.searchParams.set('utm_source', 'bing');
        a.setAttribute('href', guia.pathname.split('/').pop() + guia.search + guia.hash);
      } else if (marcado && /^https:\/\/wa\.me\/(34614365547|34642457458)/.test(h) && h.indexOf('ref.%20Ads') === -1) {
        if (/[?&]text=[^&#]*$/.test(h)) a.setAttribute('href', h + marca);
      } else if (marcado && /^mailto:/.test(h) && h.indexOf('ref.%20Ads') === -1) {
        if (/[?&]subject=/.test(h)) a.setAttribute('href', h.replace(/([?&]subject=[^&#]*)/, '$1' + marca));
        else a.setAttribute('href', h + (h.indexOf('?') === -1 ? '?' : '&') + 'subject=' + marca.replace(/^%20/, ''));
      }
    });
  } catch (e) {}
})();
