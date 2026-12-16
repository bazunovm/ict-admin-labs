# Lab 4 —  Elasticsearch

## Stack

- Kubernetes (k3s)
- Helm
- Elasticsearch 9.2.3
- Kibana 9.2.3
- Elastic Cloud on Kubernetes (ECK)
- Python / FastAPI
- Buildah
- Prometheus
- Grafana
- Elasticsearch Exporter
- Alertmanager

## 1. Elasticsearch Deployment

Я всё еще продолжаю работать на своём VPS - 2 cpu 4 ram.

Для централизованного хранения и обработки логов я развернул Elasticsearch моём кластере k3s, который я раскатывал в предудыщих лабах

Для управления и раскатки Elasticsearch и Kibana использовал Elastic Cloud on Kubernetes (ECK). Он позволит быстро и удобно поставить Elasticsearch и Kibana. Выбрал оператор еще потому что свежих helm для раскатки Elastic напрямую нет.

eck-operator-values.yaml:
```bash
replicaCount: 1

installCRDs: true

createClusterScopedResources: true

resources:
  requests:
    cpu: 100m
    memory: 150Mi
  limits:
    cpu: 500m
    memory: 512Mi
```
После установки оператора создал манифест Elasticsearch в каталоге `lab4/elasticsearch/`.

elasticsearch.yaml с уже новыми ресурсами от ECK:
```bash
apiVersion: elasticsearch.k8s.elastic.co/v1
kind: Elasticsearch
metadata:
  name: elasticsearch
  namespace: lab4
spec:
  version: 9.2.3

  nodeSets:
    - name: default
      count: 1

      config:
        node.store.allow_mmap: false

      podTemplate:
        spec:
          containers:
            - name: elasticsearch
              resources:
                requests:
                  memory: 1Gi
                  cpu: 250m
                limits:
                  memory: 1Gi
                  cpu: 1000m

      volumeClaimTemplates:
        - metadata:
            name: elasticsearch-data
          spec:
            accessModes:
              - ReadWriteOnce
            resources:
              requests:
                storage: 10Gi
```
В рамках лабораторной работы использовал конфигурацию с одной нодой Elasticsearch. Для хранения данных создал PersistentVolumeClaim размером 10 GiB.

Также настроил ограничения CPU и памяти, чтобы Elasticsearch не потреблял все ресурсы VPS.

После применения манифеста проверил состояние кластера:

```bash
kubectl get elasticsearch -n lab4
kubectl get pods -n lab4
```

Elasticsearch успешно запустился

Проверил состояние через API:

```http
GET _cluster/health
```

Кластер вернул статус `green`, все primary shards были назначены, неназначенных shards не было.

В лабораторной работе используется одна нода, поэтому полноценной отказоустойчивости нет. При переходе к проду или приближенному к реальной ситуации контуру потребовалось бы несколько Elasticsearch-нод и настройка репликации данных.

## 2. Kibana Deployment

А вот тут я столкнулся с большой проблемой которая поставила на паузу моё продвижение по лабе еще на несколько часов.

Ресурсы моего впс наконец закончились, даже учитывая что я отрубил несколько подов из предыдущих лаб.

Как только я начал раскатывать kibana (даже  ограничив ресурсы) память закончилась а cpu показывал 100%

Kubernetes api перестал отвечать и дела стали не очень.

Пришлось выделять swap на пару гигов и только тогда я смог достучаться до kubernetes api. Сразу отрубил Кибану - всё вернулось на места.

Был выбор между пробовать запустить кибану но с еще большей экономией ресурсов(но не факт что вообще что то поднимется) либо масштабироваться.

Я выбрал второе:)

В итоге я арендовал еще один впс с такими же ресами на почасовую оплату - где то 2 с лишним рубля за час. 

Зато теперь я смогу потренироваться со второй нодой в кластере k3s и немного приближу свой кластер к боевому контуру и мне кажется что это будет очень полезно. 

