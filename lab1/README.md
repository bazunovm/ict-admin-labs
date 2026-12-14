# Отчёт ЛР1
# Построение системы мониторинга небольшого веб-приложения

## Цель работы

Сделать небольшой веб-сервис и поднять для него полноценную систему мониторинга: метрики, логи и трейсы. Дополнительно настроить оповещения о проблемах в приложении.

Мой стек:
FastAPI
Kubernetes k3s, Helm
Prometheus 
Grafana 
Loki 
Promtail 
OpenTelemetry 
Jaeger 
Alertmanager.

В качестве сервера использовал свой VPS на Ubuntu 24.04 с 2 vCPU и 4 ГБ оперативной памяти.

---

## Часть 1. Создание приложения

В первой части нужно было сделать небольшой сайт с тремя кнопками, которые будут генерировать разные ситуации для последующей проверки мониторинга.

При помощи нейронки написаои приложение на Python с использованием FastAPI.

![FastAPI app](docs/screenshots/webfastapi.jpg)

В приложении реализованы следующие эндпоинты:

- `/` — главная страница с кнопками;
- `/error` — искусственно возвращает ошибку HTTP 500;
- `/delay` — создаёт случайную задержку от 1 до 3 секунд;
- `/load` — генерирует серию запросов к самому приложению;
- `/work` — внутренний эндпоинт для генерации нагрузки;
- `/health` — проверка работоспособности;
- `/metrics` — отдаёт метрики в формате Prometheus.

Для сбора метрик использовалась библиотека `prometheus-client`.

Были созданы три основные метрики:

- `http_requests_total` — общее количество запросов;
- `http_errors_total` — количество запросов с ошибками;
- `http_request_duration_seconds` — гистограмма времени выполнения запросов.

Таким образом, получилось реализовать RED-подход: Rate, Errors, Duration.

Также было настроено логирование в JSON. В каждой записи присутствуют время, уровень логирования, сообщение и trace_id (к нему вернёмся в части про OpenTelemetry).

Приложение было упаковано в Docker-образ. В Dockerfile использовался Python 3.12 Slim, устанавливались зависимости, копировался исходный код и запускался Uvicorn.

### Проверка приложения

Для сборки Docker-образа использовался Buildah, чтобы не перегружать сервер установлением докера и попрактиковаться в сборке образа в обход докера (а вдруг пригодится)

```bash
buildah bud -t lab1-fastapi:v1 .
```

После сборки образ был экспортирован в OCI-архив:

```bash
buildah push lab1-fastapi:v1 \
  oci-archive:/tmp/lab1-fastapi.tar:lab1-fastapi:v1
```

Затем импортирован во внутреннее хранилище containerd, которое использует k3s:

```bash
k3s ctr -n k8s.io images import /tmp/lab1-fastapi.tar
```

После этого проверил работу приложения через временный Pod и port-forward. Все основные эндпоинты отрабатывали корректно: `/health` возвращал 200, `/error` возвращал 500, `/delay` создавал задержку, а `/load` успешно генерировал 40 запросов.

---

## Часть 2. Подготовка Kubernetes и развёртывание приложения

Вместо Docker Compose для запуска всей инфраструктуры я решил использовать Kubernetes, так как мало с ним работал, в отличие от Docker. Для этого на VPS был установлен k3s — облегчённый дистрибутив Kubernetes.

Установка выполнялась командой:

```bash
curl -sfL https://get.k3s.io | sh -
```

После установки проверил состояние узла:

```bash
kubectl get nodes
```

Узел успешно перешёл в состояние Ready.

Вместе с k3s автоматически установились некоторые дополнительные компоненты, в том числе Traefik, CoreDNS, Metrics Server и Local Path Provisioner.

Далее установил Helm.

### Первая проблема с Helm

При первой попытке установки приложения Helm не смог подключиться к Kubernetes и выдавал ошибку подключения к `localhost:8080`.

Оказалось, что в домашнем каталоге пользователя отсутствовал kubeconfig, поэтому Helm не знал, к какому кластеру подключаться.

Решение:

k3s хранит свой конфиг по умолчанию в другом месте в отличие от полноценного Kubernetes. А Helm обычно ищет конфигурацию пользователя по пути ~/.kube/config

Соответственно выполнил:
```bash
mkdir -p ~/.kube
cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
chmod 600 ~/.kube/config
```

