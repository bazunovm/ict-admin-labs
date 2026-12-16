# Lab 3 — Databases

## Цель работы

Целью лабораторной работы является изучение принципов репликации баз данных, отказоустойчивости и мониторинга PostgreSQL в Kubernetes.

В ходе работы необходимо было развернуть PostgreSQL с использованием Primary-Replica архитектуры, настроить потоковую репликацию, проверить передачу данных между узлами, создать нагрузку и исследовать задержку репликации.

Отдельное внимание уделялось отказоустойчивости: необходимо было остановить основной узел, выполнить переключение на реплику и проверить восстановление работы приложения.

Также в рамках работы были рассмотрены CAP theorem и мониторинг PostgreSQL с помощью Prometheus, Grafana и Alertmanager.

## Используемый стек

- **Kubernetes (k3s)** 
- **Helm** 
- **PostgreSQL 18** 
- **Bitnami PostgreSQL Helm Chart**
- **Python / FastAPI** 
- **Buildah**  
- **Prometheus**
- **postgres_exporter**
- **Grafana** 
- **Alertmanager**

Я всё ещё продолжаю выполнять лабы на своём VPS с Ubuntu 2 CPU 4 RAM

## 1. Подготовка окружения

После предыдущих лаб я заметил что свободной памяти у меня осталось ой как немного поэтому временно стопаю некоторые поды 

![Stopping pods](docs/screenshots/stoppingpods.jpg)

Для выполнения лабораторной работы был создан отдельный namespace `lab3`, в котором размещаются все ресурсы приложения и базы данных.

```bash
kubectl create namespace lab3
```

Для удобства структура проекта была разделена на несколько каталогов:

```text
lab3/
├── app/
│   ├── Dockerfile
│   ├── main.py
│   ├── requirements.txt
│   └── ingress.yaml
│
├── app-chart/
│   ├── Chart.yaml
│   ├── values.yaml
│   └── templates/
|       ├── ingress.yaml
│       ├── deployment.yaml
│       └── service.yaml
|        
│
├── postgres/
│   └── values.yaml
│
└── docs/screenshots
```

В качестве системы хранения данных используется стандартный StorageClass `local-path`, доступный в установленном k3s-кластере.

## 2. Развертывание PostgreSQL с помощью Helm

Для развертывания базы данных был выбран готовый Helm Chart от Bitnami.

Такой вариант позволяет использовать готовые механизмы настройки PostgreSQL, включая создание пользователей, настройку репликации, создание сервисов и подключение постоянного хранилища.

Перед установкой были изучены некоторые параметры Helm Chart:

```bash
helm show chart oci://registry-1.docker.io/bitnamicharts/postgresql

helm show values oci://registry-1.docker.io/bitnamicharts/postgresql \
  > /tmp/postgresql-default-values.yaml
```

Использовалась версия Chart `18.12.34`, версия PostgreSQL — `18.7.0`.

### Настройка values.yaml

Для развертывания двух узлов была выбрана архитектура `replication`.

Основные параметры нашего values.yaml:

```yaml
architecture: replication

auth:
  enablePostgresUser: true
  username: labuser
  database: labdb
  replicationUsername: repl_user
  metricsUsername: postgres_exporter
  existingSecret: postgres-credentials
  secretKeys:
    adminPasswordKey: postgres-password
    userPasswordKey: password
    replicationPasswordKey: replication-password
    metricsPasswordKey: metrics-password

replication:
  synchronousCommit: "off"
  numSynchronousReplicas: 0

primary:
  resourcesPreset: nano
  persistence:
    enabled: true
    storageClass: local-path
    size: 2Gi

readReplicas:
  replicaCount: 1
  resourcesPreset: nano
  persistence:
    enabled: true
    storageClass: local-path
    size: 2Gi

metrics:
  enabled: true
  resourcesPreset: nano
```

