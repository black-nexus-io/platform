"""Tenant-private knowledge base, vector chunks and curated domain source directory."""
from alembic import op
from sqlalchemy import text as sa_text

revision = "0012_knowledge_base"
down_revision = "0011_sessions_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE nexus_domain_packs (
            id uuid PRIMARY KEY,
            slug varchar(80) NOT NULL UNIQUE,
            name varchar(160) NOT NULL,
            description text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE nexus_domain_sources (
            id uuid PRIMARY KEY,
            pack_id uuid NOT NULL REFERENCES nexus_domain_packs(id) ON DELETE CASCADE,
            title varchar(240) NOT NULL,
            publisher varchar(160) NOT NULL,
            url text NOT NULL,
            jurisdiction varchar(120) NOT NULL DEFAULT 'International',
            source_type varchar(40) NOT NULL DEFAULT 'official_portal',
            verification_status varchar(40) NOT NULL DEFAULT 'registry_only',
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(pack_id,url)
        )
    """)
    op.execute("""
        CREATE TABLE nexus_knowledge_documents (
            id uuid PRIMARY KEY,
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title varchar(240) NOT NULL,
            filename varchar(240) NOT NULL,
            mime_type varchar(120) NOT NULL,
            sha256 varchar(64) NOT NULL,
            byte_size bigint NOT NULL,
            domain_slug varchar(80) NOT NULL REFERENCES nexus_domain_packs(slug),
            jurisdiction varchar(120) NOT NULL,
            source_reference text,
            license_attested boolean NOT NULL DEFAULT false,
            original_content bytea NOT NULL,
            extracted_text text NOT NULL,
            verified_for_training boolean NOT NULL DEFAULT false,
            status varchar(24) NOT NULL DEFAULT 'indexed',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(tenant_id,user_id,sha256)
        )
    """)
    op.execute("CREATE INDEX ix_nexus_knowledge_documents_owner ON nexus_knowledge_documents(tenant_id,user_id,created_at DESC)")
    op.execute("""
        CREATE TABLE nexus_knowledge_chunks (
            id uuid PRIMARY KEY,
            document_id uuid NOT NULL REFERENCES nexus_knowledge_documents(id) ON DELETE CASCADE,
            tenant_id uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            chunk_index integer NOT NULL,
            page_number integer,
            content text NOT NULL,
            embedding vector(768) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(document_id,chunk_index)
        )
    """)
    op.execute("CREATE INDEX ix_nexus_knowledge_chunks_owner ON nexus_knowledge_chunks(tenant_id,user_id,document_id)")
    op.execute("CREATE INDEX ix_nexus_knowledge_chunks_embedding ON nexus_knowledge_chunks USING hnsw (embedding vector_cosine_ops)")

    packs = [
        ("law", "Law & Regulation", "Primary legal materials. Always confirm jurisdiction, effective date and amendments."),
        ("medicine", "Medicine & Health", "Clinical and public-health references. Require professional judgment and current guidance."),
        ("construction", "Construction & Architecture", "Building safety, codes, standards and engineering reference portals."),
        ("finance", "Finance & Economics", "Financial reporting, economic statistics and regulatory reference portals."),
        ("education", "Education & Science", "Research, education and scientific reference portals."),
        ("business", "Business & Commerce", "Enterprise, trade, labour and market reference portals."),
        ("crafts-logistics", "Trades & Logistics", "Workplace safety, transport and technical standards portals."),
        ("creative", "Creative Industries", "Copyright, intellectual-property and accessibility reference portals."),
        ("engineering", "IT & Engineering", "Cybersecurity, software, engineering and technical standards portals."),
        ("everyday", "Everyday Life", "Public services, consumer protection and general reference portals."),
    ]
    import uuid
    pack_ids = {}
    for slug, name, description in packs:
        pack_id = uuid.uuid5(uuid.NAMESPACE_URL, "black-nexus-domain-pack:" + slug)
        pack_ids[slug] = pack_id
        op.get_bind().execute(
            sa_text("INSERT INTO nexus_domain_packs(id,slug,name,description) VALUES (:id,:slug,:name,:description)"),
            {"id": pack_id, "slug": slug, "name": name, "description": description},
        )

    sources = [
        ("law", "EUR-Lex", "Publications Office of the European Union", "https://eur-lex.europa.eu/", "European Union"),
        ("law", "HUDOC", "European Court of Human Rights", "https://hudoc.echr.coe.int/", "Council of Europe"),
        ("law", "UN Treaty Collection", "United Nations", "https://treaties.un.org/", "International"),
        ("medicine", "WHO Publications", "World Health Organization", "https://www.who.int/publications", "International"),
        ("medicine", "NICE Guidance", "National Institute for Health and Care Excellence", "https://www.nice.org.uk/guidance", "United Kingdom"),
        ("medicine", "CDC Clinical Guidance", "Centers for Disease Control and Prevention", "https://www.cdc.gov/", "United States"),
        ("construction", "Eurocodes", "European Commission Joint Research Centre", "https://eurocodes.jrc.ec.europa.eu/", "European Union"),
        ("construction", "OSHA Standards", "Occupational Safety and Health Administration", "https://www.osha.gov/laws-regs", "United States"),
        ("finance", "IMF Data", "International Monetary Fund", "https://www.imf.org/en/Data", "International"),
        ("finance", "World Bank Data", "World Bank", "https://data.worldbank.org/", "International"),
        ("finance", "IFRS Standards", "IFRS Foundation", "https://www.ifrs.org/issued-standards/list-of-standards/", "International"),
        ("education", "UNESCO Digital Library", "UNESCO", "https://unesdoc.unesco.org/", "International"),
        ("education", "PubMed", "U.S. National Library of Medicine", "https://pubmed.ncbi.nlm.nih.gov/", "International"),
        ("business", "OECD Data", "Organisation for Economic Co-operation and Development", "https://data.oecd.org/", "International"),
        ("business", "ILO Statistics", "International Labour Organization", "https://ilostat.ilo.org/", "International"),
        ("crafts-logistics", "ILO Safety and Health", "International Labour Organization", "https://www.ilo.org/topics-and-sectors/safety-and-health-work", "International"),
        ("crafts-logistics", "UNECE Transport", "United Nations Economic Commission for Europe", "https://unece.org/transport", "International"),
        ("creative", "WIPO Resources", "World Intellectual Property Organization", "https://www.wipo.int/", "International"),
        ("creative", "EUIPO", "European Union Intellectual Property Office", "https://www.euipo.europa.eu/", "European Union"),
        ("engineering", "NIST Cybersecurity", "National Institute of Standards and Technology", "https://www.nist.gov/cyberframework", "United States"),
        ("engineering", "OWASP Cheat Sheets", "OWASP Foundation", "https://cheatsheetseries.owasp.org/", "International"),
        ("engineering", "IETF RFCs", "Internet Engineering Task Force", "https://www.rfc-editor.org/", "International"),
        ("everyday", "Your Europe", "European Commission", "https://europa.eu/youreurope/", "European Union"),
        ("everyday", "UN Data", "United Nations Statistics Division", "https://data.un.org/", "International"),
    ]
    for slug, title, publisher, url, jurisdiction in sources:
        source_id = uuid.uuid5(uuid.NAMESPACE_URL, "black-nexus-domain-source:" + url)
        op.get_bind().execute(
            sa_text("""INSERT INTO nexus_domain_sources(id,pack_id,title,publisher,url,jurisdiction,source_type,verification_status)
            VALUES (:id,:pack,:title,:publisher,:url,:jurisdiction,'official_portal','registry_only')"""),
            {"id": source_id, "pack": pack_ids[slug], "title": title, "publisher": publisher,
             "url": url, "jurisdiction": jurisdiction},
        )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS nexus_knowledge_chunks")
    op.execute("DROP TABLE IF EXISTS nexus_knowledge_documents")
    op.execute("DROP TABLE IF EXISTS nexus_domain_sources")
    op.execute("DROP TABLE IF EXISTS nexus_domain_packs")
