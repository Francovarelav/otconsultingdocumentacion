# Etapa 4 · Tablero en Power BI

Guía para la actividad de Power BI: el modelo dimensional, cómo cargarlo al servidor, cómo
trabajar Power BI desde una Mac, las medidas DAX, los dashboards, la historia y la publicación.

---

## 1. Qué pide la actividad y dónde queda cada cosa

| # | Paso de la actividad | Cómo lo resolvemos | Estado |
|---|---|---|---|
| 1 | Tablas de dimensiones y hechos en la BD del servidor | `src/modelo_estrella.py` genera la estrella y un `.sql` listo para el servidor | Modelo hecho · falta cargarlo |
| 2 | Conectar Power BI a la base | Power BI Desktop → Obtener datos → SQL Server / MySQL / PostgreSQL | Pendiente (requiere Windows) |
| 3 | Elementos que respondan las preguntas | Medidas DAX de la sección 5 + visuales de la sección 6 | Medidas escritas |
| 4 | Dashboards | 5 páginas (sección 6) | Pendiente |
| 5 | Historia | Navegador de páginas + marcadores (sección 7) | Pendiente |
| 6 | Publicar | Power BI Service con la cuenta del Tec, compartido en la organización | Pendiente |
| 7 | Conclusiones | Sección 8 | Borrador |
| 8 | Explorar Power Query | Pasos de la sección 4.3 | Pendiente |
| 9 | Entregar el link | El link de app.powerbi.com del reporte publicado | Pendiente |

---

## 2. El modelo estrella

```
                        dim_tiempo
                            │
        dim_puesto ──┐      │      ┌── dim_causa_baja
   dim_departamento ─┤      │      │
         dim_ciudad ─┼─ fact_plantilla_mensual · fact_movimiento
 dim_esquema_nomina ─┘      │      │
                            │      │
                     dim_colaborador
                            │
     ┌──────────────┬───────┼────────────────┬──────────────────┐
fact_asignacion  fact_evaluacion_habilidad  fact_equipo   fact_expediente
  │      │            │                        │                │
dim_proyecto     dim_habilidad              dim_marca     dim_documento
dim_cliente
                    fact_calidad_datos (independiente: completitud por tabla y columna)
```

Las dimensiones **no se ligan entre sí**: es estrella, no copo de nieve. Así Power BI no
encuentra dos caminos hacia el mismo catálogo. Puesto, departamento, ciudad y esquema son
llaves foráneas en los hechos y no en `dim_colaborador`.

### Hechos

| Tabla | Grano (una fila =) | Filas | Medidas principales | Responde |
|---|---|---|---|---|
| `fact_plantilla_mensual` | colaborador × cierre de mes (ene-2024 → corte) | 2,249 | `activo_inicio_mes`, `activo_cierre_mes`, `ingreso_mes`, `baja_mes`, `costo_mensual`, `en_banca` (solo al corte) | P1 rotación · P2 banca |
| `fact_movimiento` | un ingreso o una baja | 137 | `movimiento`, `baja_primer_anio`, `antiguedad_meses_al_movimiento`, `falta_fecha` | P1 por qué y cuándo se va la gente |
| `fact_asignacion` | una asignación | 31 | `pct_dedicacion`, `costo_personal_mes`, `vigente`, `sobreasignado`, `dias_para_fin_asignacion` | P2 utilización |
| `fact_evaluacion_habilidad` | colaborador × habilidad evaluada | 1,529 | `nivel_num`, `es_experto` | P3 talento |
| `fact_equipo` | un equipo de cómputo | 123 | `costo`, `pendiente_recuperar`, `vigente` | Costo / activos |
| `fact_expediente` | colaborador × documento | 1,498 | `cumplido`, `obligatorio` | Cumplimiento |
| `fact_calidad_datos` | tabla × columna | 31 | `completitud_aparente_pct`, `indice_completitud`, `centinelas` | Calidad de datos |

