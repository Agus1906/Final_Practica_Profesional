const nombresPlataformas = {netflix: 'Netflix', amazon_prime: 'Amazon Prime', hulu: 'Hulu', disney_plus: 'Disney+'};
const formulario = document.querySelector('#filtros');
const grilla = document.querySelector('#grilla');
const estado = document.querySelector('#estado');
const dialogo = document.querySelector('#detalle');
let pagina = 1;
let consultaCatalogo;
let consultaDetalle;
let temporizadorBusqueda;
let tmdbConfigurado = false;
let filmacionAbierta = null;
const colaPortadas = [];
let portadasActivas = 0;
const cacheCatalogos = new Map();
const cacheRecomendaciones = new Map();
const solicitudesTmdb = new Map();
const cacheTmdb = leerCacheTmdb();
let almacenamientoDisponible = true;

function leerCacheTmdb() {
  // Recuperamos las fichas que no vencieron. Si lo guardado está dañado, la web puede seguir.
  try {
    const guardadas = JSON.parse(localStorage.getItem('plano.tmdb.v1') || '[]');
    return new Map(Array.isArray(guardadas) ? guardadas.filter(([identificador, registro]) => typeof identificador === 'string' && registro?.vence > Date.now() && registro.ficha?.estado === 'disponible').slice(-100) : []);
  } catch {
    return new Map();
  }
}

function consultarFichaTmdb(identificador) {
  const guardada = cacheTmdb.get(identificador);
  if (guardada?.vence > Date.now()) return Promise.resolve(guardada.ficha);
  // Si ya estamos pidiendo esta ficha, usamos esa misma consulta para no repetirla.
  if (solicitudesTmdb.has(identificador)) return solicitudesTmdb.get(identificador);
  const consulta = consultarApi(`/api/filmaciones/${identificador}/tmdb`).then(ficha => {
    if (ficha.estado === 'disponible') {
      cacheTmdb.set(identificador, {vence: Date.now() + 86400000, ficha});
      while (cacheTmdb.size > 100) cacheTmdb.delete(cacheTmdb.keys().next().value);
      if (almacenamientoDisponible) {
        try { localStorage.setItem('plano.tmdb.v1', JSON.stringify([...cacheTmdb])); }
        catch { almacenamientoDisponible = false; }
      }
    }
    return ficha;
  }).finally(() => solicitudesTmdb.delete(identificador));
  solicitudesTmdb.set(identificador, consulta);
  return consulta;
}

function consultarRecomendaciones(identificador) {
  // Guardamos las recomendaciones para no pedirlas otra vez al reabrir el título.
  if (!cacheRecomendaciones.has(identificador)) {
    const consulta = consultarApi(`/api/filmaciones/${identificador}/recomendaciones`).catch(errorConsulta => {
      cacheRecomendaciones.delete(identificador);
      throw errorConsulta;
    });
    cacheRecomendaciones.set(identificador, consulta);
    if (cacheRecomendaciones.size > 50) cacheRecomendaciones.delete(cacheRecomendaciones.keys().next().value);
  }
  return cacheRecomendaciones.get(identificador);
}

function elemento(etiqueta, clase, texto) {
  const nodo = document.createElement(etiqueta);
  if (clase) nodo.className = clase;
  if (texto !== undefined) nodo.textContent = texto;
  return nodo;
}

async function consultarApi(ruta, signal) {
  const respuesta = await fetch(ruta, {signal});
  if (!respuesta.ok) throw new Error('No pudimos completar la consulta. Volvé a intentar.');
  return respuesta.json();
}

function colorPortada(identificador) {
  return [...identificador].reduce((color, letra) => (color * 31 + letra.charCodeAt(0)) % 360, 0);
}

