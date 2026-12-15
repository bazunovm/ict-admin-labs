# Отчёт ЛР2

## Цель работы

Целью этой лабораторной работы было изучить работу Apache Kafka и научиться использовать её для организации асинхронного взаимодействия между микросервисами в Kubernetes.

В рамках работы требовалось развернуть Kafka, создать два приложения для отправки и получения сообщений, изучить работу топиков, партиций и Consumer Groups, а также настроить мониторинг Kafka (я это сделал с помощью Prometheus и Grafana).

Мой стек на эту лаборатороную

- K3s, Helm
- FastAPI
- Prometheus
- Grafana
- Kafka(KRaft), Strimzi Operator, Kafka Exporter

Продолжу выполнять работу на уже созданном в прошлой лабе кластере k3s.


## Часть 1. Развёртывание Kafka в Kubernetes

Для начала необходимо было развернуть Kafka внутри Kubernetes-кластера.

Для этого я использовал **Strimzi** — Kubernetes Operator, который позволяет управлять Kafka с помощью YAML-манифестов. Вместо ручной установки и настройки отдельных компонентов можно описывать желаемую конфигурацию в Kubernetes-ресурсах, а Operator самостоятельно приводит кластер к нужному состоянию.

Сначала был установлен Strimzi Operator с помощью публичного чарта Helm. После установки он начал отслеживать ресурсы Kafka в namespace `lab2`.

```bash
replicas: 1
watchAnyNamespace: false
watchNamespaces: []
```

После установки в Kubernetes появилось несколько новых типов ресурсов.

Основные из них:

Deployment — запускает сам Strimzi Cluster Operator. Это основной компонент, который следит за состоянием Kafka-кластера и управляет его жизненным циклом.

CustomResourceDefinition (CRD) — добавляет в Kubernetes новые типы ресурсов, например Kafka, KafkaNodePool, KafkaTopic и KafkaUser. Благодаря этому Kafka можно настраивать через обычные YAML-манифесты, как и другие Kubernetes-объекты.

ServiceAccount — учётная запись, от имени которой работает Operator.

ClusterRole и Role — определяют, какие действия Operator может выполнять в Kubernetes.

ClusterRoleBinding и RoleBinding — связывают права доступа с ServiceAccount.

ConfigMap — хранит конфигурационные параметры Operator.

После установки Operator начал отслеживать ресурсы Kafka в namespace lab2.

Основная задача Strimzi Operator — следить за тем, чтобы фактическое состояние Kafka соответствовало конфигурации, описанной в YAML-манифестах. Например, если я создаю ресурс Kafka, Operator самостоятельно создаёт необходимые компоненты кластера, а при изменении конфигурации применяет соответствующие изменения.

Таким образом, Strimzi позволяет управлять Kafka декларативно, используя привычные механизмы Kubernetes.

Далее я создал Kafka-кластер с помощью ресурса `KafkaNodePool` и конфигурации `Kafka`.

kafka-cluster.yaml:
```bash
apiVersion: kafka.strimzi.io/v1
kind: KafkaNodePool
metadata:
  name: dual-role
  namespace: lab2
  labels:
    strimzi.io/cluster: my-cluster
spec:
  replicas: 1
  roles:
    - controller
    - broker
  storage:
    type: jbod
    volumes:
      - id: 0
        type: persistent-claim
        size: 8Gi
        kraftMetadata: shared
  resources:
    requests:
      memory: 512Mi
      cpu: 250m
    limits:
      memory: 1Gi
      cpu: "1"
---
apiVersion: kafka.strimzi.io/v1
kind: Kafka
metadata:
  name: my-cluster
  namespace: lab2
spec:
  kafka:
    version: 4.3.2
    metadataVersion: 4.3-IV0
    listeners:
      - name: plain
        port: 9092
        type: internal
        tls: false
    config:
      offsets.topic.replication.factor: 1
      transaction.state.log.replication.factor: 1
      transaction.state.log.min.isr: 1
      default.replication.factor: 1
      min.insync.replicas: 1
    jvmOptions:
      -Xms: 512m
      -Xmx: 512m
    metricsConfig:
      type: jmxPrometheusExporter
      valueFrom:
        configMapKeyRef:
          name: kafka-metrics
          key: kafka-metrics-config.yml
  entityOperator:
    topicOperator: {}
```
В качестве механизма управления метаданными был выбран **KRaft**. Он позволяет Kafka работать без ZooKeeper, используя встроенный механизм управления метаданными на основе Raft.