Создаем наши будущие креды в Kubernetes secrets:
```bash
kubectl create secret generic postgres-credentials -n lab3 \
  --from-literal=postgres-password="$(openssl rand -hex 16)" \
  --from-literal=password="$(openssl rand -hex 16)" \
  --from-literal=replication-password="$(openssl rand -hex 16)" \
  --from-literal=metrics-password="$(openssl rand -hex 16
```

Их мы и укажем в нашем кастомном values для раскатки чарта

Также не забудем ограничить хранилища на 2 гига.

В конфигурации используется асинхронная репликация. Это означает, что Primary не ожидает подтверждения применения каждой транзакции на Replica перед завершением записи.


Установка PostgreSQL выполнялась командой:

```bash
helm install lab3-postgres \
  oci://registry-1.docker.io/bitnamicharts/postgresql \
  --version 18.12.34 \
  -n lab3 \
  -f lab3/postgres/values.yaml
```
![Postgres after helm](docs/screenshots/postgresafterhelm.jpg)

postgresafterhelm

После установки были созданы два StatefulSet:

- `lab3-postgres-postgresql-primary` — основной узел.
- `lab3-postgres-postgresql-read` — реплика.

Для каждого узла был создан отдельный PVC размером 2 GiB.

Также Chart создал Kubernetes Services для подключения к Primary, Replica и их метрикам.

Exporter здесь встроенный, что очень удобно для будущей настройки мониторинга

Оба PostgreSQL Pod перешли в состояние Running.

### Проверка потоковой репликации

Для проверки подключения реплики к основному узлу была использована системная таблица `pg_stat_replication`.

На Primary выполнил запрос:

```sql
SELECT
    client_addr,
    state,
    sync_state,
    sent_lsn,
    write_lsn,
    flush_lsn,
    replay_lsn
FROM pg_stat_replication;
```

В результате было обнаружено активное соединение с репликой.

Состояние соединения — `streaming`, тип репликации — `async`.

![Postgres after helm](docs/screenshots/replica_state.jpg)

На Replica дополнительно проверил:

```sql
SELECT
    pg_is_in_recovery(),
    pg_last_wal_receive_lsn(),
    pg_last_wal_replay_lsn();
```

Значение `pg_is_in_recovery() = true` подтверждает, что сервер находится в режиме восстановления и работает как реплика.

Для проверки передачи пользовательских данных на Primary была создана таблица:

```sql
CREATE TABLE replication_test (
    id SERIAL PRIMARY KEY,
    message TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

После этого была добавлена тестовая запись:

```sql
INSERT INTO replication_test (message)
VALUES ('Hello from Primary');
```

При выполнении аналогичного SELECT-запроса на Replica запись присутствовала.

![Hello from primary](docs/screenshots/hellofromprimary.jpg)

Также была проверена невозможность записи непосредственно в реплику: попытка INSERT завершилась ошибкой `cannot execute INSERT in a read-only transaction`.

![Try to insert in replica](docs/screenshots/insertinreplica.jpg)

Таким образом, удалось подтвердить, что запись выполняется на Primary, а изменения передаются на Replica через потоковую репликацию.

## 3. Разработка тестового приложения

Для проверки работы базы данных мы (он) разработали небольшое веб-приложение на FastAPI.

Приложение предоставляет простой интерфейс, через который можно выполнять операции с базой данных.

Основные функции:

- **Create record** — добавление записи в Primary.
- **Records** — получение записей с Replica.
- **Pour in load** — массовая вставка тестовых данных.
- **Health check** — проверка доступности обоих узлов и определение их текущих ролей.

Для подключения к базе данных используются переменные окружения:

- `DB_NAME` — имя базы данных.
- `DB_USER` — пользователь PostgreSQL.
- `DB_PASSWORD` — пароль пользователя.
- `DB_PORT` — порт PostgreSQL.
- `PRIMARY_DB_HOST` — адрес основного узла.
- `REPLICA_DB_HOST` — адрес реплики.

Благодаря такому подходу адреса серверов не зашиты непосредственно в исходный код приложения.

Логика работы приложения следующая:

1. При создании записи приложение подключается к Primary.
2. При получении списка записей запрос направляется на Replica.
3. При массовой вставке приложение генерирует заданное количество записей и сохраняет их на Primary.
4. После этого изменения становятся доступны на Replica по мере применения WAL.

### Сборка Docker-образа

Для приложения был создан Dockerfile:

```dockerfile
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Сборка образа выполнялась снова с помощью Buildah:

```bash
buildah bud -t lab3-app:1.0 .
```

После сборки образ был экспортирован в Docker archive и импортирован в containerd:

```bash
buildah push localhost/lab3-app:1.0 \
  docker-archive:/tmp/lab3-app.tar:lab3-app:1.0

k3s ctr images import /tmp/lab3-app.tar
```

Это позволило использовать локально собранный образ непосредственно в Kubernetes без необходимости загружать его во внешний Container Registry.

### Развертывание приложения через Helm

Для приложения был создан собственный Helm Chart `lab3-app`.

В `values.yaml` были вынесены параметры образа, количество реплик, настройки сервиса, подключения к PostgreSQL и ограничения ресурсов.

```bash
replicaCount: 1

image:
  repository: docker.io/library/lab3-app
  tag: "1.0"
  pullPolicy: IfNotPresent

service:
  type: ClusterIP
  port: 80
  targetPort: 8000

database:
  name: labdb
  user: labuser
  port: 5432
  primaryHost: lab3-postgres-postgresql-primary.lab3.svc.cluster.local
  replicaHost: lab3-postgres-postgresql-read.lab3.svc.cluster.local
  existingSecret: postgres-credentials
  passwordKey: password

resources:
  requests:
    cpu: 50m
    memory: 64Mi
  limits:
    cpu: 300m
    memory: 256Mi
```

В Deployment через `secretKeyRef` передается пароль пользователя базы данных из ранее созданного Secret.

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
        - name: app
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          imagePullPolicy: {{ .Values.image.pullPolicy }}
          ports:
            - name: http
              containerPort: {{ .Values.service.targetPort }}
              protocol: TCP
          env:
            - name: DB_NAME
              value: {{ .Values.database.name | quote }}
            - name: DB_USER
              value: {{ .Values.database.user | quote }}
            - name: DB_PORT
              value: {{ .Values.database.port | quote }}
            - name: PRIMARY_DB_HOST
              value: {{ .Values.database.primaryHost | quote }}
            - name: REPLICA_DB_HOST
              value: {{ .Values.database.replicaHost | quote }}
            - name: DB_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: {{ .Values.database.existingSecret }}
                  key: {{ .Values.database.passwordKey }}
          resources:
            {{- toYaml .Values.resources | nindent 12 }}
```
Установка приложения:

```bash
helm install lab3-app lab3/app-chart -n lab3
```

Для доступа к приложению был создан отдельный Ingress с использованием уже установленного Traefik.

В качестве доменного имени использовался `lab3.local`.

После настройки локального hosts-файла приложение стало доступно по адресу:

```text
http://lab3.local
```

В результате получилось веб-приложение c возможностью создавать записи по одной или создавать нагрузку и просматривать записи.

![Web](docs/screenshots/web.jpg)

## 4. Исследование задержки репликации (Replication Lag)

Следующим этапом было исследование задержки между основным сервером и репликой.

Поскольку используется асинхронная репликация, изменения могут появляться на Replica не мгновенно.

Для начала была проверена текущая задержка:

```sql
SELECT
    client_addr,
    state,
    sync_state,
    pg_wal_lsn_diff(sent_lsn, replay_lsn)
        AS replication_lag_bytes
