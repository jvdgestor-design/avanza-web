/* Interfaz de la calculadora del modelo 210 en español, inglés y alemán. */
(function () {
  'use strict';
  var TXT = {
    es: {
      locale: "es-ES",
      revision: "Comprueba estos datos",
      titulo: "Impuesto estimado para este propietario y año",
      horquilla: "Entre unos {min} y {max}",
      unImporte: "Unos {total}",
      poco: "Menos de 10 €",
      municipio: "El importe aplicable depende del municipio y del año. Lo comprobamos cuando nos encargas la declaración.",
      orientativo: "Importe aproximado y solo orientativo. No es una declaración ni sustituye la revisión de tu caso. El importe a pagar puede ser distinto.",
      datos: "La estimación depende de los datos que introduzcas.",
      noGastos: "La estimación no descuenta los gastos introducidos.",
      sinGastos: "La estimación no incluye gastos porque no has introducido ninguno.",
      exceso: "Los gastos introducidos superan los ingresos. La estimación no traslada el exceso a otros inmuebles ni a otros años.",
      li2021: "La calculadora no cubre los alquileres de 2021 para residentes fiscales en Liechtenstein."
    },
    en: {
      locale: "en-IE",
      revision: "Check these details",
      titulo: "Estimated tax for this owner and tax year",
      horquilla: "Between about {min} and {max}",
      unImporte: "About {total}",
      poco: "Less than €10",
      municipio: "Which amount applies depends on the municipality and tax year. We check it as part of our filing service.",
      orientativo: "Approximate figure for guidance only. It is not a tax return and does not replace a review of your case; the amount you actually owe may differ.",
      datos: "The estimate depends on the information you enter.",
      noGastos: "The estimate excludes the expenses you entered.",
      sinGastos: "The estimate includes no expenses because you entered none.",
      exceso: "The expenses you entered exceed the income. The estimate does not carry the excess over to other properties or years.",
      li2021: "This calculator does not cover 2021 rental income for tax residents of Liechtenstein.",
      campo: {
        valor: ['the cadastral value', 'Cadastral value'],
        ingresos: ['the gross rental income', 'Gross rental income'],
        gastos: ['the deductible expenses', 'Deductible expenses']
      },
      err: {
        vacio: 'Enter {x}.',
        malo: '{X}: use digits only (decimal comma or point).',
        decimales: '{X}: two decimal places at most. Write thousands without a separator (100000) or add the decimals (100,000.00).',
        negativo: '{X} cannot be negative.',
        cero: 'Enter {x} (greater than zero).',
        'titularidad.vacio': 'Enter the ownership percentage (0 to 100).',
        'titularidad.malo': 'Ownership percentage: use digits only (decimal comma or point).',
        'titularidad.decimales': 'Ownership percentage: two decimal places at most.',
        titRango: 'The ownership percentage must be between 0 and 100.',
        anioVacio: 'Select the tax year.',
        anioCifras: 'The tax year must have four digits.',
        anioMax: 'This calculator only covers tax years up to {max}.',
        anioMin: 'This calculator only covers tax years from {min} onwards.',
        residencia: 'Select the owner’s country of tax residence (EU, Iceland or Norway, Liechtenstein, or other).',
        diasVacio: 'Enter the number of days in the year the property was at your disposal.',
        diasEntero: 'Days must be a whole number (no decimals or sign).',
        diasMin: 'Days must be at least 1.',
        diasMax: '{anio} has {diasAnio} days: you cannot enter {dias}.',
      }
    },
    de: {
      locale: "de-DE",
      revision: "Bitte prüfen Sie Ihre Angaben",
      titulo: "Geschätzte Steuer für diesen Eigentümer und dieses Steuerjahr",
      horquilla: "Etwa {min} bis {max}",
      unImporte: "Etwa {total}",
      poco: "Weniger als 10 €",
      municipio: "Welcher Betrag gilt, hängt von der Gemeinde und vom Steuerjahr ab. Wir prüfen das im Rahmen Ihres Auftrags.",
      orientativo: "Der geschätzte Betrag dient nur als Orientierung. Er ist keine Steuererklärung und ersetzt keine Prüfung Ihres Einzelfalls. Die tatsächlich zu zahlende Steuer kann davon abweichen.",
      datos: "Die Schätzung hängt von Ihren Eingaben ab.",
      noGastos: "Die eingegebenen Ausgaben wurden bei der Schätzung nicht abgezogen.",
      sinGastos: "Sie haben keine Ausgaben eingegeben. Die Schätzung enthält daher keinen Ausgabenabzug.",
      exceso: "Die eingegebenen Ausgaben übersteigen die Einnahmen. Die Schätzung überträgt den Überschuss nicht auf andere Immobilien oder Steuerjahre.",
      li2021: "Der Rechner erfasst keine Mieteinkünfte von 2021 für Personen, die in Liechtenstein steuerlich ansässig sind.",
      campo: {
        valor: ['den Katasterwert', 'Katasterwert'],
        ingresos: ['die Bruttomieteinnahmen', 'Bruttomieteinnahmen'],
        gastos: ['die abzugsfähigen Ausgaben', 'Abzugsfähige Ausgaben']
      },
      err: {
        vacio: 'Bitte geben Sie {x} an.',
        malo: '{X}: Bitte nur Ziffern eingeben (Dezimalkomma oder -punkt).',
        decimales: '{X}: höchstens zwei Nachkommastellen. Schreiben Sie Tausender ohne Trennzeichen (100000) oder mit Nachkommastellen (100.000,00).',
        negativo: '{X}: Der Betrag darf nicht negativ sein.',
        cero: 'Bitte geben Sie {x} an (größer als null).',
        'titularidad.vacio': 'Bitte geben Sie den Eigentumsanteil in Prozent an (0 bis 100).',
        'titularidad.malo': 'Eigentumsanteil: Bitte nur Ziffern eingeben (Dezimalkomma oder -punkt).',
        'titularidad.decimales': 'Eigentumsanteil: höchstens zwei Nachkommastellen.',
        titRango: 'Der Eigentumsanteil muss zwischen 0 und 100 liegen.',
        anioVacio: 'Bitte wählen Sie das Steuerjahr.',
        anioCifras: 'Das Steuerjahr muss vierstellig sein.',
        anioMax: 'Dieser Rechner erfasst nur Steuerjahre bis {max}.',
        anioMin: 'Dieser Rechner erfasst nur Steuerjahre ab {min}.',
        residencia: 'Bitte wählen Sie das Land der steuerlichen Ansässigkeit des Eigentümers (EU, Island oder Norwegen, Liechtenstein oder ein anderes Land).',
        diasVacio: 'Bitte geben Sie an, an wie vielen Tagen des Jahres Ihnen die Immobilie zur Verfügung stand.',
        diasEntero: 'Die Tage müssen eine ganze Zahl sein (ohne Nachkommastellen und Vorzeichen).',
        diasMin: 'Es muss mindestens 1 Tag sein.',
        diasMax: 'Das Jahr {anio} hat {diasAnio} Tage: {dias} ist nicht möglich.',
      }
    }
  };

  var C = window.Calculadora210;
  var f = document.getElementById('calc210');
  var presupuesto = document.getElementById('calc-presupuesto');
  if (!C || !f || !presupuesto || !C.calculaHorquillaImputada) { return; }
  var T = TXT[document.documentElement.lang.slice(0, 2)] || TXT.en;
  var moneda = new Intl.NumberFormat(T.locale, { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 });
  var $ = function (id) { return document.getElementById(id); };
  var salida = $('calc-resultado');
  var campos = ['anio', 'residencia', 'valor', 'dias', 'titularidad', 'ingresos', 'gastos'];

  function interpola(texto, datos) {
    return texto.replace(/\{(\w+)\}/g, function (marca, clave) {
      return datos[clave] === undefined ? marca : String(datos[clave]);
    });
  }

  function textoError(error) {
    if (error.codigo === 'li2021') { return T.li2021; }
    if (!T.err) { return error.mensaje; }
    var texto = T.err[error.campo + '.' + error.codigo] || T.err[error.codigo];
    if (!texto) { return error.mensaje; }
    var datos = Object.assign({}, error.datos);
    var campo = T.campo[error.campo];
    if (campo) { datos.x = campo[0]; datos.X = campo[1]; }
    return interpola(texto, datos);
  }

  function elemento(etiqueta, texto) {
    var nodo = document.createElement(etiqueta);
    if (texto) { nodo.textContent = texto; }
    return nodo;
  }

  function usoPropio() { return f.querySelector('[name="supuesto"]:checked').value === 'A'; }

  function limpia() {
    salida.replaceChildren();
    campos.forEach(function (campo) { $(campo).removeAttribute('aria-invalid'); });
  }

  function cambiaSupuesto() {
    var propio = usoPropio();
    $('bloque-A').hidden = !propio;
    $('bloque-B').hidden = propio;
    limpia();
  }

  function pintaErrores(errores) {
    var caja = elemento('div');
    caja.className = 'calc-err';
    caja.setAttribute('role', 'alert');
    var titulo = elemento('p');
    titulo.append(elemento('strong', T.revision));
    var lista = elemento('ul');
    errores.forEach(function (error) {
      var item = elemento('li');
      var enlace = elemento('a', textoError(error));
      enlace.href = '#' + error.campo;
      item.append(enlace);
      lista.append(item);
      $(error.campo).setAttribute('aria-invalid', 'true');
    });
    caja.append(titulo, lista);
    salida.append(caja);
    $(errores[0].campo).focus();
  }

  function cifra(centimos) {
    var euros = C.redondeaDecenas(centimos);
    return centimos > 0n && euros === 0n ? T.poco : interpola(T.unImporte, { total: moneda.format(euros) });
  }

  function horquilla(minimo, maximo) {
    var bajo = C.redondeaDecenas(minimo);
    var alto = C.redondeaDecenas(maximo);
    // Si coinciden tras redondear, se muestra una sola estimación.
    if (bajo === alto) { return cifra(maximo); }
    return interpola(T.horquilla, { min: moneda.format(bajo), max: moneda.format(alto) });
  }

  function pinta(resultado) {
    limpia();
    if (!resultado.ok) { pintaErrores(resultado.errores); return; }

    var propio = resultado.supuesto === 'imputada';
    var valor = propio ? horquilla(resultado.minimoCents, resultado.maximoCents) : cifra(resultado.cuotaCents);
    var estimacion = elemento('dl');
    estimacion.className = 'calc-dl';
    var total = elemento('div');
    total.className = 'calc-total';
    total.append(elemento('dt', T.titulo), elemento('dd', valor));
    estimacion.append(total);
    var aviso = elemento('p');
    aviso.append(elemento('strong', T.orientativo));
    salida.append(estimacion, aviso, elemento('p', T.datos), presupuesto.content.cloneNode(true));

    if (propio) {
      salida.append(elemento('p', T.municipio));
    }
    if (!propio) {
      var mensajes = { gastosNoLI: T.noGastos, gastosNo241: T.noGastos, sinGastos: T.sinGastos, excesoGastos: T.exceso };
      resultado.avisosCod.forEach(function (codigo) {
        if (mensajes[codigo]) { salida.append(elemento('p', mensajes[codigo])); }
      });
    }
    salida.setAttribute('tabindex', '-1');
    salida.focus({ preventScroll: true });
    var cabecera = topbar;
    if (cabecera) { salida.style.scrollMarginTop = Math.ceil(cabecera.getBoundingClientRect().height + 5) + 'px'; }
    salida.scrollIntoView({ block: 'start', behavior: 'instant' });
  }

  f.addEventListener('submit', function (evento) {
    evento.preventDefault();
    var entradas = {};
    campos.forEach(function (campo) { entradas[campo] = $(campo).value; });
    pinta(usoPropio() ? C.calculaHorquillaImputada(entradas) : C.calculaAlquiler(entradas));
  });
  f.addEventListener('input', limpia);
  f.querySelectorAll('[name="supuesto"]').forEach(function (radio) { radio.addEventListener('change', cambiaSupuesto); });
  f.addEventListener('reset', function () { setTimeout(cambiaSupuesto, 0); });
  cambiaSupuesto();
  f.querySelector('[type="submit"]').disabled = false;
})();
