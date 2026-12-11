/* Mesa de la merienda: lee y guarda confirmaciones en la planilla de Google
   (ver merienda-confirmaciones.gs en la raíz del repo). */
(function(){
  // Pegá acá la URL de la app web de Apps Script (termina en /exec).
  var API = window.MERIENDA_API || 'https://script.google.com/macros/s/AKfycbxI7Q-0M6ApJz_UzYmOmlH_4BAa-UdhPfazgrNnQX2MAY4ZHIO-qoI_W6J7-qo5W9oT/exec';
  var MAX = 21;
  var LU = { nombre: 'Lu', foto: 'lu.jpg' };

  function cargar(){
    if (!API) return Promise.resolve(null);
    return fetch(API + '?t=' + Date.now())
      .then(function(r){ return r.json(); })
      .then(function(d){ if (d.max) MAX = d.max; return d.confirmadas || []; })
      .catch(function(){ return null; });
  }

  // datos: { nombre, foto, participo, comprobante:{tipo,data,nombre}, llevas, proximo }
  function confirmar(datos){
    return fetch(API, {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(datos)
    }).then(function(r){ return r.json(); });
  }

  // Comprobante: si es foto la achica a 1400 px (se sigue leyendo bien); si es PDF va tal cual (hasta 4 MB)
  function comprobante(file){
    return new Promise(function(ok, mal){
      if (!file) return mal('Falta el comprobante');
      if (file.type === 'application/pdf'){
        if (file.size > 4 * 1024 * 1024) return mal('El PDF es muy pesado: mandá una captura de pantalla');
        var fr = new FileReader();
        fr.onload = function(){ ok({ tipo: 'application/pdf', data: String(fr.result).split(',')[1], nombre: file.name }); };
        fr.onerror = function(){ mal('No se pudo leer el archivo'); };
        return fr.readAsDataURL(file);
      }
      var img = new Image(), url = URL.createObjectURL(file);
      img.onload = function(){
        var k = Math.min(1, 1400 / Math.max(img.width, img.height));
        var c = document.createElement('canvas');
        c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
        var g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height);
        g.drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(url);
        ok({ tipo: 'image/jpeg', data: c.toDataURL('image/jpeg', 0.82).split(',')[1], nombre: 'comprobante.jpg' });
      };
      img.onerror = function(){ mal('Ese archivo no es una imagen ni un PDF'); };
      img.src = url;
    });
  }

  // Achica la foto a 200 px antes de mandarla
  function fotoChica(file){
    return new Promise(function(ok){
      if (!file) return ok('');
      var img = new Image();
      var url = URL.createObjectURL(file);
      img.onload = function(){
        var lado = Math.min(img.width, img.height), T = 200;
        var c = document.createElement('canvas'); c.width = c.height = T;
        c.getContext('2d').drawImage(img, (img.width - lado) / 2, (img.height - lado) / 2, lado, lado, 0, 0, T, T);
        URL.revokeObjectURL(url);
        ok(c.toDataURL('image/jpeg', 0.78));
      };
      img.onerror = function(){ ok(''); };
      img.src = url;
    });
  }

  function silla(p, esLu){
    var s = document.createElement('div');
    s.className = 'silla' + (p ? ' ocupada' : '') + (esLu ? ' lu' : '');
    if (p && (/^data:image\/jpeg;base64,/.test(p.foto || '') || (esLu && p.foto))){
      var im = document.createElement('img'); im.src = p.foto; im.alt = ''; s.appendChild(im);
    } else if (p){
      s.textContent = esLu ? '❀' : (p.nombre || '?').trim().charAt(0).toUpperCase();
    }
    return s;
  }

  function etiqueta(p, lado){
    var n = document.createElement('span');
    n.className = 'nombre ' + lado + (p ? '' : ' libre');
    n.textContent = p ? p.nombre : 'libre';
    return n;
  }

  function render(el, lista){
    lista = (lista || []).slice(0, MAX);
    el.innerHTML = '';
    var mesa = document.createElement('div'); mesa.className = 'mesa';
    var cab = document.createElement('div'); cab.className = 'cabecera';
    cab.appendChild(silla(LU, true));
    var nl = document.createElement('span'); nl.className = 'nombre cab'; nl.textContent = 'Lu';
    cab.appendChild(nl);
    mesa.appendChild(cab);

    var filas = Math.ceil(MAX / 2);
    for (var i = 0; i < filas; i++){
      var a = lista[i * 2], b = lista[i * 2 + 1];
      var fila = document.createElement('div'); fila.className = 'fila';
      var izq = document.createElement('div'); izq.className = 'lado izq';
      izq.appendChild(etiqueta(a, 'izq')); izq.appendChild(silla(a));
      var tramo = document.createElement('div'); tramo.className = 'tramo';
      tramo.innerHTML = '<i class="taza' + (a ? ' on' : '') + '"></i><i class="taza' + (b ? ' on' : '') + '"></i>';
      var der = document.createElement('div'); der.className = 'lado der';
      if (i * 2 + 1 < MAX){ der.appendChild(silla(b)); der.appendChild(etiqueta(b, 'der')); }
      fila.appendChild(izq); fila.appendChild(tramo); fila.appendChild(der);
      mesa.appendChild(fila);
    }
    el.appendChild(mesa);
    return { ocupadas: lista.length, quedan: Math.max(0, MAX - lista.length), max: MAX };
  }

  window.Mesa = {
    activa: function(){ return !!API; },
    cargar: cargar, confirmar: confirmar, fotoChica: fotoChica, comprobante: comprobante, render: render,
    max: function(){ return MAX; }
  };
})();
