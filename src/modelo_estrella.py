"""Modelo dimensional (estrella) de RH de OT Consulting para Power BI (Etapa 4).

Lee las tablas acondicionadas de `salida/otc_rh.db` y arma dimensiones y hechos:

    Dimensiones: dim_tiempo, dim_colaborador, dim_puesto, dim_departamento, dim_ciudad,
                 dim_esquema_nomina, dim_causa_baja, dim_cliente, dim_proyecto,
                 dim_habilidad, dim_marca, dim_documento
    Hechos:      fact_plantilla_mensual, fact_movimiento, fact_asignacion,
                 fact_evaluacion_habilidad, fact_equipo, fact_expediente, fact_calidad_datos

Salidas:
    salida/otc_rh_estrella.db              SQLite con la estrella (para revisar o para ODBC)
    salida/estrella_csv/*.csv              una tabla por archivo (UTF-8 con BOM, lo abre Excel/Power BI)
    salida/estrella_<dialecto>.sql         DDL + INSERT para cargar en el servidor de la materia

Uso:
    .venv/bin/python src/modelo_estrella.py                       # SQL para SQL Server (Azure SQL)
    .venv/bin/python src/modelo_estrella.py --dialecto mysql
    .venv/bin/python src/modelo_estrella.py --dialecto postgres
    .venv/bin/python src/modelo_estrella.py --con-nombres         # solo uso interno, nunca publicar

Reglas que respeta (CLAUDE.md):
    · Todo se une por ID; los catálogos de texto se resuelven contra su catálogo, nunca personas por nombre.
    · No se inventa nada: la llave faltante apunta al miembro «Sin dato» (SIN / -1) de su dimensión,
      que es explícito y se puede contar, en lugar de un nulo que Power BI esconde como «(En blanco)».
    · Las bajas sin fecha no se pueden ubicar en un mes: no entran al snapshot mensual, quedan en
      fact_movimiento con fecha «Sin fecha» y se reportan aparte.
    · Por omisión no sale el nombre del colaborador: el tablero no lo necesita y se va a compartir.
"""
from __future__ import annotations

import argparse
import math
import sqlite3
import sys
from datetime import date
from pathlib import Path

import warnings

import pandas as pd

warnings.filterwarnings('ignore', category=FutureWarning)   # concat con el miembro «Sin dato»

RAIZ = Path(__file__).resolve().parent.parent
SIN = 'SIN'          # miembro «Sin dato» de las dimensiones con llave de texto
SIN_FECHA = -1       # miembro «Sin fecha» de dim_tiempo
INICIO_SNAPSHOT = '2024-01-01'   # la problemática arranca con los ingresos desde 2024

MESES = ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio', 'Agosto',
         'Septiembre', 'Octubre', 'Noviembre', 'Diciembre']
DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']


# ---------------------------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------------------------
def id_fecha(valor) -> int:
    """'2026-11-20' → 20261120; nulo → -1 (Sin fecha)."""
    if valor is None or (isinstance(valor, float) and math.isnan(valor)) or pd.isna(valor):
        return SIN_FECHA
    f = pd.Timestamp(valor)
    return f.year * 10000 + f.month * 100 + f.day


def llave(serie: pd.Series) -> pd.Series:
    """FK de texto: nulo → miembro «Sin dato»."""
    return serie.where(serie.notna() & (serie.astype(str).str.strip() != ''), SIN)


def con_sin_dato(df: pd.DataFrame, pk: str, **valores) -> pd.DataFrame:
    """Antepone el miembro «Sin dato» a una dimensión."""
    fila = {c: None for c in df.columns}
    fila[pk] = SIN
    fila.update(valores)
    return pd.concat([pd.DataFrame([fila]), df], ignore_index=True)


def rango_antiguedad(meses) -> str | None:
    if pd.isna(meses):
        return None
    if meses < 12:
        return '1 · Menos de 1 año'
    if meses < 36:
        return '2 · 1 a 3 años'
    if meses < 60:
        return '3 · 3 a 5 años'
    return '4 · Más de 5 años'


def rango_edad(edad) -> str | None:
    if pd.isna(edad):
        return None
    for tope, etiqueta in [(25, '1 · Menos de 25'), (35, '2 · 25 a 34'), (45, '3 · 35 a 44'),
                           (55, '4 · 45 a 54')]:
        if edad < tope:
            return etiqueta
    return '5 · 55 o más'


