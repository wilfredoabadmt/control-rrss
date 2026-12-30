# Extensión Chrome/Edge — GAMEA Control RRSS (Captura en 1 Clic)

Lee las reacciones con nombre propio (Me gusta, Me encanta, etc.) y los comentarios de una publicación abierta en Facebook, o los comentarios de un video de TikTok, y los envía al servidor (`POST /api/v1/monitoring/hub/auto-capture`), que los cruza con el padrón.

## Instalación rápida (Modo Desarrollador)
1. Abre Chrome o Microsoft Edge y entra a `chrome://extensions` (o `edge://extensions`).
2. Activa **Modo de desarrollador** en la esquina superior derecha.
3. Pulsa **Cargar descomprimida** y selecciona la carpeta `chrome-extension/` de este repositorio.
4. Haz clic en el ícono de la extensión, verifica la URL (`https://rrss.elalto.gob.bo`) e inicia sesión con tu cuenta institucional.
5. Inicia sesión en Facebook en ese mismo Chrome, abre **una sola publicación** (clic en su fecha) y pulsa **⚡ Capturar y Cruzar en Servidor**.

Al actualizar los archivos, pulsa el botón de recargar de la extensión en `chrome://extensions`.

## Qué hace
- Abre la lista de reacciones, la recorre completa y pasa por la pestaña de cada tipo para saber qué reacción puso cada persona.
- Cambia a "Todos los comentarios", despliega comentarios y respuestas, y descarta los de otras publicaciones que Facebook muestra debajo.
- Cada comentario lleva su identificador oficial: si el sistema ya lo tenía sin autor (así lo entrega la API de Meta), se completa el nombre en vez de duplicarlo.
- Compara lo leído con los totales que muestra Facebook y avisa si faltó algo.
- Muestra todos los nombres sin coincidencia y marca con «(sin enlace)» a quienes solo se pudo comparar por nombre.
- Las reacciones de un reel se leen en su publicación original; si Facebook devuelve al visor de reels, la extensión busca el video en el muro de la página, lee ahí la lista y luego los comentarios en el reel. Un reel muy antiguo puede quedar fuera de la búsqueda (2,5 minutos). Nunca pulsa "Me gusta".
- El cruce usa la cuenta registrada: enlace, nombre de cuenta o alias ya conocido; el nombre del funcionario queda como último recurso.
- En reels y videos pausa la reproducción y queda fija en el que está abierto; si Facebook cambia a otro, se detiene y no guarda nada ajeno.
- Sigue trabajando aunque se cierre la ventanita, pero la pestaña debe quedar visible.

## Límites
- Desde el muro o la página principal no captura: se mezclarían datos de varias publicaciones.
- TikTok no muestra quién dio "me gusta"; ahí solo se leen comentarios.
- Si Facebook cambia su diseño puede requerir ajustes; los avisos de la captura lo harán visible.

## Archivos
`content.js` lee la página · `background.js` dirige la captura y la envía · `popup.*` muestra el avance · `common.js` funciones compartidas.
