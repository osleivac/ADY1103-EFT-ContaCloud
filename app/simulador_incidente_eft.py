#!/usr/bin/env python3
"""
Simulador dedicado para la Evaluación Final Transversal (EFT) de ADY1103.

Genera, en un solo proceso, la telemetría del incidente de la EFT:

1. Métricas Prometheus en http://localhost:<puerto>/metrics.
2. Logs JSON en el archivo indicado con --log (por defecto sre_transactions.log), con un evento JSON
   por transacción. El CloudWatch Agent los envía al grupo de logs de CloudWatch.
3. Opcional (--cloudwatch): métricas personalizadas por minuto en el namespace SRELab/BusinessAPI.

Línea de tiempo del escenario:

    normal  ->  incidente (la intensidad sube durante rampa_s)  ->  recuperación (baja durante rampa_s)  ->  normal

Ejemplos:

    python3 simulador_incidente_eft.py --rubro 1
    python3 simulador_incidente_eft.py --rubro 1 --cloudwatch --region us-east-1
    python3 simulador_incidente_eft.py --rubro 1 --escenario escenario_eft.json --cloudwatch

Cuando el docente publique el post-mortem, ajusta los parámetros del incidente en escenario_eft.json.
"""

import argparse
import json
import os
import random
import time
import uuid
from datetime import datetime, timezone

from prometheus_client import Counter, Gauge, Histogram, start_http_server

NAMESPACE_CW = "SRELab/BusinessAPI"

# Rubros: mismos nombres que usa inyector_telemetria_finops.py (dimensión Rubro).
RUBROS = {"1": "Banco", "2": "Clinica", "3": "Fintech", "4": "Ecommerce", "5": "Contabilidad"}

ENDPOINTS = {
    "Banco": ["/api/login", "/api/transfer"],
    "Clinica": ["/api/auth", "/api/triage"],
    "Fintech": ["/api/trade", "/api/settle"],
    "Ecommerce": ["/api/checkout", "/api/invoice"],
    "Contabilidad": ["/api/ledger", "/api/audit"],
}

# Parámetros del escenario. Se pueden sobrescribir con --escenario (JSON) y con los flags.
ESCENARIO = {
    "rps": 20,                        # peticiones por segundo
    "normal_s": 180,                  # segundos en régimen normal antes del incidente
    "incidente_s": 480,               # segundos de incidente
    "recuperacion_s": 180,            # segundos de recuperación
    "rampa_s": 120,                   # segundos que tarda la intensidad en subir y en bajar
    "tasa_5xx_base": 0.005,           # respuestas 5xx en régimen normal (0,5 %, dentro de un SLO de disponibilidad de 99 %)
    "tasa_5xx_incidente": 0.35,       # respuestas 5xx en el peak del incidente
    "tasa_4xx": 0.05,                 # respuestas 4xx (rechazos de negocio), constantes
    "lenta_base": 0.05,              # fracción de peticiones lentas (2 a 5 s) en régimen normal
    "lenta_incidente": 0.50,          # fracción de peticiones lentas en el peak
    "exito_base": 0.85,               # fracción de intentos exitosos en régimen normal
    "exito_incidente": 0.40,          # fracción de intentos exitosos en el peak
    "fds_base": [150, 200],           # descriptores de archivo en régimen normal (rango)
    "fds_extra_incidente": 900,       # descriptores de archivo adicionales en el peak (fuga)
    "cpu_normal": [30, 85],           # CPU del proceso en régimen normal (rango, %)
    "cpu_incidente": [70, 98],        # CPU del proceso en el peak (rango, %)
    "dns_ms_normal": [1, 15],         # resolución DNS en régimen normal (rango, ms)
    "dns_ms_incidente": [150, 400],   # resolución DNS en el peak (rango, ms)
    "threads_extra_incidente": 60,    # hilos adicionales en el peak
    "lag_extra_incidente": 5000,      # mensajes de atraso adicionales en el peak
}