Вторая нода у меня будет чисто worker нодой на которую пока что приземлится только Кибана. 

Проблема 2ая - у двух моих впс нет private network, а пускать kubernetes трафик через публичные айпишники я бы не хотел, да и это небезопасно.

Поэтому я решил развернуть между ними wireguard и тем самым сделаю между ними приватную сеть.

Теперь общение между двумя нодами примерно будет выглядеть так:

1. Control Plane хочет отправить запрос к Pod Kibana, который находится на Worker-ноде.
2. Flannel определяет, что Pod находится на другой ноде, и инкапсулирует исходный пакет в VXLAN.
3. VXLAN-пакет отправляется через интерфейс wg0 на WireGuard-адрес Worker-ноды — 10.10.0.2.
4. WireGuard шифрует трафик и передаёт его через VPN-туннель по UDP-порту 51820.
5. На Worker-ноде WireGuard расшифровывает полученный пакет.
6. Flannel извлекает исходный пакет из VXLAN и доставляет его в Pod Kibana.

wireguard я развернул, два впс соединил

![wg1](docs/screenshots/wg1.jpg)

![wg2](docs/screenshots/wg2.jpg)

Далее поставил k3s agent на worker ноду и подключил к control ноде используя токен

![wg3](docs/screenshots/wg3.jpg)

После запуска Elasticsearch развернул Kibana с помощью ECK.

Перед этим дал лейбл воркер ноде и указал в kibana.yaml напрямую где деплоиться

Также отключил tls в последующем

Мой
kibana.yaml
```bash
apiVersion: kibana.k8s.elastic.co/v1
kind: Kibana
metadata:
  name: kibana
  namespace: lab4
spec:
  version: 9.2.3
  count: 1

  elasticsearchRef:
    name: elasticsearch

  http:
    tls:
      selfSignedCertificate:
        disabled: true

  podTemplate:
    spec:
      nodeSelector:
        workload: kibana

      containers:
        - name: kibana
          env:
            - name: NODE_OPTIONS
              value: "--max-old-space-size=768"
          resources:
            requests:
              memory: 1Gi
              cpu: 250m
            limits:
              memory: 1536Mi
              cpu: 1500m
```

![kibana deployed](docs/screenshots/kibanadeployed.jpg)


Затем создал Ingress для доступа к интерфейсу Kibana по адресу:

```text
http://kibana.local
```

ingress.yaml:
```bash
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: kibana
  namespace: lab4
spec:
  ingressClassName: traefik
  rules:
    - host: kibana.local
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: kibana-kb-http
                port:
                  number: 5601
```

После запуска проверил доступность интерфейса

Итак я в ui:

![kibana ui](docs/screenshots/kibanaui.jpg)

Проверяем статус:

![kibana health](docs/screenshots/kibanahealth.jpg)

Всё хорошо, статус green, идем дальше

## 3. Creating an Index and Mapping

Для хранения логов создал индекс `application-logs`.

(на скриншоте повторный запрос)
![index creating](docs/screenshots/indexcreating1.jpg)

Перед загрузкой данных настроил mapping полей:

| Field | Type |
|---|---|
| timestamp | date |
| level | keyword |
| service | keyword |
| message | text |
| trace_id | keyword |

Mapping позволяет Elasticsearch правильно обрабатывать даты, фильтровать логи по уровням и сервисам, выполнять полнотекстовый поиск по сообщениям и искать события по идентификатору трассировки.

Проверил созданный индекс через Dev Tools:

```http
GET application-logs/_mapping
GET application-logs/_count
```

## 4. Log Generator Application

Для генерации тестовых логов разработал (не я а мой очень умный коллега) небольшое приложение на Python с использованием FastAPI.

Исходный код приложения находится в:

```text
lab4/app/
├── Dockerfile
├── requirements.txt
├── src/
│   └── main.py
└── chart/
```

Приложение генерирует события с полями:

- `timestamp` — время события;
- `level` — уровень логирования (INFO, WARN, ERROR);
- `service` — название сервиса;
- `message` — текст сообщения;
- `trace_id` — идентификатор запроса.

Для отправки логов в Elasticsearch использовал Bulk API.

Приложение предоставляет несколько endpoints:

```text
GET  /health
POST /generate
```

Для сборки образа использовал Buildah:

```bash
buildah bud -t lab4-log-generator:1.0 \
  -f lab4/app/Dockerfile lab4/app
```

После сборки экспортировал образ и импортировал его во внутреннее хранилище containerd Kubernetes.

Для развёртывания приложения подготовил Helm chart.

Приложение работает внутри пространства имён `lab4`, а доступ к нему настроен через Ingress:

```text
http://logs.local/docs
```

Для подключения к Elasticsearch приложение использует Kubernetes Secret с учётными данными и Secret с CA-сертификатом.

![web](docs/screenshots/web1.jpg)

## 5. Sending Logs to Elasticsearch

После развёртывания приложения UI:

```text
http://logs.local/docs
```

Выполнил запрос для генерации 30 событий:

```http
POST /generate?count=30
```

Приложение сформировало логи и отправило их в Elasticsearch.

![web2](docs/screenshots/web2.jpg)


Проверил количество документов:

```http
GET application-logs/_count
```

![kibana count](docs/screenshots/kibanacount.jpg)

Их как раз 30 - столько, сколько я и отправил

Также проверил содержимое документов:

```http
GET application-logs/_search
```

![kibana search](docs/screenshots/kibanasearch.jpg)

После этого убедился, что события корректно сохраняются в Elasticsearch и содержат все необходимые поля.


Итак, вот наш индекс сейчас, в нём 30 документов:

![index 1](docs/screenshots/index1.jpg)

Все mapping нашего index:

![index 2](docs/screenshots/index2.jpg)

## 6. Searching Logs in Kibana

В Kibana создал Data View для индекса `application-logs` чтобы кибана могла корректно отображать наши логи

![kibana view](docs/screenshots/kibanaview.jpg)

Дальше идем в Discover

Здесь уже отображаются все логи нашего индекса

Проверил несколько вариантов поиска с помощью KQL:

Поиск ошибок:

```text
level: "ERROR"
```

![error](docs/screenshots/discover.jpg)

Поиск ошибок конкретного сервиса:

```text
level: "ERROR" AND service: "payment-service"
```

![errorservice](docs/screenshots/errorservice.jpg)

Полнотекстовый поиск по сообщению:

```text
message: "Database connection failed"
```

![message](docs/screenshots/message.jpg)


Поиск по идентификатору трассировки:

```text
trace_id: "32cc8..."
```

![trace](docs/screenshots/trace.jpg)

Также проверил фильтрацию по временным диапазонам.

## 7. Kibana Visualizations and Dashboard

Для визуализации логов использовал Kibana Lens.

Создал две визуализации:

1. Log events by level — распределение событий по уровням INFO, WARN и ERROR.
2. Log events by service — количество событий по каждому сервису.

После этого объединил визуализации в Dashboard:

```text
Application Logs Overview
```

![dashboard](docs/screenshots/dashboard.jpg)

Таким образом, получил простой интерфейс для анализа количества логов и распределения ошибок по сервисам.

## 8. ILM Policy and Rollover

Для автоматического управления жизненным циклом индексов настроил Index Lifecycle Management (ILM).

Создал политику `application-logs-policy`.

В политике настроил:

- Hot phase — активное хранение и запись логов.
- Rollover — создание нового индекса при достижении размера primary shard 5 MB или возраста индекса 1 день.
- Delete phase — удаление старых индексов после 3 дней.

![ilm](docs/screenshots/ilm.jpg)

Для проверки в рамках лабораторной работы использовал небольшие пороговые значения.

Создал Index Template `application-logs-template`, который автоматически применяет к новым индексам:

- Mapping полей.
- Количество primary shards — 1.
- Количество replica shards — 0.
- ILM policy.
- Rollover alias.