def meses_entre(inicio: pd.Timestamp, fin: pd.Timestamp) -> float:
    return round((fin - inicio).days / 30.4375, 1)


# ---------------------------------------------------------------------------------------------
# Dimensiones
# ---------------------------------------------------------------------------------------------
def dim_tiempo(desde: date, hasta: date, corte: pd.Timestamp) -> pd.DataFrame:
    dias = pd.date_range(desde, hasta, freq='D')
    df = pd.DataFrame({'fecha': dias})
    df['id_fecha'] = df.fecha.dt.year * 10000 + df.fecha.dt.month * 100 + df.fecha.dt.day
    df['anio'] = df.fecha.dt.year
    df['semestre'] = (df.fecha.dt.month > 6).astype(int) + 1
    df['trimestre'] = df.fecha.dt.quarter
    df['mes'] = df.fecha.dt.month
    df['nombre_mes'] = df.mes.map(lambda m: MESES[m - 1])
    df['anio_mes'] = df.fecha.dt.strftime('%Y-%m')
    df['dia'] = df.fecha.dt.day
    df['dia_semana'] = df.fecha.dt.dayofweek + 1
    df['nombre_dia'] = df.fecha.dt.dayofweek.map(lambda d: DIAS[d])
    df['es_fin_de_semana'] = (df.fecha.dt.dayofweek >= 5).astype(int)
    df['es_fin_de_mes'] = df.fecha.dt.is_month_end.astype(int)
    df['es_corte'] = (df.fecha == corte).astype(int)
    df['fecha'] = df.fecha.dt.strftime('%Y-%m-%d')
    sin = {'id_fecha': SIN_FECHA, 'fecha': None, 'anio': None, 'semestre': None, 'trimestre': None,
           'mes': None, 'nombre_mes': 'Sin fecha', 'anio_mes': 'Sin fecha', 'dia': None,
           'dia_semana': None, 'nombre_dia': None, 'es_fin_de_semana': None, 'es_fin_de_mes': None,
           'es_corte': 0}
    df = pd.concat([pd.DataFrame([sin]), df], ignore_index=True)
    return df[['id_fecha', 'fecha', 'anio', 'semestre', 'trimestre', 'mes', 'nombre_mes', 'anio_mes',
               'dia', 'dia_semana', 'nombre_dia', 'es_fin_de_semana', 'es_fin_de_mes', 'es_corte']]


