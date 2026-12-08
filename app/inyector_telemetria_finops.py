#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
inyector_telemetria_finops.py
ADY1103 · Evaluación Parcial 4 · FinOps

Genera telemetría histórica SIMULADA de costos (USD por hora) por rubro, ambiente,
servicio y región, y la publica en AWS CloudWatch como métrica personalizada.

Lógica heredada de la EP3: menú de selección de rubro, namespace fijo y dimensiones.
Las dimensiones de CloudWatch cumplen el papel de etiquetas (tags) para filtrar
dashboards y alarmas.

Los datos son simulados: no provienen de facturación real de AWS.
"""

import argparse
import csv
import math
import random
import statistics
import sys
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from zoneinfo import ZoneInfo

# ==========================================
# CONSTANTES
# ==========================================
# Los timestamps se publican en UTC, pero los patrones (horas pico, horario laboral,
# fin de semana y cierre mensual) se calculan en hora de Chile.
ZONA_NEGOCIO = ZoneInfo("America/Santiago")
NAMESPACE_DEFAULT = "FinOpsLab/Costos"
METRIC_NAME = "UnblendedCost"      # USD por hora (Unit "None")
AMBIENTES = ("Produccion", "Desarrollo")   # ASCII: las dimensiones no admiten tildes
DIAS_DEFAULT = 13
MAX_DIAS = 14                      # CloudWatch sólo acepta puntos de hasta 2 semanas atrás
BATCH = 150                        # puntos por llamada a put_metric_data


class Servicio(NamedTuple):
    nombre: str        # dimensión Service (producto)
    region: str        # dimensión Region
    usd_h_prod: float  # costo base USD/hora en Producción
    usd_h_dev: float   # costo base USD/hora en Desarrollo
    tipo: str          # computo | base | almacenamiento | red | seguridad | observabilidad
    apagable_dev: bool # si True, en Desarrollo baja fuera de horario laboral


S = Servicio

# ==========================================
# RUBROS (misma lógica de selección que la EP3)
# ==========================================
RUBROS = {
    "1": {
        "nombre": "Banco",
        "contexto": "Criticidad máxima; tolerancia casi nula a interrupciones.",
        "crecimiento_diario": 0.002,
        "ruido": 0.05,
        "horas_pico": {h: 1.3 for h in range(9, 18)},
        "factor_fin_semana": 0.85,
        "cierre_mensual": False,
        "servicios": [
            S("EC2", "sa-east-1", 0.85, 0.20, "computo", True),
            S("RDS", "sa-east-1", 1.10, 0.30, "base", False),
            S("S3", "sa-east-1", 0.18, 0.05, "almacenamiento", False),
            S("Lambda", "sa-east-1", 0.22, 0.03, "computo", True),
            S("APIGateway", "sa-east-1", 0.20, 0.03, "red", True),
            S("KMS", "sa-east-1", 0.05, 0.02, "seguridad", False),
            S("CloudWatch", "sa-east-1", 0.12, 0.04, "observabilidad", False),
        ],
        "anomalia": ("Desarrollo", "EC2", 4.0, 5),   # (ambiente, servicio, factor, horas)
    },
    "2": {
        "nombre": "Clinica",
        "contexto": "Operación continua 24/7 para agendamiento y fichas médicas.",
        "crecimiento_diario": 0.002,
        "ruido": 0.04,
        "horas_pico": {h: 1.15 for h in range(8, 19)},
        "factor_fin_semana": 0.95,
        "cierre_mensual": False,
        "servicios": [
            S("EC2", "sa-east-1", 0.60, 0.18, "computo", True),
            S("RDS", "sa-east-1", 0.95, 0.35, "base", False),
            S("S3", "sa-east-1", 0.25, 0.06, "almacenamiento", False),
            S("Lambda", "sa-east-1", 0.12, 0.02, "computo", True),
            S("APIGateway", "sa-east-1", 0.10, 0.02, "red", True),
            S("CloudWatch", "sa-east-1", 0.08, 0.03, "observabilidad", False),
        ],
        "anomalia": ("Produccion", "RDS", 3.0, 5),
    },
    "3": {
        "nombre": "Fintech",
        "contexto": "Alta concurrencia; picos en horario bursátil y de pagos.",
        "crecimiento_diario": 0.006,
        "ruido": 0.15,
        "horas_pico": {**{h: 1.9 for h in (9, 10, 11, 12)}, **{h: 1.9 for h in (17, 18, 19, 20, 21)}},
        "factor_fin_semana": 0.6,
        "cierre_mensual": False,
        "servicios": [
            S("ECS", "sa-east-1", 1.40, 0.35, "computo", True),
            S("DynamoDB", "sa-east-1", 0.75, 0.15, "base", False),
            S("ElastiCache", "sa-east-1", 0.60, 0.12, "base", False),
            S("SQS", "sa-east-1", 0.12, 0.01, "red", True),
            S("Lambda", "sa-east-1", 0.45, 0.04, "computo", True),
            S("APIGateway", "sa-east-1", 0.38, 0.03, "red", True),
            S("CloudWatch", "sa-east-1", 0.15, 0.04, "observabilidad", False),
        ],
        "anomalia": ("Produccion", "ECS", 3.0, 4),
    },
    "4": {
        "nombre": "Ecommerce",
        "contexto": "Catálogo y carrito siempre disponibles; picos de demanda.",
        "crecimiento_diario": 0.012,
        "ruido": 0.12,
        "horas_pico": {**{h: 1.6 for h in (19, 20, 21, 22, 23)}, 12: 1.3, 13: 1.3},
        "factor_fin_semana": 1.35,
        "cierre_mensual": False,
        "servicios": [
            S("EC2", "sa-east-1", 0.95, 0.25, "computo", True),
            S("RDS", "sa-east-1", 0.80, 0.25, "base", False),
            S("ElastiCache", "sa-east-1", 0.35, 0.06, "base", False),
            S("CloudFront", "us-east-1", 0.30, 0.02, "red", False),
            S("S3", "sa-east-1", 0.22, 0.05, "almacenamiento", False),
            S("Lambda", "sa-east-1", 0.10, 0.01, "computo", True),
            S("CloudWatch", "sa-east-1", 0.10, 0.03, "observabilidad", False),
        ],
        "anomalia": ("Desarrollo", "RDS", 3.0, 6),
    },
    "5": {
        "nombre": "Contabilidad",
        "contexto": "Cálculo intensivo y cierres contables masivos a fin de mes.",
        "crecimiento_diario": 0.003,
        "ruido": 0.07,
        "horas_pico": {h: 1.3 for h in range(9, 19)},
        "factor_fin_semana": 0.5,
        "cierre_mensual": True,
        "servicios": [
            S("EC2", "sa-east-1", 1.30, 0.30, "computo", True),
            S("RDS", "sa-east-1", 0.90, 0.30, "base", False),
            S("S3", "sa-east-1", 0.20, 0.05, "almacenamiento", False),
            S("Lambda", "sa-east-1", 0.25, 0.02, "computo", True),
            S("StepFunctions", "sa-east-1", 0.08, 0.01, "computo", True),
            S("CloudWatch", "sa-east-1", 0.10, 0.03, "observabilidad", False),
        ],
        "anomalia": ("Produccion", "EC2", 1.8, 8),
    },
}


# ==========================================
# MODELO DE COSTO
# ==========================================
def factor_horario(rubro, svc, ambiente, dt):
    """Multiplicador del costo base según hora local (Chile), día de semana, ambiente y cierre."""
    local = dt.astimezone(ZONA_NEGOCIO)
    f = rubro["horas_pico"].get(local.hour, 1.0)
    if local.weekday() >= 5:
        f *= rubro["factor_fin_semana"]
    if ambiente == "Desarrollo" and svc.apagable_dev:
        if not (local.weekday() < 5 and 8 <= local.hour < 19):
            f *= 0.35                       # fuera de horario laboral se apaga parte del gasto
    if rubro["cierre_mensual"] and svc.tipo == "computo" and (local.day >= 28 or local.day <= 3):
        f *= 2.8                            # cierre contable de fin de mes
    return f


def generar_registros(clave, empresa, dias, sin_anomalia):
    """Devuelve lista de (timestamp, rubro, ambiente, servicio, region, costo_usd)."""
    rubro = RUBROS[clave]
    # La semilla depende de la empresa: cada estudiante obtiene su propia telemetría.
    rng = random.Random(f"{empresa}|{rubro['nombre']}")

    fin = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    total_horas = dias * 24
    horas = [fin - timedelta(hours=total_horas - i) for i in range(total_horas)]

    amb_anom, srv_anom, factor_anom, horas_anom = rubro["anomalia"]
    # Se sortea siempre (aunque sea --sin-anomalia) para que el ruido sea idéntico con o sin anomalía.
    inicio_anom = rng.randint(48, total_horas - 48 - horas_anom)

    registros = []
    for i, dt in enumerate(horas):
        tendencia = (1 + rubro["crecimiento_diario"]) ** (i / 24)
        for svc in rubro["servicios"]:
            for amb in AMBIENTES:
                base = svc.usd_h_prod if amb == "Produccion" else svc.usd_h_dev
                ruido = max(0.2, rng.gauss(1.0, rubro["ruido"]))
                valor = base * tendencia * factor_horario(rubro, svc, amb, dt) * ruido
                en_anomalia = (
                    not sin_anomalia
                    and amb == amb_anom
                    and svc.nombre == srv_anom
                    and inicio_anom <= i < inicio_anom + horas_anom
                )
                if en_anomalia:
                    valor *= factor_anom
                registros.append((dt, rubro["nombre"], amb, svc.nombre, svc.region, round(valor, 4)))
    return registros


# ==========================================
# CLOUDWATCH
# ==========================================
def dimensiones(rubro_nombre, ambiente, servicio, region):
    return [
        {"Name": "Rubro", "Value": rubro_nombre},
        {"Name": "Environment", "Value": ambiente},
        {"Name": "Service", "Value": servicio},
        {"Name": "Region", "Value": region},
    ]


def ya_existe_telemetria(cw, namespace, rubro_nombre):
    resp = cw.list_metrics(
        Namespace=namespace,
        MetricName=METRIC_NAME,
        Dimensions=[{"Name": "Rubro", "Value": rubro_nombre}],
    )
    return bool(resp.get("Metrics"))


def publicar(cw, namespace, registros):
    enviados = 0
    for k in range(0, len(registros), BATCH):
        lote = registros[k:k + BATCH]
        datos = [
            {
                "MetricName": METRIC_NAME,
                "Dimensions": dimensiones(rubro_nombre, amb, srv, reg),
                "Timestamp": dt,
                "Value": valor,
                "Unit": "None",
            }
            for (dt, rubro_nombre, amb, srv, reg, valor) in lote
        ]
        cw.put_metric_data(Namespace=namespace, MetricData=datos)
        enviados += len(datos)
        print(f"\rPuntos enviados: {enviados:,}/{len(registros):,}", end="", flush=True)
    print()
    return enviados


def percentil(valores, p):
    """Percentil por rango más próximo (nearest-rank)."""
    orden = sorted(valores)
    k = max(0, math.ceil(p / 100 * len(orden)) - 1)
    return orden[k]


def resumen(cw, namespace, rubro_nombre, dias):
    """Lee lo que quedó en CloudWatch y muestra totales y estadísticas por hora."""
    series, vistas = [], set()
    paginador = cw.get_paginator("list_metrics")
    for pagina in paginador.paginate(
        Namespace=namespace,
        MetricName=METRIC_NAME,
        Dimensions=[{"Name": "Rubro", "Value": rubro_nombre}],
    ):
        for m in pagina["Metrics"]:
            d = {x["Name"]: x["Value"] for x in m["Dimensions"]}
            clave = tuple(sorted(d.items()))
            if clave not in vistas:          # una serie = un conjunto único de dimensiones
                vistas.add(clave)
                series.append(d)

    if not series:
        print("No se encontró telemetría de este rubro en CloudWatch (revisa --namespace y --region) o espera unos minutos.")
        return

    fin = datetime.now(timezone.utc)
    ini = fin - timedelta(days=dias + 1)
    filas = []
    for d in series:
        resp = cw.get_metric_statistics(
            Namespace=namespace,
            MetricName=METRIC_NAME,
            Dimensions=[{"Name": k, "Value": v} for k, v in d.items()],
            StartTime=ini,
            EndTime=fin,
            Period=3600,
            Statistics=["Sum"],
        )
        horas = [p["Sum"] for p in resp["Datapoints"]]
        if not horas:
            continue
        filas.append({
            "ambiente": d["Environment"],
            "servicio": d["Service"],
            "region": d["Region"],
            "total": sum(horas),
            "media": statistics.fmean(horas),
            "p95": percentil(horas, 95),
            "p99": percentil(horas, 99),
            "max": max(horas),
            "media_3s": statistics.fmean(horas) + 3 * statistics.pstdev(horas),
        })

    print(f"\nRESUMEN · rubro {rubro_nombre} · últimos {dias} días · USD")
    for amb in AMBIENTES:
        sub = [f for f in filas if f["ambiente"] == amb]
        if not sub:
            continue
        print(f"\n{amb}: gasto total {sum(f['total'] for f in sub):,.2f} USD")
        print(f"  {'Servicio':<14}{'Total':>12}{'Media/h':>10}{'P95/h':>10}{'P99/h':>10}{'Máx/h':>10}{'Media+3σ':>11}")
        for f in sorted(sub, key=lambda x: -x["total"]):
            print(f"  {f['servicio']:<14}{f['total']:>12,.2f}{f['media']:>10,.3f}{f['p95']:>10,.3f}"
                  f"{f['p99']:>10,.3f}{f['max']:>10,.3f}{f['media_3s']:>11,.3f}")

    print(f"\nGASTO TOTAL DEL RUBRO: {sum(f['total'] for f in filas):,.2f} USD")
    print("Nota: el umbral lo defines tú a partir de estas referencias y debes justificarlo.")


# ==========================================
# UTILIDADES
# ==========================================
def guardar_csv(registros, ruta):
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp_utc", "rubro", "ambiente", "servicio", "region", "costo_usd"])
        for dt, rubro_nombre, amb, srv, reg, valor in registros:
            w.writerow([dt.isoformat(), rubro_nombre, amb, srv, reg, valor])


def elegir_rubro():
    print("=== FinOps Lab · Telemetría histórica de costos ===")
    for k, r in RUBROS.items():
        print(f"[{k}] {r['nombre']:<13} {r['contexto']}")
    op = input("\nSelecciona el rubro (1-5): ").strip()
    if op not in RUBROS:
        sys.exit("Opción inválida.")
    return op


def parsear_args():
    p = argparse.ArgumentParser(description="Inyecta telemetría histórica de costos FinOps en CloudWatch (ADY1103 EP4).")
    p.add_argument("--rubro", choices=list(RUBROS), help="1=Banco 2=Clinica 3=Fintech 4=Ecommerce 5=Contabilidad")
    p.add_argument("--empresa", default="Empresa Ficticia",
                   help="Nombre de tu empresa de la EP1. Define la telemetría generada.")
    p.add_argument("--dias", type=int, default=DIAS_DEFAULT, help=f"Días de historia (5-{MAX_DIAS - 1}).")
    p.add_argument("--namespace", default=NAMESPACE_DEFAULT, help="Namespace de CloudWatch.")
    p.add_argument("--region", default=None,
                   help="Región de la API de CloudWatch. Por defecto, la de tu sesión AWS o us-east-1.")
    p.add_argument("--sin-anomalia", action="store_true", help="Genera la telemetría sin la anomalía.")
    p.add_argument("--forzar", action="store_true",
                   help="Inyecta aunque ya existan datos del rubro (DUPLICA los totales).")
    p.add_argument("--resumen", action="store_true",
                   help="Sólo lee CloudWatch y muestra totales y estadísticas. No escribe nada.")
    p.add_argument("--no-enviar", action="store_true", help="Genera los datos sin enviarlos a AWS.")
    p.add_argument("--csv", metavar="RUTA", help="Guarda los datos generados en un archivo CSV.")
    return p.parse_args()


# ==========================================
# MAIN
# ==========================================
def main():
    args = parsear_args()
    if not 5 <= args.dias <= MAX_DIAS - 1:
        sys.exit(f"--dias debe estar entre 5 y {MAX_DIAS - 1}.")

    clave = args.rubro or elegir_rubro()
    rubro = RUBROS[clave]
    region = args.region or boto3.Session().region_name or "us-east-1"

    if args.resumen:
        cw = boto3.client("cloudwatch", region_name=region)
        try:
            resumen(cw, args.namespace, rubro["nombre"], args.dias)
        except (ClientError, BotoCoreError) as e:
            sys.exit(f"Error de AWS: {e}")
        return

    print(f"\nRubro: {rubro['nombre']} · {rubro['contexto']}")
    registros = generar_registros(clave, args.empresa, args.dias, args.sin_anomalia)
    print(f"Telemetría generada: {len(registros):,} puntos "
          f"({args.dias} días · 1 punto/hora · {len(rubro['servicios']) * len(AMBIENTES)} series).")

    if args.csv:
        guardar_csv(registros, args.csv)
        print(f"CSV guardado en: {args.csv}")

    if args.no_enviar:
        print("No se envió nada a AWS (--no-enviar).")
        return

    cw = boto3.client("cloudwatch", region_name=region)
    try:
        if ya_existe_telemetria(cw, args.namespace, rubro["nombre"]) and not args.forzar:
            sys.exit(
                "Ya existe telemetría de este rubro en el namespace indicado.\n"
                "CloudWatch no permite borrar datos métricos: inyectar de nuevo duplicaría los totales.\n"
                "Opciones: usa otro --namespace (p. ej. FinOpsLab/Costos-v2) o revisa con --resumen."
            )
        publicar(cw, args.namespace, registros)
    except (ClientError, BotoCoreError) as e:
        sys.exit(f"Error de AWS: {e}\n"
                 "Verifica credenciales (aws sts get-caller-identity) y permisos de CloudWatch.")

    print(f"Listo. Namespace: {args.namespace} · Región: {region}")
    print("Verifica con: python3 inyector_telemetria_finops.py --rubro "
          f"{clave} --resumen --namespace {args.namespace} --region {region}")


if __name__ == "__main__":
    main()