![template](docs/screenshots/template.jpg)

Для записи логов использовал alias:

```text
application-logs-write
```

Создал первый индекс:

```text
application-logs-000001
```

![creating](docs/screenshots/creating.jpg)

И настроил alias как write index.

Затем изменил конфигурацию FastAPI-приложения, чтобы оно отправляло логи не напрямую в конкретный индекс, а через alias.

Теперь из приложения логи отправляются на алиас

![sending](docs/screenshots/sending.jpg)

А новый индекс уже принял новые 30 документов

![new](docs/screenshots/new.jpg)


Не будем создавать реальные объёмы, поэтому вызовем rollover вручную:

```http
POST application-logs-write/_rollover
```
![rollover](docs/screenshots/rollover.jpg)

Elasticsearch создал новый индекс:

```text
application-logs-000002
```

После rollover alias автоматически переключился на новый индекс.

Проверил результат:

```http
GET _cat/indices?v
GET _cat/aliases?v
```

![new1](docs/screenshots/new1.jpg)

Алиас всё тот же, но логи идут уже в новый индекс

![alias](docs/screenshots/newalias.jpg)

Отправил дополнительно еще 45 документов и они ушли в новый индекс

![new3](docs/screenshots/new3.jpg)

Дополнительно создал Data View `Application Logs Rollover` с шаблоном:

```text
application-logs-*
```

Это позволило просматривать данные из обоих индексов в Kibana Discover.

![new4](docs/screenshots/new4.jpg)

Их тут 75 (30 со старого индекса и 45 еще с нового)


## 9. Elasticsearch Monitoring with Prometheus and Grafana

Для мониторинга Elasticsearch использовал уже развёрнутые в предыдущей лабораторной работе Prometheus и Grafana.

Развернул Elasticsearch Exporter

Exporter подключается к Elasticsearch по HTTPS с использованием CA-сертификата и учётных данных из Kubernetes Secret.

Для экспортера создал Deployment и Service:

```text
elasticsearch-exporter.lab4.svc.cluster.local:9114
```

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: elasticsearch-exporter
  namespace: lab4
spec:
  replicas: 1
  selector:
    matchLabels:
      app: elasticsearch-exporter
  template:
    metadata:
      labels:
        app: elasticsearch-exporter
    spec:
      nodeSelector:
        node-role.kubernetes.io/control-plane: "true"
      containers:
        - name: exporter
          image: quay.io/prometheuscommunity/elasticsearch-exporter:v1.11.0
          args:
            - --es.uri=https://elasticsearch-es-http:9200
            - --es.ca=/etc/elasticsearch-certs/ca.crt
            - --es.all
            - --es.indices
            - --collector.ilm
            - --es.timeout=10s
          ports:
            - name: metrics
              containerPort: 9114
          env:
            - name: ES_USERNAME
              value: elastic
            - name: ES_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: elasticsearch-es-elastic-user
                  key: elastic
          volumeMounts:
            - name: elasticsearch-certs
              mountPath: /etc/elasticsearch-certs
              readOnly: true
          resources:
            requests:
              cpu: 100m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 256Mi
      volumes:
        - name: elasticsearch-certs
          secret:
            secretName: elasticsearch-es-http-certs-public
---
apiVersion: v1
kind: Service
metadata:
  name: elasticsearch-exporter
  namespace: lab4
  labels:
    app: elasticsearch-exporter
spec:
  selector:
    app: elasticsearch-exporter
  ports:
    - name: metrics
      port: 9114
      targetPort: metrics

```
В конфигурацию Prometheus добавил новый scrape job:

```yaml
elasticsearch:
  enabled: true
  job_name: elasticsearch
  scrape_interval: 15s
  metrics_path: /metrics
  static_configs:
    - targets:
        - elasticsearch-exporter.lab4.svc.cluster.local:9114