Для лабораторной работы была выбрана конфигурация из одного узла, который одновременно выполняет роли `broker` и `controller`. Это позволило не расходовать лишние ресурсы виртуального сервера.

Также для хранения данных был настроен Persistent Volume размером 8 GiB.

В результате Kafka успешно запустилась в Kubernetes и стала доступна другим приложениям через внутренний Kubernetes Service.

Основные файлы конфигурации:

- `lab2/kafka/strimzi-operator-values.yaml` — настройки Strimzi Operator.
- `lab2/kafka/kafka-cluster.yaml` — конфигурация Kafka-кластера.
- `lab2/kafka/orders-topic.yaml` — конфигурация топика.


## Часть 2. Создание Kafka Topic

После развёртывания Kafka необходимо было создать топик, в который приложения будут отправлять сообщения.

Я создал топик `orders` с помощью ресурса `KafkaTopic`, который управляется Strimzi Operator.

Для топика были заданы следующие параметры:

- Количество партиций: 6.
- Replication Factor: 1.
- Retention: 7 дней.

orders-topic.yaml:

```bash
apiVersion: kafka.strimzi.io/v1
kind: KafkaTopic
metadata:
  name: orders
  namespace: lab2
  labels:
    strimzi.io/cluster: my-cluster
spec:
  partitions: 3
  replicas: 1
  config:
    retention.ms: 604000000
```

Партиции позволяют распределять сообщения внутри топика и обрабатывать их параллельно.

Replication Factor равный 1 означает, что для каждой партиции хранится только одна копия данных. Для нашего учебного односерверного стенда этого достаточно, однако в production-среде обычно используют несколько реплик для повышения отказоустойчивости.

Параметр `retention.ms` определяет, как долго Kafka хранит сообщения. Таким образом через этот параметр мы можем регулировать ротацию сообщений в kafka.

## Часть 3. Создание Producer — user-service

Следующим этапом было создание приложения, которое будет отправлять сообщения в Kafka.

Для этого я попросил своего умного коллегу из Anthropic разработать небольшое приложение на Python с использованием FastAPI и библиотеки `aiokafka`.

Приложение называется `user-service`.

В нём реализована простая веб-страница с кнопкой создания заказа. При нажатии на кнопку отправляется HTTP-запрос, после чего приложение формирует заказ с уникальным идентификатором и публикует его в Kafka Topic `orders`.

В ответ приложение возвращает информацию об отправленном сообщении:

- Название топика.
- Номер партиции.
- Offset сообщения.

![User-service web](docs/screenshots/user.jpg)

Таким образом, можно увидеть, в какую именно партицию Kafka попало сообщение и какую позицию оно занимает внутри неё.

Для запуска приложения в Kubernetes были созданы Dockerfile, Deployment.

Dockerfile:
```bash
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Deployment:
```bash
apiVersion: apps/v1
kind: Deployment
metadata:
  name: user-service
  namespace: lab2
spec:
  replicas: 1
  selector:
    matchLabels:
      app: user-service
  template:
    metadata:
      labels:
        app: user-service
    spec:
      containers:
        - name: user-service
          image: localhost/user-service:1.0
          imagePullPolicy: Never
          ports:
            - containerPort: 8000
          env:
            - name: KAFKA_BOOTSTRAP_SERVERS
              value: "my-cluster-kafka-bootstrap.lab2.svc:9092"
            - name: KAFKA_TOPIC
              value: "orders"
          resources:
            requests:
              memory: 128Mi
              cpu: 100m
            limits:
              memory: 256Mi
              cpu: 500m
---
apiVersion: v1
kind: Service
metadata:
  name: user-service
  namespace: lab2
spec:
  selector:
    app: user-service
  ports:
    - name: http
      port: 8000
      targetPort: 8000
  type: ClusterIP
```

Сборка образа выполнялась с помощью Buildah. После сборки образ был импортирован во внутреннее хранилище containerd, используемое K3s.

Для доступа к приложению был настроен Ingress через Traefik.

```bash
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: user-service
  namespace: lab2
spec:
  ingressClassName: traefik
  rules:
    - host: user-service.local
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: user-service
                port:
                  number: 8000
```

В результате приложение стало доступно по адресу `http://user-service.local`. (предварительно у себя на хостовой машине на винде я добавил user-service.local в /etc/hosts)

