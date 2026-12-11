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

var COLUMNAS = ['Fecha', 'Nombre', 'Participó de', 'Comprobante', '¿Qué te llevás de este año?', '¿Qué te gustaría vivir en 2027?', 'Foto (no tocar)'];

function configurar() {
  var ss = SpreadsheetApp.create('Merienda 22/12 · Confirmadas');
  var sh = ss.getSheets()[0];
  sh.setName('Confirmadas');
  sh.appendRow(COLUMNAS);
  sh.setFrozenRows(1);
  sh.getRange(1, 1, 1, COLUMNAS.length).setFontWeight('bold');
  [140, 140, 180, 220, 320, 320, 100].forEach(function (w, i) { sh.setColumnWidth(i + 1, w); });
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
  return sh.getRange(2, 1, n - 1, COLUMNAS.length).getValues()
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
    hoja_().appendRow([new Date(), nombre, participo, archivo.getUrl(), llevas, proximo, foto]);
    lista.push({ nombre: nombre, foto: foto });

    try {
      MailApp.sendEmail({
        to: Session.getEffectiveUser().getEmail(),
        subject: '🌸 Confirmó ' + nombre + ' (' + lista.length + '/' + MAX + ')',
        body: nombre + ' confirmó para la merienda del martes 22.\n' +
          'Ya son ' + lista.length + ' de ' + MAX + ' (más vos).\n\n' +
          'Participó de: ' + participo + '\n' +
          'Comprobante: ' + archivo.getUrl() + '\n\n' +
          (llevas ? '¿Qué se lleva de este año?\n' + llevas + '\n\n' : '') +
          (proximo ? '¿Qué le gustaría vivir en 2027?\n' + proximo + '\n' : ''),
        attachments: [blob]
      });
    } catch (err) {}

    return json_({ ok: true, confirmadas: lista, max: MAX });
  } finally {
    lock.releaseLock();
  }
}