### Dimensiones

| Tabla | Llave | Filas | Atributos útiles |
|---|---|---|---|
| `dim_tiempo` | `id_fecha` (AAAAMMDD; `-1` = Sin fecha) | 9,498 | año, semestre, trimestre, mes, nombre_mes, anio_mes, día de semana, `es_corte` |
| `dim_colaborador` | `id_colaborador` | 108 | género, rango de edad, estatus, cohorte (desde 2024 / antes), rango de antigüedad, en_banca, expediente, banderas `falta_*`. **Sin nombre** |
| `dim_puesto` | `id_puesto` | 23 | puesto |
| `dim_departamento` | `id_departamento` | 7 | departamento, objetivo, faltantes de responsable y centro de costos |
| `dim_ciudad` | `id_ciudad` | 23 | ciudad, estado, país |
| `dim_esquema_nomina` | `id_esquema_nomina` | 10 | esquema |
| `dim_causa_baja` | `id_causa_baja` | 11 | causa, grupo (voluntaria / involuntaria) |
| `dim_cliente` | `id_cliente` | 9 | cliente, industria, estatus |
| `dim_proyecto` | `id_proyecto` | 13 | proyecto, cliente (desnormalizado), estatus, falta de PM |
| `dim_habilidad` | `cod_habilidad` | 71 | habilidad, tecnología (EBS, Cloud…), tipo HARD/SOFT |
| `dim_marca` | `id_marca` | 6 | marca |
| `dim_documento` | `documento` | 14 | nombre, obligatorio |

### Decisiones de diseño (para defenderlas en la presentación)

- **Miembro «Sin dato».** Cada dimensión trae una fila `SIN` (o `-1` en el tiempo). Si un hecho
  no tiene puesto, apunta a «Sin puesto capturado» en vez de quedar nulo. En Power BI ese hueco
  se ve como una barra con nombre, no como «(En blanco)». **No se inventa nada**: es la forma
  dimensional de la regla 3 (nulo + bandera).
- **Causa de baja.** Las 32 bajas apuntan a «No capturada». La dimensión ya tiene las 10 causas
  del catálogo: cuando RH las capture, el visual se llena sin tocar el modelo.
- **Bajas sin fecha (18).** No se pueden ubicar en un mes, así que no entran al snapshot. Quedan
  en `fact_movimiento` con fecha «Sin fecha» y se cuentan aparte, igual que en `v_rotacion_mensual`.
- **Banca solo al corte.** Las asignaciones no traen historia confiable (fechas de relleno), así
  que `en_banca` solo se llena en la fila del corte (`es_corte = 1`).
- **Sueldo vigente.** No hay historia de sueldos: `costo_mensual` es el sueldo integrado al corte.
- **Privacidad.** Sin nombres ni datos personales. `--con-nombres` existe solo para uso interno.
- **Cuadre.** El script se detiene si no cuadra con el pipeline: 73 activos, 43 en banca,
  32 bajas (18 sin fecha), 1,529 evaluaciones, 123 equipos y 9 por recuperar. Ya se probó
  cargando el `.sql` en MySQL/MariaDB: entran las 19 tablas y las 29 llaves foráneas, y la
  rotación mes a mes coincide con `v_rotacion_mensual`.

---

## 3. Generar el modelo

```bash
.venv/bin/python src/acondicionamiento_rh.py         # si cambió algo en los datos
.venv/bin/python src/modelo_estrella.py              # SQL Server / Azure SQL (por omisión)
.venv/bin/python src/modelo_estrella.py --dialecto mysql
.venv/bin/python src/modelo_estrella.py --dialecto postgres
```

Salidas, todas en `salida/`, que **no se versiona** porque son datos del socio formador:

- `estrella_<dialecto>.sql`: borra y recrea las 19 tablas con PK, FK e INSERT. Se puede volver a correr.
- `otc_rh_estrella.db`: la misma estrella en SQLite.
- `estrella_csv/*.csv`: una tabla por archivo (UTF-8 con BOM). Es el plan B.

