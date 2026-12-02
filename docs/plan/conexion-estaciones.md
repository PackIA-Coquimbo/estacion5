# Conexión de las estaciones con E5

Este archivo resume la topología de la línea. La guía operativa vigente —red,
router, contrato v3, envío y consulta de datos— está en
[`docs/integracion/guia-api-e5.md`](../integracion/guia-api-e5.md). Los pasos
detallados para configurar el TP-Link y desplegar E5 están en
[`plan-conexiones.md`](plan-conexiones.md).

## Arquitectura

- E1, E2, E3, E4, E6 y E5 se conectan a la misma LAN del proyecto.
- Para integrarse con E5, cada estación envía sus lecturas directamente a la
  API en la Raspberry Pi. Los flujos propios entre estaciones (por ejemplo,
  imagen E1→E2) se mantienen aparte.
- La red usa el router `192.168.0.1`; la IP prevista para E5 es
  `192.168.0.10`, puerto `8000`.
- Se prefiere Ethernet. Un equipo sin puerto Ethernet puede usar el Wi-Fi de
  2,4 GHz `PackIA-Linea`; un switch se conecta a un puerto LAN del router.
- El puerto WAN/Internet no se usa para conectar estaciones. La demo funciona
  sin Internet y no debe configurarse reenvío del puerto 8000 hacia Internet.

## Comunicación

E1–E4 envían un JSON por mandarina a
`POST /api/v1/ingest/e1`, `/e2`, `/e3` o `/e4`. E1 asigna `id_fruta`; las
demás estaciones reutilizan ese identificador y el `id_lote`. E6 envía el
estado de la cinta a `POST /api/v1/ingest/e6`, al cambiar y como *heartbeat*
cada 10 segundos.

El contrato activo es v3: un `id_fruta` por lectura, sin `id_grupo` ni
`frutas[]`. Los campos obligatorios y ejemplos están en los archivos JSON de
[`docs/formato_datos/`](../formato_datos/README.md). Para recuperar la
trazabilidad E4 u otra estación puede consultar
`GET /api/v1/frutas/{id_fruta}`.

La API no tiene autenticación. Debe quedar accesible solo desde la LAN del
proyecto y protegida por el firewall. No enviar `X-API-Key`: la API no lo
valida. La imagen de E1 se sube aparte, después de registrar la mandarina; el
procedimiento está en la guía de integración.

**Maqueta de la topología:** [conexion-estaciones.html](conexion-estaciones.html).

> **Estado físico registrado:** el registro del 27 de noviembre de 2026 indica
> que la microSD de la Pi falló y que su instalación debía repetirse con una
> tarjeta nueva. Verifica la disponibilidad de `192.168.0.10` antes de conectar
> las estaciones; el historial está en
> [`docs/avance/registro-conexiones.md`](../avance/registro-conexiones.md).