def construir(con: sqlite3.Connection, con_nombres: bool) -> dict[str, pd.DataFrame]:
    q = lambda sql: pd.read_sql_query(sql, con)
    corte = pd.Timestamp(q("SELECT valor FROM parametro WHERE clave='fecha_corte'").valor[0])

    col = q('SELECT * FROM colaborador_acondicionado')
    asi = q('SELECT * FROM asignacion_acondicionada')
    pro = q('SELECT * FROM proyecto_acondicionado')
    cli = q('SELECT * FROM cliente_acondicionado')
    act = q('SELECT * FROM activo_acondicionado')
    dep = q('SELECT * FROM departamento_acondicionado')
    hab = q('SELECT * FROM habilidad_acondicionada')
    mat = q('SELECT * FROM matriz_habilidad_long')
    exp = q('SELECT * FROM expediente_documento_long')
    cal = q('SELECT * FROM calidad_datos')
    cat = {t: q(f'SELECT * FROM cat_{t}') for t in
           ['puesto', 'ciudad', 'esquema_nomina', 'causa_baja', 'industria', 'marca', 'documento']}

    for c in ['fecha_incorporacion', 'fecha_baja']:
        col[c] = pd.to_datetime(col[c])

    # Catálogos de texto → ID (se resuelven contra el catálogo, no se adivinan)
    col['id_esquema_nomina'] = col.esquema_nomina.map(
        dict(zip(cat['esquema_nomina'].esquema_nomina, cat['esquema_nomina'].id_esquema_nomina)))
    act['id_marca'] = act.marca.map(dict(zip(cat['marca'].marca, cat['marca'].id_marca)))
    cli['id_industria'] = cli.industria.map(dict(zip(cat['industria'].industria, cat['industria'].id_industria)))

    t = {}

    # ---- dim_tiempo
    desde = min(col.fecha_incorporacion.min(), pd.Timestamp('2003-01-01')).replace(month=1, day=1)
    fechas = pd.concat([pd.to_datetime(x, errors='coerce') for x in
                        [asi.fecha_inicio, asi.fecha_fin, pro.fecha_inicio, pro.fecha_fin, act.fecha_inicio, act.fecha_fin]])
    hasta = pd.Timestamp(max(corte.year + 1, fechas.max().year), 12, 31)
    t['dim_tiempo'] = dim_tiempo(desde, hasta, corte)

    # ---- catálogos como dimensiones
    t['dim_puesto'] = con_sin_dato(cat['puesto'][['id_puesto', 'puesto']], 'id_puesto',
                                   puesto='Sin puesto capturado')
    d = dep[['id_departamento', 'departamento', 'objetivo', 'estatus', 'falta_responsable',
             'falta_centro_costos']].rename(columns={'estatus': 'estatus_departamento'})
    t['dim_departamento'] = con_sin_dato(d, 'id_departamento', departamento='Sin departamento capturado')
    t['dim_ciudad'] = con_sin_dato(cat['ciudad'][['id_ciudad', 'ciudad', 'estado', 'pais', 'precision_ciudad']],
                                   'id_ciudad', ciudad='Sin ciudad capturada')
    t['dim_esquema_nomina'] = con_sin_dato(cat['esquema_nomina'], 'id_esquema_nomina',
                                           esquema_nomina='Sin esquema capturado')
    t['dim_causa_baja'] = con_sin_dato(cat['causa_baja'].rename(columns={'grupo': 'grupo_causa'}),
                                       'id_causa_baja', causa_baja='No capturada', grupo_causa='No capturada')
    d = cli[['id_cliente', 'cliente', 'id_industria', 'industria', 'estatus_cliente', 'tiene_contacto', 'falta_rfc']]
    t['dim_cliente'] = con_sin_dato(d, 'id_cliente', cliente='Sin cliente', industria='Sin industria')
    d = pro.merge(cli[['id_cliente', 'cliente']], on='id_cliente', how='left')[
        ['id_proyecto', 'proyecto', 'id_cliente', 'cliente', 'estatus_proyecto', 'fecha_inicio', 'fecha_fin',
         'tiene_pm_cliente', 'falta_pm', 'falta_fecha_inicio', 'fin_vencido_en_curso']]
    d = d.rename(columns={'fecha_inicio': 'fecha_inicio_proyecto', 'fecha_fin': 'fecha_fin_proyecto'})
    t['dim_proyecto'] = con_sin_dato(d, 'id_proyecto', proyecto='Sin proyecto identificado', id_cliente=SIN)
    d = hab[['cod_habilidad', 'habilidad', 'descripcion', 'tecnologia', 'tipo', 'descripcion_repetida', 'estatus']]
    t['dim_habilidad'] = d.rename(columns={'tipo': 'tipo_habilidad', 'estatus': 'estatus_habilidad'})
    t['dim_marca'] = con_sin_dato(cat['marca'], 'id_marca', marca='Sin marca')
    t['dim_documento'] = cat['documento'].rename(columns={'nombre': 'nombre_documento'})

    # ---- dim_colaborador (tipo 1: estado al corte; los sueldos viven en los hechos)
    d = pd.DataFrame({
        'id_colaborador': col.id_colaborador,
        'genero': col.genero,
        'edad': col.edad,
        'rango_edad': col.edad.map(rango_edad),
        'estatus': col.estatus,
        'es_plantilla': col.es_plantilla,
        'tipo_contrato': col.tipo_contrato.replace('', None),
        'aseguradora': col.aseguradora,
        'tiene_sgmm': col.tiene_sgmm,
        'fecha_incorporacion': col.fecha_incorporacion.dt.strftime('%Y-%m-%d'),
        'fecha_baja': col.fecha_baja.dt.strftime('%Y-%m-%d'),
        'anio_ingreso': col.anio_ingreso,
        'cohorte': col.anio_ingreso.map(lambda a: None if pd.isna(a) else ('Desde 2024' if a >= 2024 else 'Antes de 2024')),
        'antiguedad_meses': col.antiguedad_meses,
        'rango_antiguedad': col.antiguedad_meses.map(rango_antiguedad),
        # Puesto, departamento, ciudad y esquema NO van aquí: viven como FK en los hechos para que
        # el modelo sea estrella pura y Power BI no encuentre dos caminos al mismo catálogo.
        'en_banca': col.en_banca,
        'dias_en_banca': col.dias_en_banca,
        'tiene_asignacion_vigente': col.tiene_asignacion_vigente,
        'sobreasignado': col.sobreasignado,
        'pct_expediente': col.pct_expediente,
        'expediente_completo': col.expediente_completo,
        'cumple_regla_5': col.cumple_regla_5,
        'falta_puesto': col.falta_puesto,
        'falta_departamento': col.falta_departamento,
        'falta_sueldo': col.falta_sueldo,
        'falta_fecha_baja': col.falta_fecha_baja,
        'inconsistencia_estatus_fecha': col.inconsistencia_estatus_fecha,
    })
    if con_nombres:
        d.insert(1, 'nombre', col.nombre)
    # «Sin dato» para los equipos sin dueño identificado
    t['dim_colaborador'] = con_sin_dato(d, 'id_colaborador', estatus='Sin dueño identificado')

    # -----------------------------------------------------------------------------------------
    # Hechos
    # -----------------------------------------------------------------------------------------
    plantilla = col[col.es_plantilla == 1].copy()
    claves_col = pd.DataFrame({
        'id_colaborador': plantilla.id_colaborador,
        'id_puesto': llave(plantilla.id_puesto), 'id_departamento': llave(plantilla.id_departamento),
        'id_ciudad': llave(plantilla.id_ciudad), 'id_esquema_nomina': llave(plantilla.id_esquema_nomina),
    })

    # ---- fact_plantilla_mensual: snapshot periódico, una fila por colaborador activo al cierre de mes
    # Las bajas sin fecha no se pueden ubicar: quedan fuera (igual que v_rotacion_mensual).
    base = plantilla[plantilla.fecha_incorporacion.notna() &
                     ~((plantilla.estatus == 'Baja') & plantilla.fecha_baja.isna())]
    cierres = list(pd.date_range(INICIO_SNAPSHOT, corte, freq='ME')) + [corte]
    filas = []
    for i, cierre in enumerate(cierres):
        inicio_mes = cierre.replace(day=1)
        es_corte = int(cierre == corte)
        if not es_corte and cierre.to_period('M') == corte.to_period('M'):
            continue
        for _, c in base.iterrows():
            activo_cierre = c.fecha_incorporacion <= cierre and (pd.isna(c.fecha_baja) or c.fecha_baja > cierre)
            baja_mes = pd.notna(c.fecha_baja) and inicio_mes <= c.fecha_baja <= cierre
            activo_inicio = c.fecha_incorporacion < inicio_mes and (pd.isna(c.fecha_baja) or c.fecha_baja >= inicio_mes)
            if not (activo_cierre or baja_mes or activo_inicio):
                continue
            filas.append({
                'id_colaborador': c.id_colaborador,
                'id_fecha': id_fecha(cierre),
                'activo_inicio_mes': int(activo_inicio),
                'activo_cierre_mes': int(activo_cierre),
                'ingreso_mes': int(inicio_mes <= c.fecha_incorporacion <= cierre),
                'baja_mes': int(baja_mes),
                'antiguedad_meses': meses_entre(c.fecha_incorporacion, min(cierre, c.fecha_baja) if pd.notna(c.fecha_baja) else cierre),
                # El sueldo es el vigente al corte: no hay historia de sueldos en la fuente
                'costo_mensual': c.costo_mensual if activo_cierre else None,
                'es_corte': es_corte,
                # La banca solo se puede medir al corte: las asignaciones no traen historia confiable
                'en_banca': c.en_banca if es_corte and activo_cierre else None,
            })
    f = pd.DataFrame(filas).merge(claves_col, on='id_colaborador', how='left')
    t['fact_plantilla_mensual'] = f[['id_colaborador', 'id_fecha', 'id_puesto', 'id_departamento', 'id_ciudad',
                                     'id_esquema_nomina', 'activo_inicio_mes', 'activo_cierre_mes', 'ingreso_mes',
                                     'baja_mes', 'antiguedad_meses', 'costo_mensual', 'es_corte', 'en_banca']]

    # ---- fact_movimiento: un ingreso por colaborador y una baja por cada baja
    ing = plantilla.assign(tipo_movimiento='Ingreso', fecha_mov=plantilla.fecha_incorporacion,
                           id_causa_baja=SIN, antiguedad_al_movimiento=None, baja_primer_anio=None)
    bj = plantilla[plantilla.estatus == 'Baja']
    bj = bj.assign(tipo_movimiento='Baja', fecha_mov=bj.fecha_baja,
                   id_causa_baja=SIN,  # la causa de baja no existe en la fuente (tabla M14 `baja` vacía)
                   antiguedad_al_movimiento=bj.antiguedad_meses.where(bj.fecha_baja.notna()),
                   baja_primer_anio=bj.baja_primer_anio)
    m = pd.concat([ing, bj], ignore_index=True)
    m = m.sort_values(['fecha_mov', 'id_colaborador', 'tipo_movimiento'], na_position='last').reset_index(drop=True)
    t['fact_movimiento'] = pd.DataFrame({
        'id_movimiento': range(1, len(m) + 1),
        'id_colaborador': m.id_colaborador.values,
        'id_fecha': m.fecha_mov.map(id_fecha).values,
        'tipo_movimiento': m.tipo_movimiento.values,
        'id_causa_baja': m.id_causa_baja.values,
        'id_puesto': llave(m.id_puesto).values,
        'id_departamento': llave(m.id_departamento).values,
        'id_esquema_nomina': llave(m.id_esquema_nomina).values,
        'movimiento': 1,
        'falta_fecha': m.fecha_mov.isna().astype(int).values,
        'antiguedad_meses_al_movimiento': m.antiguedad_al_movimiento.values,
        'baja_primer_anio': m.baja_primer_anio.values,
        'costo_mensual': m.costo_mensual.values,
    })

    # ---- fact_asignacion: una fila por asignación
    a = asi.merge(claves_col, on='id_colaborador', how='left')
    t['fact_asignacion'] = pd.DataFrame({
        'id_asignacion': a.id_asignacion,
        'id_colaborador': a.id_colaborador,
        'id_proyecto': llave(a.id_proyecto),
        'id_cliente': llave(a.id_cliente),
        'id_puesto': llave(a.id_puesto),
        'id_fecha_inicio': a.fecha_inicio.map(id_fecha),
        'id_fecha_fin': a.fecha_fin.map(id_fecha),
        'tipo_asignacion': a.tipo_asignacion,
        'estatus_asignacion': a.estatus_asignacion,
        'vigente': a.vigente,
        'es_indefinida': a.es_indefinida,
        'cerrada_por_baja': a.cerrada_por_baja,
        'pct_dedicacion': a.pct_dedicacion,
        'pct_dedicacion_estimado': a.pct_dedicacion_estimado,
        'sobreasignado': a.sobreasignado,
        'costo_personal_mes': a.costo_personal_mes,
        'dias_para_fin_asignacion': a.dias_para_fin_asignacion,
        'vence_en': a.vence_en,
        'falta_fecha_inicio': a.falta_fecha_inicio,
        'falta_proyecto': a.falta_proyecto,
    })

    # ---- fact_evaluacion_habilidad: una fila por colaborador × habilidad evaluada
    e = mat[mat.nivel_num.notna()].merge(claves_col, on='id_colaborador', how='left')
    e = e.merge(col[['id_colaborador', 'estatus', 'es_plantilla']], on='id_colaborador', how='left')
    t['fact_evaluacion_habilidad'] = pd.DataFrame({
        'id_colaborador': e.id_colaborador,
        'cod_habilidad': e.cod_habilidad,
        'id_puesto': llave(e.id_puesto),
        'id_fecha_evaluacion': e.fecha_evaluacion.map(id_fecha),   # hoy todas «Sin fecha»
        'nivel': e.nivel,
        'nivel_num': e.nivel_num.astype(int),
        'es_experto': (e.nivel_num >= 3).astype(int),
        'colaborador_activo': ((e.estatus == 'Activo') & (e.es_plantilla == 1)).astype(int),
    })

    # ---- fact_equipo: una fila por equipo
    q_ = act.merge(claves_col[['id_colaborador', 'id_puesto']], on='id_colaborador', how='left')
    t['fact_equipo'] = pd.DataFrame({
        'cod_activo': q_.cod_activo,
        'id_colaborador': llave(q_.id_colaborador),
        'id_marca': llave(q_.id_marca),
        'id_puesto': llave(q_.id_puesto),
        'id_fecha_inicio': q_.fecha_inicio.map(id_fecha),
        'tipo_equipo': q_.tipo,
        'estatus_equipo': q_.estatus,
        'equipo': 1,
        'costo': q_.costo,
        'falta_costo': q_.falta_costo,
        'vigente': q_.vigente,
        'sin_asignar': q_.sin_asignar,
        'dueno_no_identificado': q_.dueno_no_identificado,
        'liga_difusa': q_.liga_difusa,
        'pendiente_recuperar': q_.pendiente_recuperar,
    })

    # ---- fact_expediente: una fila por colaborador × documento
    x = exp.merge(col[['id_colaborador', 'estatus', 'es_plantilla']], on='id_colaborador', how='left')
    x = x.merge(cat['documento'][['documento', 'obligatorio']], on='documento', how='left')
    x = x.merge(claves_col[['id_colaborador', 'id_departamento']], on='id_colaborador', how='left')
    t['fact_expediente'] = pd.DataFrame({
        'id_colaborador': x.id_colaborador,
        'documento': x.documento,
        'id_departamento': llave(x.id_departamento),
        'cumplido': x.cumplido,                 # 1 entregado o no aplica · 0 falta · nulo sin dato
        'obligatorio': x.obligatorio,
        'colaborador_activo': ((x.estatus == 'Activo') & (x.es_plantilla == 1)).astype(int),
    })

    # ---- fact_calidad_datos: completitud antes y después por tabla y columna
    t['fact_calidad_datos'] = cal.copy()
    return t


