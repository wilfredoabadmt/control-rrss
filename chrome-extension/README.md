# Extensión Chrome/Edge — GAMEA Control RRSS (Captura en 1 Clic)

Esta extensión permite capturar en 1 clic las reacciones con nombre propio (Me gusta, Me encanta, etc.) y comentarios visibles de una publicación abierta en Facebook o TikTok, enviándolos directamente al servidor (`POST /api/v1/monitoring/hub/auto-capture`).

## Instalación rápida (Modo Desarrollador)
1. Abre Chrome o Microsoft Edge y entra a `chrome://extensions` (o `edge://extensions`).
2. Activa **Modo de desarrollador** en la esquina superior derecha.
3. Pulsa **Cargar descomprimida** y selecciona la carpeta `chrome-extension/` de este repositorio.
4. Haz clic en el ícono de la extensión, verifica la URL (`https://rrss.elalto.gob.bo`) e inicia sesión con tu cuenta institucional.
5. Abre cualquier publicación en Facebook (con el diálogo *"Todas las reacciones"* abierto o deja que la extensión intente abrirlo) y su panel de comentarios visible; en TikTok abre el panel de comentarios del video. Pulsa **⚡ Capturar y Cruzar en Servidor** y el sistema guardará y cruzará todo automáticamente en PostgreSQL. En el popup se mostrará el listado de funcionarios que reaccionaron y comentaron, además de las reacciones que no coincidieron con el padrón para poder diagnosticarlas.