---

## 4. El entorno: Power BI desde una Mac

### 4.1 El problema

**Power BI Desktop solo existe para Windows.** No hay versión para Mac ni está anunciada.
Desde Mac solo sirve **Power BI Service** en el navegador (app.powerbi.com), que alcanza para
ver, publicar, compartir y hacer reportes sencillos. **No sirve** para lo que pide la actividad:
conectarse a la base, usar Power Query completo, armar relaciones y escribir medidas.
Eso se hace en Desktop.

**No se puede simular ni cambiar de herramienta.** El entregable es un link de Power BI en la
cuenta del Tec, y la actividad es justo comparar Power BI con Python y Tableau. Looker Studio
(Google) o nuestro tablero en React no cuentan. Lo que sí podemos es hacer el trabajo pesado
antes, en la Mac: el modelo, las medidas y el guion. Así el rato en Windows es solo armar.

### 4.2 Opciones, de la más fácil a la más laboriosa

| Opción | Costo | Tiempo de preparación | Cuándo conviene |
|---|---|---|---|
| **A. Alguien del equipo con Windows** hace la parte de Desktop y publica | $0 | Nada | Si alguien de los 5 tiene laptop Windows. **Es la recomendada** |
| **B. Compu de laboratorio del Tec** | $0 | Nada | Si tiene Power BI Desktop instalado (pregúntenle al profe). Lleven el `.sql`/CSV en USB o en OneDrive |
| **C. Máquina virtual Windows 11 en tu Mac** | $0 con VMware Fusion o UTM · Parallels tiene prueba de 14 días | 1–2 h la primera vez | Si quieres hacerlo tú, sin depender de nadie |
| **D. Máquina virtual Windows en Azure** (Azure for Students) | Sale del crédito de estudiante | ~1 h | Si tu Mac no tiene espacio o quieres dejar base y VM juntas en la nube |

**Tu Mac:** Apple M4, 16 GB de RAM y **60 GB libres**. Windows 11 ARM ocupa ~25–35 GB reales,
así que **sí cabe, pero justo**. Libera unos 20 GB antes de instalarlo.

### Opción C paso a paso (máquina virtual en tu Mac)

1. Instala un virtualizador:
   - **Parallels Desktop**: el más fácil. Descarga e instala Windows 11 ARM solo, en un clic.
     Tiene prueba de 14 días, suficiente para la actividad.
   - **VMware Fusion**: gratis para uso personal. Pide el ISO de Windows 11 ARM de Microsoft.
   - **UTM**: gratis y de código abierto, pero el más manual.
2. Windows 11 funciona **sin activar** (solo sale una marca de agua). No hace falta comprar licencia.
3. Dale a la VM 4 núcleos, 8 GB de RAM y 64 GB de disco dinámico.
4. Dentro de Windows instala **Windows Update completo** antes que Power BI. La versión para
   ARM necesita una actualización acumulativa de 2025 o posterior.
5. Instala Power BI Desktop desde la Microsoft Store, o el instalador de microsoft.com/power-bi/desktop.
   Si falla en ARM, el instalador de 64 bits x64 corre emulado.
6. Comparte la carpeta del proyecto con la VM, o copia `salida/estrella_csv` y el `.sql`.

### Opción D (VM en Azure)

1. Activa **Azure for Students** con tu correo del Tec (da crédito sin tarjeta).
2. Crea una VM Windows 11 (tamaño B2s o B2ms). **Apágala cada vez que termines**, porque cobra por hora encendida.
3. Conéctate desde la Mac con la app **Windows App** (antes «Microsoft Remote Desktop») de la App Store.
4. Instala Power BI Desktop dentro de la VM.

### 4.3 La base de datos «del servidor»

La actividad dice «tu base de datos del servidor», así que la materia probablemente ya les dio
uno: SQL Server del Tec, Azure SQL, MySQL, etc. **Primero confirmen cuál es.** Según el servidor:

| Servidor | Cómo se carga | Cómo se conecta Power BI |
|---|---|---|
| SQL Server / Azure SQL | Correr `estrella_sqlserver.sql` en SSMS, Azure Data Studio o el editor de consultas del portal de Azure | Obtener datos → SQL Server → servidor y base → **Importar** |
| MySQL | `mysql -h <host> -u <usuario> -p <base> < salida/estrella_mysql.sql` | Obtener datos → MySQL (instala antes el conector MySQL/NET que pide) |
| PostgreSQL | `psql -h <host> -U <usuario> -d <base> -f salida/estrella_postgres.sql` | Obtener datos → PostgreSQL |
| **No hay servidor** | Crear una **Azure SQL Database gratis** (oferta free: hasta 10 bases por suscripción) | Igual que SQL Server. No necesita gateway porque está en la nube |

Ojo: la oferta gratis de Azure SQL **no es compatible con «Azure for Students Starter»**.
Con «Azure for Students» normal sí funciona. Revisa cuál tienes antes de crearla.

Al conectar, elige **Importar** y no DirectQuery. Con ~15 mil filas va instantáneo, y al publicar
no hace falta un gateway para que el reporte abra.

### 4.4 Power Query (lo que hay que mostrar)

Dentro de Power BI → **Transformar datos**. Pasos con sentido para nuestro modelo:

1. **Tipos**: verificar que `dim_tiempo[fecha]` sea Fecha y los `id_fecha` sean Número entero.
2. **Columna condicional** en `dim_colaborador`: «Generación» desde `anio_ingreso`.
3. **Reemplazar valores**: en `dim_causa_baja`, mostrar que «No capturada» es el miembro `SIN`.
4. **Combinar consultas** (equivale a un `LEFT JOIN`): `fact_asignacion` con `dim_proyecto`, para
   enseñar el equivalente de SQL (aunque en el modelo final se deja como relación).
5. **Agrupar por** (equivale a `GROUP BY`): bajas por `id_fecha` en `fact_movimiento`.
6. **Filtrar filas** (equivale a `WHERE`): `dim_tiempo` de 2024 en adelante para los visuales de rotación.
7. Abrir el **Editor avanzado** y enseñar el código M generado.
8. En la presentación, comparar con nuestro pandas de la Etapa 3: `merge` ↔ Combinar,
   `groupby` ↔ Agrupar por, `melt` ↔ **Anular dinamización de columnas**. Este último es
   exactamente el M12: la matriz de 71 columnas a formato largo.

---

## 5. Modelo en Power BI: relaciones y medidas DAX

### 5.1 Relaciones (Vista de modelo)

Todas de **una a varias**, dimensión → hecho, con filtro en **una sola dirección**.
Power BI detecta la mayoría por las llaves foráneas del SQL. Revisa estas:

- `fact_asignacion` tiene dos fechas: `id_fecha_inicio` queda **activa** y `id_fecha_fin`
  **inactiva** (se usa con `USERELATIONSHIP`).
- `fact_calidad_datos` no se relaciona con nada.
- **No** relaciones `dim_proyecto` con `dim_cliente`: el filtro por cliente entra por `fact_asignacion`.
- No marques `dim_tiempo` como tabla de fechas, porque la fila «Sin fecha» no tiene fecha. Las
  medidas de abajo no usan funciones de inteligencia de tiempo, así que no hace falta.

### 5.2 Medidas

La versión oficial y completa (42 medidas) está en `powerbi/medidas.dax`, lista para pegarse de un jalón en la Vista de consultas DAX. Abajo va el resumen.
Crea una tabla vacía `_Medidas` (Inicio → Especificar datos) y pega estas.
Los valores esperados al corte (2026-11-20) sirven para comprobar que quedó bien.

