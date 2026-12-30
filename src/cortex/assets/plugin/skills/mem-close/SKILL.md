---
name: mem-close
description: Cierre de una sesión de trabajo. Escribe el episodio del día y propaga los hechos durables a la memoria cortex. Usar al terminar una sesión significativa o cuando el usuario dice "cerremos" o "guarda lo de hoy".
---

# mem-close

1. Crea `episodes/AAAA/AAAA-MM-DD--<tema-slug>.md` desde `_templates/episode.md`:
   - **Qué pasó**: relato corto y fechado de la sesión.
   - **Decisiones**: las tomadas; si una amerita nota propia, créala en `decisions/` y
     enlázala.
   - **Pendientes**: qué quedó abierto y quién lo destraba.
   - **Procedimiento** (solo si aplica): si la sesión siguió una secuencia de 3 pasos o más
     que podría repetirse, anótala bajo `## Procedimiento`, con un `### <qué se hizo>` por
     procedimiento y los pasos numerados. Escribe lo que se hizo de verdad, en orden y con las
     correcciones que pidió la persona. Sin secretos ni datos de esa vez (montos, nombres de
     clientes). Si no hubo procedimiento, no pongas la sección. De noche, cortex busca los que
     se repiten y propone convertirlos en skill.
   - **Relaciones**: `sobre [[entidad]]` por cada entidad tocada.
2. Por CADA hecho durable que surgió en la sesión (estado nuevo, gotcha, regla, acceso),
   aplica los pasos de `mem-save` sobre su nota canónica. El episodio NO reemplaza esa
   propagación.
3. El episodio es append-only: no edites episodios de días anteriores; si algo cambió, va
   como hecho nuevo en la entidad.