# ---------------------------------------------------------------------------------------------
# Llaves, validaciones y exportación
# ---------------------------------------------------------------------------------------------
PK = {
    'dim_tiempo': ['id_fecha'], 'dim_colaborador': ['id_colaborador'], 'dim_puesto': ['id_puesto'],
    'dim_departamento': ['id_departamento'], 'dim_ciudad': ['id_ciudad'],
    'dim_esquema_nomina': ['id_esquema_nomina'], 'dim_causa_baja': ['id_causa_baja'],
    'dim_cliente': ['id_cliente'], 'dim_proyecto': ['id_proyecto'], 'dim_habilidad': ['cod_habilidad'],
    'dim_marca': ['id_marca'], 'dim_documento': ['documento'],
    'fact_plantilla_mensual': ['id_colaborador', 'id_fecha'], 'fact_movimiento': ['id_movimiento'],
    'fact_asignacion': ['id_asignacion'], 'fact_evaluacion_habilidad': ['id_colaborador', 'cod_habilidad'],
    'fact_equipo': ['cod_activo'], 'fact_expediente': ['id_colaborador', 'documento'],
    'fact_calidad_datos': ['tabla', 'columna'],
}
# (tabla, columna) → (dimensión, columna de la dimensión)
FK = {
    # Las dimensiones no se ligan entre sí (estrella, no copo de nieve). dim_proyecto trae el
    # nombre del cliente desnormalizado; el filtro por cliente llega por fact_asignacion.id_cliente.
    'fact_plantilla_mensual': {'id_colaborador': 'dim_colaborador', 'id_fecha': 'dim_tiempo',
                               'id_puesto': 'dim_puesto', 'id_departamento': 'dim_departamento',
                               'id_ciudad': 'dim_ciudad', 'id_esquema_nomina': 'dim_esquema_nomina'},
    'fact_movimiento': {'id_colaborador': 'dim_colaborador', 'id_fecha': 'dim_tiempo',
                        'id_causa_baja': 'dim_causa_baja', 'id_puesto': 'dim_puesto',
                        'id_departamento': 'dim_departamento', 'id_esquema_nomina': 'dim_esquema_nomina'},
    'fact_asignacion': {'id_colaborador': 'dim_colaborador', 'id_proyecto': 'dim_proyecto',
                        'id_cliente': 'dim_cliente', 'id_puesto': 'dim_puesto',
                        'id_fecha_inicio': ('dim_tiempo', 'id_fecha'), 'id_fecha_fin': ('dim_tiempo', 'id_fecha')},
    'fact_evaluacion_habilidad': {'id_colaborador': 'dim_colaborador', 'cod_habilidad': 'dim_habilidad',
                                  'id_puesto': 'dim_puesto',
                                  'id_fecha_evaluacion': ('dim_tiempo', 'id_fecha')},
    'fact_equipo': {'id_colaborador': 'dim_colaborador', 'id_marca': 'dim_marca', 'id_puesto': 'dim_puesto',
                    'id_fecha_inicio': ('dim_tiempo', 'id_fecha')},
    'fact_expediente': {'id_colaborador': 'dim_colaborador', 'documento': 'dim_documento',
                        'id_departamento': 'dim_departamento'},
}


