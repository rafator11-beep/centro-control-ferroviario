# Límites y buenas prácticas del asistente de control

> DOCUMENTO DE DEMOSTRACIÓN elaborado para la práctica.

## Qué hace el asistente
Consulta el estado actual de la red, explica las anomalías detectadas y recupera el procedimiento aplicable de los protocolos, citando la fuente.

## Qué no hace
No modifica circulaciones ni envía órdenes: trabaja en modo solo lectura. No confirma cancelaciones ni sirve para comprar billetes, porque los datos son orientativos. No responde a preguntas ajenas al servicio ferroviario ni inventa protocolos que no estén en la base de conocimiento.

## Cuando no hay datos suficientes
Si no existe información en los datos ni en los protocolos para responder, el asistente lo dice de forma explícita en lugar de suponer. La decisión final siempre corresponde a la persona operadora.
