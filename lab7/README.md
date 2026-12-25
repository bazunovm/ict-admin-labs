# Lab 7 — AI Release Assistant с мониторингом

## 1. Цель работы

Цель лабораторной работы — развернуть инфраструктуру для автоматизированной подготовки отчётов о выпусках программного обеспечения с использованием искусственного интеллекта.

В рамках работы необходимо было создать workflow, который получает информацию о новой версии приложения, анализирует изменения между двумя Git-версиями, определяет потенциальные риски и формирует отчёт о релизе.

Дополнительно требовалось организовать мониторинг инфраструктуры и самого workflow, а также настроить отправку уведомлений о проблемах в Telegram.

В результате работы была создана система **AI Release Assistant**, состоящая из n8n, AI Agent, MCP-интеграций и инструментов мониторинга.

## 2. Архитектура и используемые технологии

Для реализации лабораторной работы я выбрал вот такой стек:

- **Docker Compose**
- **Nginx**
- **n8n**
- **Groq API**
- **GitHub MCP** 
- **Filesystem MCP**
- **PostgreSQL**
- **Prometheus**
- **Grafana**
- **Node Exporter**
- **cAdvisor** 
- **Alertmanager** 
- **Telegram Bot API** 

### 2.1. Общая схема работы

Основной процесс выглядит следующим образом:

1. Пользователь отправляет HTTP POST-запрос на Webhook n8n.
2. В запросе передаются название GitHub-репозитория, базовая версия и целевая версия.
3. Workflow получает информацию о Git-изменениях через GitHub MCP.
4. Через Filesystem MCP считываются инструкции для анализа релиза.
5. AI Agent анализирует полученные данные с помощью языковой модели Groq.
6. Сформированный отчёт сохраняется через Filesystem MCP.
7. Prometheus собирает метрики инфраструктуры и n8n.
8. Grafana отображает основные показатели.
9. При возникновении проблем Prometheus передаёт алерты в Alertmanager, который отправляет уведомления в Telegram.

Мой кейс: Release Assistant, AI ассистент который будет создавать отчет по изменениям в новом релизе продукта.

В основе всего лежит n8n, там я создаю workflows - у меня будет webhook к которому я обращаюсь с нумерованием старой версии и новой, далее будет несколько шагов перед ai agent, они будут отвечать за сбор информации и прочтение skills, с помощью filesystem mcp. Затем AI Agent который подключен к Groq api и Github MCP. И финал создание готового отчета в формате .md с помощью filesystem mcp.

![Общая архитектура лабораторной работы](screenshots/architecture.png)

## 3. Подготовка инфраструктуры

Для начала я с помощью чата создал простенькое приложение и положил его в отдельную ветку в своем репо - demo-app

Посмотреть его можно там.

Далее мы сделали несколько коммитов, добавили функций и сделали новый тег.

По инфраструктуре:

Для выполнения лабораторной работы был подготовлен VPS на базе Ubuntu 24.04.

Характеристики сервера:

| Параметр | Значение |
|---|---|
| ОС | Ubuntu 24.04 |
| CPU | 4 vCPU |
| RAM | 8 GB |
| Контейнеризация | Docker |
| Оркестрация | Docker Compose |

Взял сразу помощнее и в этот раз сделаю всё с помощью docker compose.

### 3.1. Установка и проверка Docker

После подготовки сервера была проверена доступность Docker и Docker Compose:

```bash
docker --version
docker compose version
```

Для проверки работоспособности Docker был запущен тестовый контейнер:

```bash
docker run hello-world
```

После успешного выполнения теста можно было переходить к развёртыванию основных компонентов.

### 3.2. Структура проекта

Для лабораторной работы была создана следующая структура каталогов:

