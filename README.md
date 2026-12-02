# ygo-edition-prices

Un archivo diario con el precio de mercado de cada edición de las cartas de Yu-Gi-Oh, para la app Cámara de Duelo. Un workflow de GitHub Actions descarga los precios de TCGCSV y el catálogo de YGOPRODeck, cruza cada edición con su producto y publica dos archivos JSON en GitHub Pages.

Este proyecto no está afiliado a Konami ni a TCGplayer.

## Qué se publica

- `https://larryaviles.github.io/ygo-edition-prices/v1/latest.json`: unos bytes, con la fecha de los precios publicados.
- `https://larryaviles.github.io/ygo-edition-prices/v1/prices.json`: los precios (unos 2.7 MB, 0.54 MB comprimido).

```json
{"schema": 1, "pricesAsOf": "2026-12-01T20:05:31Z"}
```

```json
{
  "schema": 1,
  "pricesAsOf": "2026-12-01T20:05:31Z",
  "editions": [
    ["RA01-EN008", "Super Rare", [["1st Edition", 203, 524809]]],
    ["PSV-EN004", "Common", [["Unlimited", null, 22107]]]
  ]
}
```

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

- Una descarga completa al día, como máximo.
- Se lee `last-updated.txt` primero. Si coincide con el `pricesAsOf` ya publicado, no se descarga nada más.
- Pausa de 150 ms entre peticiones y `User-Agent` propio (`ygo-edition-prices/1.0`).
- El workflow prepara Pages antes de descargar, para que un error de configuración no cause una segunda descarga el mismo día.

## Pruebas

Python 3.10 o posterior, solo biblioteca estándar:

```
python3 -m unittest discover -s tests
```

Para generar los archivos sin red, a partir de un volcado guardado: `python3 -m ygoprices --out site --from-dump <carpeta>`.

## Si una corrida falla

1. Abre la corrida en la pestaña Actions y lee el resumen y el registro del paso "Descargar, cruzar y generar los archivos". Si las comprobaciones previas a publicar fallan, no se publica nada y los archivos anteriores siguen en Pages.
2. Si fue un fallo pasajero de red, relánzala a mano con "Run workflow". Si el sello no cambió, termina sin descargar.
3. `--force` (casilla `force` al lanzar a mano) descarga aunque el sello no haya cambiado. Úsalo solo si hace falta.
4. El artefacto `unmatched` de cada corrida lista las ediciones sin cruzar.

## Regla de los 60 días de GitHub

Comprobado el 2026-12-02 en
<https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows>
y <https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows>:
"In a public repository, scheduled workflows are automatically disabled when no repository activity has occurred in 60 days."

Las páginas no dicen qué cuenta como actividad ni si llamar a
`PUT /repos/{owner}/{repo}/actions/workflows/{workflow_id}/enable` reinicia ese plazo. Por eso, en cada corrida programada el job `keepalive` usa dos mecanismos:

1. La llamada a esa API. Otros proyectos la usan con ese fin, pero **su efecto no está confirmado por la documentación de GitHub**.
2. Un latido: un commit con la hora actual en la rama `heartbeat`, reemplazado con push forzado en cada corrida. Es un push real, que sí es actividad del repositorio según la regla citada.

Ninguno de los dos se puede verificar hasta que pasen 60 días. La rama `heartbeat` existe solo para esto y siempre tiene un único commit; nunca se toca `main`. Pendiente: revisar alrededor del 2027-02-01 que el horario siga activo.

## Licencia de los datos

Los precios y el catálogo pertenecen a sus fuentes; consulta las condiciones de TCGCSV y YGOPRODeck antes de reutilizarlos.