```dax
// ---------- Base ----------
Fecha de corte = CALCULATE ( MAX ( dim_tiempo[fecha] ), REMOVEFILTERS ( dim_tiempo ), dim_tiempo[es_corte] = 1 )

// ---------- P1 · Rotación y permanencia ----------
Activos al cierre = SUM ( fact_plantilla_mensual[activo_cierre_mes] )
Activos al corte = CALCULATE ( [Activos al cierre], dim_tiempo[es_corte] = 1 )                       // 73
Bajas del mes = SUM ( fact_plantilla_mensual[baja_mes] )
Ingresos del mes = SUM ( fact_plantilla_mensual[ingreso_mes] )
Plantilla promedio = DIVIDE ( SUM ( fact_plantilla_mensual[activo_inicio_mes] ) + [Activos al cierre], 2 )
Rotación mensual % = DIVIDE ( [Bajas del mes], [Plantilla promedio] )

Rotación 12 meses % =                                                                         // 18.4 %
VAR fin = MIN ( MAX ( dim_tiempo[fecha] ), [Fecha de corte] )
VAR ini = EOMONTH ( fin, -12 )
VAR periodo = FILTER ( ALL ( dim_tiempo ), dim_tiempo[fecha] > ini && dim_tiempo[fecha] <= fin )
VAR bajas = CALCULATE ( [Bajas del mes], periodo )
VAR promedio = CALCULATE ( AVERAGEX ( VALUES ( dim_tiempo[anio_mes] ), [Plantilla promedio] ), periodo )
RETURN DIVIDE ( bajas, promedio )

Bajas totales = CALCULATE ( COUNTROWS ( fact_movimiento ), fact_movimiento[tipo_movimiento] = "Baja" )      // 32
Bajas sin fecha = CALCULATE ( [Bajas totales], fact_movimiento[falta_fecha] = 1 )                           // 18
Bajas sin causa = CALCULATE ( [Bajas totales], dim_causa_baja[id_causa_baja] = "SIN" )                      // 32
Bajas en el primer año = CALCULATE ( [Bajas totales], fact_movimiento[baja_primer_anio] = 1 )

Ingresos desde 2024 = CALCULATE ( COUNTROWS ( dim_colaborador ), dim_colaborador[es_plantilla] = 1, dim_colaborador[cohorte] = "Desde 2024" )   // 55
Bajas desde 2024 = CALCULATE ( [Ingresos desde 2024], dim_colaborador[estatus] = "Baja" )                   // 25
% que ya salió (desde 2024) = DIVIDE ( [Bajas desde 2024], [Ingresos desde 2024] )                          // 45 %

// ---------- P2 · Utilización y costo ----------
En banca = CALCULATE ( SUM ( fact_plantilla_mensual[en_banca] ), dim_tiempo[es_corte] = 1 )                 // 43
% en banca = DIVIDE ( [En banca], [Activos al corte] )                                                      // 58.9 %
Costo nómina mes = CALCULATE ( SUM ( fact_plantilla_mensual[costo_mensual] ), dim_tiempo[es_corte] = 1 )
Costo banca mes =                                                                                           // $1,912,228
CALCULATE ( SUMX ( fact_plantilla_mensual, fact_plantilla_mensual[costo_mensual] * fact_plantilla_mensual[en_banca] ),
            dim_tiempo[es_corte] = 1 )
Activos con sueldo = CALCULATE ( COUNT ( fact_plantilla_mensual[costo_mensual] ), dim_tiempo[es_corte] = 1 )   // 68 de 73
Asignaciones vigentes = CALCULATE ( COUNTROWS ( fact_asignacion ), fact_asignacion[vigente] = 1 )
Colaboradores asignados = CALCULATE ( DISTINCTCOUNT ( fact_asignacion[id_colaborador] ), fact_asignacion[vigente] = 1 )   // 30
Costo personal asignado = CALCULATE ( SUM ( fact_asignacion[costo_personal_mes] ), fact_asignacion[vigente] = 1 )
Asignaciones que terminan = CALCULATE ( COUNTROWS ( fact_asignacion ),
                             USERELATIONSHIP ( fact_asignacion[id_fecha_fin], dim_tiempo[id_fecha] ) )

// ---------- P3 · Talento ----------
Expertos = CALCULATE ( DISTINCTCOUNT ( fact_evaluacion_habilidad[id_colaborador] ),
                       fact_evaluacion_habilidad[es_experto] = 1, fact_evaluacion_habilidad[colaborador_activo] = 1 )
Habilidades en riesgo = COUNTROWS ( FILTER ( VALUES ( dim_habilidad[cod_habilidad] ), [Expertos] <= 1 ) )      // 11
Activos con matriz = CALCULATE ( DISTINCTCOUNT ( fact_evaluacion_habilidad[id_colaborador] ),
                                 fact_evaluacion_habilidad[colaborador_activo] = 1 )                        // 47
% cobertura matriz = DIVIDE ( [Activos con matriz], [Activos al corte] )                                    // 64.4 %
Nivel promedio = AVERAGE ( fact_evaluacion_habilidad[nivel_num] )
Evaluaciones sin fecha = CALCULATE ( COUNTROWS ( fact_evaluacion_habilidad ), fact_evaluacion_habilidad[id_fecha_evaluacion] = -1 )   // 1,529

// ---------- Cumplimiento, activos y calidad ----------
Expedientes completos = CALCULATE ( COUNTROWS ( dim_colaborador ), dim_colaborador[expediente_completo] = 1,
                                    dim_colaborador[estatus] = "Activo", dim_colaborador[es_plantilla] = 1 )   // 1
% documento entregado = CALCULATE ( AVERAGE ( fact_expediente[cumplido] ), fact_expediente[colaborador_activo] = 1,
                                    fact_expediente[obligatorio] = 1 )
Equipos por recuperar = SUM ( fact_equipo[pendiente_recuperar] )                                                // 9
Valor no recuperado = CALCULATE ( SUM ( fact_equipo[costo] ), fact_equipo[pendiente_recuperar] = 1 )
Equipos sin costo = SUM ( fact_equipo[falta_costo] )                                                            // 70
Completitud aparente % = AVERAGE ( fact_calidad_datos[completitud_aparente_pct] ) / 100                       // 80.8 %
Completitud real % = AVERAGE ( fact_calidad_datos[indice_completitud] ) / 100                                // 54.3 %
```