```text
lab7/
├── docker-compose.yml
├── .env
├── .gitignore
│
├── nginx/
│   └── conf.d/
│       └── default.conf
│
├── n8n/
│
├── mcp/
│   └── filesystem/
│       └── data/
│           ├── docs/
│           └── reports/
│
├── skills/
│   ├── release-guide.md
│   ├── risk-assessment.md
│   └── release-checklist.md
│
└── monitoring/
    ├── prometheus/
    │   ├── prometheus.yml
    │   └── rules/
    │       └── alert.rules.yml
    │
    ├── grafana/
    │
    └── alertmanager/
        ├── alertmanager.yml
        └── secrets/
            └── bot-token
```

Секретные данные, включая пароли и токены, хранятся отдельно в `.env` и специальных файлах. Они исключены из Git с помощью `.gitignore`.

### 3.3. Развёртывание сервисов

Мой docker-compose.yml:


```bash
services:
  postgres:
    image: postgres:17-alpine
    container_name: lab7-postgres
    restart: unless-stopped
    env_file:
      - .env
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    networks:
      - backend
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER} -d $${POSTGRES_DB}"]
      interval: 10s
      timeout: 5s
      retries: 5

  n8n:
    image: docker.n8n.io/n8nio/n8n:latest
    container_name: lab7-n8n
    restart: unless-stopped
    env_file:
      - .env
    environment:
      DB_TYPE: postgresdb
      DB_POSTGRESDB_HOST: postgres
      DB_POSTGRESDB_PORT: 5432
      DB_POSTGRESDB_DATABASE: ${POSTGRES_DB}
      DB_POSTGRESDB_USER: ${POSTGRES_USER}
      DB_POSTGRESDB_PASSWORD: ${POSTGRES_PASSWORD}

      N8N_HOST: ${N8N_HOST}
      N8N_PORT: 5678
      N8N_PROTOCOL: http
      N8N_PROXY_HOPS: 1
      N8N_SECURE_COOKIE: "false"
      WEBHOOK_URL: http://${N8N_HOST}/

      N8N_ENCRYPTION_KEY: ${N8N_ENCRYPTION_KEY}
      N8N_ENFORCE_SETTINGS_FILE_PERMISSIONS: "true"
      N8N_RUNNERS_ENABLED: "true"
      N8N_METRICS: "true"
      GENERIC_TIMEZONE: Europe/Moscow
      TZ: Europe/Moscow

    volumes:
      - n8n_data:/home/node/.n8n
    networks:
      - backend
      - proxy
      - monitoring
    depends_on:
      postgres:
        condition: service_healthy


  filesystem-mcp:
    image: node:24-alpine
    container_name: lab7-filesystem-mcp
    restart: unless-stopped
    environment:
      HOST: 0.0.0.0
      PORT: 3000
    command:
      - npx
      - -y
      - "@modelcontextprotocol/server-filesystem"
      - --transport
      - streamable-http
      - /data
    volumes:
      - ./mcp/filesystem/data:/data
    networks:
      - backend          
        
  prometheus:
    image: prom/prometheus:latest
    container_name: lab7-prometheus
    restart: unless-stopped
    command:
      - "--config.file=/etc/prometheus/prometheus.yml"
      - "--storage.tsdb.path=/prometheus"
      - "--storage.tsdb.retention.time=7d"
    volumes:
      - ./monitoring/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro
      - ./monitoring/prometheus/rules/alert.rules.yml:/etc/prometheus/rules/alert.rules.yml:ro
      - prometheus_data:/prometheus
    networks:
      - monitoring
      - proxy


  alertmanager:
    image: prom/alertmanager:latest
    container_name: lab7-alertmanager
    restart: unless-stopped
    command:
      - "--config.file=/etc/alertmanager/alertmanager.yml"
      - "--storage.path=/alertmanager"
    volumes:
      - ./monitoring/alertmanager/alertmanager.yml:/etc/alertmanager/alertmanager.yml:ro
      - ./monitoring/alertmanager/secrets:/etc/alertmanager/secrets:ro
      - alertmanager_data:/alertmanager
    networks:
      - monitoring


  grafana:
    image: grafana/grafana:latest
    container_name: lab7-grafana
    restart: unless-stopped
    env_file:
      - .env
    environment:
      GF_SECURITY_ADMIN_USER: admin
      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_ADMIN_PASSWORD}
      GF_USERS_ALLOW_SIGN_UP: "false"
    volumes:
      - grafana_data:/var/lib/grafana
    networks:
      - monitoring
      - proxy
    depends_on:
      - prometheus

  node-exporter:
    image: prom/node-exporter:latest
    container_name: lab7-node-exporter
    restart: unless-stopped
    command:
      - "--path.rootfs=/host"
    volumes:
      - "/:/host:ro,rslave"
    networks:
      - monitoring

  cadvisor:
    image: gcr.io/cadvisor/cadvisor:latest
    container_name: lab7-cadvisor
    restart: unless-stopped
    privileged: true
    devices:
      - "/dev/kmsg:/dev/kmsg"
    volumes:
      - "/:/rootfs:ro"
      - "/var/run:/var/run:ro"
      - "/sys:/sys:ro"
      - "/var/lib/docker:/var/lib/docker:ro"
      - "/dev/disk:/dev/disk:ro"
    networks:
      - monitoring

  nginx:
    image: nginx:1.28-alpine
    container_name: lab7-nginx
    restart: unless-stopped
    ports:
      - "80:80"
    volumes:
      - ./nginx/conf.d:/etc/nginx/conf.d:ro
      - ./nginx/logs:/var/log/nginx
    networks:
      - proxy
    depends_on:
      - n8n
      - grafana
      - prometheus

volumes:
  postgres_data:
  n8n_data:
  prometheus_data:
  grafana_data:
  alertmanager_data:

networks:
  backend:
    driver: bridge
  monitoring:
    driver: bridge
  proxy:
    driver: bridge
    ipam:
      config:
        - subnet: 172.30.0.0/16
```