RANGOS = {"fds_base", "cpu_normal", "cpu_incidente", "dns_ms_normal", "dns_ms_incidente"}

# ==========================================
# MÉTRICAS PROMETHEUS
# ==========================================
HTTP_REQUESTS = Counter("http_requests_total", "Total de peticiones HTTP procesadas", ["rubro", "endpoint", "status_code"])
HTTP_LATENCY = Histogram("http_request_duration_seconds", "Latencia de peticiones HTTP", ["rubro", "endpoint"], buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0])
BIZ_TRANSACTIONS = Counter("business_transactions_total", "Métricas de impacto comercial", ["rubro", "status"])
CPU_USAGE = Gauge("process_cpu_usage_percent", "Uso de CPU del proceso", ["rubro"])
MEM_USAGE = Gauge("process_memory_usage_bytes", "Uso de memoria (bytes)", ["rubro"])
PROCESS_UPTIME = Gauge("process_uptime_seconds", "Tiempo de actividad del proceso", ["rubro"])
PROCESS_FDS = Gauge("process_fds_open", "Descriptores de archivo abiertos (sockets y archivos)", ["rubro"])
PROCESS_THREADS = Gauge("process_threads", "Cantidad de hilos activos", ["rubro"])
DISK_IO_READ = Counter("process_disk_read_bytes_total", "Bytes leídos del disco por el proceso", ["rubro", "device"])
DNS_TIME = Gauge("network_dns_resolution_ms", "Tiempo de resolución DNS", ["rubro"])
KAFKA_LAG = Gauge("kafka_consumer_group_lag", "Mensajes atrasados en auditoría", ["rubro"])


# ==========================================
# ESCENARIO
# ==========================================
def cargar_escenario(ruta_json):
    """Combina los valores por defecto con el JSON indicado. Ignora las claves que empiezan con '_'."""
    esc = dict(ESCENARIO)
    if ruta_json:
        with open(ruta_json, encoding="utf-8") as f:
            datos = json.load(f)
        for clave, valor in datos.items():
            if clave.startswith("_"):
                continue
            if clave not in ESCENARIO:
                raise SystemExit(f"Clave desconocida en {ruta_json}: '{clave}'")
            esc[clave] = valor
    for clave in RANGOS:
        valor = esc[clave]
        if not (isinstance(valor, list) and len(valor) == 2):
            raise SystemExit(f"'{clave}' debe ser una lista de dos números, por ejemplo [150, 200].")
    return esc


def intensidad(t, esc):
    """Intensidad del incidente entre 0 y 1 en el segundo t de la simulación."""
    rampa = max(esc["rampa_s"], 1)
    t_inc = t - esc["normal_s"]
    if t_inc < 0:
        return 0.0
    if t_inc < esc["incidente_s"]:
        return min(1.0, t_inc / rampa)
    t_rec = t_inc - esc["incidente_s"]
    if t_rec < esc["recuperacion_s"]:
        return max(0.0, 1.0 - t_rec / rampa)
    return 0.0


def fase_de(t, esc):
    if t < esc["normal_s"]:
        return "normal"
    if t < esc["normal_s"] + esc["incidente_s"]:
        return "incidente"
    if t < esc["normal_s"] + esc["incidente_s"] + esc["recuperacion_s"]:
        return "recuperación"
    return "normal (post-incidente)"


def uniforme(rango):
    return random.uniform(rango[0], rango[1])


# ==========================================
# LOGS JSON
# ==========================================
def ahora_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def datos_negocio(rubro):
    """Carga útil de negocio por rubro, dentro del campo business_data de cada evento."""
    if rubro == "Banco":
        return {"monto_clp": random.randint(5000, 1500000), "cta_destino": f"CTA-{random.randint(1000, 9999)}"}
    if rubro == "Clinica":
        return {"especialidad": random.choice(["Cardiologia", "Pediatria", "Medicina General"]), "medico_id": f"MED-{random.randint(10, 99)}"}
    if rubro == "Fintech":
        return {"ticker": random.choice(["BTC", "ETH", "AAPL", "TSLA"]), "operacion": random.choice(["BUY", "SELL"]), "cantidad": round(random.uniform(0.1, 5.0), 4)}
    if rubro == "Ecommerce":
        return {"total_carrito": random.randint(15000, 800000), "items_count": random.randint(1, 12)}
    return {"factura_id": f"DTE-{random.randint(10000, 99999)}", "monto_iva": random.randint(1000, 50000)}