FROM pg_stat_replication;
```

На момент первоначальной проверки значение задержки составляло 0 байт.

Я пошел в веб интерфейс и нагрузил базу сначала 100 запросами, lag не появился, затем 1000 и даже 10000, но лага всё еще не было

### Создание искусственной задержки

Поэтому для демонстрации отставания реплики была использована функция PostgreSQL:

```sql
SELECT pg_wal_replay_pause();
```

Она приостанавливает применение полученных WAL-записей на Replica.

После этого через веб-приложение была запущена массовая вставка 10 000 записей.

Для этого использовалась функция `Pour in load`.

В результате количество записей на Primary увеличилось, а Replica продолжала отображать предыдущее состояние базы данных.

![Replication lag](docs/screenshots/replication_lag.jpg)

Проверка количества записей выполнялась следующим запросом:

```sql
SELECT COUNT(*) FROM replication_test;
```

На Primary было 61 017 записей, а на Replica — 51 017.

![Replication lag2](docs/screenshots/replication_lag2.jpg)

Таким образом, разница составила наши созданные 10 000 записей.

Дополнительно на Primary была проверена разница между отправленным и примененным WAL:

```sql
SELECT
    pg_wal_lsn_diff(sent_lsn, replay_lsn)
        AS replication_lag_bytes
FROM pg_stat_replication;
```

В ходе эксперимента отставание составило приблизительно 1599 KiB WAL.

При такой паузе праймари продолжает передавать новые записи в WAL, однако реплика приостанавливает внесение новых данных согласно WAL

### Восстановление репликации

После завершения эксперимента применение WAL было возобновлено:

```sql
SELECT pg_wal_replay_resume();
```

Через некоторое время Replica догнала Primary.

Количество записей на обоих узлах снова совпало — 61 017.

![Wal resume](docs/screenshots/wal_resume.jpg)

### Вывод по эксперименту

Эксперимент показал, что при использовании асинхронной репликации между основным сервером и репликой может возникать временное расхождение данных.

Это особенно важно при использовании Replica для чтения: приложение может получить устаревшие данные.

Также при аварийном переключении на реплику существует риск потери последних транзакций, если они еще не успели примениться на новом основном узле.
## 5. CAP theorem

В рамках работы была рассмотрена теорема CAP и ее применение к архитектуре PostgreSQL Primary-Replica.

CAP включает три свойства:

- **Consistency (согласованность)** — все клиенты должны видеть согласованные данные.
- **Availability (доступность)** — каждый запрос к работающей системе должен получать ответ.
- **Partition Tolerance (устойчивость к разделению сети)** — система должна продолжать работу при потере связи между отдельными узлами.

Согласно CAP theorem, при сетевом разделении невозможно одновременно гарантировать полную согласованность и доступность.

### Пример на нашей архитектуре

В нашей системе все операции записи направляются на Primary, а чтение выполняется с Replica.

При нормальной работе изменения передаются через потоковую репликацию.

Однако если между Primary и Replica произойдет сетевое разделение, возможны два варианта поведения.

**Вариант 1 — приоритет доступности (Availability).**

Primary продолжает принимать записи, даже если Replica временно недоступна.

Преимущество — приложение может продолжать работу.

Недостаток — Replica перестает получать актуальные изменения. Если произойдет аварийное переключение на устаревшую реплику, часть последних записей может быть потеряна. А также наше приложение которое читает данные с Replica перестаёт отображать консистентные данные.

**Вариант 2 — приоритет согласованности (Consistency).**

Система ограничивает операции, для которых невозможно гарантировать актуальность данных.

Например, можно запретить чтение с Replica при отсутствии подтвержденной репликации или приостановить запись до восстановления необходимой связи.

Преимущество — снижается вероятность выдачи устаревших данных.

Недостаток — доступность приложения уменьшается, а ожидание подтверждений может увеличить задержку операций.

### Вывод по CAP

В нашей конфигурации используется асинхронная репликация, поэтому основной акцент сделан на доступности и производительности записи (Availability)

Даже в условиях когда Replica перестает следовать за primary и выдавать консистентные данные в список записей в интерфейсе, пользователь всё равно имеет доступ к интерфейсу, записи новых строк и просмотру имеющихся. Наша система сделала уклон в доступность.

## 6. Отказоустойчивость и Failover

Следующим этапом была проверка поведения системы при отказе основного узла PostgreSQL.

В качестве сценария отказа было выбрано полное отключение StatefulSet, отвечающего за первоначальный Primary.

Перед экспериментом были проверены роли обоих серверов:

- Primary — `pg_is_in_recovery() = false`.
- Replica — `pg_is_in_recovery() = true`.

### Остановка Primary

Для имитации отказа основной сервер был остановлен:

```bash
kubectl scale statefulset lab3-postgres-postgresql-primary \
  -n lab3 --replicas=0