Para dar formato: las de `%` como Porcentaje con 1 decimal y las de costo como Moneda.

---

## 6. Dashboards (páginas del reporte)

Regla del proyecto: **rayado o gris = dato que falta o se estimó**. En Power BI se usa gris claro
para el miembro «Sin dato». Cada página lleva una nota de «sobre cuántos registros confiables».

| Página | Pregunta | Visuales |
|---|---|---|
| **0 · Portada** | ¿Qué preguntamos? | Las 3 preguntas, 4 tarjetas grandes (45 % salió desde 2024 · 58.9 % en banca · 11 habilidades en riesgo · 1 de 73 expedientes completos) y el navegador de páginas |
| **1 · Rotación** | ¿Por qué se va la gente y cuánto cuesta? | Líneas: activos al cierre por `anio_mes` (2024 →) · Columnas: ingresos vs bajas por mes · Matriz de cohortes por `anio_ingreso` (ingresos, bajas, % salió) · Dona de causa de baja (100 % «No capturada»: ese es el hallazgo) · Tarjetas: rotación 12 m, bajas sin fecha |
| **2 · Utilización** | ¿Cuánta plantilla genera ingreso? | Medidor: % en banca · Barras: banca por puesto · Tarjeta: costo de banca al mes · Treemap: colaboradores asignados por cliente · Tabla: asignaciones por `vence_en` (30/60/90) · Barras: costo de nómina por esquema |
| **3 · Talento** | ¿Tenemos el talento para lo que viene? | Barras: expertos por habilidad (ordenadas, con las ≤ 1 resaltadas) · Matriz: tecnología × nivel promedio · Tarjetas: habilidades en riesgo, cobertura de la matriz, evaluaciones sin fecha · Segmentador por tecnología y HARD/SOFT |
| **4 · Calidad y captura** | ¿Por qué no se puede responder todo? | Barras agrupadas: completitud antes vs después por tabla · Barras: % entregado por documento · Tarjetas: equipos por recuperar y su valor, equipos sin costo, activos sin puesto · Lista de captura pendiente (causa de baja, horas, tarifas, certificaciones, fecha de evaluación) |

