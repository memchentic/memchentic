# memchentic Helm chart

Deploys the single application image (FastAPI + FastMCP + React SPA) and
optional in-cluster pgvector Postgres.

Image default: `registry.memchentic.ai/memchentic/memchentic:<Chart.appVersion>`
(pinned; mirrored to GHCR). Set `image.tag` to deploy another release. Do not
deploy `latest`.

## Required values

| Value | Why |
| --- | --- |
| `config.baseUrl` | Public https origin. The chart refuses to render without it |
| `secrets.existingSecret` | Name of the Secret, in the default mode `secrets.mode: existing` |

Set `config.corsOrigins` to the same origin as `config.baseUrl`. Every other
`config.*` value maps to one environment variable; `values.yaml` names it, and
`docker/README.md` describes it.

## Install

```bash
helm upgrade --install memchentic ./helm \
  -n memchentic --create-namespace \
  --set config.baseUrl=https://memchentic.example.com \
  --set config.corsOrigins=https://memchentic.example.com \
  --set secrets.existingSecret=memchentic-env
```

Put longer configuration in a values file and pass it with `-f my-values.yaml`.

`replicaCount` defaults to `1`. Multi-replica is supported: auth rate limits,
bootstrap and hygiene automation coordinate through Postgres. Size
`config.dbPoolSize` and `config.dbMaxOverflow` so

```text
replicas × (pool_size + max_overflow + 1 LISTEN) < postgres max_connections
```

with headroom. See `helm/examples/scaled.yaml`. When running more than one
replica, prefer `migrations.initContainer.enabled: true` so app pods do not
hold the owner-role password. Boot DDL and Alembic still use a Postgres
advisory lock across rolling updates.

For an external or CloudNativePG database, see `helm/examples/external-cnpg.yaml`.
The owner role must be a superuser (documented there and under External Postgres).

## Secret modes

Set `secrets.mode` to exactly one of:

| Mode | Behavior |
| --- | --- |
| `existing` | Default. Use `secrets.existingSecret` (any sync tool). |
| `externalSecret` | Chart creates an ExternalSecret; cluster needs [External Secrets Operator](https://external-secrets.io/) and a SecretStore. |
| `inline` | Chart creates a Secret from `secrets.inline.*` (dev only). |

Required Secret keys. The application refuses to start when one of the first
five is missing, a placeholder, or too short:

| Key | Rule |
| --- | --- |
| `ADMIN_PASSWORD` | 16 or more characters |
| `ADMIN_API_KEY` | 16 or more characters |
| `POSTGRES_PASSWORD` | 16 or more characters; password of the owner role (migrations) |
| `POSTGRES_APP_PASSWORD` | 16 or more characters; password of the app role `memchentic_app` (all request queries) |
| `ENCRYPTION_KEY` | 32 or more characters; encrypts signing keys and the SMTP password; after a change those values cannot be read |
| `OAUTH_CLIENT_SECRET` | May be empty when `OAUTH_PROVIDER=internal` |

### Vault (homelab-style)

SecretStore points at Vault; chart ExternalSecret maps properties. Every key
under `secrets.externalSecret.data` maps one secret to a provider item. A
blank `key` omits that secret from the ExternalSecret. Five secrets always
need a `key` and the render fails without one: `ADMIN_PASSWORD`,
`ADMIN_API_KEY`, `POSTGRES_PASSWORD`, `POSTGRES_APP_PASSWORD` and
`ENCRYPTION_KEY`. `OAUTH_CLIENT_SECRET`, `SMTP_PASSWORD`,
`MEMORY_LLM_API_KEY` and `MEMORY_DECISION_API_KEY` are optional; leave their
`key` blank to omit them (the application then treats them as empty). Set
`OAUTH_CLIENT_SECRET` when you use an external provider:

```yaml
secrets:
  mode: externalSecret
  externalSecret:
    secretStoreRef:
      name: memchentic-vault
      kind: SecretStore
    data:
      ADMIN_PASSWORD:
        key: k8s/memchentic
        property: ADMIN_PASSWORD
      ADMIN_API_KEY:
        key: k8s/memchentic
        property: ADMIN_API_KEY
      POSTGRES_PASSWORD:
        key: k8s/memchentic
        property: POSTGRES_PASSWORD
      POSTGRES_APP_PASSWORD:
        key: k8s/memchentic
        property: POSTGRES_APP_PASSWORD
      ENCRYPTION_KEY:
        key: k8s/memchentic
        property: ENCRYPTION_KEY
      OAUTH_CLIENT_SECRET:
        key: k8s/memchentic
        property: OAUTH_CLIENT_SECRET
      SMTP_PASSWORD:
        key: k8s/memchentic
        property: SMTP_PASSWORD
      MEMORY_LLM_API_KEY:
        key: k8s/memchentic
        property: MEMORY_LLM_API_KEY
      MEMORY_DECISION_API_KEY:
        key: k8s/memchentic
        property: MEMORY_DECISION_API_KEY
```

Vault KV v2 path example: `secret/k8s/memchentic`. Optional
`MEMORY_LLM_API_KEY` is only needed when using the optional ingest LLM
(`MEMORY_LLM_PROVIDER` / `MEMORY_LLM_BASE_URL` / `MEMORY_LLM_MODEL` on the
ConfigMap). Optional `MEMORY_DECISION_API_KEY` is for the System One
decision gate (`MEMORY_DECISION_BASE_URL` / `MEMORY_DECISION_MODEL` on the
ConfigMap; Jev hosted or Kev self-hosted).

### AWS Secrets Manager

Use an ESO `SecretStore` / `ClusterSecretStore` with provider `aws`. Set each
`secrets.externalSecret.data.<KEY>.key` to the secret name or ARN and
`property` to the JSON field.

### 1Password

Use an ESO store with provider `onepassword` (Connect). Set each
`secrets.externalSecret.data.<KEY>.key` to the item path and `property` to
the field name.

## External Postgres

```yaml
postgres:
  enabled: false
config:
  postgresHostname: my.db.example
```

`POSTGRES_PASSWORD` and `POSTGRES_APP_PASSWORD` still come from the resolved
Secret.

The owner role (`POSTGRES_USER`) must be a Postgres superuser, as it is in
the bundled Postgres. A deployment whose owner role is not a superuser is
not supported: row-level security then also applies inside the database
functions that sign-in uses, and sign-in with an API key fails.

To verify the server certificate, mount the CA bundle with `extraVolumes`
and `extraVolumeMounts`, and set `config.postgresSslmode: verify-full` and
`config.postgresSslrootcert` to the mounted path. `values.yaml` has an
example above `extraVolumes`.

## Migrations

By default the application applies schema migrations when it starts, and so
holds the owner-role password (`POSTGRES_PASSWORD`) for its whole lifetime.
Set `migrations.initContainer.enabled: true` to apply them in an init
container (`python -m memchentic.migrate`). The application container then
starts with `RUN_MIGRATIONS_ON_BOOT=false` and an empty `POSTGRES_PASSWORD`.
The init container can start before the bundled Postgres is ready; it then
exits with an error and Kubernetes retries it.

## Ingress

When the Ingress is enabled, set `config.forwardedAllowIps` to the address
range of the ingress controller; otherwise all clients share one rate-limit
bucket.

## Upgrading from chart 0.1.x

Chart 0.2.0 adds `app.kubernetes.io/component: application` to the application
selector. Kubernetes does not allow a Deployment selector to change, so delete
the Deployment once before the upgrade. The database and its volume are not
touched. The application is unavailable until the new pod is ready.

    kubectl delete deployment <deployment>
    helm upgrade <release> <chart> -f <your values>

`<deployment>` is `<release>-memchentic`. When the release name contains
`memchentic`, it is the release name alone (`helm upgrade --install memchentic ./helm`
creates the Deployment `memchentic`).

Chart 0.2.0 also adds a NetworkPolicy for the bundled Postgres
(`postgres.networkPolicy.enabled`, default `true`). Only the application
pods may connect. List other workloads that connect to the database (backup,
monitoring) in `postgres.networkPolicy.extraFrom`.

A release whose computed full name is longer than 43 characters gets shorter
object names. With an external database, Helm replaces the Deployment, the
Service and the ConfigMap under the shorter name on upgrade; no data is
involved.