```

После изменения конфигурации обновил Helm release Prometheus:

```bash
helm upgrade prometheus \
  oci://ghcr.io/prometheus-community/charts/prometheus \
  --version 31.0.2 \
  -n monitoring \
  -f lab1/monitoring/prometheus/values.yaml
```

Проверил получение метрик Elasticsearch через Prometheus.

В Grafana создал Dashboard:

```text
Elasticsearch Monitoring
```

Добавил панели для отображения:

- Состояния Elasticsearch Cluster.
- Использования JVM Heap.
- Количества Active Shards.
- Количества Unassigned Shards.
- Доступности Elasticsearch Exporter.

![grafana](docs/screenshots/grafana.jpg)

## 10. Alerting

Для контроля состояния Elasticsearch добавил три alert rules в конфигурацию Prometheus.

### ElasticsearchClusterRed

Срабатывает, если Elasticsearch Cluster переходит в состояние RED.

Это означает, что одна или несколько primary shards не назначены и часть данных может быть недоступна.

### ElasticsearchHighJvmHeap

Срабатывает, если использование JVM Heap превышает 85% в течение 5 минут.

Высокое использование Heap может привести к частым Garbage Collection, увеличению задержек и проблемам с производительностью Elasticsearch.

### ElasticsearchExporterDown

Срабатывает, если Prometheus не может получать метрики от Elasticsearch Exporter в течение 1 минуты.

Это позволяет обнаружить проблемы с доступностью экспортера или сбором метрик.

Для доставки уведомлений использовал существующую конфигурацию Alertmanager с Telegram.

Всё это я внёс в /lab1/monitoring/prometheus/values.yaml к остальным алертам

```bash
- name: elasticsearch-alerts
        rules:
          - alert: ElasticsearchClusterRed
            expr: elasticsearch_cluster_health_status{color="red"} == 1
            for: 1m
            labels:
              severity: critical
            annotations:
              summary: "Elasticsearch cluster is RED"
              description: "At least one primary shard is unassigned. Elasticsearch data may be unavailable."

          - alert: ElasticsearchHighJvmHeap
            expr: |
              100 *
              elasticsearch_jvm_memory_used_bytes{area="heap"}
              /
              elasticsearch_jvm_memory_max_bytes{area="heap"} > 85
            for: 5m
            labels:
              severity: warning
            annotations:
              summary: "Elasticsearch JVM heap usage is high"
              description: "JVM heap usage has remained above 85% for 5 minutes."

          - alert: ElasticsearchExporterDown
            expr: up{job="elasticsearch"} == 0
            for: 1m
            labels:
              severity: critical
            annotations:
              summary: "Elasticsearch exporter is unavailable"
              description: "Prometheus cannot scrape Elasticsearch metrics."
```
Проверил работу алертинга экспериментально: временно остановил Elasticsearch Exporter:

```bash
kubectl scale deployment elasticsearch-exporter \
  -n lab4 --replicas=0
```

После этого Prometheus перестал получать метрики, и алерт `ElasticsearchExporterDown` перешёл в состояние Firing.

Уведомление успешно поступило в Telegram

![tg](docs/screenshots/tg.jpg)

После проверки восстановил exporter:

```bash
kubectl scale deployment elasticsearch-exporter \
  -n lab4 --replicas=1
```

Убедился, что exporter снова работает и метрики поступают в Prometheus.

## Conclusion

В ходе лабораторной работы я развернул Elasticsearch и Kibana в Kubernetes, настроил централизованное хранение логов и разработал приложение для генерации тестовых событий.

Научился создавать индексы и mapping, выполнять поиск и фильтрацию логов через Kibana, строить визуализации и Dashboard.

Также настроил ILM policy, Index Template и rollover alias, проверил создание нового индекса и переключение записи между индексами.

В завершение подключил Elasticsearch Exporter к Prometheus, создал Dashboard в Grafana и настроил alert rules с отправкой уведомлений в Telegram.

В результате получил работающий стенд для сбора, хранения, анализа и мониторинга логов приложений. Это было очень полезно и интересно.