# ==========================================
# ACUMULADO PARA CLOUDWATCH (por minuto)
# ==========================================
class Acumulado:
    def __init__(self):
        self.reset()

    def reset(self):
        self.requests = {}
        self.errores = {}
        self.latencia_ms = {}
        self.intentadas = 0
        self.exitosas = 0
        self.mermas = 0

    def registrar(self, endpoint, status, lat_ms, intentada, estado):
        self.requests[endpoint] = self.requests.get(endpoint, 0) + 1
        if status >= 500:
            self.errores[endpoint] = self.errores.get(endpoint, 0) + 1
        self.latencia_ms[endpoint] = self.latencia_ms.get(endpoint, 0.0) + lat_ms
        if intentada:
            self.intentadas += 1
        if estado == "exitosas":
            self.exitosas += 1
        elif estado == "mermas":
            self.mermas += 1


def publicar_cloudwatch(cw_client, rubro, acum):
    """Envía las métricas del último minuto. Si falla, informa y sigue la simulación."""
    datos = []
    dims_negocio = [{"Name": "Rubro", "Value": rubro}]
    for endpoint, n in acum.requests.items():
        dims = [{"Name": "Rubro", "Value": rubro}, {"Name": "Endpoint", "Value": endpoint}]
        e = acum.errores.get(endpoint, 0)
        datos += [
            {"MetricName": "ApiRequests", "Dimensions": dims, "Value": n, "Unit": "Count"},
            {"MetricName": "ApiErrors", "Dimensions": dims, "Value": e, "Unit": "Count"},
            {"MetricName": "ApiAvailability", "Dimensions": dims, "Value": round(100 * (1 - e / n), 2), "Unit": "Percent"},
            {"MetricName": "ApiLatency", "Dimensions": dims, "Value": round(acum.latencia_ms[endpoint] / n, 2), "Unit": "Milliseconds"},
        ]
    datos += [
        {"MetricName": "TransaccionesIntentadas", "Dimensions": dims_negocio, "Value": acum.intentadas, "Unit": "Count"},
        {"MetricName": "TransaccionesExitosas", "Dimensions": dims_negocio, "Value": acum.exitosas, "Unit": "Count"},
        {"MetricName": "Mermas", "Dimensions": dims_negocio, "Value": acum.mermas, "Unit": "Count"},
    ]
    try:
        cw_client.put_metric_data(Namespace=NAMESPACE_CW, MetricData=datos)
    except Exception as exc:  # noqa: BLE001 - la simulación no debe detenerse por un error de AWS
        print(f"[CloudWatch] No se pudo publicar: {exc}")


