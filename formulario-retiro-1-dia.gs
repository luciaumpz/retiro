/**
 * Crea el formulario de inscriptas del "Retiro de 1 día" (13 de diciembre).
 * Cómo usarlo:
 *   1. Entrá a https://script.google.com con tu cuenta de Google y tocá "Nuevo proyecto".
 *   2. Borrá lo que aparece y pegá todo este código.
 *   3. Tocá "Ejecutar" (▶). La primera vez Google te pide permiso para crear formularios: aceptá.
 *   4. Abajo, en "Registro de ejecución", aparecen el link para editar y el link para mandar a las chicas.
 */
function crearFormularioRetiro1Dia() {
  var form = FormApp.create('Retiro de 1 día · Reconectá con tu Fuego Interior · 13 de diciembre');
  form.setDescription(
    '¡Qué alegría que seas parte! 🔥\n\n' +
    'Completá este formulario para que podamos preparar el retiro pensando en vos: ' +
    'traslado, almuerzo, cuidados y tu intención para el día.\n\n' +
    'Tus respuestas son confidenciales: solo las vemos Lucía e Ignacio.\n\n' +
    '📅 Domingo 13 de diciembre · 📍 Laguna del Sauce'
  );
  form.setCollectEmail(false);
  form.setProgressBar(true);
  form.setConfirmationMessage('¡Gracias! Ya tenemos todo 🤍 Nos vemos el 13. Con fuego, Lu 🔥');

  // ---------- Datos ----------
  form.addSectionHeaderItem().setTitle('Tus datos');
  form.addTextItem().setTitle('Nombre completo').setRequired(true);
  form.addTextItem().setTitle('WhatsApp').setRequired(true);
  form.addTextItem().setTitle('¿Desde dónde venís?').setHelpText('Ciudad o barrio').setRequired(true);
  form.addTextItem().setTitle('Contacto de emergencia').setHelpText('Nombre y teléfono').setRequired(true);

  // ---------- Traslado ----------
  form.addPageBreakItem().setTitle('Traslado')
    .setHelpText('El traslado no está incluido. Lo coordinamos entre todas y, según cuántas seamos, organizamos un traslado para ir juntas.');
  form.addMultipleChoiceItem()
    .setTitle('¿Cómo pensás llegar a Laguna del Sauce?')
    .setChoiceValues([
      'Voy en auto y tengo lugar para llevar a otras',
      'Voy en auto, sin lugares libres',
      'Necesito que me lleven o me sumo a un traslado grupal'
    ])
    .setRequired(true);
  form.addTextItem().setTitle('Si tenés lugares en el auto, ¿cuántos?');

  // ---------- Salud y cuidado ----------
  form.addPageBreakItem().setTitle('Salud y cuidado');
  form.addParagraphTextItem()
    .setTitle('¿Tenés alguna restricción, preferencia alimentaria o alergia?')
    .setHelpText('Celiaquía, vegetariana, vegana, etc. Si no tenés, poné "No".')
    .setRequired(true);
  form.addParagraphTextItem()
    .setTitle('¿Hay alguna condición física, lesión, embarazo o algo de salud que debamos saber para las dinámicas de movimiento y con caballos?')
    .setHelpText('Si no hay nada, poné "No".')
    .setRequired(true);
  form.addMultipleChoiceItem()
    .setTitle('¿Tenés miedo a los caballos o alguna experiencia previa con ellos?')
    .setChoiceValues(['Ninguna experiencia', 'Me dan respeto', 'Tengo experiencia'])
    .setRequired(true);

  // ---------- Intención ----------
  form.addPageBreakItem().setTitle('Tu intención para el día')
    .setHelpText('No hay respuestas correctas. Escribí lo que te salga 🤍');
  form.addParagraphTextItem().setTitle('¿Qué te hizo decir que sí a este retiro?');
  form.addParagraphTextItem().setTitle('¿Qué te gustaría dejar atrás de este año?');
  form.addParagraphTextItem().setTitle('¿Qué querés encender para el 2027?');
  form.addScaleItem()
    .setTitle('Del 1 al 10, ¿qué tan conectada te sentís hoy con tu propósito?')
    .setBounds(1, 10)
    .setLabels('Nada', 'Totalmente');

  // ---------- Fotos y cierre ----------
  form.addPageBreakItem().setTitle('Para cerrar');
  form.addMultipleChoiceItem()
    .setTitle('¿Nos autorizás a usar fotos y videos del retiro en redes?')
    .setChoiceValues(['Sí', 'Prefiero que no'])
    .setRequired(true);
  form.addParagraphTextItem().setTitle('¿Algo más que quieras contarnos antes del 13?');

  Logger.log('✏️ Link para editar: ' + form.getEditUrl());
  Logger.log('📩 Link para mandar a las chicas: ' + form.getPublishedUrl());
}