Здесь у меня разворачиваются все необходимые компоненты, подключил тома, создал 3 сети - backend, monitoring, proxy

Буду использовать nginx чтобы я мог зайти спокойно со своей локальной машины на свои сервисы.

Для запуска инфраструктуры используется Docker Compose:

```bash
docker compose up -d
```

Проверить состояние контейнеров можно командой:

```bash
docker compose ps
```

Для просмотра логов отдельных сервисов использовалась команда:

```bash
docker compose logs -f n8n
```

В результате были запущены основные компоненты инфраструктуры: PostgreSQL, n8n, Filesystem MCP, Nginx, Prometheus, Grafana, Node Exporter, cAdvisor и Alertmanager.

![Запущенные контейнеры Docker Compose](docs/screenshots/dockerstarted.jpg)

## 4. Настройка доступа к сервисам

Для доступа к веб-интерфейсам был настроен Nginx в качестве reverse proxy.

В конфигурации были определены следующие адреса:

| Сервис | Адрес |
|---|---|
| n8n | `http://n8n.lab.local` |
| Grafana | `http://grafana.lab.local` |
| Prometheus | `http://prometheus.lab.local` |

На рабочей машине в файл hosts были добавлены соответствующие записи, указывающие на публичный IP-адрес VPS.

Таким образом, доступ к сервисам осуществляется по локальным доменным именам через Nginx.

default.conf:

```bash
# n8n
server {
    listen 80;
    server_name n8n.lab.local;

    location / {
        proxy_pass http://n8n:5678;
        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket support
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }
}

# Grafana
server {
    listen 80;
    server_name grafana.lab.local;

    location / {
        proxy_pass http://grafana:3000;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# Prometheus
server {
    listen 80;
    server_name prometheus.lab.local;

    location / {
        proxy_pass http://prometheus:9090;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

# Nginx status
server {
    listen 80;
    server_name nginx.lab.local;

    location /nginx_status {
        stub_status;
        allow 172.30.0.0/16;
        deny all;
    }
}
```

## 5. Создание AI Release Assistant

Итак, я попал в n8n:

![n8n1](docs/screenshots/n8n1.jpg)