def destino_fk(dim, col):
    return dim if isinstance(dim, tuple) else (dim, col)


def validar(t: dict[str, pd.DataFrame]) -> list[str]:
    errores = []
    for tabla, pk in PK.items():
        df = t[tabla]
        if df.duplicated(pk).any():
            errores.append(f'{tabla}: llave primaria {pk} repetida')
        if df[pk].isna().any().any():
            errores.append(f'{tabla}: llave primaria {pk} con nulos')
    for tabla, fks in FK.items():
        for c, dim in fks.items():
            d, dc = destino_fk(dim, c)
            valores = t[tabla][c].dropna()
            huerfanos = set(valores) - set(t[d][dc])
            if huerfanos:
                errores.append(f'{tabla}.{c} → {d}: {len(huerfanos)} llaves sin dimensión, p. ej. {sorted(huerfanos)[:3]}')

    # Cuadre contra las cifras del pipeline (CLAUDE.md, corte 2026-11-20)
    pm = t['fact_plantilla_mensual']
    corte = pm[pm.es_corte == 1]
    cuadre = {
        'activos al corte': (int(corte.activo_cierre_mes.sum()), 73),
        'en banca al corte': (int(corte.en_banca.sum()), 43),
        'bajas en fact_movimiento': (int((t['fact_movimiento'].tipo_movimiento == 'Baja').sum()), 32),
        'bajas sin fecha': (int(((t['fact_movimiento'].tipo_movimiento == 'Baja') &
                                 (t['fact_movimiento'].falta_fecha == 1)).sum()), 18),
        'evaluaciones de habilidad': (len(t['fact_evaluacion_habilidad']), 1529),
        'equipos': (len(t['fact_equipo']), 123),
        'equipos por recuperar': (int(t['fact_equipo'].pendiente_recuperar.sum()), 9),
    }
    for nombre, (obtenido, esperado) in cuadre.items():
        estado = 'ok' if obtenido == esperado else 'NO CUADRA'
        print(f'  {estado:9} {nombre}: {obtenido} (pipeline: {esperado})')
        if obtenido != esperado:
            errores.append(f'cuadre {nombre}: {obtenido} ≠ {esperado}')
    return errores