Segmentadores globales (sincronízalos en Vista → Sincronizar segmentaciones): estatus,
departamento, puesto y cohorte.

---

## 7. La historia

Power BI no tiene el «Story» de Tableau. Se arma así:

1. **Navegador de páginas** (Insertar → Botones → Navegador → Navegador de páginas) en cada página.
2. **Marcadores** (Ver → Marcadores) para los momentos de la historia, por ejemplo:
   - «Se va casi la mitad»: página 1 filtrada a cohorte «Desde 2024».
   - «Y no sabemos por qué»: la dona de causa resaltada.
   - «6 de cada 10 en banca»: página 2.
   - «Talento concentrado en una persona»: página 3 con riesgo ≤ 1.
   - «La causa raíz son los datos»: página 4.
3. Un **navegador de marcadores** en la portada para recorrerlos en orden: así se presenta.
4. Arco narrativo: **pregunta → lo que muestran los datos → lo que no se puede saber → qué
   capturar para saberlo**.

---

## 8. Publicar y entregar

1. Power BI Desktop → **Iniciar sesión** con la cuenta `@tec.mx`.
2. **Publicar** → «Mi área de trabajo» o un área de trabajo del equipo.
3. En app.powerbi.com: abre el reporte → **Compartir** con el profe y el equipo (personas de la
   organización), o **Copiar vínculo**. Ese link es el que se entrega.
4. Si piden un **Dashboard** del Service (no solo el reporte): en el reporte publicado, ancla
   visuales con el icono del alfiler → «Nuevo panel». También se puede entregar ese link.
5. **No usen «Publicar en la web»**: deja el reporte público en internet y los datos son del
   socio formador. Además, el Tec suele tenerlo desactivado.
6. Si compartir pide licencia Pro, revisen qué licencia les da el Tec. Si no alcanza, la salida es
   un área de trabajo del curso, o que cada quien lo vea en «Mi área de trabajo» del que publicó.

---

## 9. Conclusiones (borrador para la sección 7 de la actividad)

- **Rotación:** de 55 ingresos desde 2024 ya salieron 25 (45 %). La rotación medible a 12 meses
  es de 18.4 %, pero solo 14 de 32 bajas tienen fecha y **ninguna tiene causa**. El costo de la
  rotación no se puede calcular hasta que exista la tabla `baja`.
- **Utilización:** 43 de 73 activos (58.9 %) no tienen asignación vigente, con un costo de
  ~$1.9 M al mes. Ese costo se calcula solo sobre los que tienen sueldo capturado. Sin horas ni
  tarifas no se puede separar banca real de asignación no registrada.
- **Talento:** 11 habilidades dependen de una persona o de nadie, y 26 activos no tienen matriz.
  Ninguna evaluación tiene fecha, así que no se sabe si la matriz está vigente.
- **Comparación de herramientas:**
  - Power BI: modelado y relaciones visuales, DAX para medidas que respetan el filtro, Power Query
    como ETL sin código y publicación con permisos de la organización.
  - Python: control total y reproducible (nuestro pipeline M1–M14 y sus validaciones), pero sin
    interactividad para el usuario de negocio.
  - Tableau: más fluido para explorar y con «Story» nativo; Power BI se integra mejor con
    Microsoft 365, que es lo que usa el Tec.