function cargarImagen(imagen, ruta, respaldo) {
  if (!ruta) return;
  imagen.onload = () => { imagen.hidden = false; imagen.style.opacity = '1'; if (respaldo) respaldo.hidden = true; };
  imagen.onerror = () => { imagen.hidden = true; if (respaldo) respaldo.hidden = false; };
  imagen.style.opacity = '0';
  imagen.hidden = false;
  imagen.src = ruta;
}

function procesarPortadas() {
  while (portadasActivas < 4 && colaPortadas.length) {
    const solicitud = colaPortadas.shift();
    if (!solicitud.portada.isConnected) continue;
    portadasActivas++;
    consultarFichaTmdb(solicitud.filmacion.id)
      .then(ficha => cargarImagen(solicitud.portada.querySelector('.poster'), ficha.poster?.replace('/w500/', '/w342/'), solicitud.portada.querySelector('.portada-respaldo')))
      .catch(() => { solicitud.portada.querySelector('.sin-portada').textContent = 'Imagen no disponible'; })
      .finally(() => { portadasActivas--; procesarPortadas(); });
  }
}

function crearTarjeta(filmacion) {
  const tarjeta = document.querySelector('#tarjeta-template').content.firstElementChild.cloneNode(true);
  const portada = tarjeta.querySelector('.portada');
  portada.style.setProperty('--tono', colorPortada(filmacion.id));
  tarjeta.querySelector('.titulo-portada').textContent = filmacion.titulo;
  tarjeta.querySelector('h3').textContent = filmacion.titulo;
  tarjeta.querySelector('.insignia-plataforma').textContent = nombresPlataformas[filmacion.plataforma];
  tarjeta.querySelector('.metadatos').textContent = `${filmacion.anio} · ${filmacion.tipo === 'Movie' ? 'Película' : 'Serie'}`;
  tarjeta.querySelector('.poster').alt = `Carátula de ${filmacion.titulo}`;
  const boton = tarjeta.querySelector('button');
  boton.setAttribute('aria-label', `Ver ficha de ${filmacion.titulo}, ${filmacion.anio}, ${nombresPlataformas[filmacion.plataforma]}`);
  boton.addEventListener('click', () => abrirDetalle(filmacion.id, filmacion));
  if (tmdbConfigurado) colaPortadas.push({filmacion, portada});
  return tarjeta;
}

async function cargarCatalogo() {
  consultaCatalogo?.abort();
  consultaCatalogo = new AbortController();
  const signal = consultaCatalogo.signal;
  const parametros = new URLSearchParams(new FormData(formulario));
  parametros.set('pagina', pagina);
  grilla.setAttribute('aria-busy', 'true');
  document.querySelector('#anterior').disabled = true;
  document.querySelector('#siguiente').disabled = true;
  estado.textContent = 'Buscando historias…';
  estado.classList.remove('error');
  try {
    const ruta = `/api/catalogo?${parametros}`;
    let catalogo = cacheCatalogos.get(ruta);
    if (!catalogo) {
      catalogo = await consultarApi(ruta, signal);
      cacheCatalogos.set(ruta, catalogo);
      if (cacheCatalogos.size > 20) cacheCatalogos.delete(cacheCatalogos.keys().next().value);
    }
    tmdbConfigurado = catalogo.tmdb_configurado;
    grilla.replaceChildren(...catalogo.titulos.map(crearTarjeta));
    document.querySelector('#cantidad-catalogo').textContent = `${catalogo.total.toLocaleString('es-AR')} títulos en el catálogo`;
    document.querySelector('#pagina-actual').textContent = catalogo.paginas ? `Página ${pagina} de ${catalogo.paginas}` : 'Sin resultados';
    document.querySelector('#anterior').disabled = pagina <= 1;
    document.querySelector('#siguiente').disabled = pagina >= catalogo.paginas;
    estado.textContent = catalogo.total ? (formulario.elements.namedItem('buscar').value.trim() ? 'Elegí el título que te gustó y tocá Ver similares para descubrir qué ver después.' : '') : 'No encontramos títulos con esos filtros. Probá otro nombre o elegí otra plataforma.';
    procesarPortadas();
  } catch (errorConsulta) {
    if (errorConsulta.name !== 'AbortError') { estado.textContent = errorConsulta.message; estado.classList.add('error'); }
  } finally {
    if (!signal.aborted) grilla.setAttribute('aria-busy', 'false');
  }
}