Основной частью лабораторной работы является workflow в n8n, который автоматизирует подготовку отчёта о выпуске новой версии приложения.

### 5.1. Webhook

В качестве точки входа используется Webhook node.

![webhook](docs/screenshots/webhook.jpg)

Он принимает POST-запрос с информацией о репозитории и версиях, между которыми необходимо выполнить анализ.

Пример запроса:

```json
{
  "repository": "bazunovm/ict-admin-labs",
  "base_ref": "v1.1.0",
  "target_ref": "v1.2.0"
}
```

В результате запуска workflow получает три основных параметра:

- `repository` — GitHub-репозиторий;
- `base_ref` — версия, с которой начинается сравнение;
- `target_ref` — версия, до которой необходимо выполнить анализ.

Для проверки использовался тестовый адрес Webhook:

```text
http://n8n.lab.local/webhook-test/release-assistant
```

### 5.2. AI Agent

Далее добавляем ноду AI Agent и здесь нам потребуется API одной из LLM. После долгого поиска и множественных попыток победить блок Gemini по гео, пробуя 3+ разных впн, мой выбор пал на Groq API. Он неплох, бесплатный и не банит по гео.

Итак добавляем ноду AI Agent и подсоединяем к ней Groq

![aiapi](docs/screenshots/aiapi.jpg)

Мой первоначальный промпт: (в будущем мне придется его изменить примерно 678154237654671236712 раз):

![agent1](docs/screenshots/agent1.jpg)

Проверка webhook через curl - всё работает:

![webhook1](docs/screenshots/webhook1.jpg)

Соединяем всё в единую. схему:

![n8n2](docs/screenshots/n8n2.jpg)

Пробуем стартовать через курл и получаем ошибку:

![error1](docs/screenshots/error1.jpg)

Главная проблема всеё лабы -  у Groq API лимит на токены 8000 в минуту. В какой то момент лимит начинает превышать 8000 и он падает с ошибкой.

И тут начинается оптимизация.

Но прежде не забываем подключить GithubMCP:
![githubmcp](docs/screenshots/githubmcp.jpg)

Для оптимизации придется ограничить selected tools т.к. он подгружает описание каждого tool в запрос что увеличивает использование токенов.



Итак получаем первый результат. Он неточный с выдуманными фактами, но тем не менее результат.

![1result](docs/screenshots/1result.jpg)

### 5.2. Full workflow


Чтобы наш агент больше не выдумывал факты - пишем skills, которые он будет читать через filesystem MCP. подключаем ноду с filesystem MCP между webhook и ai agent:

![schema](docs/screenshots/schema.jpg)

настройки filesystem MCP ноды:

![filesystem](docs/screenshots/filesystem.jpg)

После того как webhook принимает запрос дальше по цепочке идет нода read skills - она с помощью filesystem MCP читает 3 скилла:

release-checklist.md:

```md
# Skill: Release Readiness Checklist

## Purpose

Provide a structured checklist for evaluating release readiness.

The checklist is generated from available GitHub data,
source code and repository documentation.

## Checklist status rules

Use the following statuses:

- [x] DONE: completion is explicitly supported by evidence.
- [ ] PENDING: action is required but completion is not confirmed.
- [ ] BLOCKED: a confirmed issue prevents safe release.
- [ ] UNVERIFIED: available information is insufficient.

Never mark an item as DONE based only on assumptions
or recommendations.

## 1. Release scope

- [ ] Confirm repository and target reference.
- [ ] Confirm base reference.
- [ ] Review commits between base and target.
- [ ] Review pull requests when available.
- [ ] Identify affected services and components.
- [ ] Review relevant source code changes.

## 2. Application and API compatibility

- [ ] Identify new or modified API endpoints.
- [ ] Compare request and response contracts.
- [ ] Check authentication and authorization changes.
- [ ] Identify deprecated or removed functionality.
- [ ] Check compatibility with existing clients.
- [ ] Identify changes to application behavior.

## 3. Configuration and dependencies

- [ ] Identify new or modified environment variables.
- [ ] Review dependency changes.
- [ ] Check configuration compatibility.
- [ ] Identify external integration changes.
- [ ] Identify infrastructure requirements.

## 4. Database and data

- [ ] Identify database schema changes.
- [ ] Identify required migrations.
- [ ] Review migration compatibility.
- [ ] Consider data loss and rollback risks.
- [ ] Identify backup requirements.

If no database changes are found in the inspected scope,
state that no changes were identified in the available evidence.
Do not assume that no migrations exist if relevant files
could not be inspected.

## 5. Testing and verification

- [ ] Identify required unit tests.
- [ ] Identify required integration tests.
- [ ] Identify API contract tests.
- [ ] Identify smoke tests.
- [ ] Review available CI results, if provided.

Do not claim that tests passed unless actual results
are available.

## 6. Deployment preparation

- [ ] Identify deployment configuration changes.
- [ ] Verify required environment variables.
- [ ] Identify migration execution requirements.
- [ ] Review monitoring and logging requirements.
- [ ] Prepare rollback considerations.
- [ ] Identify required operational actions.

These are preparation checks, not authorization
to perform deployment actions.

## 7. Final decision

Select one recommendation:

### GO

No confirmed critical blockers were identified.
Remaining checks are completed or explicitly accepted.

### GO WITH CONDITIONS

Release may proceed after specified checks,
mitigations or approvals are completed.

List every required condition.

### NO-GO

A confirmed critical issue prevents safe release.

Explain the blocker and the required resolution.

## Final report requirements

Include:

- Completed checklist items with supporting evidence.
- Pending and unverified items.
- Confirmed blockers.
- Required mitigations.
- Overall release risk.
- Final GO / GO WITH CONDITIONS / NO-GO recommendation.

## Safety restrictions

The checklist is an analysis and preparation tool.

The agent must not:

- Execute tests or migrations.
- Deploy or restart services.
- Modify application configuration.
- Push code or create GitHub releases.
- Mark actions as completed without evidence.
```

release-guide.md
```md
# Skill: Release Analysis Guide

## Purpose

Prepare an evidence-based release report by analyzing changes
between a base Git reference and a target Git reference.

The report helps DevOps engineers and developers understand
what changes are included in a release, identify potential
risks and prepare deployment activities.

## Required input

The workflow must provide:

- Repository name in owner/repository format.
- Base Git reference (branch, tag or commit).
- Target Git reference (branch, tag or commit).

If any required input is missing, do not guess its value.
Report the missing information.

## Analysis workflow

### 1. Validate release references

- Confirm the repository and both Git references.
- Retrieve available tags and commit information.
- Verify that the base and target references are distinguishable.
- Do not assume that a tag name or commit message proves
  the actual application behavior.

### 2. Inspect release changes

- Review commits between the base and target references.
- Inspect relevant pull requests when available.
- Identify changed files and affected components.
- Group changes into features, bug fixes, refactoring,
  documentation and configuration updates.

### 3. Analyze source code

- Compare base and target implementations when source code
  for both references is available.
- Inspect API endpoints, request parameters, response formats,
  authentication and authorization.
- Identify configuration changes, dependencies and migrations.
- Use source code as evidence of implemented behavior.

If only the target source is available, do not invent
the previous implementation or claim a verified difference.

### 4. Evaluate changes

For each important change:

- Describe what changed.
- Reference the supporting commit, file or source code.
- Explain the possible operational or compatibility impact.
- Identify required verification steps.

Pay special attention to:

- API contract changes.
- Authentication and authorization.
- Database schema and migrations.
- Environment variables and configuration.
- External integrations and runtime dependencies.

### 5. Handle evidence correctly

Separate information into three categories:

- Confirmed facts: directly supported by commits, files or code.
- Potential risks: plausible consequences requiring verification.
- Unknowns: information that cannot be confirmed from available data.

Never claim that tests, reviews, builds or deployments
were completed without explicit evidence.

Do not interpret a commit message as proof that a feature
is fully implemented.

### 6. Prepare the release report

Use the following structure:

1. Release overview.
2. Changes by category.
3. Breaking changes and compatibility.
4. Security considerations.
5. Operational risks.
6. Migration and deployment considerations.
7. Release checklist.
8. Unresolved questions.
9. Overall risk and release recommendation.

Recommendations must be clearly separated from confirmed
release-specific requirements.

## Risk assessment

Use the following general risk levels:

- HIGH: confirmed breaking changes, data loss potential
  or security-critical modifications.
- MEDIUM: configuration changes, new dependencies
  or significant behavior changes.
- LOW: documentation changes or non-functional refactoring.

Follow the detailed rules in `risk-assessment.md`.

## Safety restrictions

The agent operates in read-only analysis mode.

- Never push commits or tags.
- Never create branches or pull requests.
- Never deploy or restart applications.
- Never modify repository source code.
- Never execute migrations or tests.
- Only create the requested release report
  in the permitted reports directory.

## Final recommendation

Choose one of the following:

- GO: no confirmed critical blockers.
- GO WITH CONDITIONS: release is possible after
  specified checks or mitigations.
- NO-GO: confirmed critical blockers must be resolved.

Explain the reasoning and list any unresolved questions.
```

