/**
 * Guarda las confirmaciones de la merienda de fin de año (martes 22 de diciembre)
 * en una planilla de Google, y se las pasa a la página para que la mesa se vaya llenando.
 *
 * Cómo ponerlo en marcha (una sola vez, unos 5 minutos):
 *   1. Entrá a https://script.google.com con tu cuenta de Google y tocá "Nuevo proyecto".
 *   2. Borrá lo que aparece y pegá todo este código. Guardá (💾).
 *   3. Arriba, elegí la función "configurar" y tocá "Ejecutar" (▶).
 *      Google te pide permisos (planillas, Drive y mail): aceptá.
 *      En "Registro de ejecución" aparecen el link de tu planilla "Merienda 22/12 · Confirmadas"
 *      y el de la carpeta de Drive donde se guardan los comprobantes (solo vos la ves).
 *   4. Tocá "Implementar" → "Nueva implementación" → engranaje ⚙️ → "Aplicación web".
 *        - Ejecutar como: Yo
 *        - Quién tiene acceso: Cualquier usuario
 *      Tocá "Implementar" y copiá la "URL de la aplicación web" (termina en /exec).
 *   5. Pasale esa URL a Claude para conectarla con la página.
 *
 * En el día a día:
 *   - Cada vez que alguien confirma te llega un mail con su comprobante y se suma una fila a la planilla.
 *   - Revisá que el comprobante esté bien: si no, borrá la fila y avisale.
 *   - Si alguien se baja, borrá su fila en la planilla y su lugar en la mesa queda libre.
 *   - Si cambiás este código, implementalo de nuevo con "Gestionar implementaciones" → editar → "Nueva versión",
 *     así la URL sigue siendo la misma.
 */

var MAX = 21; // lugares para las chicas (Lu va en la cabecera)

var COLUMNAS = ['Fecha', 'Nombre', 'Participó de', 'Comprobante', '¿Qué te llevás de este año?', '¿Qué te gustaría vivir en 2027?', 'Foto (no tocar)', 'Mail'];
var PAGINA = 'https://luciaumpz.github.io/retiro/merienda/';
var WHATSAPP = 'https://wa.me/59899281542';

function configurar() {
  var ss = SpreadsheetApp.create('Merienda 22/12 · Confirmadas');
  var sh = ss.getSheets()[0];
  sh.setName('Confirmadas');
  sh.appendRow(COLUMNAS);
  sh.setFrozenRows(1);
  sh.getRange(1, 1, 1, COLUMNAS.length).setFontWeight('bold');
  [140, 140, 180, 220, 320, 320, 100, 200].forEach(function (w, i) { sh.setColumnWidth(i + 1, w); });
  var carpeta = DriveApp.createFolder('Merienda 22/12 · Comprobantes');
  var props = PropertiesService.getScriptProperties();
  props.setProperty('SHEET_ID', ss.getId());
  props.setProperty('FOLDER_ID', carpeta.getId());
  MailApp.getRemainingDailyQuota(); // para que Google pida el permiso de mail ahora
  Logger.log('Listo. Tu planilla: ' + ss.getUrl());
  Logger.log('Carpeta de comprobantes: ' + carpeta.getUrl());
}

function hoja_() {
  var id = PropertiesService.getScriptProperties().getProperty('SHEET_ID');
  return SpreadsheetApp.openById(id).getSheetByName('Confirmadas');
}