```

![Primary_off](docs/screenshots/primary_off.jpg)

При этом! PVC который был закреплен за primary остался. Это важно для дальнейшего восстановления.

После остановки основного узла была выполнена попытка создать запись через веб-приложение.

Операция завершилась ошибкой подключения к базе данных (`connection timeout expired`).

![Web_cannot_create](docs/screenshots/web_cannot_create.jpg)

Это подтвердило, что приложение не выполняет автоматическое переключение на Replica.

### Promotion Replica

Для восстановления работы базы данных бывшая Replica была повышена до Primary.

Для этого использовалась функция:

```sql
SELECT pg_promote(wait => true);
```

После выполнения команды была проверена роль сервера:

```sql
SELECT pg_is_in_recovery();
```

Результат `false` подтвердил, что узел больше не находится в режиме восстановления и теперь работает как Primary.

![Replica promotion](docs/screenshots/replica_promotion.jpg)

В этот момент в вею интерфейсе всё еще нет возможности создать запись тк Service primary всё еще смотрит на старый отколюченный под primary. Однако я создал запись руками через консоль и веб интерфейсе уже можно её наблюдать

![Write after promotion](docs/screenshots/write_after_promotion.jpg)


### Переключение приложения на новый Primary

После promotion необходимо было изменить маршрутизацию подключений.

Для этого Kubernetes Service `lab3-postgres-postgresql-primary` был переключен на Pod бывшей Replica.

Таким образом, приложение продолжило использовать прежнее DNS-имя сервиса, но запросы уже направлялись на новый основной сервер.

![Service switch](docs/screenshots/service_switch.jpg)

После переключения через веб-интерфейс была успешно создана новая запись.

![Web create](docs/screenshots/web_create.jpg)

Это подтвердило восстановление возможности записи в базу данных.

### Возвращение старого Primary

После проверки failover было необходимо вернуть первоначальный Primary в кластер в качестве реплики.

Просто запускать старый сервер с прежними данными было нельзя, поскольку после promotion новый Primary уже начал формировать собственную историю WAL.

После Failover новый Primary уже принял две новые записи (61050 и 61051). Старый Primary их не содержит. Если просто выполнить scale --replicas=1, мы рискуем получить два независимых Primary — split-brain.

Поэтому мы сделаем старый primary новой репликой, а старую реплику уже сделали новым primary

Я отредактировал старый StatefulSet на режим реплики с указанием нового Primary:

```bash
kubectl set env statefulset/lab3-postgres-postgresql-primary \
  -n lab3 \
  POSTGRES_REPLICATION_MODE=slave \
  POSTGRES_MASTER_HOST=lab3-postgres-postgresql-primary \
  POSTGRES_MASTER_PORT_NUMBER=5432
```

После этого старый PVC был пересоздан, чтобы PostgreSQL смог получить актуальную копию данных от нового Primary с помощью `pg_basebackup`.

После этого Kubernetes Service read свитчнули на под primary(который теперь реплика).

У нас получилась интересная ситуация - сервис read смотрит на primary а сервис primary смотрит на read. Выглядит криво, но технически работает.

После
```bash
kubectl scale statefulset lab3-postgres-postgresql-primary \
  -n lab3 --replicas=0