После этого Helm смог нормально работать с кластером.


Создание Helm Chart

Для приложения был создан собственный Helm Chart:

Структура Helm Chart приложения:

```text
lab1/charts/fastapi/
├── Chart.yaml
├── values.yaml
└── templates/
    ├── deployment.yaml
    ├── service.yaml
    └── ingress.yaml
```
В Deployment описывается сам Pod с приложением, его контейнерный образ, переменные окружения, проверки работоспособности и ограничения ресурсов.

Service обеспечивает внутренний доступ к приложению внутри Kubernetes.

Ingress отвечает за внешний доступ через Traefik.

Deployment 
```bash
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ .Release.Name }}
  labels:
    app: {{ .Release.Name }}
spec:
  replicas: {{ .Values.replicaCount }}
  selector:
    matchLabels:
      app: {{ .Release.Name }}
  template:
    metadata:
      labels:
        app: {{ .Release.Name }}
    spec:
      containers:
        - name: fastapi
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          ports:
            - name: http
              containerPort: 8000
              protocol: TCP
          env:
            {{- range $name, $value := .Values.env }}
            - name: {{ $name }}
              value: {{ $value | quote }}
            {{- end }}
          readinessProbe:
            httpGet:
              path: /health
              port: http
            initialDelaySeconds: 5
            periodSeconds: 10
          livenessProbe:
            httpGet:
              path: /health
              port: http
            initialDelaySeconds: 10
            periodSeconds: 20
          resources:
            {{- toYaml .Values.resources | nindent 12 }}
```
Service:
```bash
apiVersion: v1
kind: Service
metadata:
  name: {{ .Release.Name }}
  labels:
    app: {{ .Release.Name }}
spec:
  type: {{ .Values.service.type }}
  selector:
    app: {{ .Release.Name }}
  ports:
    - name: http
      port: {{ .Values.service.port }}
      targetPort: {{ .Values.service.targetPort }}
      protocol: TCP
```
Ingress:
```bash
{{- if .Values.ingress.enabled }}
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: {{ .Release.Name }}
spec:
  ingressClassName: {{ .Values.ingress.className }}
  rules:
    {{- range .Values.ingress.hosts }}
    - http:
        paths:
          {{- range .paths }}
          - path: {{ .path }}
            pathType: {{ .pathType }}
            backend:
              service:
                name: {{ $.Release.Name }}
                port:
                  number: {{ $.Values.service.port }}
          {{- end }}
    {{- end }}
{{- end }}
```

Chart.yaml - описание чарта:
```bash
apiVersion: v2
name: fastapi
description: FastAPI application for Observability Lab 1
type: application
version: 0.1.0
appVersion: "1.0.0"
```

values.yaml:
```bash
replicaCount: 1

image:
  repository: docker.io/library/lab1-fastapi
  tag: v1
  pullPolicy: Never

service:
  type: ClusterIP
  port: 80
  targetPort: 8000

ingress:
  enabled: true
  className: traefik
  annotations: {}
  hosts:
    - paths:
        - path: /
          pathType: Prefix

resources:
  requests:
    cpu: 100m
    memory: 128Mi
  limits:
    cpu: 500m
    memory: 384Mi

env:
  OTEL_SERVICE_NAME: lab1-fastapi
  ENVIRONMENT: lab1
  OTEL_EXPORTER_OTLP_TRACES_ENDPOINT: http://jaeger.monitoring.svc.cluster.local:4318/v1/traces
```

В values.yaml на всякий случай ограничили потребление ресурсов потому что мы на не самом мощном серваке работаем, указали образ, ингресс, и эндпоинт к jaeger, заготовка на будущее

Перед установкой проверил Chart:

```bash
helm lint .
```

Затем установил приложение:

```bash
helm install lab1-fastapi . -n lab1
```

После установки проверил Pod:

```bash
kubectl get pods -n lab1
```

Приложение успешно запустилось.

В итоге получилось следующее:

Интернет ->
Traefik ->
Ingress ->
Service ->
FastAPI Pod

Веб-страница приложения открывалась по внешнему IP-адресу VPS.

Часть 3. Prometheus и Grafana

Дальше нужно было поднять Prometheus и Grafana.

Для этого использовал готовые Helm Charts. Перед установкой я изучал стандартные настройки через helm show values, чтобы понять, какие параметры нужно изменить под нашу инфраструктуру.