TIPOS = {
    'sqlserver': {'txt': 'NVARCHAR({n})', 'int': 'INT', 'num': 'DECIMAL(14,2)', 'date': 'DATE', 'q': '[{}]', 'str': "N'{}'"},
    'mysql':     {'txt': 'VARCHAR({n})', 'int': 'INT', 'num': 'DECIMAL(14,2)', 'date': 'DATE', 'q': '`{}`', 'str': "'{}'"},
    'postgres':  {'txt': 'VARCHAR({n})', 'int': 'INTEGER', 'num': 'NUMERIC(14,2)', 'date': 'DATE', 'q': '"{}"', 'str': "'{}'"},
}
COLUMNAS_FECHA = {'fecha', 'fecha_incorporacion', 'fecha_baja', 'fecha_inicio_proyecto', 'fecha_fin_proyecto'}


def tipo_columna(serie: pd.Series, nombre: str, dialecto: str) -> str:
    T = TIPOS[dialecto]
    if nombre in COLUMNAS_FECHA:
        return T['date']
    s = serie.dropna()
    if not s.empty and s.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)).all():
        s = pd.to_numeric(s)          # columnas object por el miembro «Sin dato» pero numéricas
    if s.empty:
        return T['txt'].format(n=50)
    if pd.api.types.is_bool_dtype(s) or pd.api.types.is_integer_dtype(s):
        return T['int']
    if pd.api.types.is_numeric_dtype(s):
        return T['int'] if (s == s.round()).all() and not nombre.startswith(('costo', 'pct', 'edad', 'antig', 'dias', 'dedic', 'indice', 'complet')) else T['num']
    largo = int(s.astype(str).str.len().max())
    return T['txt'].format(n=max(50, 2 ** math.ceil(math.log2(largo + 1))) if largo < 1000 else 4000)


