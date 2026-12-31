# FREE_DEPLOY - BLACK NEXUS public preview

Last reviewed: 2026-12-31  
Repository: `black-nexus-io/platform`

This guide describes a **$0 preview deployment**, not a production guarantee. Free-tier limits and provider terms can change; re-check the linked pricing pages before creating resources. Do not add a payment method or upgrade a plan just to follow this guide.

## 1. Recommended preview topology

| Component              | Provider                          | Free endpoint                    | Important limitation                                                                                                                                         |
| ---------------------- | --------------------------------- | -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Next.js Studio         | Vercel Hobby                      | `https://<project>.vercel.app`   | Hobby is for personal/non-commercial use only.                                                                                                               |
| FastAPI                | Render Free Web Service           | `https://<service>.onrender.com` | Sleeps after 15 minutes idle; cold start can take about a minute.                                                                                            |
| PostgreSQL + pgvector  | Neon Free                         | Neon connection string           | 1 GB storage/project, 100 CU-hours/project/month, 5 GB public egress/project; compute scales to zero after inactivity.                                       |
| Model Gateway / Ollama | Not covered by this free topology | -                                | The current architecture expects a Model Gateway and Ollama runtime. A free CPU web service is not a dependable host for production inference or GPU models. |

This can provide a publicly shareable **frontend preview** and a low-traffic API/database test environment. It does **not** provide reliable, always-on, self-hosted model inference at $0. The local Model Gateway/Ollama running on the developer PC is not reachable after the local Cloudflare tunnel is stopped. Do not point a public deployment at localhost or at the temporary Quick Tunnel URL.

### Provider alternatives

- **Railway Free** can host small container services and databases with $5 of monthly usage, no credit card, and sleep-on-idle behavior. Services stop when the monthly allowance is exhausted. It is a usage allowance, not unlimited hosting.
- **Render Free** is the simpler default for the API. Free web services sleep after 15 minutes without inbound traffic. Render's free Postgres expires after 30 days, so use Neon for any data that must persist beyond a short test.
- Do not use a free Render Postgres instance as the long-term database.

## 2. Before deploying: repository-specific blockers

The current repository is not yet a one-click public deployment. Resolve these items before inviting external users:

**CORS is local-only.** `apps/api/app/main.py` currently allows only `http://localhost:3000` and `http://127.0.0.1:3000`. The API must allow the exact Vercel production origin. The file already imports `os`; replace the hard-coded `allow_origins` argument with a configurable list, for example:

```python
cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
```

Then pass `allow_origins=cors_origins` to `CORSMiddleware`. In the deployed API environment set `CORS_ORIGINS=https://<project>.vercel.app`. Do not use `*` with credentialed requests.

**The model runtime is separate.** The architecture in `docs/ARCHITECTURE.md` is FastAPI -> Model Gateway -> Ollama. The API container alone does not include the Model Gateway or model weights. Deploy and securely connect the gateway and a compatible inference runtime before promising that chat/agent inference works. A $0 CPU tier is suitable only for a limited integration experiment, not dependable model serving.

**Production authentication must be enabled.** Set `APP_ENV=production` and `DEV_AUTH_ENABLED=false`. Generate a unique `JWT_SECRET` of at least 32 random characters. Never expose server secrets as `NEXT_PUBLIC_*` variables.

**Persistent file storage is not local disk.** Free container filesystems may be ephemeral. If document upload/storage is enabled, configure a supported external S3-compatible store and test it; otherwise disable or avoid those features in the public preview.

**Run database migrations before accepting traffic.** The API uses Alembic migrations under `apps/api/migrations`; deploy the schema to the Neon database before relying on `/health/ready`.

The frontend currently reads `NEXT_PUBLIC_API_BASE_URL` and defaults to `http://localhost:8010`. Set it at Vercel build time to the public API URL. The frontend also has development fallback values for tenant/user IDs; validate the real sign-in/session flow and remove any development-only assumptions before inviting external users.

## 3. Create the Neon PostgreSQL database