Prometheus

Для установки использовался Helm Chart Prometheus Community.

Сначала добавил необходимые настройки в файл:

lab1/monitoring/prometheus/values.yaml

```bash
server:
  global:
    scrape_interval: 15s
    scrape_timeout: 10s
    evaluation_interval: 15s
  resources:
    requests:
      cpu: 100m
      memory: 256Mi
    limits:
      cpu: 500m
      memory: 512Mi

  persistentVolume:
    enabled: true
    size: 5Gi

  retention: "3d"

scrapeConfigs:
  prometheus:
    enabled: true
    job_name: prometheus
    static_configs:
      - targets:
          - localhost:9090

  kubernetes-api-servers:
    enabled: false

  kubernetes-nodes:
    enabled: false

  kubernetes-nodes-cadvisor:
    enabled: false

  kubernetes-service-endpoints:
    enabled: false

  kubernetes-service-endpoints-slow:
    enabled: false

  prometheus-pushgateway:
    enabled: false

  kubernetes-services:
    enabled: false

  kubernetes-pods:
    enabled: false

  kubernetes-pods-slow:
    enabled: false

  fastapi:
    enabled: true
    job_name: fastapi
    scrape_interval: 5s
    metrics_path: /metrics
    static_configs:
      - targets:
          - lab1-fastapi.lab1.svc.cluster.local:80

kube-state-metrics:
  enabled: false

prometheus-node-exporter:
  enabled: false

prometheus-pushgateway:
  enabled: false

alertmanager:
  enabled: true
```
В конфигурации были указаны:
интервал сбора метрик

настройки самого Prometheus;

адрес нашего приложения;

постоянное хранилище;

включение Alertmanager.

Для приложения был настроен отдельный scrape job:

```bash
fastapi:
  enabled: true
  job_name: fastapi
  scrape_interval: 5s
  metrics_path: /metrics
  static_configs:
    - targets:
        - lab1-fastapi.lab1.svc.cluster.local:80
```

Здесь scrape_interval определяет, как часто Prometheus обращается к эндпоинту /metrics.

Приложение и Prometheus находятся в разных Kubernetes Namespace, поэтому для обращения использовалось полное DNS-имя Service.

Для установки использовалась команда:

```bash
helm install prometheus \
  oci://ghcr.io/prometheus-community/charts/prometheus \
  --version 31.0.2 \
  -n monitoring \
  -f lab1/monitoring/prometheus/values.yaml
  ```

После установки проверил targets через API Prometheus. Наше приложение отображалось со статусом UP, значит, сбор метрик работает.

Grafana

Далее была установлена Grafana через Helm Chart.

Для неё был создан файл lab1/monitoring/grafana/values.yaml.

```bash
service:
  enabled: true
  type: ClusterIP
  port: 80
  targetPort: 3000

admin:
  existingSecret: grafana-admin
  userKey: admin-user
  passwordKey: admin-password

persistence:
  type: pvc
  enabled: true
  size: 2Gi
  accessModes:
    - ReadWriteOnce

resources:
  requests:
    cpu: 100m
    memory: 128Mi
  limits:
    cpu: 500m
    memory: 512Mi

datasources:
  datasources.yaml:
    apiVersion: 1
    datasources:
      - name: Prometheus
        type: prometheus
        access: proxy
        url: http://prometheus-server.monitoring.svc.cluster.local
        isDefault: true
        editable: true
```

В конфигурации указал ресурсы, постоянное хранилище и подключение к Prometheus (чтобы зафиксировать это в коде и иметь воспроизводимый конфиг на гитхабе, а не делать это через ui)

Адрес Prometheus внутри Kubernetes:

http://prometheus-server.monitoring.svc.cluster.local

Также был создан Kubernetes Secret для хранения логина и пароля администратора Grafana, чтобы не записывать их непосредственно в values.yaml.

Для доступа к интерфейсу использовал port-forward, чтобы пока что не заморачиваться с отдельным ингрессом:

kubectl port-forward -n monitoring svc/grafana 3000:80

Поскольку сервер удалённый, дополнительно создавал SSH-туннель с локального компьютера:

ssh -L 3000:127.0.0.1:3000 root@SERVER_IP

После входа в Grafana проверил источник данных Prometheus через Explore.

![Prometheus Grafana](docs/screenshots/grafanaup.jpg)

