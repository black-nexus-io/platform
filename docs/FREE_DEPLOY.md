# FREE_DEPLOY - BLACK NEXUS public preview

Last reviewed: 2026-12-31
Repository: `black-nexus-io/platform`

This guide describes a **$0 preview deployment**, not a production guarantee. Free-tier limits and provider terms can change; re-check the linked pricing pages before creating resources. Do not add a payment method or upgrade a plan just to follow this guide.

## 1. Recommended preview topology

| Component              | Provider                          | Free endpoint                         | Important limitation                                                                                                                                         |
| ---------------------- | --------------------------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Next.js Studio         | Vercel Hobby                      | `https://<project>.vercel.app`        | Hobby is for personal/non-commercial use only.                                                                                                               |
| FastAPI                | Render Free Web Service           | `https://<service>.onrender.com`      | Sleeps after 15 minutes idle; cold start can take about a minute.                                                                                            |
| PostgreSQL + pgvector  | Supabase Free                     | Supabase PostgreSQL connection string | Free-tier quotas, inactivity pausing and backup limitations apply; verify current limits before relying on it.                                               |
| Model Gateway / Ollama | Not covered by this free topology | -                                     | The current architecture expects a Model Gateway and Ollama runtime. A free CPU web service is not a dependable host for production inference or GPU models. |

This can provide a publicly shareable **frontend preview** and a low-traffic API/database test environment. It does **not** provide reliable, always-on, self-hosted model inference at $0. The local Model Gateway/Ollama running on the developer PC is not reachable after the local Cloudflare tunnel is stopped. Do not point a public deployment at localhost or at the temporary Quick Tunnel URL.

### Provider alternatives

- **Railway Free** can host small container services and databases with $5 of monthly usage, no credit card, and sleep-on-idle behavior. Services stop when the monthly allowance is exhausted. It is a usage allowance, not unlimited hosting.
- **Render Free** is the simpler default for the API. Free web services sleep after 15 minutes without inbound traffic. Render's free Postgres expires after 30 days, so use the external Supabase database for persistent test data.
- Do not use a free Render Postgres instance as the long-term database.

## 2. Before deploying: repository-specific blockers

The current repository is not yet a one-click public deployment. Resolve these items before inviting external users:

**CORS is configurable in the API now.** `apps/api/app/main.py` reads a comma-separated `CORS_ORIGINS` environment variable, trims whitespace/trailing slashes and defaults to the two local Studio origins. The Render blueprint sets it to `https://black-nexus.vercel.app`. If Vercel assigns a different production hostname, update this single Render environment variable to the exact deployed origin and redeploy the API. Do not use `*` with credentialed requests.
**The model runtime is separate.** The architecture in `docs/ARCHITECTURE.md` is FastAPI -> Model Gateway -> Ollama. The API container alone does not include the Model Gateway or model weights. Deploy and securely connect the gateway and a compatible inference runtime before promising that chat/agent inference works. A $0 CPU tier is suitable only for a limited integration experiment, not dependable model serving.

**Production authentication must be enabled.** Set `APP_ENV=production` and `DEV_AUTH_ENABLED=false`. Generate a unique `JWT_SECRET` of at least 32 random characters. Never expose server secrets as `NEXT_PUBLIC_*` variables.

**Persistent file storage is not local disk.** Free container filesystems may be ephemeral. If document upload/storage is enabled, configure a supported external S3-compatible store and test it; otherwise disable or avoid those features in the public preview.

**Run database migrations before accepting traffic.** The API uses Alembic migrations under `apps/api/migrations`; deploy the schema to the Supabase database before relying on `/health/ready`.

The frontend reads `NEXT_PUBLIC_API_BASE_URL`. Set it at Vercel build time to the public Render API URL. Local development uses the ignored `apps/web/.env.local` file; do not commit it. The frontend also has development fallback values for tenant/user IDs; validate the real sign-in/session flow and remove any development-only assumptions before inviting external users.

## 3. Create the Supabase PostgreSQL + pgvector database

