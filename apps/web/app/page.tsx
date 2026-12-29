export const dynamic = "force-dynamic";

type ApiHealth = { status: string; service?: string };

async function getApiHealth(): Promise<ApiHealth | null> {
  const baseUrl = process.env.API_BASE_URL ?? "http://localhost:8000";
  try {
    const response = await fetch(new URL("/health/live", baseUrl), {
      cache: "no-store",
      signal: AbortSignal.timeout(1500),
    });
    if (!response.ok) return null;
    return (await response.json()) as ApiHealth;
  } catch {
    return null;
  }
}

export default async function HomePage() {
  const health = await getApiHealth();
  return (
    <main className="shell">
      <header className="topbar">
        <span className="wordmark">BLACK NEXUS</span>
        <span className="product-label">NEXUS AGENTS / DOSSIER ENGINE</span>
      </header>
      <section className="hero">
        <p className="eyebrow">VENDOR REVIEW WORKSPACE</p>
        <h1>Evidence before decisions.</h1>
        <p className="intro">
          A controlled workspace for onboarding and renewal reviews,
          source-backed findings, and human-reviewed vendor dossiers.
        </p>
        <div className="status">
          <span className={health ? "dot online" : "dot offline"} />
          <span>API liveness: {health?.status ?? "not reachable"}</span>
        </div>
        <p className="footnote">
          MVP foundation · PostgreSQL-backed API · Onboarding + Renewal
        </p>
      </section>
    </main>
  );
}