Создание RED Dashboard

![RED Grafana](docs/screenshots/grafanared.jpg)

В Grafana был создан Dashboard с тремя панелями.

1. Request Rate (RPS)

Количество запросов в секунду:

```bash
sum(rate(http_requests_total{job="fastapi"}[1m]))
```

2. Error Rate

Доля ошибочных запросов в процентах:

```bash
100 *
sum(rate(http_errors_total{job="fastapi"}[1m]))
/
sum(rate(http_requests_total{job="fastapi"}[1m]))
```

3. Response Time (p95)

95-й перцентиль времени ответа:

```bash
histogram_quantile(
  0.95,
  sum by (le) (
    rate(http_request_duration_seconds_bucket{job="fastapi"}[5m])
  )
)
```

В результате получился Dashboard из трёх графиков, на котором можно наблюдать за количеством запросов, ошибками и временем ответа приложения.

Обо что я споткнулся на моменте создания Dashboard

В какой-то момент возникла странная ситуация: в Explore запрос показывал одно значение, а на Dashboard отображалось другое(показывал просто ноль).

Сначала казалось, что проблема в PromQL, но оказалось, что Dashboard просто не обновлялся автоматически.

Значения появлялись только когда я менял Last 15 minutes допустим на Last 6 hours и обратно. И я заметил интересную закономерность - допустим я меняю этот параметр в 16:43 и он начинает показывать мне значения с 16:28 до 16:43. Проходит 5-7 мин но он все еще показывает мне значения с 16:28 по 16:43. Оказывается там есть кнопка auto refresh и можно указать с каким интервалом она должна обновляться. Я не знаю как я ее выключил перед этим, но хорошо что нашел.

В итоге включил автоматическое обновление с интервалом 5–10 секунд. После этого значения стали обновляться корректно.

![Ошибка в Grafane](docs/screenshots/grafanarefresh.jpg)

Часть 4. Loki и Promtail

Следующим этапом было необходимо настроить централизованный сбор логов.

Для этого использовались Loki и Promtail.

Loki отвечает за хранение и поиск логов, а Promtail собирает логи с Kubernetes-узлов и отправляет их в Loki.

Кстати, Promtail уже считается устаревшим и с 2026 года не поддерживается. Мне приходило множество предупреждений что он уже deprecated, и что вместо него в новых проектах рекомендуется использовать Grafana Alloy.
но раз указано в тз использовать Promtail - буду использовать его.

Loki

Для установки Loki использовался Helm Chart Grafana Community.

В файле lab1/monitoring/loki/values.yaml была настроена монолитная конфигурация с одной репликой.

```bash
deploymentMode: Monolithic

loki:
  auth_enabled: false

  commonConfig:
    path_prefix: /var/loki
    replication_factor: 1

  storage:
    type: filesystem

  schemaConfig:
    configs:
      - from: "2024-04-01"
        store: tsdb
        object_store: filesystem
        schema: v13
        index:
          prefix: index_
          period: 24h

  limits_config:
    allow_structured_metadata: true
    volume_enabled: true
    retention_period: 72h

  compactor:
    working_directory: /var/loki/compactor
    retention_enabled: true
    delete_request_store: filesystem

singleBinary:
  enabled: true
  replicas: 1

  resources:
    requests:
      cpu: 100m
      memory: 256Mi
    limits:
      cpu: 500m
      memory: 768Mi

  persistence:
    enabled: true
    storageClass: local-path
    accessModes:
      - ReadWriteOnce
    size: 5Gi

gateway:
  enabled: false

chunksCache:
  enabled: false

resultsCache:
  enabled: false

lokiCanary:
  enabled: false

test:
  enabled: false

monitoring:
  selfMonitoring:
    enabled: false
    grafanaAgent:
      installOperator: false
  lokiCanary:
    enabled: false
# Отключаем компоненты SimpleScalable
read:
  replicas: 0

write:
  replicas: 0

backend:
  replicas: 0
```

Сам чарт предлагал нам два варианта установки
SingleBinary с несколькими компонентами Loki
И Monolithic
Но раз у нас лабораторная и ограниченные ресы, будем использовать Monolithic

Также выделил для Loki PVC на 5 ГБ со сроком хранения логов 72 часа.


Promtail

Далее установил Promtail через Helm Chart.

Сначала искал его в репозитории Grafana Community, но Chart там не нашёлся, опять же потому что Promtail deprecated.