risk-assessment.md
```md
# Skill: Release Risk Assessment

## Purpose

Evaluate technical and operational risks introduced by
changes between the base and target Git references.

Every identified risk must be supported by available evidence.

## Risk levels

### HIGH

Use HIGH when confirmed changes may cause:

- Breaking API or backward compatibility changes.
- Data loss or database migration failures.
- Authentication or authorization vulnerabilities.
- Exposure of sensitive information.
- Critical application functionality failures.

Examples:

- An existing API endpoint changes its response contract.
- Authentication requirements change and existing clients
  may no longer be compatible.
- A database migration removes or restructures existing data.

### MEDIUM

Use MEDIUM when changes may cause:

- Configuration incompatibility.
- New or upgraded runtime dependencies.
- Changes to application behavior.
- External integration failures.
- Increased operational complexity.

Examples:

- A new required environment variable is introduced.
- An external service integration changes.
- Application startup requirements are modified.

### LOW

Use LOW when changes are unlikely to affect production behavior:

- Documentation updates.
- Internal refactoring without confirmed behavior changes.
- Non-functional code cleanup.
- Formatting and comments.

## Assessment procedure

For every potential risk:

1. Identify the affected component.
2. Reference a commit, file or source code fragment.
3. Describe the confirmed technical change.
4. Explain the possible impact.
5. Assign a risk level.
6. Recommend a mitigation or verification step.

## Evidence requirements

- Every confirmed risk must reference specific evidence.
- Commit messages alone are not sufficient to prove
  implementation details.
- Compare base and target source code when available.
- Do not claim a breaking change without evidence
  of an incompatible contract or behavior.
- If the base implementation is unavailable,
  explicitly mark compatibility as unverified.
- Do not claim that a vulnerability exists based only
  on a theoretical possibility.

## Unverified risks

When available information is insufficient:

- Mark the item as UNVERIFIED.
- Explain what information is missing.
- Describe what should be checked.
- Do not present an unverified assumption as a confirmed issue.

An unverified risk must not automatically increase
the confirmed overall risk level.

## Overall release risk

Determine the overall risk using the highest confirmed
individual risk:

- HIGH if at least one HIGH risk is confirmed.
- MEDIUM if there are no HIGH risks but at least
  one MEDIUM risk is confirmed.
- LOW if all confirmed risks are LOW or no relevant
  risks have been identified.

If evidence is insufficient, explicitly mention
that the assessment is incomplete.

## Mitigation recommendations

Each recommendation must be actionable.

Examples:

- Run API contract tests against existing clients.
- Verify required environment variables.
- Test authentication with valid and invalid credentials.
- Review database migration and rollback procedures.
- Verify external integration compatibility.

Do not claim that recommended checks have already
been performed without evidence.

## Output format

For each risk, provide:

| Field | Description |
|---|---|
| Risk | Short risk title |
| Severity | HIGH / MEDIUM / LOW |
| Status | CONFIRMED / UNVERIFIED |
| Evidence | Commit, file or code reference |
| Impact | Possible technical or business consequence |
| Mitigation | Recommended verification or action |
```