1. Create a free account at [Neon](https://neon.com/).
2. Create a project and select a region close to the backend region where possible.
3. Open the project dashboard and copy the pooled or direct PostgreSQL connection string. Use the connection string supplied by Neon; do not construct one manually.
4. Keep the connection string private. It belongs in the API host's `DATABASE_URL` secret, never in Vercel or browser-visible configuration.
5. Confirm that the connection string uses TLS/SSL as provided by Neon. The project uses SQLAlchemy with psycopg and requires PostgreSQL; migrations also enable/use pgvector.

Neon Free currently documents 100 CU-hours per project per month, 1 GB storage per project and 5 GB public network transfer per project. Free compute scales to zero after five minutes of inactivity. Review [Neon plans and limits](https://neon.com/docs/introduction/plans).

## 4. Deploy the API to Render Free

1. Create an account at [Render](https://render.com/) and connect the GitHub account that can access `black-nexus-io/platform`.
2. In the Render dashboard choose **New - Web Service**, then select the repository and `main` branch.
3. Configure the service:
   - Runtime: **Docker**
   - Root Directory: repository root (`.`)
   - Dockerfile Path: `apps/api/Dockerfile`
   - Instance Type: **Free**
   - Health Check Path: `/health/ready`
   - Port: use `8000` (the current API Dockerfile listens on port 8000; if the provider requires a `PORT` environment variable, set `PORT=8000`).
4. Add the environment variables listed below. Use Render's secret/environment-variable UI; do not commit them to Git.
5. Before the first public test, make the CORS change in section 2 and deploy the API again.
6. Apply migrations using a one-off shell/command supported by the selected host, from the API container working directory:
   ```sh
   alembic upgrade head
   ```
   Do this once against the intended Neon database before exposing the app. Confirm `/health/ready` returns HTTP 200.
7. Copy the Render service URL. It will look like `https://<service>.onrender.com`.

Render Free web services sleep after 15 minutes without inbound traffic and may take about a minute to wake. They have ephemeral filesystems and are not intended for production. Free Render Postgres databases expire after 30 days. See [Render Free services](https://render.com/docs/free).

### API environment variables

Set only variables needed by the deployed services. At minimum:

- `APP_ENV=production`
- `DEV_AUTH_ENABLED=false`
- `DATABASE_URL` = Neon connection string
- `JWT_SECRET` = newly generated random secret, at least 32 characters
- `PORT=8000` if required by the host
- `CORS_ORIGINS=https://<project>.vercel.app` after the API supports this variable

For Whop billing, add these as private API environment variables only when enabling public checkout/webhooks:

- `WHOP_API_KEY`
- `WHOP_WEBHOOK_SECRET`
- `WHOP_STARTER_CHECKOUT_URL`
- `WHOP_PRO_CHECKOUT_URL`
- `WHOP_BUSINESS_CHECKOUT_URL`

The webhook URL after deployment will be:

```
https://<service>.onrender.com/api/v1/billing/whop/webhook
```

Register that exact HTTPS URL in the Whop webhook configuration. Use the production webhook secret generated by Whop. Never paste the secret into GitHub, this document, client-side code or a public issue.

The model gateway settings and any object-storage credentials must be added only after the gateway/storage services have been deployed and their network addresses and requirements have been verified. Do not copy local `.env` values blindly.

## 5. Deploy the Next.js frontend to Vercel

> **Plan restriction:** Vercel's free Hobby plan is limited by its Terms of Service to personal or non-commercial use. It is suitable for a non-commercial preview/portfolio deployment. Do not use Hobby for a commercial BLACK NEXUS service or monetized production workload; check Vercel's current plan terms first.

1. Create a Vercel account at [Vercel](https://vercel.com/) and import the GitHub repository `black-nexus-io/platform`.
2. Select the `main` branch.
3. Configure the monorepo:
   - Framework Preset: **Next.js**
   - Root Directory: repository root (`.`), not `apps/web` (the npm package manifest and dependencies are at repository root).
   - Install Command: `npm ci`
   - Build Command: `npm run build:web`
   - Output Directory: leave the framework default; do not enter a static export directory.
4. Add these build environment variables:
   - `NEXT_PUBLIC_API_BASE_URL=https://<service>.onrender.com`
   - `NEXT_PUBLIC_APP_ENV=production`
5. Do not add `DATABASE_URL`, `JWT_SECRET`, Whop secrets, model provider credentials or storage keys to Vercel's `NEXT_PUBLIC_*` variables. Only public browser configuration belongs in that namespace.
6. Deploy. Vercel assigns a public `*.vercel.app` project domain automatically. Use the production project domain shown under **Settings - Domains**, not a temporary preview deployment URL.
7. Copy that exact production origin into the API's `CORS_ORIGINS` setting, redeploy the API, then test sign-in, API requests and the browser console.

The repository's Next.js config uses standalone output and the build script prepares standalone assets. Verify the first Vercel build in the deployment logs; if Vercel's Next.js builder reports a conflict with standalone output, adjust the Next.js deployment configuration specifically for Vercel before sharing the URL.

See [Vercel Hobby limits](https://vercel.com/docs/plans/hobby), [Vercel generated URLs](https://vercel.com/docs/deployments/generated-urls) and [Vercel Terms of Service](https://vercel.com/legal/terms).

## 6. Railway alternative for the API

If Render's cold-start behavior or Docker configuration is unsuitable:

1. Create a Railway account and connect GitHub.
2. Create a project from `black-nexus-io/platform`.
3. Add an API service using `apps/api/Dockerfile` (repository root as the build context).
4. Add the same API environment variables as in section 4 and set the service's public networking/domain option to generate a `*.up.railway.app` URL.
5. Apply migrations against Neon before sending traffic.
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

A $0 deployment can make a prototype URL publicly reachable, but free tiers can sleep, pause at quota limits, change terms or remove resources. Neon Free is suitable for development and small tests, not a substitute for tested backups and production database operations. The current self-hosted inference architecture still needs compute for the Model Gateway and Ollama model runtime; a stable public AI service cannot be promised at zero cost with the listed free tiers.

Do not enter payment details or enable automatic upgrades unless you explicitly decide to move beyond the $0 setup.
