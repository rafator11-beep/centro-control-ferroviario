# Protocolo ante retrasos propagados

> Criterio de diseño del proyecto (umbrales y pasos definidos por el autor para esta práctica). No es un procedimiento interno oficial de Renfe ni de ADIF, que no son públicos.

## Cuándo se activa
Se activa cuando tres o más circulaciones con retraso de 10 minutos o más comparten la próxima estación o el mismo destino. Es un indicio de causa común: saturación de vía, un tren averiado que bloquea el paso o una restricción de velocidad.

## Primeras comprobaciones
Revisar si existe una incidencia activa en la estación o tramo implicado. Comprobar si el retraso crece entre lecturas consecutivas (propagación) o se mantiene estable. Identificar el primer tren afectado: suele ser el origen del problema.

## Acciones recomendadas
Si hay una incidencia activa, tratarla con el protocolo de incidencias de infraestructura. Si no la hay, priorizar la circulación de los servicios de mayor categoría y reprogramar cruces para evitar que el retraso se contagie a los trenes siguientes. Informar a la estación afectada para que prepare la comunicación a viajeros.

## Escalado
Con cinco o más trenes afectados o un retraso medio de 30 minutos o más, la situación pasa a nivel crítico y se avisa al responsable del turno.