Основные файлы:

- `lab2/user-service/main.py` — исходный код приложения.
- `lab2/user-service/Dockerfile` — сборка контейнера.
- `lab2/user-service/deployment.yaml` — Deployment и Service.
- `lab2/user-service/ingress.yaml` — настройка Ingress.

## Часть 4. Создание Consumer — picker-service

После создания Producer необходимо было реализовать приложение, которое будет получать сообщения из Kafka.

Для этого я(мы) создали второе приложение — `picker-service`.

Оно также написано на Python с использованием FastAPI и библиотеки `aiokafka`.

В приложении реализован Kafka Consumer, который подписывается на топик `orders` и читает поступающие сообщения.

Для Consumer была настроена Consumer Group с именем `picker-group` в Deployment.yaml

Это важно, поскольку Kafka распределяет партиции между участниками одной Consumer Group. Благодаря этому несколько экземпляров приложения могут параллельно обрабатывать сообщения из одного топика.

Также была реализована имитация обработки заказа с задержкой в 3 секунды. После успешной обработки Consumer фиксирует Offset с помощью `commit()`.

Для отображения результатов приложение хранит последние обработанные сообщения в памяти и предоставляет HTTP endpoint `/events`.

В ответе можно увидеть информацию о заказах, включая идентификатор экземпляра приложения, партицию и Offset.

Для определения имени Pod использовался Kubernetes Downward API. Имя Pod передаётся в приложение через переменную окружения.

Приложение было развёрнуто в Kubernetes с помощью Deployment и Service. Для доступа к нему также настроен Ingress.

Dockerfile:
```bash
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Deployment:

```bash
apiVersion: apps/v1
kind: Deployment
metadata:
  name: picker-service
  namespace: lab2
spec:
  replicas: 1
  selector:
    matchLabels:
      app: picker-service
  template:
    metadata:
      labels:
        app: picker-service
    spec:
      containers:
        - name: picker-service
          image: localhost/picker-service:1.0
          imagePullPolicy: Never
          ports:
            - containerPort: 8000
          env:
            - name: KAFKA_BOOTSTRAP_SERVERS
              value: "my-cluster-kafka-bootstrap.lab2.svc:9092"
            - name: KAFKA_TOPIC
              value: "orders"
            - name: KAFKA_GROUP_ID
              value: "picker-group"
            - name: INSTANCE_NAME
              valueFrom:
                fieldRef:
                  fieldPath: metadata.name
          resources:
            requests:
              memory: 128Mi
              cpu: 100m
            limits:
              memory: 256Mi
              cpu: 500m
---
apiVersion: v1
kind: Service
metadata:
  name: picker-service
  namespace: lab2
spec:
  selector:
    app: picker-service
  ports:
    - name: http
      port: 8000
      targetPort: 8000
  type: ClusterIP
```

Ingress:

```bash
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: picker-service
  namespace: lab2
spec:
  ingressClassName: traefik
  rules:
    - host: picker-service.local
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: picker-service
                port:
                  number: 8000
```

В результате приложение стало доступно по адресу `http://picker-service.local`.

![Picker-service web](docs/screenshots/picker.jpg)

Основные файлы:

- `lab2/picker-service/main.py` — логика Consumer.
- `lab2/picker-service/Dockerfile` — сборка контейнера.
- `lab2/picker-service/deployment.yaml` — Deployment и Service.
- `lab2/picker-service/ingress.yaml` — настройка Ingress.

## Часть 5. Проверка работы Producer и Consumer

После развёртывания обоих приложений я проверил их взаимодействие.

Открыл страницу `user-service` и создал несколько заказов. Приложение успешно отправило сообщения в Kafka, а в ответе отображались номер партиции и Offset.

Затем проверил работу `picker-service`. Consumer получал сообщения из топика `orders`, обрабатывал их и отображал результат на своей странице.

Таким образом, удалось реализовать простую схему асинхронного взаимодействия между двумя микросервисами:

1. Пользователь создаёт заказ через `user-service`.
2. Producer отправляет сообщение в Kafka.
3. Kafka сохраняет сообщение в топике `orders`.
4. Consumer из `picker-service` получает сообщение.
5. Приложение имитирует обработку заказа и фиксирует Offset.

В отличие от обычного HTTP-взаимодействия, Producer и Consumer не должны обращаться друг к другу напрямую. Kafka выступает промежуточным хранилищем сообщений.