# ==========================================
# SIMULACIÓN
# ==========================================
def generar_peticion(rubro, f, esc, log, acum):
    """Genera una petición: actualiza Prometheus, escribe su log y la acumula para CloudWatch."""
    endpoint = random.choice(ENDPOINTS[rubro])
    trx_id = str(uuid.uuid4())
    client_id = f"USR-{random.randint(100000, 999999)}"

    # Estado HTTP: la tasa de 5xx sube con la intensidad del incidente.
    p5xx = esc["tasa_5xx_base"] + f * (esc["tasa_5xx_incidente"] - esc["tasa_5xx_base"])
    r = random.random()
    if r < p5xx:
        status, nivel, msg = random.choice([500, 502, 503]), "ERROR", "Error interno"
    elif r < p5xx + esc["tasa_4xx"]:
        status, nivel, msg = random.choice([400, 401, 403, 404]), "WARNING", "Rechazo de negocio"
    else:
        status, nivel, msg = random.choice([200, 201]), "INFO", "Transaccion exitosa"

    # Latencia en milisegundos: más peticiones lentas a medida que sube la intensidad.
    plenta = esc["lenta_base"] + f * (esc["lenta_incidente"] - esc["lenta_base"])
    r = random.random()
    if r < plenta:
        lat_ms = random.uniform(2000, 5000)
    elif r < plenta + 0.15:
        lat_ms = random.uniform(500, 1500)
    else:
        lat_ms = random.uniform(50, 300)

    HTTP_REQUESTS.labels(rubro=rubro, endpoint=endpoint, status_code=str(status)).inc()
    HTTP_LATENCY.labels(rubro=rubro, endpoint=endpoint).observe(lat_ms / 1000)

    # Negocio: una cuarta parte de las peticiones son intentos de transacción.
    intentada = random.random() < 0.25
    estado = None
    if intentada:
        BIZ_TRANSACTIONS.labels(rubro=rubro, status="intentadas").inc()
        pexito = esc["exito_base"] + f * (esc["exito_incidente"] - esc["exito_base"])
        estado = "exitosas" if random.random() < pexito else "mermas"
        BIZ_TRANSACTIONS.labels(rubro=rubro, status=estado).inc()

    registro = {
        "timestamp": ahora_iso(),
        "level": nivel,
        "message": msg,
        "trx_id": trx_id,
        "client_id": client_id,
        "rubro": rubro,
        "endpoint": endpoint,
        "status_code": status,
        "duration_ms": round(lat_ms, 2),
        "business_data": datos_negocio(rubro),
    }
    log.write(json.dumps(registro, ensure_ascii=False) + "\n")
    acum.registrar(endpoint, status, lat_ms, intentada, estado)
    return status


def actualizar_infraestructura(rubro, f, esc, t):
    """Actualiza las métricas de proceso e infraestructura. Varían con la intensidad del incidente."""
    PROCESS_UPTIME.labels(rubro=rubro).set(t)
    CPU_USAGE.labels(rubro=rubro).set(uniforme(esc["cpu_normal"]) * (1 - f) + uniforme(esc["cpu_incidente"]) * f)
    MEM_USAGE.labels(rubro=rubro).set(random.uniform(250, 1024) * 1024 * 1024)
    PROCESS_THREADS.labels(rubro=rubro).set(random.randint(15, 25) + round(f * esc["threads_extra_incidente"]))
    PROCESS_FDS.labels(rubro=rubro).set(random.randint(*esc["fds_base"]) + round(f * esc["fds_extra_incidente"]))
    DISK_IO_READ.labels(rubro=rubro, device="nvme0n1").inc(random.randint(1024, 1048576))
    DNS_TIME.labels(rubro=rubro).set(uniforme(esc["dns_ms_normal"]) * (1 - f) + uniforme(esc["dns_ms_incidente"]) * f)
    KAFKA_LAG.labels(rubro=rubro).set(max(0, random.randint(-50, 150) + round(f * esc["lag_extra_incidente"])))