1. In [Supabase Dashboard](https://supabase.com/dashboard), create a project named `black-nexus-platform` in **Central EU (Frankfurt)** (`eu-central-1`) if available. Select the intended organization and review the displayed price before confirming creation. The Free plan has quotas and inactivity/backup limitations; verify the current [Supabase pricing](https://supabase.com/pricing) and [Free plan limits](https://supabase.com/docs/guides/platform/billing-on-supabase).
2. After the project reaches **Healthy**, open **Database → Extensions**, search for `vector`, and enable the `vector` extension. It may also be enabled by the repository's first Alembic migration; explicitly enabling it in Dashboard makes the setup state visible before deploy.
3. Open **Connect** (top of the project dashboard) or **Project Settings → Database → Connection string**. Choose **URI** and select **Session pooler** for the Render API. Copy the generated URI exactly; do not compose the host, username or password yourself. The session pooler is preferred for this long-running SQLAlchemy API and Alembic migrations. Use **Transaction pooler** only if required by connection/network constraints; transaction pooling is intended for short-lived/serverless connections and has different session semantics.
4. Keep the connection string private. Paste it directly into Render's `DATABASE_URL` secret, never into GitHub, this document, Vercel or browser-visible configuration. Do not send the password in chat or screenshots.
5. The API uses SQLAlchemy with psycopg 3. For the URL scheme, ensure it begins `postgresql+psycopg://` (if Supabase provides `postgresql://`, change only that prefix). Ensure the query string includes `sslmode=require`. If the copied URL already has query parameters, append `&sslmode=require`; otherwise append `?sslmode=require`. Preserve the generated pooler hostname, port, username and password unchanged. Alembic reads the same `DATABASE_URL` through `apps/api/migrations/env.py`, so this format is used for both app connections and migrations.

**Recommended Render setting:** use Supabase **Session pooler** URI + `sslmode=require` as `DATABASE_URL`. The `render.yaml` intentionally leaves it `sync: false` so no credential enters Git. For migrations, Render runs `alembic upgrade head` at container startup before Uvicorn starts. If the migration fails, the service will not become healthy; inspect Render logs and verify the Supabase URL/credentials and that `vector` is enabled.

## 4. Deploy the API to Render Free

1. Create a Render account and connect GitHub access to `black-nexus-io/platform`.
2. In the Render dashboard choose **New -> Blueprint**, select this repository and the `main` branch. Render reads the root `render.yaml` and creates the API service using the free plan.
3. When prompted, provide the Supabase Session Pooler `DATABASE_URL` as described in section 3. The blueprint generates a private `JWT_SECRET`, sets `APP_ENV=production`, disables development authentication, sets `PORT=8000`, and configures CORS for `https://black-nexus.vercel.app`.
4. The Docker image is built from repository root using `apps/api/Dockerfile`. At container startup, the Dockerfile runs `alembic upgrade head` before starting Uvicorn. If migrations fail, the API does not start; check Render logs and the Supabase connection string.
5. Copy the public Render service URL. It will look like `https://<service>.onrender.com`.

Add these private API environment variables only when enabling Whop checkout/webhooks:

- `WHOP_API_KEY`
- `WHOP_ACCOUNT_ID`
- `WHOP_WEBHOOK_SECRET`
- `WHOP_STARTER_CHECKOUT_URL`
- `WHOP_PRO_CHECKOUT_URL`
- `WHOP_BUSINESS_CHECKOUT_URL`

The webhook URL after deployment will be:

```
https://<service>.onrender.com/api/v1/billing/whop/webhook
```

Register that exact HTTPS URL in Whop. Use the production webhook secret generated by Whop. Never put secrets in GitHub, this document, client-side code or a public issue.

Render Free web services sleep after 15 minutes without inbound traffic and can take about a minute to wake. They have ephemeral filesystems, no shell/SSH access, and are intended for previews rather than production. Free Render Postgres databases expire after 30 days; this guide uses Supabase instead. See [Render Free services](https://render.com/docs/free) and [Render Blueprint YAML](https://render.com/docs/blueprint-spec).

## 5. Deploy the Next.js frontend to Vercel

> **Plan restriction:** Vercel's free Hobby plan is limited to personal/non-commercial use under its Terms of Service. It is suitable for a non-commercial preview/portfolio deployment, not a commercial or monetized BLACK NEXUS service. Check the current plan terms before using it.

1. Create a Vercel account and import `black-nexus-io/platform` from GitHub. Select `main` as the production branch.
2. Configure the project:
   - Framework Preset: **Next.js**.
   - Root Directory: **`apps/web`**.
   - Enable **Include source files outside the Root Directory in the Build Step**. The npm manifest, lockfile and build script are at repository root.
   - Keep the default Next.js output directory.
3. `apps/web/vercel.json` supplies the install command `cd ../.. && npm ci` and build command `cd ../.. && npm run build:web`. The project config is located inside the selected Vercel Root Directory.
4. Add these build environment variables:
   - `NEXT_PUBLIC_API_BASE_URL=https://<service>.onrender.com`
   - `NEXT_PUBLIC_APP_ENV=production`
5. Do not add `DATABASE_URL`, `JWT_SECRET`, Whop secrets, model provider credentials or storage keys to Vercel or any `NEXT_PUBLIC_*` variable.
6. Deploy. Vercel assigns a public `*.vercel.app` hostname. The committed Render blueprint currently allows `https://black-nexus.vercel.app`; claim that exact project name if available. If Vercel assigns a different hostname, update Render's `CORS_ORIGINS` to that exact origin and redeploy the API.
7. Test sign-in, API requests and the browser console. Keep the Vercel production hostname and Render `CORS_ORIGINS` exactly aligned.

See [Vercel build configuration](https://vercel.com/docs/builds/configure-a-build), [Vercel monorepos](https://vercel.com/docs/monorepos) and [Vercel Hobby limits](https://vercel.com/docs/plans/hobby).

## 6. Railway alternative for the API

If Render's cold-start behavior or Docker configuration is unsuitable:

1. Create a Railway account and connect GitHub.
2. Create a project from `black-nexus-io/platform`.
3. Add an API service using `apps/api/Dockerfile` (repository root as the build context).
4. Add the same API environment variables as in section 4 and set the service's public networking/domain option to generate a `*.up.railway.app` URL.
5. The Dockerfile applies Supabase migrations at container startup before Uvicorn accepts traffic.
6. Set the Vercel `NEXT_PUBLIC_API_BASE_URL` and API CORS origin to the Railway URL.

Railway Free currently includes $5 of monthly resource usage, up to three services per project, and sleep-on-idle behavior. If the allowance is exhausted, services stop until the next billing cycle or an upgrade. It is a capped test allowance, not guaranteed always-on hosting. See [Railway Free plan](https://docs.railway.com/pricing/free-plan).

## 7. Final verification checklist

- [ ] The Vercel production URL opens over HTTPS.
- [ ] The API `/health/live` returns HTTP 200.
- [ ] The API `/health/ready` returns HTTP 200 and confirms PostgreSQL connectivity.
- [ ] Browser requests from the exact Vercel origin pass CORS.
- [ ] Production sign-in works; development authentication is disabled.
- [ ] API migrations are current.
- [ ] Model Gateway and Ollama/inference runtime are reachable from the API, or inference-dependent UI is clearly marked unavailable.
- [ ] File uploads are disabled or use persistent external object storage.
- [ ] Whop webhook uses the public API URL and production secret; verify a real test event before enabling payments.
- [ ] No `.env`, private key, database URL or server secret is tracked by Git.
- [ ] Free-tier usage/quotas and provider terms are checked before sharing the link widely.

## 8. What $0 does and does not mean

A $0 deployment can make a prototype URL publicly reachable, but free tiers can sleep, pause at quota limits, change terms or remove resources. Supabase Free is suitable for development and small tests, not a substitute for tested backups and production database operations. The current self-hosted inference architecture still needs compute for the Model Gateway and Ollama model runtime; a stable public AI service cannot be promised at zero cost with the listed free tiers.

Do not enter payment details or enable automatic upgrades unless you explicitly decide to move beyond the $0 setup.