```

Под праймари должен был подключиться к настоящему праймари и начать recovery. Он должен был стать репликой и подтянуть все данные в свой новый пустой PVC.

Но я столкнулся с небольшой ошибкой

![Error](docs/screenshots/error1.jpg)

В текущем pg_hba.conf есть правила для обычных подключений:
host all all 0.0.0.0/0 md5
Но PostgreSQL рассматривает физическую репликацию отдельно: для неё база указывается специальным ключевым словом replication. Поэтому существующее правило не подходит.
Сделаем отдельное правило:
host replication repl_user 10.42.0.0/24 md5

![Adding rule](docs/screenshots/adding_rule.jpg)

После этого репликация пошла

![Replication started](docs/screenshots/replication_started.jpg)

После завершения инициализации старый сервер перешел в режим standby и начал получать WAL от нового Primary.

![streaming_ok](docs/screenshots/streaming_ok.jpg)

Проверка ролей показала:

- новый Primary — `pg_is_in_recovery() = false`
- бывший Primary — `pg_is_in_recovery() = true`

После этого Kubernetes Service для чтения был направлен на фактическую реплику.

### Вывод по Failover

В ходе эксперимента удалось вручную выполнить переключение с отказавшего Primary на Replica, восстановить запись через приложение и вернуть старый сервер в кластер уже в качестве реплики.

Эксперимент показал, что само наличие реплики не обеспечивает автоматическую отказоустойчивость.

В данной работе переключение выполнялось вручную: promotion, изменение Service и повторная инициализация старого узла.

В production-среде для автоматизации подобных процессов можно использовать Patroni, repmgr, CloudNativePG или pg_auto_failover.

Также важно исключать ситуацию split-brain, при которой два сервера одновременно считают себя основными.

## 7. Мониторинг PostgreSQL

Для мониторинга PostgreSQL был использован уже развернутый в Kubernetes стек Prometheus и Grafana.

В Helm Chart PostgreSQL изначально была включена поддержка метрик:

```yaml
metrics:
  enabled: true
  resourcesPreset: nano
```

Для экспорта метрик использовался `postgres_exporter`.

В результате были созданы два отдельных Kubernetes Service:

- `lab3-postgres-postgresql-primary-metrics`;
- `lab3-postgres-postgresql-read-metrics`.

Они предоставляют метрики PostgreSQL на порту `9187`.

### Настройка Prometheus

В конфигурацию Prometheus были добавлены два scrape job:

```yaml
postgres-primary:
  enabled: true
  job_name: postgres-primary
  scrape_interval: 15s
  metrics_path: /metrics
  static_configs:
    - targets:
        - lab3-postgres-postgresql-read-metrics.lab3.svc.cluster.local:9187

postgres-replica:
  enabled: true
  job_name: postgres-replica
  scrape_interval: 15s
  metrics_path: /metrics
  static_configs:
    - targets:
        - lab3-postgres-postgresql-primary-metrics.lab3.svc.cluster.local:9187
```

Адреса были указаны с учетом фактического расположения ролей после ручного failover.

После изменения конфигурации был выполнен Helm upgrade существующего релиза Prometheus.

```bash
helm upgrade prometheus \
  oci://ghcr.io/prometheus-community/charts/prometheus \
  --version 31.0.2 \
  -n monitoring \
  -f lab1/monitoring/prometheus/values.yaml
```

После обновления конфигурации проверил доступность целей через Prometheus API.

Оба PostgreSQL target получили статус `up`.

### Проверка метрик

Для проверки состояния PostgreSQL использовались следующие метрики:

| Метрика | Назначение |
|---|---|
| `pg_up` | Доступность PostgreSQL |
| `pg_replication_is_replica` | Определение роли узла |
| `pg_replication_lag_seconds` | Задержка репликации |
| `pg_database_size_bytes` | Размер базы данных |


Также я зашёл в Grafana и сделал новый Dashboard


![grafana dashboard](docs/screenshots/dashboard.jpg)
Здесь у меня:

- Postgres status  - подняты ли праймари и реплика
- Roles - распределение ролей (кто праймари а кто реплика)
- Replication Lag - есть ли лаг сейчас
- Database size - размер бд 
- Transactions per sec - операции в секунду

### Настройка алертов

В конфигурацию Prometheus были добавлены три правила мониторинга.

**1. PostgreSQLExporterDown**

```yaml
- alert: PostgreSQLExporterDown
  expr: up{job=~"postgres-primary|postgres-replica"} == 0
  for: 1m
  labels:
    severity: critical
  annotations:
    summary: "PostgreSQL exporter is unavailable"
    description: "Prometheus cannot scrape a PostgreSQL metrics endpoint."