Далее начинается игра с токенами и оптимизацией

Мой AI Agent после добавления скиллов начал каждый раз ругаться на токены поэтому - пришлось оставить в ai agent только два tools для github mcp:

- `list_tags` — получение списка тегов репозитория;
- `list_commits` — получение информации о коммитах;

- get_file_contents пришлось вынести в отдельную ноду - она будет читать с помощью GithubMCP исходный код новой версии

Также пришлось сделать отдельную ноду которая будет читать код старой версии - Get source base

Но и этого оказалось недостаточно. Агент всё равно ругался на токены. И тут я решил - раз я всё равно делаю лабораторную, то в целом не важно насколько долго будет обрабатываться запрос. Будь я в промышленной среде - я бы конечно запросил платный api без такого жесткого лимита на токены. Но я делаю лабу, поэтому...

Я сделал цикл который после каждого end of token ждёт минуту чтобы лимит обновился

Итак моя схема выглядела в итоге вот так:

![itog](docs/screenshots/itog.jpg)

Итак запрос попадает в AI Agent - он начинает обрабатывать его, затем (я поставил настройку continue on error) цикл продолжается с ошибкой, идет на выход error и к ноде wait. Нода Wait ждет 60 секунд и далее переходим к ноде prepare retry. Там я хотел ограничить количество повторов до 3, но на самом деле это не сработало (что даже хорошо, потому что иногда нужно 4-5 попыток) и затем снова идем в ai agent где уже сбросились лимиты и он продолжает с того же места где остановился. По итогу всё получилось, и в основном надо подождать 3-5 мин пока весь этот цикл отработает. Да, несколько попыток, зато управился с беплатной версией Groq :)

В конце нода Save Release Report - filesystem MCP с tool - write file

Он записывает полученный отчет в .md

![otchet](docs/screenshots/otchet.jpg)

Схему сохраняю в json и она будет доступна по пути /lab7/docs

## 6. Настройка мониторинга

Для контроля состояния инфраструктуры был развёрнут стек мониторинга на основе Prometheus и Grafana.

В отличие от предыдущих лабораторных работ, в этой работе мониторинг настроен непосредственно для Docker Compose-инфраструктуры без использования Kubernetes.

### 6.1. Prometheus

Prometheus используется для периодического сбора метрик с основных компонентов.

Были настроены следующие targets:

| Target | Назначение |
|---|---|
| `prometheus:9090` | Метрики самого Prometheus |
| `node-exporter:9100` | Метрики VPS |
| `cadvisor:8080` | Метрики Docker-контейнеров |
| `n8n:5678` | Метрики n8n |

Для n8n предварительно была включена публикация метрик через переменную окружения:

```yaml
N8N_METRICS: "true"
```

В конфигурации Prometheus задан интервал сбора метрик 15 секунд.

Проверить доступность targets можно через веб-интерфейс Prometheus:

```text
http://prometheus.lab.local/targets
```

### 6.2. Grafana

Для визуализации метрик была развёрнута Grafana.

В ней создан dashboard:

```text
Lab7 - Release Assistant Monitoring
```

В dashboard добавлены следующие панели:

**Workflow Executions**

Показывает количество выполнений workflow с разделением по статусам.

Используемый PromQL-запрос:

```promql
sum by (status) (
  n8n_workflow_execution_duration_seconds_count
)
```

**Average Workflow Duration**

Показывает среднее время выполнения workflow.

```promql
sum(n8n_workflow_execution_duration_seconds_sum)
/
sum(n8n_workflow_execution_duration_seconds_count)
```

**n8n Memory Usage**

Показывает потребление оперативной памяти процессом n8n в мегабайтах.