def literal(v, dialecto: str) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)) or (not isinstance(v, str) and pd.isna(v)):
        return 'NULL'
    if isinstance(v, (bool,)):
        return str(int(v))
    if isinstance(v, (int,)) or (hasattr(v, 'dtype') and pd.api.types.is_integer_dtype(type(v))):
        return str(int(v))
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(round(v, 4))
    try:
        import numpy as np
        if isinstance(v, np.integer):
            return str(int(v))
        if isinstance(v, np.floating):
            return literal(float(v), dialecto)
    except ImportError:  # pragma: no cover
        pass
    return TIPOS[dialecto]['str'].format(str(v).replace("'", "''"))


def exportar_sql(t: dict[str, pd.DataFrame], dialecto: str, ruta: Path) -> None:
    Q = TIPOS[dialecto]['q'].format
    orden = [n for n in t if n.startswith('dim_')]
    orden.remove('dim_colaborador')
    orden.remove('dim_proyecto')
    orden = orden + ['dim_proyecto', 'dim_colaborador'] + [n for n in t if n.startswith('fact_')]
    lineas = [f'-- Modelo estrella de RH · OT Consulting · generado por src/modelo_estrella.py ({dialecto})',
              '-- Se puede volver a correr: borra y recrea las tablas.', '']
    if dialecto == 'mysql':
        lineas += ['SET NAMES utf8mb4;', 'SET FOREIGN_KEY_CHECKS = 0;', '']
    for n in reversed(orden):
        lineas.append(f'DROP TABLE IF EXISTS {Q(n)};')
    lineas.append('')
    for n in orden:
        df = t[n]
        cols = [f'    {Q(c)} {tipo_columna(df[c], c, dialecto)}' + (' NOT NULL' if c in PK[n] else '')
                for c in df.columns]
        cols.append(f'    PRIMARY KEY ({", ".join(Q(c) for c in PK[n])})')
        for c, dim in FK.get(n, {}).items():
            d, dc = destino_fk(dim, c)
            cols.append(f'    FOREIGN KEY ({Q(c)}) REFERENCES {Q(d)}({Q(dc)})')
        lineas.append(f'CREATE TABLE {Q(n)} (\n' + ',\n'.join(cols) + '\n);')
        lineas.append('')
    for n in orden:
        df = t[n]
        if df.empty:
            continue
        encabezado = f'INSERT INTO {Q(n)} ({", ".join(Q(c) for c in df.columns)}) VALUES'
        registros = df.astype(object).where(df.notna(), None).values.tolist()
        for i in range(0, len(registros), 500):       # SQL Server acepta hasta 1000 filas por VALUES
            bloque = registros[i:i + 500]
            valores = ',\n'.join('(' + ', '.join(literal(v, dialecto) for v in r) + ')' for r in bloque)
            lineas.append(f'{encabezado}\n{valores};')
        lineas.append('')
    if dialecto == 'mysql':
        lineas.append('SET FOREIGN_KEY_CHECKS = 1;')
    # Con BOM en SQL Server: SSMS y sqlcmd en Windows leen bien los acentos
    ruta.write_text('\n'.join(lineas), encoding='utf-8-sig' if dialecto == 'sqlserver' else 'utf-8')


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--origen', default=str(RAIZ / 'salida' / 'otc_rh.db'))
    ap.add_argument('--salida', default=str(RAIZ / 'salida'))
    ap.add_argument('--dialecto', choices=list(TIPOS), default='sqlserver')
    ap.add_argument('--con-nombres', action='store_true', help='incluye el nombre (solo uso interno)')
    args = ap.parse_args()

    origen, salida = Path(args.origen), Path(args.salida)
    if not origen.exists():
        print(f'No existe {origen}. Corre primero src/acondicionamiento_rh.py', file=sys.stderr)
        return 1
    with sqlite3.connect(origen) as con:
        t = construir(con, args.con_nombres)

    print('Cuadre contra el pipeline:')
    errores = validar(t)
    if errores:
        print('\nEl modelo NO pasa las validaciones:', *errores, sep='\n  · ', file=sys.stderr)
        return 1

    # Sin las fechas como texto vacío: SQLite y CSV con nulos reales
    db = salida / 'otc_rh_estrella.db'
    db.unlink(missing_ok=True)
    with sqlite3.connect(db) as con:
        for n, df in t.items():
            df.to_sql(n, con, index=False)
    csv = salida / 'estrella_csv'
    csv.mkdir(exist_ok=True)
    for n, df in t.items():
        df.to_csv(csv / f'{n}.csv', index=False, encoding='utf-8-sig')
    sql = salida / f'estrella_{args.dialecto}.sql'
    exportar_sql(t, args.dialecto, sql)

    print('\nTablas:')
    for n, df in t.items():
        print(f'  {n:28} {len(df):6} filas  {len(df.columns):3} columnas')
    print(f'\nSQLite: {db}\nCSV:    {csv}/\nSQL:    {sql}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