```

Данное правило отслеживает недоступность exporter или соответствующего target.

**2. PostgreSQLReplicationLagHigh**

```yaml
- alert: PostgreSQLReplicationLagHigh
  expr: pg_replication_lag_seconds{job="postgres-replica"} > 5
  for: 1m
  labels:
    severity: warning
  annotations:
    summary: "PostgreSQL replication lag is high"
    description: "Replica replication lag has exceeded 5 seconds for 1 minute."
```

Алерт срабатывает, если задержка репликации превышает 5 секунд в течение одной минуты.

Это позволяет обнаружить ситуацию, когда реплика не успевает применять изменения с основного сервера.

**3. PostgreSQLReplicaRoleLost**

```yaml
- alert: PostgreSQLReplicaRoleLost
  expr: pg_replication_is_replica{job="postgres-replica"} == 0
  for: 30s
  labels:
    severity: critical
  annotations:
    summary: "PostgreSQL replica lost its standby role"
    description: "The PostgreSQL node monitored as replica is no longer in recovery mode."
```

Данное правило позволяет обнаружить ситуацию, когда узел, который должен работать как Replica, перестал находиться в режиме восстановления.

### Проверка алертов и Telegram

После настройки правил была выполнена проверка их загрузки через Prometheus API.

Все три правила присутствовали в группе `postgres-alerts`.

Для проверки алерта `PostgreSQLReplicationLagHigh` была повторно приостановлена обработка WAL на Replica.

После этого на Primary была создана дополнительная нагрузка с помощью массовой вставки записей.

В результате задержка репликации превысила установленный порог, и Prometheus обнаружил условие срабатывания алерта.

Повышение lag:

![alert1](docs/screenshots/alert1.jpg)


Alertmanager обработал событие и отправил уведомление в Telegram.

![alert2](docs/screenshots/alert2.jpg)

После проверки обработка WAL была возобновлена, а Replica догнала Primary.

Таким образом, удалось проверить не только сбор метрик, но и полный путь уведомления: PostgreSQL → postgres_exporter → Prometheus → Alertmanager → Telegram.

## 9. Вывод

В ходе лабораторной работы я развернул PostgreSQL с использованием Helm и настроил архитектуру Primary-Replica в Kubernetes.

Удалось разобраться с принципом потоковой репликации PostgreSQL, проверить передачу данных через WAL и убедиться, что Replica работает в режиме read-only.

Отдельно был проведен эксперимент с искусственной задержкой репликации. Для этого была приостановлена обработка WAL на реплике, после чего на основном сервере была создана дополнительная нагрузка. В результате удалось увидеть расхождение данных и измерить отставание в байтах.

Также был рассмотрен CAP theorem и его применение к архитектуре с асинхронной репликацией.

В ходе проверки отказоустойчивости я остановил основной сервер, повысил Replica до Primary, переключил Kubernetes Service и восстановил работу приложения. После этого старый Primary был повторно инициализирован и возвращен в кластер в качестве реплики.

В заключительной части работы был настроен мониторинг PostgreSQL с использованием Prometheus и Grafana. Были добавлены метрики, Dashboard и три правила оповещения. Дополнительно проверена отправка уведомлений в Telegram при превышении порога задержки репликации.

В результате удалось получить практический опыт развертывания PostgreSQL в Kubernetes, настройки репликации, ручного failover, восстановления узла и мониторинга состояния базы данных.

Работа также показала, что наличие реплики само по себе не гарантирует автоматическую отказоустойчивость: для полноценного production-решения необходим отдельный механизм управления ролями, обнаружения отказов и переключения между узлами.