```promql
n8n_process_resident_memory_bytes / 1024 / 1024
```

В результате получен dashboard, позволяющий отслеживать активность workflow, продолжительность выполнения и потребление памяти.

![grafana](docs/screenshots/grafana.jpg)

dashboard так же сохранил в json по пути /lab7/docs
## 7. Настройка алертов и уведомлений

Для автоматического обнаружения проблем был настроен Alertmanager.

Prometheus периодически проверяет условия из файла:

```text
monitoring/prometheus/rules/alert.rules.yml
```

В рамках лабораторной работы были созданы следующие правила.

| Alert | Условие | Severity |
|---|---|---|
| `WorkflowFailed` | За последние 5 минут обнаружено неуспешное выполнение workflow | critical |
| `WorkflowSlow` | 95-й перцентиль времени выполнения превышает 300 секунд | warning |
| `N8nHighMemory` | Потребление памяти n8n превышает 1 GiB | warning |
| `N8nExporterDown` | Prometheus не может получить метрики n8n | critical |

Для передачи уведомлений используется Alertmanager.

### 7.1. Конфигурация Alertmanager

Alertmanager принимает алерты от Prometheus и передаёт уведомления в Telegram.

Для этого был создан Telegram-бот и настроена интеграция с Telegram Bot API.

Токен бота хранится в отдельном файле:

```text
monitoring/alertmanager/secrets/bot-token
```

Файл исключён из Git и доступен только контейнеру Alertmanager.

В конфигурации Alertmanager задан получатель `telegram`, а также параметры группировки уведомлений и повторной отправки.

Дополнительно включена отправка уведомлений как при срабатывании алерта, так и при его разрешении (`send_resolved`).


### 7.2. Проверка отправки уведомлений

Для проверки интеграции был создан тестовый алерт `TelegramTest`, чтобы не ломать ничего.

После добавления тестового алерта Alertmanager обработал уведомление и отправил его в Telegram.

В результате в Telegram было получено сообщение о тестовом событии.

![tg](docs/screenshots/tg.jpg)

## 8. Результаты работы

В результате выполнения лабораторной работы удалось:

1. Подготовить VPS на Ubuntu 24.04.
2. Развернуть инфраструктуру с помощью Docker Compose.
3. Настроить Nginx для доступа к веб-интерфейсам сервисов.
4. Развернуть n8n и PostgreSQL.
5. Настроить GitHub MCP для получения информации о репозитории.
6. Настроить Filesystem MCP для чтения инструкций и сохранения отчётов.
7. Создать AI Release Assistant с использованием Groq.
8. Реализовать анализ изменений между версиями приложения.
9. Проверить формирование и сохранение Markdown-отчёта.
10. Развернуть Prometheus и Grafana.
11. Настроить сбор метрик n8n, VPS и Docker-контейнеров.
12. Создать правила оповещения в Prometheus.
13. Настроить Alertmanager и интеграцию с Telegram.
14. Проверить отправку тестового уведомления.

Все основные компоненты системы были развёрнуты и проверены.

## 9. Выводы

В ходе выполнения лабораторной работы я получил практический опыт построения автоматизированной системы подготовки релизов с использованием искусственного интеллекта.

Основной результат — созданный workflow в n8n, который получает данные из GitHub, использует MCP-инструменты для работы с репозиторием и файловой системой, анализирует изменения с помощью AI Agent и сохраняет итоговый отчёт.

Дополнительно была реализована система мониторинга, позволяющая отслеживать состояние инфраструктуры и работу workflow. С помощью Prometheus были настроены правила обнаружения проблем, а Alertmanager обеспечил отправку уведомлений в Telegram.

В процессе работы я закрепил навыки работы с Docker Compose, Nginx, n8n, MCP, Prometheus, Grafana и Alertmanager.

Таким образом, поставленная цель лабораторной работы была достигнута: удалось развернуть работающую систему AI Release Assistant с мониторингом и автоматическими уведомлениями.