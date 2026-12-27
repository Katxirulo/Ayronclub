# Ayron Club

Dashboard con los partidos, resultados, goleadores y clasificaciones de todos los equipos del Ayron Club,
a partir de los datos públicos de la Real Federación Cántabra de Fútbol.

- `equipos.json`: los equipos del club con su competición y grupo de la federación.
- `scripts/actualizar.py`: descarga lo pendiente (pocas páginas por ejecución) y escribe `data/club.json`.
- `index.html`: la página (GitHub Pages).
- El workflow `Actualizar datos del club` lo lanza cron-job.org cada 15 minutos.