# ==========================================
# MAIN
# ==========================================
def main():
    p = argparse.ArgumentParser(description="Simulador dedicado para la EFT de ADY1103.")
    p.add_argument("--rubro", choices=sorted(RUBROS), default="1", help="1=Banco 2=Clinica 3=Fintech 4=Ecommerce 5=Contabilidad")
    p.add_argument("--escenario", metavar="JSON", help="Archivo JSON con los parámetros del incidente (ver escenario_eft.json).")
    p.add_argument("--normal", type=int, help="Segundos en régimen normal (sobrescribe el escenario).")
    p.add_argument("--incidente", type=int, help="Segundos de incidente (sobrescribe el escenario).")
    p.add_argument("--recuperacion", type=int, help="Segundos de recuperación (sobrescribe el escenario).")
    p.add_argument("--rampa", type=int, help="Segundos que tarda la intensidad en subir y en bajar (sobrescribe el escenario).")
    p.add_argument("--rps", type=int, help="Peticiones por segundo (sobrescribe el escenario).")
    p.add_argument("--puerto", type=int, default=8000, help="Puerto del endpoint /metrics (por defecto 8000).")
    p.add_argument("--log", default="sre_transactions.log", help="Archivo de logs JSON (por defecto sre_transactions.log).")
    p.add_argument("--cloudwatch", action="store_true", help="Publica métricas por minuto en CloudWatch (SRELab/BusinessAPI).")
    p.add_argument("--region", help="Región de AWS para --cloudwatch.")
    p.add_argument("--semilla", type=int, help="Semilla aleatoria para repetir la misma simulación.")
    args = p.parse_args()

    esc = cargar_escenario(args.escenario)
    for flag, clave in [("normal", "normal_s"), ("incidente", "incidente_s"), ("recuperacion", "recuperacion_s"), ("rampa", "rampa_s"), ("rps", "rps")]:
        valor = getattr(args, flag)
        if valor is not None:
            esc[clave] = valor
    if args.semilla is not None:
        random.seed(args.semilla)

    rubro = RUBROS[args.rubro]

    cw_client = None
    region = None
    if args.cloudwatch:
        import boto3  # solo se importa si se usa CloudWatch
        session = boto3.Session()
        region = args.region or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or session.region_name or "us-east-1"
        cw_client = boto3.client("cloudwatch", region_name=region)

    # Solo escucha en localhost: Prometheus corre en la misma instancia y así
    # el puerto 8000 no queda expuesto a internet aunque el grupo de seguridad lo abra.
    start_http_server(args.puerto, addr="127.0.0.1")
    log = open(args.log, "a", encoding="utf-8")

    total_incidente = esc["normal_s"] + esc["incidente_s"] + esc["recuperacion_s"]
    print("=== Simulador dedicado EFT · ADY1103 ===")
    print(f"Rubro:        {rubro}")
    print(f"Métricas:     http://localhost:{args.puerto}/metrics")
    print(f"Logs JSON:    {os.path.abspath(args.log)}")
    print(f"CloudWatch:   {'SRELab/BusinessAPI en ' + region if cw_client else 'desactivado (usa --cloudwatch)'}")
    print(f"Escenario:    normal {esc['normal_s']} s · incidente {esc['incidente_s']} s · recuperación {esc['recuperacion_s']} s · total {total_incidente} s")
    print("Presiona Ctrl+C para detener.\n")

    acum = Acumulado()
    stats = {"total": 0, "5xx": 0}
    inicio = time.monotonic()
    proximo_minuto = inicio + 60
    proximo_reporte = inicio
    try:
        while True:
            t = time.monotonic() - inicio
            f = intensidad(t, esc)
            for _ in range(esc["rps"]):
                status = generar_peticion(rubro, f, esc, log, acum)
                stats["total"] += 1
                if status >= 500:
                    stats["5xx"] += 1
            actualizar_infraestructura(rubro, f, esc, t)
            log.flush()

            if time.monotonic() >= proximo_minuto:
                if cw_client:
                    publicar_cloudwatch(cw_client, rubro, acum)
                acum.reset()
                proximo_minuto += 60

            if time.monotonic() >= proximo_reporte:
                ratio = stats["5xx"] / stats["total"] if stats["total"] else 0
                print(f"[{t:6.0f} s] fase={fase_de(t, esc):<22} intensidad={f:.2f} peticiones={stats['total']} 5xx={ratio:.1%}")
                proximo_reporte += 10
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if cw_client and acum.requests:
            publicar_cloudwatch(cw_client, rubro, acum)
        log.close()
        ratio = stats["5xx"] / stats["total"] if stats["total"] else 0
        print(f"\nSimulación detenida. Peticiones: {stats['total']} · 5xx: {stats['5xx']} ({ratio:.1%})")


if __name__ == "__main__":
    main()