## Часть 6. Масштабирование Consumer и работа Consumer Groups

Бизнес-кейс: Что если бы была распродажа?

Если у нас распродажа - значит много заказов. Было бы не очень если бы у нас один пикер обрабатывал их по одному а они накапливались бы в большую очередь. Особенно если заказы будут создаваться быстрее и больше чем обрабатываться. Поэтому

Я решил масштабироваться что распараллелить обработку заказов - для этого сначала увеличим количество партиций, это даст нам больше возможностей к масштабированию

В orders-topic.yaml изменил количество партиций с 3 на 6:
```bash
apiVersion: kafka.strimzi.io/v1
kind: KafkaTopic
metadata:
  name: orders
  namespace: lab2
  labels:
    strimzi.io/cluster: my-cluster
spec:
  partitions: 6
  replicas: 1
  config:
    retention.ms: 172800000
```

и принял изменения с помощью kubectl apply

Далее Strimzi подхватил манифест и сам внес изменения в Кафку

Тут важный момент я заметил по работе с партициями - их можно только увеличивать. Это вполне логично ведь если убирать партиции то куда денутся сообщения которые были в них и как обеспечить их порядок? Соответственно, как я понял Kafka не предлагает нам простой функциональности по уменьшению партиций. Сделать это можно через танцы с бубнами, но нам сейчас это не нужно, так что идем дальше.

Далее, в условиях распродажи помимо количества партиций которые я увеличл до 6 необходимо увеличить и число consumer которые будут обрабатывать заказы

Для этого последовательно изменял количество реплик `picker-service` с помощью `kubectl scale`.

Проверил работу с 1, 2, 3 и 7 экземплярами приложения.

![Kafka CTL stats](docs/screenshots/kafkactlstats1.jpg)

Поскольку топик `orders` содержит 6 партиций, одновременно обрабатывать сообщения в рамках одной Consumer Group могут максимум 6 активных Consumer.

При запуске 7 экземпляров один из них оставался без назначенных партиций.

Поэтому создавать больше consumer чем количество партиций нет никакого смысла ведь скорость обработки будет та же (один из консьюмеров будет просто ничего не делать)

Таким образом, удалось на практике увидеть зависимость параллелизма обработки сообщений от количества партиций.

Также было проверено, что несколько Consumer с одинаковым `group.id` работают как участники одной группы, а не читают каждое сообщение независимо друг от друга.

После завершения эксперимента количество реплик было возвращено к одной.

Опять же через kubectl scale

## Часть 7. Проверка накопления сообщений и Consumer Lag

Следующим экспериментом стала проверка поведения Kafka при остановке Consumer.

Я временно остановил Deployment `picker-service`, оставив Kafka и Producer работающими.

После этого создал несколько новых заказов через `user-service`.

Сообщения продолжали успешно записываться в Kafka, несмотря на отсутствие Consumer.

![Kafka CTL stats - no consumer](docs/screenshots/kafkactlstats-no-consumer.jpg)

Удалось увидеть, что Consumer Group отстаёт от конца топика, то есть появляется Consumer Lag.

А также, ни на одну из партиций не назначен Consumer

С созданием большего количества заказов консюмер лаг увеличивался - то есть current offset (последний обработанный заказ) оставался на месте, а log-end-offset (последний созданный заказ) увеличивался .

После повторного запуска `picker-service` приложение начало обрабатывать накопившиеся сообщения.

Это позволило убедиться, что Kafka сохраняет сообщения независимо от доступности Consumer и позволяет продолжить обработку после восстановления приложения.

## Часть 9. Установка Kafka UI

Для удобства управления Kafka я установил веб-интерфейс Kafka UI от Provectus.

Установка выполнялась с помощью публичного чарта Helm.

kafka-ui-values.yaml

```bash
yamlApplicationConfig:
  kafka:
    clusters:
      - name: my-cluster
        bootstrapServers: my-cluster-kafka-bootstrap.lab2.svc:9092

  auth:
    type: disabled

  management:
    health:
      ldap:
        enabled: false

service:
  type: ClusterIP
  port: 8080

resources:
  requests:
    memory: 128Mi
    cpu: 100m
  limits:
    memory: 384Mi
    cpu: 500m
```

здесь я указал адрес Kafka, порт, ограничения по ресам

Также для удобства сделал Ingress:

kafka-ui-ingress.yaml:
```bash
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: kafka-ui
  namespace: lab2
spec:
  ingressClassName: traefik
  rules:
    - host: kafka-ui.local
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: kafka-ui
                port:
                  number: 8080
```

После настройки подключения к Kafka-кластеру через внутренний Kubernetes Service интерфейс стал доступен по адресу `http://kafka-ui.local`.

![Kafka UI](docs/screenshots/kafkaui.jpg)

Наш топик orders:

![Kafka UI - orders](docs/screenshots/kafkaui-orders.jpg)


![Kafka UI - orders - consumers](docs/screenshots/kafkaui-orders-consumers.jpg)


С помощью Kafka UI я смог:

- Просматривать Kafka-кластер.
- Просматривать топики и их партиции.
- Изучать содержимое сообщений.
- Просматривать Consumer Groups.
- Проверять Offset и Consumer Lag.
- Управлять Offset и выполнять повторное чтение сообщений.

Kafka UI значительно упростил проверку работы кластера и проведение экспериментов.

Бизнес-кейс: жалоба на конкретный заказ

Допустим пользователи отправили жалобу на один конкретный заказ (например прислали мне его id)

Сделаем вид что я пользователь - зайдем на user-service.local и создадим проблемный заказ

![User-service bad order](docs/screenshots/user-service-orderid.jpg)

Запомним его id и передаем девопсу, то есть мне, чтобы тот разобрался

Далее идем в Kafka UI и вбиваем в поиск тот самый id

Собственно вот тот самый заказ с надписью Done 
Мы его нашли и он уже обработан


![UI bad order](docs/screenshots/kafkaui-orderid.jpg)


## Часть 8. Сброс Offset и повторное чтение сообщений

Дополнительно я проверил механизм управления Offset через Kafka UI.

Сначала остановил picker service

Нашел Reset offsets и сбросил оффсеты

Для этого остановил Consumer и изменил Offset группы `picker-group` на `Earliest`, а также выбрал все партиции.

![Reset offsets part1](docs/screenshots/reset-offsets1.jpg)

Это означает, что Consumer должен начать чтение с самого раннего доступного сообщения в партициях.

После повторного запуска `picker-service` сообщения начали читаться повторно.

![Reset offsets part2](docs/screenshots/reset-offsets2.jpg)

Таким образом, я изучил механизм повторного воспроизведения сообщений и понял, как можно управлять позицией чтения Consumer Group.

Важно отметить, что сброс Offset изменяет положение чтения группы, но не удаляет и не изменяет сами сообщения в Kafka.

## Часть 10. Проверка Retention

Я проверил механизм хранения и удаления сообщений в Kafka.

Сейчас у нас  стоит retention на неделю

Для такого маленького vps как у меня и допустим в перспективе большго потока людей это слишком долгий срок хранения

Но для начала проверим как они вообще удаляются

Для ускорения эксперимента я временно изменил параметры Retention:

- `retention.ms` — 60000 миллисекунд.
- `segment.ms` — 10000 миллисекунд.

Параметр `retention.ms` задаёт срок хранения данных, а `segment.ms` определяет период, через который Kafka закрывает текущий сегмент и создаёт новый.

Это важно, поскольку Kafka удаляет данные не по одному сообщению, а целыми сегментами.

После изменения параметров и ожидания 1 минуты я проверил результат через Kafka UI и убедился, что старые сообщения удаляются согласно политике хранения.

![Kafka ui deleted messages](docs/screenshots/kafkaui-deleted.jpg)

По окончании эксперимента срок хранения выставил на 2 дня а временный параметр `segment.ms` удалён.

## Часть 11. Настройка мониторинга Kafka

После проверки основной функциональности необходимо было настроить мониторинг Kafka.

В качестве системы мониторинга я использовал Prometheus и Grafana, которые уже были развёрнуты в рамках предыдущей лабораторной работы.

Для сбора метрик Kafka использовались два экспортера.

### JMX Prometheus Exporter

Первым был настроен JMX Prometheus Exporter.

Он работает непосредственно внутри JVM-процесса Kafka как Java Agent, получает данные через JMX и преобразует их в формат, совместимый с Prometheus.

Сначала сделали kafka-metrics-config.yaml:

```bash
apiVersion: v1
kind: ConfigMap
metadata:
  name: kafka-metrics
  namespace: lab2
data:
  kafka-metrics-config.yml: ""
```

