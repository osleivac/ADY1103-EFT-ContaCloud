# Evaluación Final Transversal ADY1103 - Monitoreo y Observabilidad
## ContaCloud SpA - Plataforma SaaS de contabilidad

**Alumno:** Oscar Leiva Cessap · **Profesor:** Ignacio Javier Verdejo Lagos · **Sede:** Maipú · **Fecha:** 08/12/2026

> Informe técnico ejecutivo. La configuración está en las carpetas `app/`, `infraestructura/`, `prometheus/` y `cloudwatch/`; las evidencias, en `evidencias/`.


## Entregables

| Entregable | Enlace |
|---|---|
| Informe técnico (PDF) | [Abrir](docs/%5B20261208%5D_Informe_EFT_ADY1103_Oscar_Leiva_Cessap.pdf) |
| Presentación (PDF) | [Abrir](docs/%5B20261208%5D_Presentacion_EFT_ADY1103_Oscar_Leiva_Cessap.pdf) |
| Video de la presentación | [Ver](https://github.com/osleivac/ADY1103-EFT-ContaCloud/raw/refs/heads/main/docs/%5B20261208%5D_Video_Presentacion_EFT_ADY1103_Oscar_Leiva_Cessap.mp4) |
https://github.com/user-attachments/assets/0f4f932d-ec14-4be8-b7eb-287f010396d6

## Evidencias dinámicas (dashboards reaccionando al incidente)

| Dashboard | Video |
|---|---|
| Infraestructura (Prometheus/Grafana) | [Ver](evidencias/dashboards_dinamicos/infra_EFT_ADY1103_ventana_20261205.mp4) |
https://github.com/user-attachments/assets/0e16331d-3e6a-4295-84b8-a5021521f193
| Negocio | [Ver](evidencias/dashboards_dinamicos/negocio_EFT_ADY1103_ventana_20261205.mp4) |
https://github.com/user-attachments/assets/313ced0e-cf34-4e79-8a8b-76753dad516f
| Costos y pérdidas | [Ver](evidencias/dashboards_dinamicos/costos_EFT_ADY1103_ventana_20261205.mp4) |
https://github.com/user-attachments/assets/aa34c6d7-069a-4788-bfff-188ba1571c31
| CloudWatch unificado | [Ver](evidencias/dashboards_dinamicos/cloudwatch_EFT_ADY1103_ventana_20261205.mp4) |
https://github.com/user-attachments/assets/9fc3a7a9-00ba-4b98-b0a0-a122e2539bd9

## Estructura del repositorio

| Carpeta | Contenido |
|---|---|
| `app/` | Simulador (`simulador_incidente_eft.py`), inyector FinOps, escenario y dependencias |
| `infraestructura/` | `docker-compose.yml` (Prometheus + Grafana) |
| `prometheus/` | `prometheus.yml` comentado y `consultas_promql.txt` |
| `cloudwatch/` | `amazon-cloudwatch-agent.json` comentado |
| `evidencias/` | Capturas, diagrama, GIF/video de dashboards y correo SNS |

# **Declaración de Uso de Inteligencia Artificial**

Se declara el uso de Inteligencia Artificial en la elaboración de este informe, conforme a lo solicitado en el encargo de la Evaluación Final Transversal (EFT).

- **Herramienta utilizada:** Gemini (Google).
- **Propósito:** apoyo en la estructura, la redacción y la revisión del informe, y en la elaboración de los archivos y la solución técnica.
- **Prompts utilizados:** están detallados, sección por sección, en la tabla "Prompts por sección" de la Declaración de Uso de Inteligencia Artificial: el documento **[20261208]_Informe_EFT_ADY1103_Oscar_Leiva_Cessap**, entregado por separado.

# **1. Introducción**

## 1.1 Contexto del modelo de negocio y rubro

**ContaCloud SpA** es una empresa del rubro **Contabilidad** que ofrece una plataforma SaaS de contabilidad cuyo servicio transaccional procesa las operaciones de sus clientes en la nube. Según el post-mortem de referencia, el ticket promedio por transacción de este rubro es de **USD 80** y la operación está sujeta a acuerdos de nivel de servicio (SLA) con penalidades económicas por incumplimiento.

Este informe da continuidad al caso de estudio desarrollado en las evaluaciones parciales (EP1 a EP4). Asumiendo el rol de Ingeniero de Observabilidad e Infraestructura, se diseña, implementa y justifica un plan de mejora integral frente a un incidente crítico de Nivel 1, organizado en tres dashboards (Infraestructura, Negocio, y Costos y Pérdidas) y apoyado en tres tipos de monitoreo: infraestructura, aplicación (logs y métricas de negocio) y costos.

## 1.2 Alcance y naturaleza de los datos

La solución se desplegó en un **AWS Learner Lab** (región us-east-1) sobre una instancia EC2. El incidente es **simulado**: lo reproduce el script de simulación provisto por el docente, que replica la forma del incidente (tiempos, tasas, fugas de recursos y latencias) pero no sus montos. Las pérdidas económicas se calculan con la tabla del post-mortem y no con las mermas que registra el simulador. La telemetría de costos (FinOpsLab/Costos) la inyecta el curso, por lo que sus valores son simulados y sus dimensiones (Rubro, Environment, Service, Region = sa-east-1) son las del inyector.

Las evidencias conservan procedencias diferentes: consultas históricas y capturas posteriores, fotogramas de incidentes anteriores y diagrama de diseño documental. No son una única toma ni una sola corrida. Los cuatro MP4 se entregan como archivos externos y sus glosas indican duración y límites. El despliegue histórico se automatizó con el script de despliegue del curso (no incluido en este repositorio); esta edición no lo ejecuta.

# **2. Planteamiento del problema**

## 2.1 El incidente según el post-mortem

Incidente de Nivel 1 en el servicio transaccional. Durante 8 minutos las respuestas con error 5xx llegaron al **35 %** del tráfico y la mitad de las peticiones superó los 2 segundos. **Los clientes detectaron el problema antes que el equipo técnico**, y el servicio se recuperó con un reinicio controlado de procesos.

| **Minuto** | **Evento (post-mortem §2)**                                                              |
|------------|------------------------------------------------------------------------------------------|
| **0 a 3**  | Operación normal. Respuestas 5xx cerca del 0,5 %.                                        |
| **3**      | La resolución DNS hacia el proveedor externo sube de 1–15 ms a 150–400 ms.               |
| **3 a 5**  | Reintentos sin límite: se acumulan descriptores de archivo e hilos y suben los 5xx.      |
| **5**      | Máximo del incidente: 35 % de respuestas 5xx y 50 % de peticiones lentas.                |
| **7**      | **Soporte recibe reclamos de clientes. No hay alarma ni dashboard que lo muestre.**      |
| **9**      | Se identifica la causa: reintentos sin límite contra un proveedor externo con DNS lento. |
| **11**     | Reinicio controlado de los procesos; la tasa de errores empieza a bajar.                 |
| **13**     | Régimen normal.                                                                          |

**Causa raíz.** Reintentos sin límite contra un proveedor externo con resolución DNS lenta. Los procesos acumularon descriptores de archivo e hilos hasta agotar sus recursos, y entonces las peticiones fallaron con 5xx o tardaron más de 2 segundos. Las señales de infraestructura del proceso (descriptores, hilos y DNS) cambiaron **antes** que las de negocio; esa es la ventana de detección temprana que se perdió por no contar con observabilidad.

## 2.2 Acuerdos e indicadores de nivel de servicio afectados

| **Acuerdo o indicador**                                  | **Objetivo**                                                          | **Comportamiento durante el incidente**                                                                                   |
|----------------------------------------------------------|-----------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| **Disponibilidad: referencia mensual del escenario EFT** | 99% mensual del post-mortem; no sustituye SLO 96 %/SLA 94% históricos | Se observan errores técnicos sintéticos; el ensayo no demuestra el cumplimiento ni incumplimiento mensual de un contrato. |
| **SLO de respuestas 5xx**                                | ≤ 1 % por minuto                                                      | Superado desde el minuto 3 hasta el 13; máximo cercano al 35 %.                                                           |
| **SLO de latencia p95**                                  | ≤ 1,2 s (EP1: 95 % de las peticiones ≤ 1,2 s)                         | Superado: peticiones de 2 a 5 s en el máximo.                                                                             |
| **SLA de latencia crítica**                              | ≤ 2,0 s (EP1: 90 % de las peticiones ≤ 2,0 s)                         | Superado durante el incidente.                                                                                            |

Criterio documental adoptado para este caso. Se conserva el SLO de latencia p95 ≤ 1,2 s de ContaCloud (EP1, p.11; continuidad EP3, p.8) y se distingue del valor genérico ≤ 1 s del post-mortem §4. Es una elección de modelado explícita, no una aprobación contractual del docente ni un cambio de la regla desplegada. Con ambos límites las evidencias muestran incumplimiento; incluso la línea base ya supera 1,2 s. Para disponibilidad se mantienen como antecedentes el SLO 96% y SLA 94% de EP1, reiterados en EP2/EP3. El 99% mensual del post-mortem se usa solo como referencia del escenario EFT y no reemplaza ni renegocia el contrato histórico. No se ha medido disponibilidad mensual en el laboratorio. Matriz de fuentes, definiciones y ventanas: anexos_documentales_20261205_215140/05_reconciliacion_SLO_SLA.md.

## 2.3 Impacto económico del incidente

Fórmula del post-mortem: pérdida total = transacciones no completadas × ticket promedio + penalidades SLA + horas de recuperación × 4 personas × USD 60/h. Fila del rubro Contabilidad:

| **Concepto**                  | **Cálculo**                                | **USD**    |
|-------------------------------|--------------------------------------------|------------|
| **Pérdida por transacciones** | 300 × 80                                   | 24.000     |
| **Penalidades SLA**           | dato del post-mortem                       | 4.000      |
| **Costo de recuperación**     | 3 h × 4 personas × 60                      | 720        |
| **Pérdida por incidente**     |                                            | **28.720** |
| **Pérdida anual esperada**    | 28.720 × 3 incidentes/año (post-mortem §6) | **86.160** |

# **3. Objetivos de la observabilidad**

La implementación técnica busca resolver la «ceguera» del incidente: el equipo se enteró por reclamos de clientes y tardó 4 minutos más en identificar la causa. Los objetivos son:

| **N.º** | **Objetivo**                                 | **Cómo se logra**                                                                             | **Evidencia**       |
|---------|----------------------------------------------|-----------------------------------------------------------------------------------------------|---------------------|
| **O1**  | Detectar antes que el cliente                | Alarma de CloudWatch sobre la métrica personalizada de errores, con notificación SNS          | Sección 4.4         |
| **O2**  | Ver la causa y no solo el síntoma            | Dashboard de infraestructura con descriptores, hilos, DNS y latencia p95 (Prometheus/Grafana) | Secciones 4.2 y 4.5 |
| **O3**  | Medir el impacto en el negocio               | Dashboard de negocio: conversión, mermas y 5xx contra el SLO                                  | Sección 4.5         |
| **O4**  | Trazabilidad extremo a extremo               | Log → filtro métrico → métrica → alarma → SNS                                                 | Sección 4.6         |
| **O5**  | Controlar el gasto y justificar la inversión | Tags, alarma de costo y proyección costo-beneficio frente a la pérdida del post-mortem        | Sección 4.7         |

Convención de rutas. Las rutas de evidencias son relativas a la carpeta 03.Implementacion/10_Evaluacion_Final_Transversal del proyecto; los anexos anexos_documentales_20261205_215140/ son relativos a la carpeta 04.Entrega que contiene este documento.

# **4. Desarrollo de la solución**

## 4.1 Arquitectura integral

La arquitectura es **híbrida**: Prometheus y Grafana (open source) explican *por qué* ocurre la falla desde las señales de infraestructura y aplicación, mientras que CloudWatch (logs, métricas personalizadas, alarma y SNS) garantiza que *alguien se entere* de forma gestionada y trazable. Una capa FinOps cierra el ciclo mostrando cuánto cuesta el servicio y cuánto se pierde.

<p align="center"><img src="evidencias/diagramas/figura01_arquitectura.png" width="800" alt="Figura 1"></p>

<sub>Fuente: elaboración propia (05/12/2026) a partir del script de despliegue del curso y prometheus.yml. Los bloques son componentes y servicios, no una topología de red; representa el flujo configurado, no su disponibilidad en un instante dado.</sub>


*Figura 1. Arquitectura de observabilidad de ContaCloud SpA*

| **Capa**                         | **Herramienta**                                            | **Justificación**                                                                           |
|----------------------------------|------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| **Infraestructura y aplicación** | Prometheus v2.45.0 + Grafana, en la EC2 con Docker Compose | PromQL sobre señales de proceso (descriptores, hilos, DNS, latencia); sin costo de licencia |
| **Logs y alarmas**               | CloudWatch Logs, filtro métrico, alarma estándar y SNS     | Notificación automática sin operar infraestructura adicional; trazabilidad nativa en AWS    |
| **Costos**                       | Métricas FinOpsLab/Costos, tags y alarma de costo          | Atribución del gasto por servicio y ambiente                                                |
| **Orquestación**                 | Script de despliegue del curso + variables de entorno (no incluidos)                             | Despliegue reproducible por etapas con captura automática de evidencias de texto            |

**Infraestructura.** Una instancia EC2 t3.small (Ubuntu 24.04, 20 GiB) en us-east-1 creada por la etapa instancia del script, con LabInstanceProfile y un grupo de seguridad que abre los puertos 22, 3000 y 9090 solo desde la IP del operador.

## 4.2 Métricas de infraestructura: exporters, Prometheus y PromQL

### 4.2.1 Configuración de Prometheus y orígenes de datos

Prometheus v2.45.0 se levanta con Docker Compose y el archivo prometheus.yml se valida con promtool check config antes de iniciar. Define dos targets: el propio prometheus y simulador_negocio, que corresponde al endpoint /metrics del simulador (puerto 8000) y actúa como *exporter* de las métricas de proceso y de negocio. La memoria y el disco de la instancia los publica el **CloudWatch Agent** en el namespace SRELab/EC2. La retención de datos se verifica por el flag storage.tsdb.retention.time. Grafana se configura con dos orígenes de datos: Prometheus-EFT (http://localhost:9090) y CloudWatch-EFT.

<p align="center"><img src="evidencias/capturas/figura02_image3.png" width="800" alt="Figura 2"></p>

<sub>Fuente: terminal, 05/12/2026. Copia comentada de prometheus.yml; idéntica al archivo de la EC2 salvo los comentarios agregados. No reemplaza la configuración en operación.</sub>


*Figura 2. prometheus.yml instrumentado y comentado*

<p align="center"><img src="evidencias/capturas/figura03_image4.png" width="800" alt="Figura 3"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:21:37 Chile (UTC-03). Prometheus /targets: prometheus y simulador_negocio UP. Estado actual; no se inició otra ventana.</sub>


*Figura 3. Prometheus → Status → Targets con ambos targets en UP*

<p align="center"><img src="evidencias/capturas/figura04_image5.png" width="800" alt="Figura 4"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:18:50 Chile (UTC-03). Prometheus: http_requests_total ejecutada y series visibles. Lectura actual; no es un nuevo ensayo.</sub>


*Figura 4. Ingesta de la métrica http_requests_total en Prometheus*

### 4.2.2 Consultas PromQL orientadas a fallas de infraestructura

Se construyeron seis consultas. Las consultas 01, 03 y 04 siguen la **causa raíz** (descriptores, hilos y DNS): son los indicadores adelantados que cambian antes de que los errores 5xx rompan el SLO.

| **N.º** | **Objetivo**                    | **Consulta PromQL**                                                                                                     |
|---------|---------------------------------|-------------------------------------------------------------------------------------------------------------------------|
| **01**  | Fuga de descriptores de archivo | max by (rubro) (max_over_time(process_fds_open\[5m\]))                                                                  |
| **02**  | Latencia p95 por endpoint       | histogram_quantile(0.95, sum by (le, endpoint) (rate(http_request_duration_seconds_bucket\[5m\])))                      |
| **03**  | Hilos activos                   | max by (rubro) (process_threads)                                                                                        |
| **04**  | Resolución DNS (causa raíz)     | max by (rubro) (network_dns_resolution_ms)                                                                              |
| **05**  | Tasa de errores 5xx             | sum by (rubro) (rate(http_requests_total{status_code=~"5.."}\[5m\])) / sum by (rubro) (rate(http_requests_total\[5m\])) |
| **06**  | CPU del proceso                 | avg by (rubro) (process_cpu_usage_percent)                                                                              |

<p align="center"><img src="evidencias/capturas/figura05_image6.png" width="800" alt="Figura 5"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:21:44 Chile (UTC-03). Consulta histórica de descriptores de archivo (max_over_time, ventana de 5 min). Intervalo consultado: 05/12/2026 18:25–18:55 UTC; incidente ya ejecutado a las 18:34:14 UTC. No es una nueva ejecución.</sub>


*Figura 5. Consulta PromQL 01: descriptores de archivo abiertos durante el incidente*

<p align="center"><img src="evidencias/capturas/figura06_image7.png" width="800" alt="Figura 6"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:22:51 Chile (UTC-03). Consulta histórica de latencia p95 por endpoint. Intervalo consultado: 05/12/2026 18:25–18:55 UTC; incidente ya ejecutado a las 18:34:14 UTC. No es una nueva ejecución.</sub>


*Figura 6. Consulta PromQL 02: latencia p95 por endpoint*

<p align="center"><img src="evidencias/capturas/figura07_image8.png" width="800" alt="Figura 7"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:22:58 Chile (UTC-03). Consulta histórica de hilos activos. Intervalo consultado: 05/12/2026 18:25–18:55 UTC; incidente ya ejecutado a las 18:34:14 UTC. No es una nueva ejecución.</sub>


*Figura 7. Consulta PromQL 03: hilos activos*

<p align="center"><img src="evidencias/capturas/figura08_image9.png" width="800" alt="Figura 8"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:23:04 Chile (UTC-03). Consulta histórica de resolución DNS. Intervalo consultado: 05/12/2026 18:25–18:55 UTC; incidente ya ejecutado a las 18:34:14 UTC. No es una nueva ejecución.</sub>


*Figura 8. Consulta PromQL 04: resolución DNS*

<p align="center"><img src="evidencias/capturas/figura09_image10.png" width="800" alt="Figura 9"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:23:11 Chile (UTC-03). Consulta histórica de fracción de respuestas 5xx. Intervalo consultado: 05/12/2026 18:25–18:55 UTC; incidente ya ejecutado a las 18:34:14 UTC. No es una nueva ejecución.</sub>


*Figura 9. Consulta PromQL 05: tasa de errores 5xx*

<p align="center"><img src="evidencias/capturas/figura10_image11.png" width="800" alt="Figura 10"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:23:18 Chile (UTC-03). Consulta histórica de CPU del proceso. Intervalo consultado: 05/12/2026 18:25–18:55 UTC; incidente ya ejecutado a las 18:34:14 UTC. No es una nueva ejecución.</sub>


*Figura 10. Consulta PromQL 06: CPU del proceso*

## 4.3 Instrumentación y logs

El simulador escribe un log en formato JSON (sre_transactions.log) con el nivel del evento, el endpoint y el código de estado, y expone métricas de negocio como business_transactions_total por estado (intentadas, exitosas y mermas). El **CloudWatch Agent** envía el log al grupo /sre-lab/transacciones. Sobre ese grupo, un **filtro métrico** (errores-5xx-eft) con patrón { \$.level = "ERROR" } incrementa en 1 la métrica personalizada EventosIncidente del namespace SRELab/Incidente por cada evento de error, de modo que el log se convierte en una métrica sobre la que se puede alarmar.

La siguiente tabla explica todas las claves de la configuración generada conservada en evidencias/base/agente.json, no la plantilla file_amazon-cloudwatch-agent.json. El file_path contiene la ruta concreta del log. La evidencia 02a_agente_status.txt registra running/configured el 05/12/2026 a las 13:55:04 UTC; no se consulta ni se afirma el estado actual del servicio. El JSON no admite comentarios internos; esta tabla y el anexo documental los sustituyen sin modificarlo. Detalle completo: anexos_documentales_20261205_215140/02_claves_agente.md.

| **Clave exacta de la configuración conservada**               | **Valor y función técnica**                                                                                                                                                |
|---------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **agent**                                                     | **objeto — Parámetros generales del agente.**                                                                                                                              |
| agent.metrics_collection_interval                             | 60 — Intervalo de recolección en segundos:60.                                                                                                                              |
| agent.run_as_user                                             | "root" — Usuario de ejecución declarado:root; no implica cambio de permisos en esta edición.                                                                               |
| metrics                                                       | objeto — Recolección de métricas del host; no de CPU del simulador.                                                                                                        |
| metrics.namespace                                             | "SRELab/EC2" — Namespace destino de memoria/disco:SRELab/EC2.                                                                                                              |
| metrics.append_dimensions                                     | objeto — Dimensiones que acompañan las métricas del agente.                                                                                                                |
| metrics.append_dimensions.InstanceId                          | "\${aws:InstanceId}" — Marcador dinámico\${aws:InstanceId}; el agente obtiene el identificador de EC2.                                                                     |
| metrics.metrics_collected                                     | objeto — Bloques de colectores habilitados.                                                                                                                                |
| metrics.metrics_collected.mem                                 | objeto — Colector de memoria del host.                                                                                                                                     |
| metrics.metrics_collected.mem.measurement                     | \["mem_used_percent"\] — Métrica mem_used_percent:porcentaje de memoria utilizada.                                                                                         |
| metrics.metrics_collected.mem.metrics_collection_interval     | 60 — Intervalo de recolección en segundos:60.                                                                                                                              |
| metrics.metrics_collected.disk                                | objeto — Colector de uso del sistema de archivos.                                                                                                                          |
| metrics.metrics_collected.disk.measurement                    | \["used_percent"\] — Métrica used_percent del colector disk,publicada como disk_used_percent.                                                                              |
| metrics.metrics_collected.disk.metrics_collection_interval    | 60 — Intervalo de recolección en segundos:60.                                                                                                                              |
| metrics.metrics_collected.disk.resources                      | \["/"\] — Solo sistema de archivos raíz /; la configuración no prueba que el panel tenga dato visible.                                                                     |
| logs                                                          | objeto — Envío de archivos de log.                                                                                                                                         |
| logs.logs_collected                                           | objeto — Fuentes de logs habilitadas.                                                                                                                                      |
| logs.logs_collected.files                                     | objeto — Colector de archivos.                                                                                                                                             |
| logs.logs_collected.files.collect_list                        | lista de objetos — Lista con una fuente de archivo configurada.                                                                                                            |
| logs.logs_collected.files.collect_list\[0\].file_path         | "/home/ubuntu/10_Evaluacion_Final_Transversal/sre_transactions.log" — Ruta concreta del log JSON que genera el simulador; no el literal de plantilla RUTA_ABSOLUTA_AL_LOG. |
| logs.logs_collected.files.collect_list\[0\].log_group_name    | "/sre-lab/transacciones" — Grupo de destino /sre-lab/transacciones.                                                                                                        |
| logs.logs_collected.files.collect_list\[0\].log_stream_name   | "{instance_id}" — El marcador{instance_id} crea el stream por instancia.                                                                                                   |
| logs.logs_collected.files.collect_list\[0\].retention_in_days | 7 — Retención declarada de logs:7días; no es la retención TSDB dePrometheus.                                                                                               |

Las capturas del grupo de logs recibiendo eventos y del filtro métrico aplicado se presentan en la sección 4.6 (trazabilidad, pasos 02 y 03).

## 4.4 Alarmas y notificaciones

| **Elemento**                                               | **Configuración**                                                                                                                                                    | **Justificación del umbral**                                                                                                                          |
|------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Alarma alarma-errores-incidente-eft**                    | Métrica SRELab/Incidente · EventosIncidente, estadístico Sum, período 60 s, 1 evaluación, **≥ 12 eventos/min**, datos faltantes notBreaching; acciones en ALARM y OK | 12 eventos/min equivale al 1 % de 1.200 peticiones/min, que es el SLO de 5xx. El período de 1 minuto permite detectar en el minuto 4–5 en lugar del 7 |
| **Regla de alerta de Grafana Errores 5xx sobre SLO (EFT)** | Tasa de 5xx de Prometheus sobre el 1 % del SLO, con período de espera antes del disparo                                                                              | Segunda detección independiente, basada en Prometheus                                                                                                 |
| **Tópico SNS Alertas-Criticas-SRE**                        | Suscripción por correo confirmada                                                                                                                                    | Notificación automática al soporte                                                                                                                    |

### 4.4.1 Resultado de la corrida del incidente

En la corrida del 05-12-2026 (inicio del simulador a las 14:37:09 UTC) se muestreó el estado cada 30 segundos. Los hitos medidos fueron los siguientes:

| **Hito**                                | **Hora UTC** | **Minuto** | **Valor observado**                                                       |
|-----------------------------------------|--------------|------------|---------------------------------------------------------------------------|
| **Primeras señales de infraestructura** | 14:40:15     | 3,1        | DNS sube de ~7 a 35 ms y descriptores de ~160 a 260, con 5xx aún en 0,5 % |
| **5xx supera el SLO de 1 %**            | 14:40:46     | 3,6        | 1,66 %                                                                    |
| **Alarma de CloudWatch en ALARM**       | **14:41:17** | **4,1**    | 5xx en 3,4 %                                                              |
| **Máximo de 5xx**                       | 14:46:59     | 9,8        | 36,0 %                                                                    |
| **Máximo de descriptores**              | 14:47:30     | 10,3       | 1.096                                                                     |
| **Recursos normalizados**               | 14:50:37     | 13,5       | 195 descriptores, 7 ms de DNS                                             |
| **Alarma de vuelta a OK**               | 14:51:39     | 14,5       |                                                                           |

La alarma se activó en el minuto 4,1, frente al minuto 7 en que el post-mortem registra el primer aviso por reclamos de clientes: una anticipación aproximada de 2,9 minutos, equivalente a cerca del 29 % de un incidente de unos 10 minutos. Las señales de infraestructura (DNS y descriptores) se movieron desde el minuto 3,1, antes de que los 5xx superaran el SLO. La hora exacta de la transición está entre dos muestras consecutivas; el historial de la alarma (describe-alarm-history) entrega el instante preciso. Nota de procedencia: los hitos de esta tabla se conservan para la corrida indicada de las 14:37 UTC. La Figura 14 corresponde a la ejecución complementaria iniciada 2026-12-05T23:38:04+00:00; muestra Firing en las horas de captura rotuladas, no un instante exacto de transición. No se mezclan ambas corridas ni se recalcula esta anticipación con datos distintos.

**Sensibilidad del umbral y falsas alarmas.** Los correos recibidos muestran 16 notificaciones ALARM de la alarma alarma-errores-incidente-eft. Tres corresponden a las corridas del incidente (14:37, 18:34 y 23:38 UTC), con 59 a 99 eventos en el minuto de disparo; las otras 13 se dispararon con solo 12 a 15 eventos por minuto, apenas sobre el umbral. El umbral de 12 eventos/min detecta el incidente temprano, pero es sensible al ruido del simulador y genera falsas alarmas.

**Mejora propuesta.** Configurar la alarma para que exija 2 de 3 períodos de 1 minuto sobre el umbral (datapoints to alarm = 2, evaluation periods = 3). Así se filtrarían los picos aislados de 12 a 15 eventos, aceptando cerca de un minuto más de demora en la notificación. Esta mejora es una propuesta y no se probó en el laboratorio.

<p align="center"><img src="evidencias/capturas/figura11_image12.png" width="800" alt="Figura 11"></p>



Figura 11. CloudWatch Alarms: disparo ALARM histórico verificable; estado OK al capturar

<p align="center"><img src="evidencias/alarmas_sns/alerta_correo.png" width="800" alt="Figura 0"></p>

<sub>Fuente: recorte de la exportación a PDF (Gmail, 08/12/2026) del correo de AWS Notifications (no-reply@sns.amazonaws.com), con el título del hilo y el mensaje. Transición OK → ALARM del 05/12/2026 18:38:08 UTC, recibido 15:38 Chile: 59 eventos en el minuto 18:37 (umbral ≥ 12). Corresponde a la ventana iniciada a las 18:34:14 UTC, la misma de los videos.</sub>


*Figura 12. Correo de notificación SNS en estado ALARM*

<p align="center"><img src="evidencias/alarmas_sns/alerta_correo_ok.png" width="800" alt="Figura 0"></p>

<sub>Fuente: recorte de la exportación a PDF (Gmail, 08/12/2026) del correo de AWS Notifications, con el título del hilo, el remitente y el cuerpo del mensaje (en el PDF quedan en páginas contiguas). Transición ALARM → OK del 05/12/2026 18:49:08 UTC, recibido 15:49 Chile: 5 eventos en el minuto 18:48. Cierra la misma ventana de la Figura 12.</sub>


*Figura 13. Correo de notificación SNS al volver a OK*

<p align="center"><img src="evidencias/alarmas_sns/grafana_regla_firing.png" width="800" alt="Figura 0"></p>

<sub>Fuente: Grafana Alerting, 05/12/2026 20:44:27 Chile (UTC-03). Regla «Errores 5xx sobre SLO (EFT)» en Firing. Corresponde a una ejecución adicional iniciada a las 23:38:04 UTC (20:38:04 Chile), distinta de la ventana de las 18:34 UTC de los videos.</sub>


*Figura 14. Regla de alerta de Grafana en estado Firing*

<p align="center"><img src="evidencias/capturas/figura15_image18.png" width="800" alt="Figura 15"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:23:31 Chile (UTC-03). alarma-errores-incidente-eft en OK. El gráfico conserva el incidente anterior y su umbral de 12 eventos/min; el estado mostrado es actual, posterior a la recuperación.</sub>


*Figura 15. Alarma de CloudWatch de vuelta a OK*

Definiciones y ventanas. EP1/EP2 calculaban disponibilidad con errores 4xx+5xx; EP3 advierte que AVG por endpoint no equivale al cociente global ponderado. El simulador EFT calcula ApiAvailability=100×(1−5xx/peticiones) por endpoint y minuto: cuenta los 4xx como no 5xx, de modo que un valor cercano a99% de esa métrica no prueba disponibilidad contractual mensual ni es directamente comparable con EP1. El compromiso técnico de 5xx≤1 % por minuto, la alarma de conteo Sum/60s ≥12 y la fracción rate\[5m\] de Grafana usan definiciones/ventanas diferentes. La equivalencia 12≈1% exige el supuesto de 1.200 peticiones/min; no es un cociente medido si cambia el tráfico. Grafana suaviza cinco minutos y compara una fracción con 0,01, no 0,01%. La conversión de negocio y el p95 son señales distintas. Ninguna regla, umbral o simulador fue modificado en esta corrección.

## 4.5 Dashboards

Se construyeron tres dashboards en Grafana y uno unificado en CloudWatch. Cada dashboard de Grafana tiene al menos tres paneles con distintos tipos de visualización, títulos claros, unidades de medida y **semaforización** (verde, amarillo y rojo) definida a partir de los SLA/SLO. El lenguaje es técnico en Infraestructura y ejecutivo en Negocio y en Costos.

### 4.5.1 Dashboard de Infraestructura (técnico)

| **Panel**                                    | **Tipo**        | **Umbrales (verde / amarillo / rojo)** | **Decisión que apoya**               |
|----------------------------------------------|-----------------|----------------------------------------|--------------------------------------|
| **CPU del proceso (%)**                      | Serie de tiempo | \< 75 % / 75–90 % / ≥ 90 %             | Escalar o reiniciar antes de saturar |
| **Descriptores de archivo abiertos**         | Serie de tiempo | \< 400 / 400–800 / ≥ 800               | Detectar la fuga de recursos         |
| **Latencia p95 por endpoint (s)**            | Serie de tiempo | \< 1,2 s / 1,2–2,0 s / ≥ 2,0 s         | Verificar el SLO de latencia         |
| **Hilos activos**                            | Gauge           | \< 40 / 40–70 / ≥ 70                   | Detectar acumulación de hilos        |
| **Resolución DNS (ms)**                      | Stat            | \< 50 / 50–150 / ≥ 150                 | Identificar la causa raíz            |
| **CPU, memoria y disco de la instancia EC2** | Serie y gauges  | \< 75 % / 75–90 % / ≥ 90 %             | Capacidad del host                   |

<p align="center"><img src="evidencias/capturas/figura16_image19.png" width="800" alt="Figura 16"></p>



Figura 16. Línea base real previa al incidente, con límites de latencia y valores observados

<p align="center"><img src="evidencias/capturas/figura17_image21.png" width="800" alt="Figura 17"></p>

<sub>Fuente: fotograma del video pico_infra.mp4, 05/12/2026 15:44:25 Chile (UTC-03). Descriptores, hilos y DNS elevados y semaforizados durante el incidente. No se afirma que el panel Disco raíz tenga un valor visible.</sub>


*Figura 17. Dashboard de Infraestructura durante el incidente*

| Video del dashboard Infraestructura durante la ventana del incidente (05/12/2026), infra_EFT_ADY1103_ventana_20261205.mp4, 159 s, con cortes rotulados. Se entrega por separado; ruta en el Anexo A. |
|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

*Figura 18. Dashboard de Infraestructura reaccionando al incidente en tiempo real*

### 4.5.2 Dashboard de Negocio (ejecutivo)

| **Panel**                               | **Tipo**        | **Umbrales**                                   | **Decisión que apoya**                 |
|-----------------------------------------|-----------------|------------------------------------------------|----------------------------------------|
| **Transacciones del negocio (30 min)**  | Bar gauge       | Sin umbral (intentadas, exitosas, mermas)      | Dimensionar las transacciones perdidas |
| **Tasa de conversión (%)**              | Stat            | Rojo \< 85 % / amarillo 85–95 % / verde ≥ 95 % | Medir el efecto en ventas              |
| **Respuestas con error 5xx (%) vs SLO** | Gauge           | Amarillo al 80 % del SLO / rojo al 1 %         | Comprobar el cumplimiento del SLO      |
| **Evolución de errores 5xx (%)**        | Serie de tiempo | Línea roja en el SLO                           | Ver la tendencia y la recuperación     |

<p align="center"><img src="evidencias/capturas/figura19_image22.png" width="800" alt="Figura 19"></p>

<sub>Fuente: fotograma del video pico_negocio.mp4, 05/12/2026 15:45:13 Chile (UTC-03). Conversión 40,3 % y errores 5xx 34,7 % visibles durante el tramo alto de la misma ventana.</sub>


*Figura 19. Dashboard de Negocio durante el incidente*

| Video del dashboard Negocio durante la ventana del incidente (05/12/2026), negocio_EFT_ADY1103_ventana_20261205.mp4, 159 s, con cortes rotulados. Se entrega por separado; ruta en el Anexo A. |
|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

*Figura 20. Dashboard de Negocio reaccionando al incidente en tiempo real*

### 4.5.3 Dashboard de Costos y Pérdidas (ejecutivo)

| **Panel**                                    | **Tipo**        | **Umbrales**            | **Decisión que apoya**                     |
|----------------------------------------------|-----------------|-------------------------|--------------------------------------------|
| **Costo por servicio (USD, 2 semanas)**      | Bar gauge       | Por servicio y ambiente | Identificar dónde se concentra el gasto    |
| **Costo total del período (USD)**            | Stat            | —                       | Visión ejecutiva del gasto acumulado       |
| **Pérdida del incidente (post-mortem, USD)** | Stat            | Rojo                    | Contrastar el costo técnico con la pérdida |
| **Mermas del simulador (última hora)**       | Stat            | Naranja                 | Cuantificar transacciones no completadas   |
| **Costo EC2 por hora (USD)**                 | Serie de tiempo | —                       | Detectar la anomalía de sobreconsumo       |

<p align="center"><img src="evidencias/capturas/figura21_image23.png" width="800" alt="Figura 21"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:25:06 Chile (UTC-03). Grafana eft-costos, rango Last 14 days. Telemetría histórica simulada del curso, no facturación real de AWS; etiquetas sin llaves.</sub>


*Figura 21. Dashboard de Costos y Pérdidas con rango de 2 semanas*

| Video del dashboard Costos durante la ventana del incidente (05/12/2026), costos_EFT_ADY1103_ventana_20261205.mp4, 95 s, con cortes rotulados. Se entrega por separado; ruta en el Anexo A. Los costos son telemetría simulada, no facturación real de AWS. |
|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

*Figura 22. Dashboard de Costos y Pérdidas durante el incidente*

### 4.5.4 Dashboard unificado de CloudWatch

El dashboard EFT-Unificado-Incidente centraliza las métricas críticas obtenidas a partir de los logs del incidente: un widget de **Logs Insights** que cuenta los errores por minuto directamente desde los logs, la métrica personalizada EventosIncidente con la línea del umbral de la alarma, y las métricas de negocio por endpoint (latencia promedio, errores y disponibilidad).

<p align="center"><img src="evidencias/capturas/figura23_image24.png" width="800" alt="Figura 23"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:30:26 Chile (UTC-03). Consulta histórica del dashboard EFT-Unificado-Incidente: 05/12/2026 18:30–19:00 UTC (30 min). Curvas del incidente conservado; el widget de alarma muestra OK actual, no ALARM histórico.</sub>


*Figura 23. Dashboard unificado de CloudWatch con widget de Logs Insights*

| Video del dashboard CloudWatch durante la ventana del incidente (05/12/2026), cloudwatch_EFT_ADY1103_ventana_20261205.mp4, 124 s, con cortes rotulados. Se entrega por separado; ruta en el Anexo A. Al inicio del segmento los widgets de API aún no mostraban datos. |
|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|

*Figura 24. Dashboard unificado de CloudWatch reaccionando al incidente*

## 4.6 Trazabilidad de la métrica personalizada

La siguiente matriz documenta el recorrido log → filtro → métrica → alarma → notificación para la ventana iniciada el 05/12/2026 a las 18:34:14 UTC. La métrica registró 59 eventos en el minuto 18:37, la alarma pasó a ALARM a las 18:38:08 UTC, SNS envió el correo recibido a las 15:38 Chile y la alarma volvió a OK a las 18:49:08 UTC. El evento de log de la Figura 25 (18:39:59 UTC) es un ejemplo del mismo incidente, posterior al disparo, y no el evento que lo originó. Las horas de evento, recepción, captura y transición son conceptos diferentes.

| **Paso** | **Qué se demuestra**                                    | **Descripción**                                                                                                                                                                                                                                                                          |
|----------|---------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **01**   | Evento ERROR en CloudWatch Logs                         | Evento sintético level=ERROR,status_code=500; JSON 18:39:59.771Z, recepción 18:40:00.778Z. Figura 25, captura 05/12/2026 16:32:41 Chile. Es un ejemplo posterior al ALARM 18:38:08Z, no el evento identificado que disparó esa transición.                                               |
| **02**   | El grupo /sre-lab/transacciones recibe datos del agente | Grupo /sre-lab/transacciones y stream i-070b12d9e9105e455 visibles en Figura26; captura 05/12/2026 16:25:43 Chile. El archivo generado del agente apunta a ese grupo y al log del simulador. Last event time puede estar retrasado; esta lista no prueba envío en el segundo de captura. |
| **03**   | Filtro métrico errores-5xx-eft                          | errores-5xx-eft aplica { \$.level = "ERROR" } al grupo; transforma cada coincidencia en valor 1 de SRELab/Incidente/EventosIncidente. Figura 27,captura 05/12/2026 16:26:49 Chile. Es configuración visible, no hora de ejecución de un evento.                                          |
| **04**   | Métrica EventosIncidente graficada durante el incidente | Figura 28 grafica SRELab/Incidente/EventosIncidente con Sum y período 1 min, subida histórica de la corrida 18:34 UTC; captura 05/12/2026 16:30:13 Chile. No se atribuye la curva a la hora de captura.                                                                                  |
| **05**   | La alarma pasa a ALARM                                  | Figura 29 muestra ALARM en fotograma 05/12/2026 15:41:27 Chile, umbral 12 eventos/min. La vista History complementaria de Figura11 registra el disparo 18:38:08 UTC y retorno OK18:49:08 UTC de esa corrida; al consultar el historial el estado actual era OK.                          |
| **06**   | Correo SNS recibido por el soporte                      | Figura 30: correo de la transición OK → ALARM del 05/12/2026 18:38:08 UTC, recibido a las 15:38 Chile (mismo mensaje de la Figura 12). Pertenece a la ventana de las 18:34 UTC y coincide con el historial de la alarma.                                                                 |

<p align="center"><img src="evidencias/capturas/figura25_image25.png" width="800" alt="Figura 25"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:32:41 Chile (UTC-03). CloudWatch Logs, evento ERROR expandido del intervalo histórico 18:40–18:41 UTC. El JSON del evento indica 18:39:59.771Z, status_code 500; la columna de recepción indica 18:40:00.778Z. Datos sintéticos de la misma ventana.</sub>


*Figura 25. Trazabilidad 01: Evento de error en CloudWatch Logs*

<p align="center"><img src="evidencias/capturas/figura26_image26.png" width="800" alt="Figura 26"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:25:43 Chile (UTC-03). Grupo /sre-lab/transacciones y stream i-070b12d9e9105e455. Vista actual de la configuración; el campo Last event time de la lista puede estar retrasado, por lo que esta captura no prueba por sí sola el envío en ese instante.</sub>


*Figura 26. Trazabilidad 02: Grupo de logs recibiendo datos del agente*

<p align="center"><img src="evidencias/capturas/figura27_image27.png" width="800" alt="Figura 27"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:26:49 Chile (UTC-03). Filtro errores-5xx-eft, patrón { $.level = &amp;quot;ERROR&amp;quot; }, destino SRELab/Incidente / EventosIncidente y valor 1.</sub>


*Figura 27. Trazabilidad 03: Filtro métrico aplicado al grupo de logs*

<p align="center"><img src="evidencias/capturas/figura28_image28.png" width="800" alt="Figura 28"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:30:13 Chile (UTC-03). Metrics: SRELab/Incidente / EventosIncidente, Sum y período 1 minuto. Curva histórica del incidente de las 18:34 UTC; captura actual de datos retenidos.</sub>


*Figura 28. Trazabilidad 04: Métrica EventosIncidente graficada durante el incidente*

<p align="center"><img src="evidencias/capturas/figura29_image13.png" width="800" alt="Figura 29"></p>

<sub>Fuente: fotograma del video incidente_cloudwatch.mp4, 05/12/2026 15:41:27 Chile (UTC-03). Métrica EventosIncidente por encima del umbral de 12 y widget de la alarma rojo. Misma fuente audiovisual utilizada como evidencia parcial en la figura 11; no representa el estado actual.</sub>


*Figura 29. Trazabilidad 05: Alarma en ALARM*

<p align="center"><img src="evidencias/alarmas_sns/alerta_correo.png" width="800" alt="Figura 0"></p>

<sub>Fuente: recorte de la exportación a PDF (Gmail, 08/12/2026) del correo de AWS Notifications (no-reply@sns.amazonaws.com), con el título del hilo y el mensaje. Transición OK → ALARM del 05/12/2026 18:38:08 UTC, recibido 15:38 Chile: 59 eventos en el minuto 18:37 (umbral ≥ 12). Corresponde a la ventana iniciada a las 18:34:14 UTC, la misma de los videos. Es el mismo mensaje de la Figura 12, usado como paso 06 de trazabilidad.</sub>


*Figura 30. Trazabilidad 06: Correo de SNS recibido*

## 4.7 Estrategia FinOps

### 4.7.1 Taxonomía de etiquetado (tags)

Alcance de tags actualizado con lecturas AWS del 06/12/2026. Las cuatro etiquetas Project, Rubro, Environment, Owner coincidían en cinco recursos revisados: EC2 i-070b12d9e9105e455, SG sg-0141f230e9ddc08d0, grupo /sre-lab/transacciones, SNS Alertas-Criticas-SRE y alarma-errores-incidente-eft. En esa lectura la consulta de alarma-costo-eft devolvió Tags=\[\] y no se modificó ninguna etiqueta. El 08/12/2026 se aplicaron a esa alarma las cuatro etiquetas (Project=ADY1103-EFT, Rubro=Contabilidad, Environment=Produccion, Owner=oscar-leiva) con aws cloudwatch tag-resource, y list-tags-for-resource las devolvió completas; con ello son seis los recursos con las cuatro etiquetas. Las capturas históricas de EC2/logs/SNS se conservan; estas lecturas y el etiquetado posterior no prueban retroactivamente los tags del incidente ni constituyen un inventario exhaustivo de todos los recursos AWS. Respuestas por recurso: anexos_documentales_20261205_215140/08_lecturas_AWS_20261206_055624/tags_summary.json.

| **Etiqueta**    | **Valor**    | **Uso en el análisis de costos**                  |
|-----------------|--------------|---------------------------------------------------|
| **Project**     | ADY1103-EFT  | Agrupa todos los recursos de la evaluación        |
| **Rubro**       | Contabilidad | Alinea el gasto con el rubro y con el post-mortem |
| **Environment** | Produccion   | Separa Producción de Desarrollo                   |
| **Owner**       | oscar-leiva  | Responsable de cada recurso                       |

Límite de atribución. Los tags de seis recursos están acreditados: cinco en la lectura del 06/12/2026 y la alarma de costo, etiquetada y verificada el 08/12/2026, es decir, después de la corrida del incidente. No se acredita activación de cost allocation tags en Billing ni asignación exacta de gasto real. Las dimensiones del inyector no son resource tags. No se declara una excepción institucional sin fuente ni se cambian Billing, IAM o recursos para cerrar la rúbrica.

<p align="center"><img src="evidencias/capturas/figura31_image29.png" width="800" alt="Figura 31"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:25:29 Chile (UTC-03). EC2 i-070b12d9e9105e455 (eft-ady1103), pestaña Tags: Owner, Name, Environment, Project y Rubro visibles. Lectura actual.</sub>


*Figura 31. Pestaña Tags de la instancia EC2*

### 4.7.2 Alarma de costo

La alarma alarma-costo-eft vigila la métrica FinOpsLab/Costos · UnblendedCost de la serie Contabilidad / Produccion / EC2 / sa-east-1, con estadístico Sum en períodos de 1 día. Se definió un presupuesto mensual de **USD 1.350** (supuesto del autor, no un dato de AWS), lo que da un umbral diario de **USD 45**. Notifica al mismo tópico SNS.

<p align="center"><img src="evidencias/capturas/figura32_image30.png" width="800" alt="Figura 32"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:25:17 Chile (UTC-03). Alarma alarma-costo-eft en OK y umbral 45 USD por 1 día. Vigila UnblendedCost simulado; no es AWS Budgets ni facturación real.</sub>


*Figura 32. Alarma de costo alarma-costo-eft*

<p align="center"><img src="evidencias/capturas/figura33_image31.png" width="800" alt="Figura 33"></p>

<sub>Fuente: consola web. Captura: 05/12/2026 16:36:00 Chile (UTC-03). CloudWatch Metrics: UnblendedCost, Contabilidad / Produccion / EC2 / sa-east-1; Sum, período 1 hora y rango 2 semanas. Telemetría simulada: pico corto y variación de cierre de mes visibles; no se cuantifica aquí una facturación real.</sub>


*Figura 33. Anomalía de sobreconsumo de EC2 identificada en CloudWatch*

Lectura AWS y propuesta para la gerencia (06/12/2026). Se recuperó la serie histórica FinOpsLab/Costos · UnblendedCost en AWS us-east-1, dimensiones exactas Rubro=Contabilidad, Environment=Produccion, Service=EC2, Region=sa-east-1, con Sum/3600 s. Para sumar días de calendario se alineó la consulta a 2026-11-21T00:00:00Z inclusive / 2026-12-06T00:00:00Z exclusiva: una envolvente UTC de la captura Last14days, no una afirmación de 15 días con datos. La consulta primaria devuelve 312 puntos horarios contiguos desde 2026-11-22T13:00:00+00:00 hasta 2026-12-05T12:00:00+00:00, suma USD 752,8419 (USD 753 redondeados). El resultado total coincide con la consulta inicial de la ventana de captura; su alineación al minuto 25 se conserva como procedencia, no como suma diaria autoritativa. Hay 12 fechas UTC completas entre 23/11 y 04/12; siete superan USD 45: 2026-11-24, 2026-11-28, 2026-11-29, 2026-11-30, 2026-12-01, 2026-12-02, 2026-12-03. El 22/11 tiene 11 horas, el 05/12 tiene 13 y el 21/11 no tiene puntos: los huecos no se convierten en cero ni se afirma «7 de 14 días». Estos importes son SIMULADOS, no factura. CSV primarios y método: anexos_documentales_20261205_215140/09_serie_costos_UTC_alineada/serie_horaria_UTC.csv, serie_diaria_UTC.csv y resumen_UTC.json. El recuento analítico no acredita siete transiciones ALARM ni siete correos SNS. Propuesta: no ratificar aún USD 1.350/mes como suficiente; revisar presupuesto con FinOps a partir de siete excedencias completas. La extrapolación lineal de 13 días efectivos da USD 1.737,33/30 días, solo sensibilidad, no previsión mensual porque la muestra incluye cierre contable ×2,8. Mantener USD 45 como referencia de observación; no toda excedencia es una anomalía. No se generó contrafactual ni se cambió presupuesto, alarma o telemetría.

### 4.7.3 Proyección del costo de la observabilidad

Escenario documental mensual en us-east-1, no factura ni cotización vigente verificada. Se mantienen los precios unitarios de trabajo del borrador fechado 05/12/2026. La lectura ListMetrics del 06/12/2026 confirma 14 identidades(namespace,nombre,dimensiones) en el alcance de observabilidad: 11 BusinessAPI (7 nombres: 4 por dos endpoints y 3 agregadas), 2 del agente y 1 del filtro; FinOpsLab/Costos tiene otras 12 series que se excluyen del escenario por ser telemetría del curso. El inventario conserva las dimensiones exactas, incluidas las del agente, en anexos_documentales_20261205_215140/08_lecturas_AWS_20261206_055624/metric_inventory.json. ListMetrics no acredita consumo facturado ni todas las series históricas fuera de su ventana de visibilidad; la proyección sigue siendo un supuesto de capacidad. No se han consultado nuevos precios ni se cambia la tarifa de trabajo.

| **Componente**                                     | **Cantidad**                                         | **Precio unitario**                          | **USD/mes**  |
|----------------------------------------------------|------------------------------------------------------|----------------------------------------------|--------------|
| **EC2 t3.small (Prometheus, Grafana y simulador)** | 730 h                                                | 0,0208 USD/h (1)                             | 15,18        |
| **EBS gp3**                                        | 20 GiB                                               | 0,08 USD/GiB-mes                             | 1,60         |
| **Métricas personalizadas de CloudWatch**          | 14series observadas; proyección, no conteo facturado | 0,30 USD/métrica                             | 4,20         |
| **Alarmas estándar**                               | 2                                                    | 0,10 USD/alarma                              | 0,20         |
| **Dashboard personalizado de CloudWatch**          | 1                                                    | 3,00 USD/dashboard                           | 3,00         |
| **Ingesta de logs**                                | ~1 GB (supuesto)                                     | 0,50 USD/GB                                  | 0,50         |
| **Almacenamiento de logs**                         | ~1 GB                                                | 0,03 USD/GB-mes                              | 0,03         |
| **Logs Insights, SNS por correo**                  | Marginal                                             | Consulta 0,005 USD/GB; SNS en tramo gratuito | ~0,00        |
| **Prometheus y Grafana**                           | —                                                    | Open source                                  | 0,00         |
| **Total mensual**                                  |                                                      |                                              | **≈ 24,71**  |
| **Total anual**                                    |                                                      |                                              | **≈ 296,52** |

*(1) El precio de t3.small proviene de un agregador de precios que replica la lista pública de AWS; se recomienda confirmarlo en la calculadora oficial de AWS. Las métricas FinOpsLab/Costos las inyecta el curso y no se incluyen. Dentro del nivel gratuito de CloudWatch caben 3 dashboards, 10 métricas y 10 alarmas, por lo que el costo real podría ser menor.*

### 4.7.4 Análisis costo-beneficio

Con una pérdida anual esperada de **USD 86.160**, la mitigación (porcentaje de pérdida evitada gracias a la detección temprana) es un **supuesto** y por eso se presentan tres escenarios:

| **Escenario**   | **Pérdida evitada** | **Ahorro anual (USD)** | **Costo anual (USD)** | **Beneficio neto (USD)** | **Beneficio/costo (×)** |
|-----------------|---------------------|------------------------|-----------------------|--------------------------|-------------------------|
| **Conservador** | 25 %                | 21.540                 | 296,52                | 21.243,48                | 73 ×                    |
| **Medio**       | 50 %                | 43.080                 | 296,52                | 42.783,48                | 145 ×                   |
| **Optimista**   | 75 %                | 64.620                 | 296,52                | 64.323,48                | 218 ×                   |

- Punto de equilibrio del escenario: evitar aproximadamente 0,34% de la pérdida anual esperada o 1,03% de un solo incidente (296,52÷28.720). No es pérdida realmente evitada.

- Proporción orientativa: 1,83% del presupuesto mensual supuesto de USD 1.350 (24,71÷1.350). Ese presupuesto corresponde al servicio vigilado y no ha sido ratificado como adecuado, no a la inversión en observabilidad.

- **Por qué 25 % es razonable:** la alarma disparó en el minuto 4,1 frente al minuto 7 del post-mortem; adelantar el diagnóstico y el reinicio unos 3 minutos en un incidente de unos 10 minutos equivale al orden de un cuarto del tiempo de impacto.

- **Qué no incluye:** penalidades contractuales y daño reputacional más allá de lo que declara el post-mortem, ni las horas de operación del equipo.

Alcance económico del escenario. La lectura actual respalda 14 series recientes de observabilidad, no 14 nombres de métrica ni un inventario de facturación. La conciliación y cada combinación de dimensiones figuran en anexos_documentales_20261205_215140/08_lecturas_AWS_20261206_055624/reconciliacion_lecturas.json y metric_inventory.json. Se excluye la telemetría de costos del curso; IPv4 pública, transferencia y operación humana deben cotizarse o justificarse aparte. No se descuentan créditos o gratuidad no verificados. El precio EC2 proviene del agregador citado en el borrador; las referencias AWS no equivalen a una cotización oficial capturada. Las lecturas no cambiaron presupuesto, umbral, recursos ni resultados históricos.

# **5. Conclusiones**

**1. El problema no era la falta de datos, sino la falta de visibilidad.** Las señales de infraestructura (descriptores, hilos y DNS) cambiaron en el minuto 3 y los clientes llamaron en el 7. Con las consultas PromQL 01, 03 y 04 y la alarma sobre la métrica de errores, el equipo habría sido alertado hacia el minuto 4, unos 3 minutos antes.

**2. Un modelo híbrido cubre los tres tipos de monitoreo.** Prometheus y Grafana explican *por qué* ocurre la falla (infraestructura y aplicación), CloudWatch asegura *que alguien se entere* (alarma y SNS) y la capa FinOps muestra *cuánto cuesta y cuánto se pierde*. La correlación entre ellos (DNS ↑ → descriptores e hilos ↑ → 5xx ↑ → mermas ↑ → pérdida en USD) es lo que hace útil la solución.

3\. La inversión propuesta se justifica bajo hipótesis explícitas. El escenario actualizado de aproximadamente USD 297/año se compara con USD 86.160 de pérdida anual esperada; el equilibrio se alcanzaría evitando aproximadamente 0,34% de esa pérdida anual. La reducción 25/50/75% es una hipótesis de decisión, no una mejora medida ni una factura validada.

4\. Limitaciones. Los precios son estimaciones; el porcentaje de mitigación es un supuesto; los datos de incidente y de costos son simulados; el despliegue se validó en el Learner Lab y no en un entorno productivo; y las lecturas posteriores acreditan las cuatro etiquetas en seis recursos, la alarma de costo etiquetada el 08/12/2026 incluida; no hay activación de Billing demostrada. Como mejora, en producción convendría incorporar un exporter de host (por ejemplo node_exporter), Alertmanager para el enrutamiento de alertas, límites y backoff en los reintentos (la causa raíz) y etiquetas de asignación de costos activadas en Billing.

Validación complementaria de evidencias (05/12/2026). Se documentó la arquitectura y la copia comentada de Prometheus sin desplegar cambios. La vista Alarms/History acredita el disparo de la ventana 18:34 UTC; estaba OK al consultar. Los fotogramas de la línea base muestran 5xx0,239%, DNS 4,35 ms y latencia p95 ya sobre su SLO: no se interpreta la fase previa al incidente como cumplimiento global. El cierre inicial se realizó sin nueva ventana. La Figura 14 se completó después con una única ejecución adicional iniciada 2026-12-05T23:38:04+00:00 y captura nativa de Firing con consulta/umbral. Sus observaciones no sustituyen las cifras ni las conclusiones de latencia de las corridas anteriores.

# **6. Bibliografía**

Amazon Web Services. (2026). *Amazon CloudWatch pricing*. https://aws.amazon.com/cloudwatch/pricing/ (consultado el 05-12-2026).

Amazon Web Services. (2026). *Amazon EBS pricing* y *Amazon EBS General Purpose Volumes (gp3)*. https://aws.amazon.com/ebs/pricing/ (consultado el 05-12-2026).

Amazon Web Services. (2026). *Amazon EC2 On-Demand Pricing*. https://aws.amazon.com/ec2/pricing/on-demand/ (consultado el 05-12-2026).

Amazon Web Services. (2026). *Amazon SNS pricing*. https://aws.amazon.com/sns/pricing/ (consultado el 05-12-2026).

Amazon Web Services. (s. f.). *Analyzing, optimizing, and reducing CloudWatch costs*. Amazon CloudWatch User Guide. https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/cloudwatch_billing.html

Holori. (2026). *AWS t3.small price in us-east-1*. https://calculator.holori.com/aws/ec2/t3.small/us-east-1 (consultado el 05-12-2026).

Duoc UC. (2026). *Evaluación Final Transversal ADY1103 Monitoreo y Observabilidad: instrucciones y pauta de corrección (estudiante)*.

Docente de la asignatura. (2026). *Post-mortem de referencia EFT* (post-mortem-eft.md) y script de simulación de errores.

# **Anexo A. Lista de verificación de capturas y evidencias**

Actualización de capturas (05/12/2026). \[X\] = imagen incorporada; \[~\] = evidencia parcial; \[ \] = pendiente; \[MP4 externo\] = video entregado por separado. Los correos de las Figuras 12, 13 y 30, los fotogramas y las consultas del incidente corresponden a la ventana de las 18:34 UTC.

Las rutas de esta tabla son relativas a 03.Implementacion/10_Evaluacion_Final_Transversal (desde 04.Entrega: ../03.Implementacion/10_Evaluacion_Final_Transversal/). Las marcas indican que la evidencia está disponible, no el cumplimiento de la rúbrica.

<table>
<colgroup>
<col style="width: 6%" />
<col style="width: 11%" />
<col style="width: 36%" />
<col style="width: 35%" />
<col style="width: 11%" />
</colgroup>
<thead>
<tr class="header">
<th><strong>N.º</strong></th>
<th><strong>Tipo</strong></th>
<th><strong>Qué debe mostrar</strong></th>
<th><strong>Ruta (relativa)</strong></th>
<th><strong>Hecho</strong></th>
</tr>
</thead>
<tbody>
<tr class="odd">
<td>01</td>
<td>Diagrama</td>
<td>Arquitectura de observabilidad de ContaCloud SpA</td>
<td>evidencias/cierre_figuras_20261205_200311/imagenes/figura01_arquitectura.png<br />
evidencias/cierre_figuras_20261205_200311/anexos/arquitectura_EFT.svg</td>
<td>[X] Diseño documental</td>
</tr>
<tr class="even">
<td>02</td>
<td>Archivo</td>
<td>prometheus.yml instrumentado y comentado</td>
<td>evidencias/cierre_figuras_20261205_200311/anexos/prometheus_comentado_documental.yml<br />
evidencias/cierre_figuras_20261205_200311/imagenes/figura02_seleccionada.png</td>
<td>[X] Anexo y captura</td>
</tr>
<tr class="odd">
<td>03</td>
<td>Captura</td>
<td>Prometheus → Status → Targets con ambos targets en UP</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura03_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>04</td>
<td>Captura</td>
<td>Ingesta de la métrica http_requests_total en Prometheus</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura04_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>05</td>
<td>Captura</td>
<td>Consulta PromQL 01: descriptores de archivo abiertos durante el incidente</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura05_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>06</td>
<td>Captura</td>
<td>Consulta PromQL 02: latencia p95 por endpoint</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura06_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>07</td>
<td>Captura</td>
<td>Consulta PromQL 03: hilos activos</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura07_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>08</td>
<td>Captura</td>
<td>Consulta PromQL 04: resolución DNS</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura08_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>09</td>
<td>Captura</td>
<td>Consulta PromQL 05: tasa de errores 5xx</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura09_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>10</td>
<td>Captura</td>
<td>Consulta PromQL 06: CPU del proceso</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura10_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>11</td>
<td>Captura</td>
<td>Alarma de CloudWatch en estado ALARM</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura11_fotograma_cloudwatch_incidente.png<br />
evidencias/cierre_figuras_20261205_200311/imagenes/figura11_seleccionada.png</td>
<td>[X] ALARM histórico</td>
</tr>
<tr class="even">
<td>12</td>
<td>Captura</td>
<td>Correo de notificación SNS en estado ALARM</td>
<td>evidencias/correos_sns/figura12_correo_ALARM_183808 UTC.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>13</td>
<td>Captura</td>
<td>Correo de notificación SNS al volver a OK</td>
<td>evidencias/correos_sns/figura13_correo_OK_184908 UTC.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>14</td>
<td>Captura</td>
<td>Regla de alerta de Grafana en estado Firing</td>
<td>evidencias/cierre_figuras_20261205_200311/figura14_20261205_203435/imagenes/figura14a_Firing_regla.png<br />
evidencias/cierre_figuras_20261205_200311/figura14_20261205_203435/imagenes/figura14b_Firing_consulta_umbral.png</td>
<td>[X] UI Firing</td>
</tr>
<tr class="odd">
<td>15</td>
<td>Captura</td>
<td>Alarma de CloudWatch de vuelta a OK</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura15_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>16</td>
<td>Captura</td>
<td>Dashboard de Infraestructura en operación normal (línea base)</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura16_fotograma_infra_baseline.png<br />
evidencias/cierre_figuras_20261205_200311/imagenes/figura16_negocio_baseline.png</td>
<td>[X] Baseline real; ver límites</td>
</tr>
<tr class="odd">
<td>17</td>
<td>Captura</td>
<td>Dashboard de Infraestructura durante el incidente</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura17_fotograma_infra_pico.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>18</td>
<td>MP4 externo</td>
<td>Dashboard de Infraestructura reaccionando al incidente en tiempo real</td>
<td>evidencias/videos_ventana_20261205_153100/final/infra_EFT_ADY1103_ventana_20261205.mp4</td>
<td>MP4 disponible; no incrustado</td>
</tr>
<tr class="odd">
<td>19</td>
<td>Captura</td>
<td>Dashboard de Negocio durante el incidente</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura19_fotograma_negocio_pico.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>20</td>
<td>MP4 externo</td>
<td>Dashboard de Negocio reaccionando al incidente en tiempo real</td>
<td>evidencias/videos_ventana_20261205_153100/final/negocio_EFT_ADY1103_ventana_20261205.mp4</td>
<td>MP4 disponible; no incrustado</td>
</tr>
<tr class="odd">
<td>21</td>
<td>Captura</td>
<td>Dashboard de Costos y Pérdidas con rango de 2 semanas</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura21_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>22</td>
<td>MP4 externo</td>
<td>Dashboard de Costos y Pérdidas durante el incidente</td>
<td>evidencias/videos_ventana_20261205_153100/final/costos_EFT_ADY1103_ventana_20261205.mp4</td>
<td>MP4 disponible; no incrustado</td>
</tr>
<tr class="odd">
<td>23</td>
<td>Captura</td>
<td>Dashboard unificado de CloudWatch con widget de Logs Insights</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura23_dashboard_historico_30 min.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>24</td>
<td>MP4 externo</td>
<td>Dashboard unificado de CloudWatch reaccionando al incidente</td>
<td>evidencias/videos_ventana_20261205_153100/final/cloudwatch_EFT_ADY1103_ventana_20261205.mp4</td>
<td>MP4 disponible; no incrustado</td>
</tr>
<tr class="odd">
<td>25</td>
<td>Captura</td>
<td>Trazabilidad 01: Evento de error en CloudWatch Logs</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura25_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>26</td>
<td>Captura</td>
<td>Trazabilidad 02: Grupo de logs recibiendo datos del agente</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura26_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>27</td>
<td>Captura</td>
<td>Trazabilidad 03: Filtro métrico aplicado al grupo de logs</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura27_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>28</td>
<td>Captura</td>
<td>Trazabilidad 04: Métrica EventosIncidente graficada durante el incidente</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura28_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>29</td>
<td>Captura</td>
<td>Trazabilidad 05: Alarma en ALARM</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura29_fotograma_cloudwatch_incidente.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>30</td>
<td>Captura</td>
<td>Trazabilidad 06: Correo de SNS recibido</td>
<td>evidencias/correos_sns/figura12_correo_ALARM_183808 UTC.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>31</td>
<td>Captura</td>
<td>Pestaña Tags de la instancia EC2</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura31_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="even">
<td>32</td>
<td>Captura</td>
<td>Alarma de costo alarma-costo-eft</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura32_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
<tr class="odd">
<td>33</td>
<td>Captura</td>
<td>Anomalía de sobreconsumo de EC2 identificada en CloudWatch</td>
<td>evidencias/capturas_documento_20261205_161705/imagenes/figura33_seleccionada.png</td>
<td>[X] Imagen</td>
</tr>
</tbody>
</table>

# **Anexo B. Cumplimiento de la pauta de evaluación**

| **Indicador de la pauta**                                                                                | **Dónde se evidencia**             |
|----------------------------------------------------------------------------------------------------------|------------------------------------|
| 1\. Integra los tipos de monitoreo (infraestructura, aplicación y costos)                                | Secciones 4.1 y 5                  |
| 2\. Umbrales de alerta fundamentados en SLA y tolerancia a fallos                                        | Secciones 2.2, 4.4 y 4.5           |
| 3\. Orígenes de datos y targets en Prometheus                                                            | Sección 4.2.1                      |
| 4\. Al menos 3 consultas PromQL con evidencia visual                                                     | Sección 4.2.2                      |
| 5\. Archivos comentados en el repositorio                                                                | Secciones 4.2.1 y 4.3; repositorio |
| 6\. Dashboard unificado en CloudWatch desde logs                                                         | Secciones 4.3 y 4.5.4              |
| 7\. Alarma operativa con notificación SNS                                                                | Sección 4.4                        |
| 8\. Tags estructurados para atribución de gastos                                                         | Sección 4.7.1                      |
| 9\. Proyección de gastos con datos del post-mortem                                                       | Secciones 4.7.3 y 4.7.4            |
| 10 a 16. Presentación en video (alertas, arquitectura, discurso, Grafana, trazabilidad, Costos y FinOps) | Secciones 4.4 a 4.7 y presentación |

*Esta tabla localiza soporte documental, no certifica nota ni la presentación en video oral. Las limitaciones de datos, prompts históricos, trazabilidad y costos quedan declaradas en el texto y anexos. Este README es el informe técnico del repositorio; la presentación se entrega como video.*
