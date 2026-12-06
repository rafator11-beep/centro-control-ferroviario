# Criterios de puntualidad y niveles de alerta

> DOCUMENTO DE DEMOSTRACIÓN elaborado para la práctica. No es normativa oficial de Renfe ni de ADIF: sustitúyelo por documentación real si dispones de ella.

## Qué se considera un tren puntual
Un tren de Cercanías es puntual si llega con 3 minutos o menos de retraso. En el resto de servicios (alta velocidad, larga y media distancia, regionales) el umbral es de 5 minutos o menos. Este es el mismo criterio que publica la fuente de datos utilizada.

## Niveles de alerta del centro de control
Retraso leve: entre el umbral de puntualidad y 9 minutos. Solo se registra, no genera alerta.
Aviso: de 10 a 29 minutos de retraso en una circulación. Se muestra en el panel y se vigila su evolución.
Crítico: 30 minutos o más, o cinco o más circulaciones retrasadas con una causa común. Requiere revisión inmediata por la persona operadora.

## Qué no se debe concluir solo con el retraso
Un retraso aislado no implica una avería ni una cancelación. Los datos de posición y retraso son orientativos y pueden tener desfases de unos segundos a minutos.