function mostrarFicha(filmacion) {
  const principal = elemento('div', 'ficha-principal');
  const portada = elemento('div', 'ficha-poster portada');
  portada.style.setProperty('--tono', colorPortada(filmacion.id));
  const respaldo = elemento('div', 'portada-respaldo');
  respaldo.append(elemento('span', 'marca-portada', 'PLANO / SELECCIÓN'), elemento('span', 'titulo-portada', filmacion.titulo), elemento('span', 'sin-portada', 'Carátula no disponible'));
  const poster = elemento('img', 'poster');
  poster.alt = `Carátula de ${filmacion.titulo}`;
  poster.hidden = true;
  portada.append(respaldo, poster);
  const texto = elemento('div', 'ficha-texto');
  const cabecera = elemento('div', 'ficha-cabecera');
  cabecera.append(elemento('p', 'sobre-titulo', nombresPlataformas[filmacion.plataforma]));
  const titulo = elemento('h2', 'ficha-titulo', filmacion.titulo);
  titulo.id = 'detalle-titulo';
  const duracion = filmacion.duracion !== null ? ` · ${filmacion.duracion} ${filmacion.unidad_duracion}` : '';
  cabecera.append(titulo, elemento('p', 'ficha-datos', `${filmacion.anio} · ${filmacion.tipo === 'Movie' ? 'Película' : 'Serie'}${duracion}`));
  const verSimilares = elemento('button', 'boton-principal boton-similares', 'Ver mis 5 recomendaciones');
  verSimilares.type = 'button';
  verSimilares.addEventListener('click', () => document.querySelector('#similares').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start'}));
  cabecera.append(verSimilares);
  const logo = elemento('img', 'ficha-logo');
  logo.alt = `Logo de ${filmacion.titulo}`;
  logo.hidden = true;
  cabecera.append(logo);
  texto.append(cabecera);
  const generos = elemento('div', 'ficha-generos');
  generos.append(...filmacion.generos.map(genero => elemento('span', '', genero)));
  const sinopsis = elemento('p', 'ficha-sinopsis', filmacion.descripcion || 'No hay una descripción disponible para este título.');
  const fuente = elemento('p', 'ficha-aviso', 'Descripción del catálogo original.');
  const score = filmacion.score === null ? 'Sin valoraciones' : `${filmacion.score.toFixed(2)} / 5 · ${filmacion.cantidad_valoraciones} valoraciones`;
  texto.append(generos, sinopsis, fuente, elemento('p', 'ficha-score', score), elemento('p', 'ficha-aviso', 'Promedio del conjunto académico. No representa una valoración de TMDB ni una garantía de calidad.'));
  const enlaceTmdb = elemento('a', 'ficha-enlace', 'Ver ficha en TMDB');
  enlaceTmdb.hidden = true;
  enlaceTmdb.target = '_blank';
  enlaceTmdb.rel = 'noopener noreferrer';
  texto.append(enlaceTmdb);
  principal.append(portada, texto);
  const seccion = elemento('section', 'ficha-recomendaciones');
  seccion.id = 'similares';
  seccion.append(elemento('h3', '', `Si te gustó ${filmacion.titulo}, probá estas historias`));
  const estadoRecomendaciones = elemento('p', 'ficha-aviso', 'Buscando cinco títulos parecidos…');
  const relacionadas = elemento('div', 'grilla grilla-recomendaciones');
  seccion.append(estadoRecomendaciones, relacionadas, elemento('p', 'ficha-aviso', 'Abrí una sugerencia para conocer su historia y seguir explorando. La similitud se calcula con descripciones y géneros; no garantiza que todas las recomendaciones te gusten.'));
  document.querySelector('#contenido-detalle').replaceChildren(principal, seccion);
  dialogo.scrollTop = 0;
  procesarPortadas();
  consultarRecomendaciones(filmacion.id).then(recomendaciones => {
    if (filmacionAbierta !== filmacion.id) return;
    relacionadas.replaceChildren(...recomendaciones.titulos.map(crearTarjeta));
    estadoRecomendaciones.textContent = 'Estas son tus cinco sugerencias. Elegí una para abrir su ficha.';
    procesarPortadas();
  }).catch(() => {
    if (filmacionAbierta !== filmacion.id) return;
    estadoRecomendaciones.textContent = 'No pudimos cargar las sugerencias. Podés volver a intentarlo.';
    const reintentar = elemento('button', 'boton-principal', 'Reintentar recomendaciones');
    reintentar.type = 'button';
    reintentar.addEventListener('click', () => abrirDetalle(filmacion.id, filmacion));
    relacionadas.replaceChildren(reintentar);
  });
  if (tmdbConfigurado) {
    consultarFichaTmdb(filmacion.id).then(ficha => {
      if (filmacionAbierta !== filmacion.id) return;
      cargarImagen(poster, ficha.poster, respaldo);
      cargarImagen(logo, ficha.logo);
      if (ficha.fondo) principal.style.backgroundImage = `url("${ficha.fondo}")`;
      if (ficha.sinopsis) { sinopsis.textContent = ficha.sinopsis; fuente.textContent = 'Sinopsis: TMDB.'; }
      if (ficha.url_tmdb) { enlaceTmdb.href = ficha.url_tmdb; enlaceTmdb.hidden = false; }
    }).catch(errorFicha => {
      if (errorFicha.name !== 'AbortError' && filmacionAbierta === filmacion.id) fuente.textContent = 'Descripción del catálogo. No pudimos obtener la información adicional.';
    });
  }
}

async function abrirDetalle(identificador, filmacionConocida) {
  consultaDetalle?.abort();
  consultaDetalle = new AbortController();
  filmacionAbierta = identificador;
  const contenido = document.querySelector('#contenido-detalle');
  const cargando = elemento('p', 'dialogo-estado', 'Preparando la ficha y sus recomendaciones…');
  cargando.id = 'detalle-titulo';
  contenido.replaceChildren(cargando);
  if (!dialogo.open) dialogo.showModal();
  try {
    const filmacion = filmacionConocida || await consultarApi(`/api/filmaciones/${identificador}`, consultaDetalle.signal);
    if (filmacionAbierta === identificador) mostrarFicha(filmacion);
  } catch (errorDetalle) {
    if (errorDetalle.name !== 'AbortError') { cargando.textContent = errorDetalle.message; cargando.classList.add('error'); }
  }
}

formulario.addEventListener('submit', evento => { evento.preventDefault(); clearTimeout(temporizadorBusqueda); pagina = 1; cargarCatalogo(); });
document.querySelector('#buscar').addEventListener('input', () => { clearTimeout(temporizadorBusqueda); temporizadorBusqueda = setTimeout(() => { pagina = 1; cargarCatalogo(); }, 350); });
for (const filtro of ['plataforma', 'tipo']) document.querySelector(`#${filtro}`).addEventListener('change', () => { clearTimeout(temporizadorBusqueda); pagina = 1; cargarCatalogo(); });
document.querySelector('#anterior').addEventListener('click', () => { pagina--; cargarCatalogo(); });
document.querySelector('#siguiente').addEventListener('click', () => { pagina++; cargarCatalogo(); });
document.querySelector('#cerrar-detalle').addEventListener('click', () => dialogo.close());
dialogo.addEventListener('close', () => { consultaDetalle?.abort(); filmacionAbierta = null; });
cargarCatalogo();