function lista_() {
  var sh = hoja_();
  var n = sh.getLastRow();
  if (n < 2) return [];
  return sh.getRange(2, 1, n - 1, 7).getValues()
    .filter(function (r) { return String(r[1]).trim(); })
    .map(function (r) { return { nombre: String(r[1]).trim(), foto: String(r[6] || '') }; });
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

function doGet() {
  return json_({ confirmadas: lista_(), max: MAX });
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  lock.waitLock(15000);
  try {
    var d = JSON.parse((e.postData && e.postData.contents) || '{}');
    var limpio = function (v, max) { return String(v || '').replace(/[<>]/g, '').replace(/^[=+\-@]+/, '').trim().slice(0, max); };
    var nombre = limpio(d.nombre, 24);
    var foto = String(d.foto || '');
    if (!/^data:image\/jpeg;base64,[A-Za-z0-9+\/=]+$/.test(foto) || foto.length > 45000) foto = '';
    if (!nombre) return json_({ ok: false, error: 'Falta el nombre' });
    var mail = String(d.mail || '').trim().slice(0, 120);
    if (!/^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/.test(mail)) return json_({ ok: false, error: 'Revisá tu mail' });

    var c = d.comprobante || {};
    var tipos = { 'image/jpeg': 'jpg', 'application/pdf': 'pdf' };
    if (!tipos[c.tipo] || !c.data) return json_({ ok: false, error: 'Falta el comprobante de la transferencia o del depósito' });

    var lista = lista_();
    if (lista.length >= MAX) return json_({ ok: false, lleno: true, confirmadas: lista, max: MAX });

    var blob = Utilities.newBlob(Utilities.base64Decode(c.data), c.tipo,
      'Comprobante · ' + nombre + ' · ' + Utilities.formatDate(new Date(), 'America/Montevideo', 'dd-MM HH.mm') + '.' + tipos[c.tipo]);
    var archivo = DriveApp.getFolderById(PropertiesService.getScriptProperties().getProperty('FOLDER_ID')).createFile(blob);

    var participo = limpio(d.participo, 120);
    var llevas = limpio(d.llevas, 800);
    var proximo = limpio(d.proximo, 800);
    var sh = hoja_();
    if (!sh.getRange(1, 8).getValue()) sh.getRange(1, 8).setValue('Mail').setFontWeight('bold');
    sh.appendRow([new Date(), nombre, participo, archivo.getUrl(), llevas, proximo, foto, mail]);
    lista.push({ nombre: nombre, foto: foto });

    try {
      MailApp.sendEmail({
        to: Session.getEffectiveUser().getEmail(),
        subject: '🌸 Confirmó ' + nombre + ' (' + lista.length + '/' + MAX + ')',
        body: nombre + ' confirmó para la merienda del martes 22.\n' +
          'Ya son ' + lista.length + ' de ' + MAX + ' (más vos).\n\n' +
          'Mail: ' + mail + '\n' +
          'Participó de: ' + participo + '\n' +
          'Comprobante: ' + archivo.getUrl() + '\n\n' +
          (llevas ? '¿Qué se lleva de este año?\n' + llevas + '\n\n' : '') +
          (proximo ? '¿Qué le gustaría vivir en 2027?\n' + proximo + '\n' : ''),
        attachments: [blob]
      });
    } catch (err) {}

    try { mailConfirmacion_(nombre, mail); } catch (err) {}

    return json_({ ok: true, confirmadas: lista, max: MAX });
  } finally {
    lock.releaseLock();
  }
}

// ---------- Mail de confirmación para cada participante ----------

function esc_(t) {
  return String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function ics_() {
  return [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Lu//Merienda de fin de año//ES', 'METHOD:PUBLISH',
    'BEGIN:VEVENT',
    'UID:merienda-fin-de-anio-2026@luciaumpz.github.io',
    'DTSTAMP:' + Utilities.formatDate(new Date(), 'UTC', "yyyyMMdd'T'HHmmss'Z'"),
    'DTSTART:20261222T210000Z', 'DTEND:20261222T233000Z',
    'SUMMARY:Merienda de fin de año con Lu 🌸',
    'LOCATION:Queriéndote (Sala Magdala)\\, Ellauri 1249\\, Montevideo',
    'DESCRIPTION:Merienda de fin de año. Tu lugar ya está confirmado.\\n' + PAGINA,
    'BEGIN:VALARM', 'TRIGGER:-PT3H', 'ACTION:DISPLAY', 'DESCRIPTION:Hoy es la merienda de fin de año 🌸', 'END:VALARM',
    'END:VEVENT', 'END:VCALENDAR'
  ].join('\r\n');
}

function mailConfirmacion_(nombre, mail) {
  var gcal = 'https://calendar.google.com/calendar/render?action=TEMPLATE' +
    '&text=' + encodeURIComponent('Merienda de fin de año con Lu 🌸') +
    '&dates=20261222T180000/20261222T203000&ctz=America/Montevideo' +
    '&location=' + encodeURIComponent('Queriéndote (Sala Magdala), Ellauri 1249, Montevideo') +
    '&details=' + encodeURIComponent('Merienda de fin de año. Tu lugar ya está confirmado.\n' + PAGINA);
  var mapa = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent('Queriéndote Ellauri 1249 Montevideo');
  var n = esc_(nombre);
  var btn = function (href, txt, lleno) {
    return '<a href="' + href + '" style="display:inline-block;margin:6px 4px;padding:13px 24px;border-radius:999px;font-family:Arial,sans-serif;font-size:15px;font-weight:bold;text-decoration:none;' +
      (lleno ? 'background:#5E4391;color:#ffffff;' : 'border:1px solid #5E4391;color:#5E4391;') + '">' + txt + '</a>';
  };
  var html =
    '<div style="background:#F1EBF7;padding:24px 12px;">' +
    '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;margin:0 auto;background:#FBF8F3;border-radius:10px;overflow:hidden;font-family:Georgia,serif;color:#2A1E3D;">' +
    '<tr><td><img src="' + PAGINA + 'og.jpg" width="560" alt="La Sala Magdala" style="display:block;width:100%;height:auto;"></td></tr>' +
    '<tr><td style="padding:30px 30px 8px;text-align:center;">' +
      '<p style="margin:0;font-family:Arial,sans-serif;font-size:11px;letter-spacing:3px;text-transform:uppercase;color:#7E9A8A;">Merienda de fin de año</p>' +
      '<h1 style="margin:10px 0 6px;font-size:28px;font-weight:normal;color:#5E4391;">¡Tu lugar en la mesa está confirmado, ' + n + '!</h1>' +
      '<p style="margin:0;font-size:17px;line-height:1.6;">Recibí tu comprobante y ya tenés tu silla. Qué alegría que vengas a celebrar este año con nosotras 🤍</p>' +
    '</td></tr>' +
    '<tr><td style="padding:18px 30px;">' +
      '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#ffffff;border:1px solid #E4D9F0;border-radius:8px;font-family:Arial,sans-serif;font-size:15px;line-height:1.6;">' +
      '<tr><td style="padding:16px 20px;border-bottom:1px solid #EFE7F7;"><b style="color:#5E4391;">Cuándo</b><br>Martes 22 de diciembre · de 18 a 20:30 h</td></tr>' +
      '<tr><td style="padding:16px 20px;border-bottom:1px solid #EFE7F7;"><b style="color:#5E4391;">Dónde</b><br>Sala Magdala · Queriéndote<br>Ellauri 1249, Montevideo · <a href="' + mapa + '" style="color:#5E4391;">Ver en el mapa</a></td></tr>' +
      '<tr><td style="padding:16px 20px;"><b style="color:#5E4391;">La merienda</b><br>Degustación Queriéndote para compartir de a dos, y al final brindamos todas juntas 🥂</td></tr>' +
      '</table>' +
    '</td></tr>' +
    '<tr><td style="padding:6px 24px 4px;text-align:center;">' +
      '<p style="margin:0 0 6px;font-size:17px;">Dejalo en tu calendario 🗓️</p>' +
      btn(gcal, 'Agendalo en Google Calendar', true) +
      '<p style="margin:6px 0 0;font-family:Arial,sans-serif;font-size:13px;color:#7E9A8A;">¿Usás iPhone u Outlook? Abrí el archivo adjunto a este mail.</p>' +
    '</td></tr>' +
    '<tr><td style="padding:22px 30px 6px;text-align:center;font-family:Arial,sans-serif;font-size:14px;line-height:1.6;color:#2A1E3D;">' +
      'Si tenés que cancelar, te pido que me avises con al menos <b>48 horas de anticipación</b>, ' +
      'escribiéndome directo por <a href="' + WHATSAPP + '" style="color:#5E4391;">WhatsApp</a>.' +
    '</td></tr>' +
    '<tr><td style="padding:10px 30px 30px;text-align:center;">' +
      btn(PAGINA + '#confirmar', 'Ver cómo se llena la mesa', false) +
      '<p style="margin:22px 0 0;font-size:26px;font-style:italic;color:#5E4391;">Con amor, Lu 🌸</p>' +
    '</td></tr>' +
    '</table></div>';

  var texto = '¡Tu lugar en la mesa está confirmado, ' + nombre + '!\n\n' +
    'Martes 22 de diciembre, de 18 a 20:30 h\n' +
    'Sala Magdala · Queriéndote, Ellauri 1249, Montevideo\n\n' +
    'Agendalo: ' + gcal + '\n\n' +
    'Si tenés que cancelar, avisame con al menos 48 horas de anticipación por WhatsApp: ' + WHATSAPP + '\n\n' +
    'Con amor, Lu';

  MailApp.sendEmail({
    to: mail,
    subject: '🌸 Tu lugar está confirmado · Merienda de fin de año, martes 22',
    body: texto,
    htmlBody: html,
    name: 'Lu',
    attachments: [Utilities.newBlob(ics_(), 'text/calendar', 'merienda-22-diciembre.ics')]
  });
}

// Para ver cómo llega el mail sin confirmar en la página: elegí esta función y tocá Ejecutar (te llega a vos).
function probarMail() {
  mailConfirmacion_('Lu', Session.getEffectiveUser().getEmail());
}
