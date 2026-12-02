# ygo-edition-prices

Un archivo diario con el precio de mercado de cada edición de las cartas de Yu-Gi-Oh, para la app Cámara de Duelo. Un workflow de GitHub Actions descarga los precios de TCGCSV y el catálogo de YGOPRODeck, cruza cada edición con su producto y publica dos archivos JSON en GitHub Pages.

> Note for TCGCSV's maintainer: this is a GitHub Actions job that copies the Yu-Gi-Oh prices into two static JSON files for a hobby phone app, which never contacts TCGCSV itself. It normally syncs at most once a day (a failed run is retried once, a few hours later), only after checking `last-updated.txt`, with a 150 ms pause between requests and its own User-Agent (`ygo-edition-prices/1.0 (+https://github.com/LarryAviles/ygo-edition-prices)`).

Este proyecto no está afiliado a Konami ni a TCGplayer.

## Qué se publica

- `https://larryaviles.github.io/ygo-edition-prices/v1/latest.json`: unos bytes, con la fecha de los precios publicados.
- `https://larryaviles.github.io/ygo-edition-prices/v1/prices.json`: los precios de unas 43,000 ediciones (unos 2.8 MB, 0.41 MB comprimido).

```json
{"schema": 1, "pricesAsOf": "2026-12-01T20:05:31Z"}
```

```json
{
  "schema": 1,
  "pricesAsOf": "2026-12-01T20:05:31Z",
  "editions": [
    ["MACR-EN036", "Secret Rare", [["1st Edition", 1902, 131153], ["Unlimited", 1361, 131153]]],
    ["MRD-EN098", "Common", [["Unlimited · Worldwide English", 129, 476711], ["Unlimited · 25th Anniversary Edition", 21, 486385]]],
    ["PSV-EN004", "Common", [["Unlimited · Worldwide English", null, 476234], ["Unlimited · 25th Anniversary Edition", 25, 486607]]],
    ["RA01-EN008", "Super Rare", [["1st Edition", 203, 524809]]]
  ]
}
```

Los precios y los `productId` del ejemplo son ilustrativos.

Reglas del formato:

- `pricesAsOf` es el contenido de `last-updated.txt` de TCGCSV, en UTC.
- Cada elemento de `editions` es `[código, rareza, precios]`. El código y la rareza van exactamente como los da YGOPRODeck en `set_code` y `set_rarity`. La pareja no se repite.
- Cada precio es `[etiqueta, centavos, productId]`. `centavos` es el precio de mercado en centavos de dólar, o `null` si el producto no tiene precio de mercado. La etiqueta nunca es nula.
- Una edición que no cruzó con ningún producto no aparece.
- `v1/` es el formato. Un cambio incompatible se publica en `v2/`, y `v1/` se sigue publicando mientras haya versiones de la app que lo lean.
- Quien lea el archivo debe ignorar los campos que no conoce y rechazar un `schema` distinto de 1.

## De dónde salen los datos

- Precios: [TCGCSV](https://tcgcsv.com), que republica los datos de TCGplayer. Gracias a su autor.
- Catálogo de cartas y ediciones: [YGOPRODeck](https://ygoprodeck.com). Gracias a su equipo.

## Cómo cuida a TCGCSV

- En funcionamiento normal, una descarga completa al día como máximo. No es así los días en que una corrida falla (cada corrida después de un fallo vuelve a descargar todo) ni al usar `force`.
- Se lee `last-updated.txt` primero. Si coincide con el `pricesAsOf` ya publicado, no se descarga nada más.
- Pausa de 150 ms entre peticiones y `User-Agent` propio (`ygo-edition-prices/1.0 (+https://github.com/LarryAviles/ygo-edition-prices)`).
- El workflow prepara Pages antes de descargar, para que, si Pages no está habilitado, la corrida falle sin haberle pedido nada a TCGCSV y no cause una segunda descarga el mismo día.

## Pruebas

Python 3.10 o posterior, solo biblioteca estándar:

```
python3 -m unittest discover -s tests
```

Para generar los archivos sin red, a partir de un volcado guardado: `python3 -m ygoprices --out site --from-dump <carpeta>`.

## Si una corrida falla

El trabajo corre todos los días a las 21:30 UTC y a las 01:30 UTC. La corrida de las 01:30 ya es el reintento automático: si la de las 21:30 publicó, termina tras leer el sello; si falló, vuelve a descargar todo.

1. Una corrida fallida no publica nada: los archivos anteriores siguen en Pages. Abre la corrida en la pestaña Actions y lee el registro del paso "Descargar, cruzar y generar los archivos" y el resumen. Si fallaron las comprobaciones previas a publicar, el resumen dice cuáles y el artefacto `unmatched` lista las ediciones sin cruzar.
2. Cada relanzamiento a mano después de una corrida fallida es una descarga completa de TCGCSV (1,323 peticiones): como no se publicó nada, el sello publicado sigue siendo el anterior y no corta la corrida. Más de 10,000 peticiones en 24 horas pueden terminar en un bloqueo permanente. Lee primero el registro y el resumen, y relanza solo cuando la causa esté resuelta.
3. Si solo falló el job `deploy`, usa "Re-run failed jobs" en esa misma corrida: reutiliza el artefacto que ya armó `build` y no le pide nada a TCGCSV. Nunca lances una corrida nueva para eso.
4. Después de un deploy, espera al menos 10 minutos antes de lanzar otra corrida: GitHub Pages guarda los archivos en caché 10 minutos y la comprobación del sello lee el `latest.json` publicado, así que antes de ese plazo vería el sello anterior y volvería a descargar todo.
5. `force` (casilla al lanzar a mano) descarga aunque el sello no haya cambiado: es otra descarga completa. Úsalo solo si hace falta.
6. El artefacto `unmatched` de cada corrida que llega a cruzar las ediciones lista las que no cruzaron.

## Regla de los 60 días de GitHub

Comprobado el 2026-12-02 en
<https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows>
y <https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows>:
"In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in 60 days."

Las páginas no dicen qué cuenta como actividad ni si llamar a
`PUT /repos/{owner}/{repo}/actions/workflows/{workflow_id}/enable` reinicia ese plazo. Por eso, en cada corrida, programada o manual, el job `keepalive` usa dos mecanismos:

1. La llamada a esa API. Otros proyectos la usan con ese fin, pero **su efecto no está confirmado por la documentación de GitHub**.
2. Un latido: un commit con la hora actual en la rama `heartbeat`, reemplazado con push forzado en cada corrida. Es un push real y se espera que cuente como actividad del repositorio, pero la regla citada no define qué es actividad, así que **tampoco está confirmado**.

Ninguno de los dos se puede verificar hasta que pasen 60 días. La rama `heartbeat` existe solo para esto y siempre tiene un único commit; nunca se toca `main`. Pendiente: revisar alrededor del 2027-02-01 que el horario siga activo.

## Licencia de los datos

Los precios y el catálogo pertenecen a sus fuentes; consulta las condiciones de TCGCSV y YGOPRODeck antes de reutilizarlos.