Он находится в отдельном старом Helm-репозитории Grafana:

helm repo add grafana https://grafana.github.io/helm-charts
helm repo update

После этого Chart стал доступен как grafana/promtail.

Promtail был настроен в режиме DaemonSet с перспективой на масштабирование проекта. Если вдруг у нас появятся другие ноды, Кубер раскатает Promtail и на них. Но других нод не будет :) 

promtail values:

```bash
daemonset:
  enabled: true
  autoscaling:
    enabled: false

config:
  enabled: true
  logLevel: info
  logFormat: logfmt
  serverPort: 3101

  clients:
    - url: http://loki.monitoring.svc.cluster.local:3100/loki/api/v1/push

  positions:
    filename: /run/promtail/positions.yaml

  enableTracing: false

  snippets:
    pipelineStages:
      - cri: {}

    addScrapeJobLabel: false

resources:
  requests:
    cpu: 50m
    memory: 64Mi
  limits:
    cpu: 200m
    memory: 128Mi

defaultVolumes:
  - name: run
    hostPath:
      path: /run/promtail
  - name: pods
    hostPath:
      path: /var/log/pods

defaultVolumeMounts:
  - name: run
    mountPath: /run/promtail
  - name: pods
    mountPath: /var/log/pods
    readOnly: true
```

В конфигурации были указаны:

путь к логам Kubernetes Pod;

обработка формата CRI;

адрес Loki для отправки логов.

Адрес Loki:

http://loki.monitoring.svc.cluster.local:3100/loki/api/v1/push

Проверка логов

В Grafana добавил Loki как второй Data Source.

lab1/monitoring/grafana/values.yaml:
```bash
- name: Loki
        type: loki
        access: proxy
        url: http://loki.monitoring.svc.cluster.local:3100
        editable: true
```

Здесь указал у локи порт 3100 потому что в отличие от Prometheus который использует стандартный для http порт 80, нужно указать конкретный порт 3100

После этого открыл Explore и смог увидеть логи нашего FastAPI-приложения.

![Логи в Grafana](docs/screenshots/grafanalogs.jpg)

В логах отображались JSON-записи с уровнем логирования, сообщением и trace_id.

На этом этапе централизованный сбор логов заработал.

Часть 5. OpenTelemetry и Jaeger

Вот здесь я начал немного плыть.

До этого момента в основном приходилось работать с уже знакомыми инструментами, а здесь появились новые понятия: OpenTelemetry, spans, traces, OTLP, TracerProvider и exporters.

Я очень сильно обрадовался узнав что настройкой работы OTel внутри самого приложения занимаются разрабы а не я. Хотя в процессе удалось разобраться хотя бы в основных принципах работы.

В любом случае, надеюсь я правильно понял, что моей задачей было сделать всё так, чтобы данные доходили до нужного эндпоинат Jaeger

OpenTelemetry

Сначала пришлось изменить код приложения и добавить инструментирование через OpenTelemetry.

Для этого моим умным другом из Калифорнии был создан отдельный файл telemetry.py.

В нём настраивались:

TracerProvider;

OTLPSpanExporter;

BatchSpanProcessor;

автоматическое инструментирование FastAPI.

Также для эндпоинта /delay был добавлен вложенный span с названием slow-dependency.

Для /error было настроено обозначение трассировки как ошибочной.

В JSON-логи добавили trace_id, чтобы можно было связать конкретную запись в Loki с соответствующей трассировкой в Jaeger.

Немного о понятиях которые я попытался осмыслить:

TracerProvider — отвечает за создание и управление трейсерами, через которые приложение создаёт spans.

Span — отдельная операция внутри запроса. Например, обработка HTTP-запроса или обращение к внешней зависимости.

Trace — полная последовательность связанных spans, описывающая обработку одного запроса.

OTLP Exporter — отправляет собранные spans в систему, которая принимает телеметрию.

Инструментирование — добавление в приложение механизмов, которые автоматически или вручную создают spans при выполнении операций.

trace_id — уникальный идентификатор трассировки, позволяющий связать связанные spans и найти соответствующие логи.

В моей реализации OpenTelemetry Collector не устанавливался. Приложение отправляло трассировки напрямую в Jaeger по OTLP HTTP.
Надеюсь так можно.

Jaeger

Для просмотра трассировок был установлен Jaeger через Helm Chart.