Затем в kafka-cluster.yaml добавил:
```bash
metricsConfig:
      type: jmxPrometheusExporter
      valueFrom:
        configMapKeyRef:
          name: kafka-metrics
          key: kafka-metrics-config.yml
```
Именно эта настройка сообщила Strimzi что пора подключить JMX exporter

Метрики доступны по HTTP на порту 9404.

Для их получения был создан Kubernetes Service `kafka-metrics`, который направляет запросы на порт экспортера внутри Pod Kafka.

kafka-metrics-service.yaml:
```bash
apiVersion: v1
kind: Service
metadata:
  name: kafka-metrics
  namespace: lab2
  labels:
    app: kafka-metrics
spec:
  selector:
    strimzi.io/name: my-cluster-kafka
  ports:
    - name: metrics
      port: 9404
      targetPort: 9404
      protocol: TCP
  type: ClusterIP
```

С помощью этого экспортера собираются метрики самого брокера и JVM, включая информацию о запросах, задержках и использовании памяти.

### Kafka Exporter

Однако при проверке метрик выяснилось, что JMX Exporter не предоставляет в удобном виде всю необходимую информацию о Consumer Groups и их отставании.

Поэтому дополнительно был установлен Kafka Exporter от danielqsj который позволяет вытаскивать более интересные для нас метрик

Он подключается к Kafka и предоставляет метрики Consumer Groups, Offset и Lag по HTTP на порту 9308.

Для него был создан отдельный Deployment и Service в namespace `lab2`.
```bash
apiVersion: apps/v1
kind: Deployment
metadata:
  name: kafka-exporter
  namespace: lab2
spec:
  replicas: 1
  selector:
    matchLabels:
      app: kafka-exporter
  template:
    metadata:
      labels:
        app: kafka-exporter
    spec:
      containers:
        - name: kafka-exporter
          image: danielqsj/kafka-exporter:v1.8.0
          args:
            - --kafka.server=my-cluster-kafka-bootstrap.lab2.svc:9092
          ports:
            - name: metrics
              containerPort: 9308
          resources:
            requests:
              cpu: 50m
              memory: 64Mi
            limits:
              cpu: 200m
              memory: 128Mi
---
apiVersion: v1
kind: Service
metadata:
  name: kafka-exporter
  namespace: lab2
spec:
  selector:
    app: kafka-exporter
  ports:
    - name: metrics
      port: 9308
      targetPort: 9308
```

В результате Prometheus будет получать данные из двух источников:

- `kafka-metrics.lab2.svc.cluster.local:9404` — метрики Kafka Broker и JVM.
- `kafka-exporter.lab2.svc.cluster.local:9308` — метрики Consumer Groups и Lag.

## Часть 12. Подключение Kafka к Prometheus

После настройки экспортеров я добавил новые scrape jobs в конфигурацию Prometheus.

Для этого изменил файл `lab1/monitoring/prometheus/values.yaml`.
```bash
  # Kafka broker metrics
  kafka:
    enabled: true
    job_name: kafka
    scrape_interval: 15s
    metrics_path: /metrics
    static_configs:
      - targets:
          - kafka-metrics.lab2.svc.cluster.local:9404

  # Kafka Exporter
  kafka-exporter:
    enabled: true
    job_name: kafka-exporter
    scrape_interval: 15s
    metrics_path: /metrics
    static_configs:
      - targets:
          - kafka-exporter.lab2.svc.cluster.local:9308
```
Были добавлены два задания сбора метрик:

- `kafka`.
- `kafka-exporter`.

Интервал сбора метрик установлен равным 15 секундам.

После изменения конфигурации выполнил обновление Helm-релиза Prometheus.

Затем проверил доступность метрик через HTTP API Prometheus.

В частности, удалось получить следующие значения:

- `up{job="kafka"}` — показывает доступность Kafka Broker для сбора метрик.
- `kafka_consumergroup_members` — показывает количество участников Consumer Group.
- `kafka_consumergroup_lag` — показывает отставание Consumer Group.

Проверка показала, что Prometheus успешно получает метрики от обоих экспортеров.

## Часть 13. Создание Dashboard в Grafana

После подключения метрик я создал Dashboard `Kafka Overview` в Grafana.

На нём были добавлены следующие панели:

1. **Broker Status** — отображает доступность Kafka Broker.
2. **Active Consumers** — показывает количество активных участников Consumer Group `picker-group`.
3. **Consumer Lag** — отображает количество сообщений, которые Consumer ещё не обработал.
4. **Kafka Throughput** — показывает интенсивность запросов Produce и Fetch.
5. **Request Performance** — отображает 95-й перцентиль времени обработки запросов Produce и Fetch.
6. **JVM Heap Usage** — показывает процент используемой Java Heap-памяти относительно максимально доступного объёма.

![Grafana Dashboard](docs/screenshots/grafana-dashboard.jpg)

Благодаря Dashboard можно одновременно наблюдать за доступностью брокера, нагрузкой, состоянием Consumer Group и использованием ресурсов JVM.

Dashboard был экспортирован в JSON и сохранён в репозитории в `lab2/monitoring/kafka-overview.json`.

## Часть 14. Настройка алертов

Последним этапом мониторинга стала настройка алертов в Prometheus.

У нас уже есть alertmanager из прошлой лабы который присылает алерты в Telegram.

Я решил его и использовать.

Я добавил три правила для контроля состояния Kafka:

**1. KafkaBrokerDown**

Срабатывает, если Prometheus перестаёт получать метрики Kafka Broker в течение одной минуты.

Позволяет обнаружить недоступность брокера или проблемы со сбором его метрик.

**2. KafkaHighConsumerLag**

Срабатывает, если Consumer Lag группы `picker-group` превышает 100 сообщений в течение двух минут.

Позволяет обнаружить ситуацию, когда Consumer не успевает обрабатывать поступающие сообщения.

**3. KafkaNoConsumers**

Срабатывает, если в Consumer Group `picker-group` отсутствуют активные участники в течение одной минуты.

Позволяет обнаружить ситуацию, когда приложение-потребитель остановилось или потеряло связь с Kafka.

Опять же в lab1/monitoring/prometheus/values.yaml
я добавил новые 3 правила:
```bash
 - name: kafka-alerts
        interval: 15s
        rules:
          - alert: KafkaBrokerDown
            expr: up{job="kafka"} == 0
            for: 1m
            labels:
              severity: critical
            annotations:
              summary: "Kafka broker is down"
              description: "Prometheus cannot scrape Kafka broker metrics."

          - alert: KafkaHighConsumerLag
            expr: |
              sum(kafka_consumergroup_lag{
                consumergroup="picker-group",
                topic="orders"
              }) > 100
            for: 2m
            labels:
              severity: warning
            annotations:
              summary: "Kafka consumer lag is high"
              description: "Consumer group picker-group has more than 100 pending messages."

          - alert: KafkaNoConsumers
            expr: kafka_consumergroup_members{consumergroup="picker-group"} == 0
            for: 1m
            labels:
              severity: critical
            annotations:
              summary: "Kafka has no active consumers"
              description: "Consumer group picker-group has no active members."
```

Для проверки работы алертов я остановил Deployment `picker-service`, установив количество реплик равным нулю.

После ожидания необходимого времени Prometheus обнаружил отсутствие активных Consumer, и Alertmanager отправил уведомление в Telegram.

![Tg alert](docs/screenshots/tg-alert.jpg)

Затем я восстановил одну реплику `picker-service`.

После восстановления Consumer алерт перешёл в состояние `resolved`, и Telegram прислал соответствующее уведомление.

![Tg alert - resolved](docs/screenshots/tg-resolved.jpg)

Таким образом, удалось проверить полный цикл работы мониторинга: обнаружение проблемы, отправку уведомления и фиксацию восстановления сервиса.

## Заключение

В ходе лабораторной работы я развернул Kafka в Kubernetes с использованием Strimzi Operator и механизма KRaft, создал топик `orders` и реализовал два приложения для асинхронного взаимодействия через Kafka.

На практике удалось изучить работу Producer и Consumer, распределение партиций между участниками Consumer Group, накопление Consumer Lag, повторное чтение сообщений через сброс Offset и механизм Retention.

Отдельно была выполнена настройка Kafka UI, Prometheus и Grafana. Для сбора метрик использовались JMX Prometheus Exporter и Kafka Exporter. В Grafana был создан Dashboard для наблюдения за состоянием Kafka, а в Prometheus настроены три алерта с отправкой уведомлений в Telegram через Alertmanager.

В результате работы я лучше разобрался в архитектуре Kafka, принципах работы KRaft, Consumer Groups и Offset, а также получил практический опыт интеграции Kafka с Kubernetes и системой мониторинга.