Использовалась конфигурация All-in-One с одной репликой и хранением данных в памяти. Для лабораторной работы этого достаточно.

lab1/monitoring/jaeger/values.yaml

```bash
jaeger:
  enabled: true
  replicas: 1

  resources:
    requests:
      cpu: 100m
      memory: 128Mi
    limits:
      cpu: 500m
      memory: 512Mi
```


Jaeger принимает OTLP на порту 4318, а веб-интерфейс доступен на порту 16686.

Через kubectl get svc проверил что все порты доступны

В конфигурации приложения в начале мы указывали адрес:

http://jaeger.monitoring.svc.cluster.local:4318/v1/traces


Проверка трассировок

Я сумел попасть в UI Jaeger

![UI Jaeger](docs/screenshots/jaegerui.jpg)

После открытия Jaeger нажал кнопку задержки в приложении и нашёл соответствующую трассировку.

На графике отображался основной HTTP span и вложенный slow-dependency.

![Delay в Jaeger](docs/screenshots/jaegerdelay.jpg)

Было видно, что почти всё время выполнения запроса заняла именно операция с искусственной задержкой.

Затем нажал кнопку ошибки и проверил трассировку запроса /error. В Jaeger она отображалась со статусом ERROR.

![Error в Jaeger](docs/screenshots/jaegererror.jpg)

Таким образом, удалось увидеть, как OpenTelemetry передаёт информацию о выполнении запроса в Jaeger.

Часть 6. Alertmanager и Telegram

В последней части нужно было настроить алерты и отправку уведомлений о проблемах.

Alertmanager был включён как часть Helm-релиза Prometheus. В качестве subchart - соответственно для правил использовался файл lab1/monitoring/prometheus/values.yaml, в котором через serverFiles были описаны три alerting rules.

Я добавил в lab1/monitoring/prometheus/values.yaml:
```bash
serverFiles:
  alerting_rules.yml:
    groups:
      - name: fastapi-alerts
        interval: 15s
        rules:
          - alert: HighErrorRate
            expr: |
              (
                sum(rate(http_errors_total{job="fastapi"}[1m]))
                /
                clamp_min(sum(rate(http_requests_total{job="fastapi"}[1m])), 0.001)
              ) > 0.05
            for: 15s
            labels:
              severity: warning
            annotations:
              summary: "High HTTP error rate"
              description: "FastAPI error rate is above 5%."

          - alert: HighRequestRate
            expr: |
              sum(rate(http_requests_total{job="fastapi"}[1m])) > 2
            for: 15s
            labels:
              severity: warning
            annotations:
              summary: "High request rate"
              description: "FastAPI receives more than 2 requests per second."

          - alert: HighP95Latency
            expr: |
              histogram_quantile(
                0.95,
                sum by (le) (
                  rate(http_request_duration_seconds_bucket{job="fastapi"}[1m])
                )
              ) > 1
            for: 15s
            labels:
              severity: warning
            annotations:
              summary: "High p95 latency"
              description: "FastAPI p95 response time is above 1 second."

```

И сделал helm upgrade

1. HighErrorRate

Срабатывает, если доля ошибочных запросов превышает 5%.
```bash
(
  sum(rate(http_errors_total{job="fastapi"}[1m]))
  /
  clamp_min(sum(rate(http_requests_total{job="fastapi"}[1m])), 0.001)
) > 0.05
```

2. HighRequestRate

Срабатывает, если количество запросов превышает 2 запроса в секунду.
```bash
sum(rate(http_requests_total{job="fastapi"}[1m])) > 2
```
3. HighP95Latency

Срабатывает, если p95 времени ответа превышает одну секунду.
```bash
histogram_quantile(
  0.95,
  sum by (le) (
    rate(http_request_duration_seconds_bucket{job="fastapi"}[1m])
  )
) > 1
```
Для всех трёх правил был настроен период for: 15s. То есть условие должно сохраняться в течение 15 секунд, прежде чем алерт перейдёт в состояние FIRING.

Подключение Telegram

В качестве получателя уведомлений я решил использовать Telegram. Вряд ли в бигтехах используют именно тг в качестве ресивера, но мне лично это было бы удобно.

Сначала через BotFather создал бота, получил токен и Chat ID чата.

Токен бота был сохранён в Kubernetes Secret:

kubectl create secret generic alertmanager-telegram \
  -n monitoring \
  --from-literal=bot-token="$BOT_TOKEN"

В конфигурации Alertmanager был указан путь к файлу с токеном:

telegram_configs:
  - bot_token_file: /etc/alertmanager/secrets/bot-token
    chat_id: CHAT_ID
    send_resolved: true
    parse_mode: HTML

Сам Secret был подключён к Pod Alertmanager через дополнительный volume mount.

Таким образом, токен не пришлось записывать непосредственно в values.yaml и отправлять в GitHub.

Что в итоге я добавил в lab1/monitoring/prometheus/values.yaml:

```bash
alertmanager:
  enabled: true

  config:
    enabled: true

    global: {}

    route:
      receiver: telegram
      group_by:
        - alertname
      group_wait: 10s
      group_interval: 30s
      repeat_interval: 3h

    receivers:
      - name: telegram
        telegram_configs:
          - bot_token_file: /etc/alertmanager/secrets/bot-token
            chat_id: 890885511
            send_resolved: true
            parse_mode: HTML
            message: |
              {{ range .Alerts }}
              <b>{{ .Status | toUpper }}: {{ .Labels.alertname }}</b>
              {{ .Annotations.summary }}
              {{ .Annotations.description }}
              Severity: {{ .Labels.severity }}
              {{ end }}

  extraSecretMounts:
    - name: telegram-secret
      mountPath: /etc/alertmanager/secrets
      secretName: alertmanager-telegram
      readOnly: true
```
После изменения конфигурации выполнил обновление Helm-релиза Prometheus:
```bash
helm upgrade prometheus \
  oci://ghcr.io/prometheus-community/charts/prometheus \
  --version 31.0.2 \
  -n monitoring \
  -f lab1/monitoring/prometheus/values.yaml
```
Проверка Telegram

Сначала отправил тестовый алерт напрямую через API Alertmanager, чтобы проверить именно доставку уведомлений.

После этого тестовое сообщение успешно пришло в Telegram.

![Тестовое уведомление Telegram](docs/screenshots/tgtest.jpg)

Проверка трёх алертов

Затем я начал беспорядочно нажимать на все кнопки своего приложения в вебе и получил соответствующие алерты

![Алерты в Telegram](docs/screenshots/tgalerts.jpg)

В итоге все три алерта были успешно проверены. Уведомления приходили как при возникновении проблемы, так и после её устранения.

Часть 7. Итоговая проверка и сохранение проекта

После завершения настройки проверил состояние всех Pod:

kubectl get pods -A

Все основные компоненты находились в состоянии Running.

Также проверил постоянные хранилища:

kubectl get pvc -A

Все четыре PVC — Grafana, Prometheus, Loki и Alertmanager — находились в состоянии Bound.

Проверил установленные Helm-релизы:

helm list -A

Все основные релизы имели статус Deployed.

В результате в Kubernetes были развёрнуты:

FastAPI;

Prometheus;

Grafana;

Loki;

Promtail;

Jaeger;

Alertmanager.

Конфигурации и исходный код были сохранены в Git-репозитории ict-admin-labs и отправлены на GitHub.

Заключение

В ходе лабораторной работы м не удалось развернуть полноценную систему мониторинга для небольшого веб-приложения.

Было создано приложение на FastAPI, настроен сбор метрик через Prometheus, построен RED Dashboard в Grafana, организован централизованный сбор логов через Loki и Promtail, а также настроена трассировка запросов через OpenTelemetry и Jaeger.

В последней части был настроен Alertmanager с отправкой уведомлений в Telegram. Все три правила успешно сработали, а после прекращения искусственно созданных проблем пришли уведомления о восстановлении.

В общем полная наблюдаемая система. Мне очень понравилось выполнение данной лабораторной работы и я собой доволен. До этого не приходилось настраивать все полностью и с нуля.

Самой сложной частью оказалась настройка OpenTelemetry. До выполнения работы я сталкивался с трассировками и понимал что такое Trace, Span, но на этом всё. В остальном пришлось разбираться. Круто что можно визуализировать весь путь прохождение логов в удобной UI от Jaeger. 

В целом лабораторная оказалась довольно объёмной, но позволила на практике с нуля развернуть такую важную систему. Теперь стало гораздо понятнее, как метрики, логи и трассировки дополняют друг друга и как на их основе строится система оповещений.

