#!/usr/bin/env node
/**
 * Writes crawlable city SEO HTML into frontend/public/{ottawa,toronto}/,
 * neighbourhood hubs, and /alternatives/* comparison pages.
 * Neighbourhood × service URLs are not generated (they 301 to city × service).
 * Crawlers get real titles, copy, and JSON-LD — not the SPA shell.
 */
const fs = require('fs');
const path = require('path');

const data = require('../src/seo/cities.json');
const publicDir = path.join(__dirname, '../public');

function fill(str, city, neighbourhood = '', service = '') {
  return String(str)
    .replaceAll('{city}', city)
    .replaceAll('{neighbourhood}', neighbourhood)
    .replaceAll('{service}', service);
}

function esc(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function categoriesFor(cityName) {
  return data.categories.map((c) => ({
    ...c,
    title: fill(c.title, cityName),
    description: fill(c.description, cityName),
    h1: fill(c.h1, cityName),
    blurb: fill(c.blurb, cityName),
    extra: c.extra ? fill(c.extra, cityName) : '',
    covers: Array.isArray(c.covers) ? c.covers.map((item) => fill(item, cityName)) : [],
  }));
}

function nearMeCats(cityName) {
  const slugs = new Set(data.nearMeCategorySlugs || []);
  return categoriesFor(cityName).filter((c) => slugs.has(c.slug));
}

function faqSchema(faq) {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: faq.map((item) => ({
      '@type': 'Question',
      name: item.q,
      acceptedAnswer: { '@type': 'Answer', text: item.a },
    })),
  };
}

function orgSchema() {
  return {
    '@context': 'https://schema.org',
    '@type': 'Organization',
    name: data.brand,
    url: `${data.siteUrl}/`,
    description: data.home.description,
    areaServed: { '@type': 'Country', name: 'Canada' },
    sameAs: data.sameAs,
  };
}

function websiteSchema() {
  return {
    '@context': 'https://schema.org',
    '@type': 'WebSite',
    name: data.brand,
    url: `${data.siteUrl}/`,
    description: data.home.description,
    publisher: { '@type': 'Organization', name: data.brand, url: `${data.siteUrl}/` },
    inLanguage: 'en-CA',
  };
}

function cityLinks() {
  return data.cities
    .map((c) => `<a href="/${c.slug}/">${esc(c.city)} services</a>`)
    .join(' · ');
}

function footerLinks() {
  const near = '<a href="/near-me/">Near me</a>';
  const alt = '<a href="/alternatives/">Alternatives</a>';
  const pricing = '<a href="/pricing/">Pricing</a>';
  const play = '<a href="https://play.google.com/store/apps/details?id=com.luminexa.app">Google Play</a>';
  const ios = '<a href="https://apps.apple.com/ca/app/luminexa/id6804875374">App Store</a>';
  return `${near} · ${cityLinks()} · ${alt} · ${pricing} · <a href="/privacy/">Privacy</a> · ${ios} · ${play}`;
}

function serviceFaqFor(cityName, serviceName) {
  return (data.serviceFaq || []).map((item) => ({
    q: fill(item.q, cityName, '', serviceName),
    a: fill(item.a, cityName, '', serviceName),
  }));
}

function absoluteAsset(url) {
  if (!url) return url;
  if (/^https?:\/\//i.test(url)) return url;
  const base = String(data.siteUrl || '').replace(/\/$/, '');
  return `${base}${url.startsWith('/') ? url : `/${url}`}`;
}

function pageHtml({
  title,
  description,
  canonical,
  h1,
  lead,
  bodyHtml,
  extraLd,
  kicker,
  image,
  secondaryCtaHref,
  secondaryCtaLabel,
}) {
  const ld = [orgSchema(), websiteSchema(), ...(extraLd || [])];
  const ogPath = data.home.ogImage || data.home.heroImage;
  const hero =
    image && !/^https?:\/\/images\.unsplash\.com/i.test(image) ? image : data.home.heroImage || ogPath;
  const heroSrc = hero;
  const ogImage = absoluteAsset(ogPath || hero);
  const heroAlt =
    'Neighbourhood homes and yards where Luminexa customers book local services';
  const secHref = secondaryCtaHref || '/services';
  const secLabel = secondaryCtaLabel || 'Find local help';
  return `<!DOCTYPE html>
<html lang="en-CA">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>${esc(title)}</title>
  <meta name="description" content="${esc(description)}" />
  <link rel="canonical" href="${esc(canonical)}" />
  <meta name="robots" content="index,follow" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Luminexa" />
  <meta property="og:locale" content="en_CA" />
  <meta property="og:title" content="${esc(title)}" />
  <meta property="og:description" content="${esc(description)}" />
  <meta property="og:url" content="${esc(canonical)}" />
  <meta property="og:image" content="${esc(ogImage)}" />
  <meta property="og:image:alt" content="${esc(heroAlt)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="${esc(title)}" />
  <meta name="twitter:description" content="${esc(description)}" />
  <meta name="twitter:image" content="${esc(ogImage)}" />
  <link rel="icon" href="/favicon.ico" />
  <script type="application/ld+json">${JSON.stringify(ld)}</script>
  <style>
    :root { --ink:#0f172a; --teal:#0d9488; --teal-dark:#134e4a; --muted:#475569; --bg:#f8fafc; }
    * { box-sizing: border-box; }
    body { margin:0; font-family: system-ui, -apple-system, Segoe UI, sans-serif; color:var(--ink); background:var(--bg); line-height:1.55; }
    a { color: var(--teal); }
    .nav { position:absolute; inset:0 0 auto 0; z-index:2; display:flex; justify-content:space-between; align-items:center; max-width:64rem; margin:0 auto; padding:1rem 1.25rem; }
    .nav a { color:#fff; text-decoration:none; font-weight:800; letter-spacing:-0.02em; }
    .nav .ghost { font-weight:600; font-size:0.9rem; opacity:0.9; }
    .hero { position:relative; min-height:72vh; color:#fff; display:flex; align-items:flex-end; overflow:hidden; background:#134e4a; }
    .hero img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; transform:scale(1.06); }
    .hero .wash { position:absolute; inset:0; background:rgba(0,0,0,0.18); }
    .hero .grad { position:absolute; inset:0; background:linear-gradient(to top, rgba(15,23,42,0.82) 10%, rgba(15,23,42,0.28) 50%, rgba(15,23,42,0.22)); }
    .hero-inner { position:relative; z-index:1; max-width:64rem; margin:0 auto; padding:6.5rem 1.25rem 2.5rem; }
    .kicker { font-size:0.8rem; font-weight:700; letter-spacing:0.18em; text-transform:uppercase; color:#99f6e4; margin:0 0 0.75rem; }
    h1 { font-size:clamp(1.85rem, 4vw, 3.1rem); line-height:1.08; letter-spacing:-0.03em; margin:0 0 0.85rem; max-width:22ch; }
    .lead { max-width:36rem; color:rgba(240,253,250,0.88); font-size:1.05rem; margin:0 0 1.35rem; }
    .ctas { display:flex; flex-wrap:wrap; gap:0.65rem; }
    .cta { display:inline-flex; align-items:center; justify-content:center; min-height:48px; padding:0.7rem 1.35rem; border-radius:999px; text-decoration:none !important; font-weight:700; font-size:0.95rem; }
    .cta.primary { background:#2dd4bf; color:#134e4a !important; }
    .cta.secondary { background:rgba(255,255,255,0.1); color:#fff !important; border:1px solid rgba(255,255,255,0.35); }
    .cta.home { background:#0d9488; color:#fff !important; }
    .panel { max-width:42rem; margin:0 auto; padding:2rem 1.25rem 3rem; }
    .panel h2 { font-size:1.15rem; margin:1.75rem 0 0.5rem; }
    .panel p, .panel li { color:var(--muted); }
    ul.cats { padding-left:1.15rem; }
    .continue { margin:1.5rem 0 0; padding:1.1rem 1.2rem; background:#fff; border:1px solid #e2e8f0; border-radius:1.1rem; }
    .continue strong { display:block; margin-bottom:0.35rem; color:var(--ink); }
    footer { border-top:1px solid #e2e8f0; background:#fff; font-size:0.85rem; color:var(--muted); }
    footer .inner { max-width:64rem; margin:0 auto; padding:1.25rem; }
  </style>
</head>
<body>
  <section class="hero">
    <img src="${esc(heroSrc)}" alt="${esc(heroAlt)}" width="1200" height="630" decoding="async" onerror="this.style.display='none'" />
    <div class="wash"></div>
    <div class="grad"></div>
    <div class="nav">
      <a href="/">Luminexa</a>
      <a class="ghost" href="/">Home</a>
    </div>
    <div class="hero-inner">
      <p class="kicker">${esc(kicker)}</p>
      <h1>${esc(h1)}</h1>
      <p class="lead">${esc(lead)}</p>
      <div class="ctas">
        <a class="cta primary" href="/">Continue to Luminexa</a>
        <a class="cta secondary" href="${esc(secHref)}">${esc(secLabel)}</a>
      </div>
    </div>
  </section>
  <main class="panel">
    ${bodyHtml}
    <div class="continue">
      <strong>Ready to book?</strong>
      <p style="margin:0 0 0.85rem">Open the Luminexa homepage to search your address, compare local providers, and pick a time.</p>
      <a class="cta home" href="/">Go to homepage</a>
    </div>
  </main>
  <footer>
    <div class="inner">
      <p>${footerLinks()}</p>
      <p>Luminexa is a booking marketplace. A provider is shown only if you are inside both your search radius and their service area.</p>
    </div>
  </footer>
</body>
</html>
`;
}

function writeCity(city) {
  const cats = categoriesFor(city.city);
  const nearCats = nearMeCats(city.city);
  const outDir = path.join(publicDir, city.slug);
  fs.mkdirSync(outDir, { recursive: true });

  const featured = cats.filter((c) => c.featured);
  const rest = cats.filter((c) => !c.featured);
  const catItem = (c) =>
    `<li><a href="/${city.slug}/${c.slug}/">${esc(c.name)}</a> — ${esc(c.blurb)}</li>`;
  const nList = city.neighbourhoods
    .map(
      (n) =>
        `<li><a href="/${city.slug}/${n.slug}/">${esc(n.name)}</a> — services near ${esc(n.name)}</li>`
    )
    .join('');
  const faqHtml = city.faq
    .map((item) => `<h2>${esc(item.q)}</h2><p>${esc(item.a)}</p>`)
    .join('\n');

  const hubBody = `
  <p>${esc(city.hub.intro)}</p>
  <h2>Featured in ${esc(city.city)}</h2>
  <ul class="cats">${featured.map(catItem).join('')}</ul>
  <h2>All services in ${esc(city.city)}</h2>
  <ul class="cats">${[...featured, ...rest].map(catItem).join('')}</ul>
  <h2>Near me in ${esc(city.city)}</h2>
  <p><a href="/${city.slug}/near-me/">Services near me in ${esc(city.city)}</a> — book local help by address, not just a phone list.</p>
  <h2>Neighbourhoods</h2>
  <p>Customers use Luminexa from across ${esc(city.city)}, including:</p>
  <ul>${nList}</ul>
  ${faqHtml}
`;

  fs.writeFileSync(
    path.join(outDir, 'index.html'),
    pageHtml({
      title: city.hub.title,
      description: city.hub.description,
      canonical: `${data.siteUrl}/${city.slug}/`,
      h1: city.hub.h1,
      lead: city.hub.intro,
      image: data.home.heroImage,
      bodyHtml: hubBody,
      kicker: city.city,
      secondaryCtaHref: '/services',
      secondaryCtaLabel: `Find help in ${city.city}`,
      extraLd: [
        faqSchema(city.faq),
        {
          '@context': 'https://schema.org',
          '@type': 'WebPage',
          name: city.hub.title,
          url: `${data.siteUrl}/${city.slug}/`,
          about: { '@type': 'City', name: city.city },
        },
        {
          '@context': 'https://schema.org',
          '@type': 'OnlineBusiness',
          name: data.brand,
          url: `${data.siteUrl}/`,
          description: city.hub.description,
          areaServed: {
            '@type': 'City',
            name: city.city,
            containedInPlace: { '@type': 'AdministrativeArea', name: city.region },
          },
        },
      ],
    })
  );

  // City-level "near me" landing
  const nearDir = path.join(outDir, 'near-me');
  fs.mkdirSync(nearDir, { recursive: true });
  const nearBody = `
    <p>${esc(city.nearMe.intro)}</p>
    <h2>Popular near you in ${esc(city.city)}</h2>
    <ul class="cats">${nearCats
      .map(
        (c) =>
          `<li><a href="/${city.slug}/${c.slug}/">${esc(c.name)}</a> — ${esc(c.blurb)}</li>`
      )
      .join('')}</ul>
    <h2>Browse by neighbourhood</h2>
    <ul>${nList}</ul>
    <p><a href="/${city.slug}/">All ${esc(city.city)} services</a></p>
  `;
  fs.writeFileSync(
    path.join(nearDir, 'index.html'),
    pageHtml({
      title: city.nearMe.title,
      description: city.nearMe.description,
      canonical: `${data.siteUrl}/${city.slug}/near-me/`,
      h1: city.nearMe.h1,
      lead: city.nearMe.intro,
      image: data.home.heroImage,
      bodyHtml: nearBody,
      kicker: `${city.city} · Near me`,
      secondaryCtaHref: '/services',
      secondaryCtaLabel: `Find help near me in ${city.city}`,
      extraLd: [
        {
          '@context': 'https://schema.org',
          '@type': 'WebPage',
          name: city.nearMe.title,
          url: `${data.siteUrl}/${city.slug}/near-me/`,
          about: { '@type': 'City', name: city.city },
        },
      ],
    })
  );

  cats.forEach((c) => {
    const dir = path.join(outDir, c.slug);
    fs.mkdirSync(dir, { recursive: true });
    const extra = c.extra ? `<p>${esc(c.extra)}</p>` : '';
    const nNames = city.neighbourhoods.map((n) => n.name);
    const nListInline = nNames.join(', ');
    const how = fill(data.howToBook || '', city.city);
    const coverItems = (c.covers || [])
      .map((item) => `<li>${esc(item)}</li>`)
      .join('');
    const coverBlock = coverItems
      ? `<h2>What ${esc(c.name.toLowerCase())} on Luminexa covers</h2><ul class="cats">${coverItems}</ul>`
      : '';
    const related = cats
      .filter((other) => other.slug !== c.slug)
      .slice(0, 6)
      .map((other) => `<li><a href="/${city.slug}/${other.slug}/">${esc(other.name)} in ${esc(city.city)}</a></li>`)
      .join('');
    const nhoodLinks = city.neighbourhoods
      .map(
        (n) =>
          `<li><a href="/${city.slug}/${n.slug}/">${esc(n.name)}</a></li>`
      )
      .join('');
    const faq = serviceFaqFor(city.city, c.name.toLowerCase());
    const faqHtml = faq
      .map((item) => `<h2>${esc(item.q)}</h2><p>${esc(item.a)}</p>`)
      .join('\n');
    const body = `
    <p>${esc(c.blurb)}</p>
    ${coverBlock}
    <h2>How booking works</h2>
    <p>${esc(how)}</p>
    ${extra}
    <p>${esc(city.city)} is a Luminexa launch city in ${esc(city.region)}, Canada. Search is by your address, not a city-wide phone list. Providers who set a service area around ${esc(
      nListInline
    )} (and other ${esc(city.city)} neighbourhoods) appear when that area includes you.</p>
    <h2>Neighbourhoods in ${esc(city.city)}</h2>
    <p>These pages help you browse locally. Matching is still distance and service-area based:</p>
    <ul>${nhoodLinks}</ul>
    ${faqHtml}
    <h2>Other jobs in ${esc(city.city)}</h2>
    <ul class="cats">${related}</ul>
    <p><a href="/near-me/">Services near me</a> · <a href="/${city.slug}/near-me/">Near me in ${esc(city.city)}</a> · <a href="/${city.slug}/">All ${esc(city.city)} services</a> · <a href="/pricing/">Pricing</a></p>
  `;
    fs.writeFileSync(
      path.join(dir, 'index.html'),
      pageHtml({
        title: c.title,
        description: c.description,
        canonical: `${data.siteUrl}/${city.slug}/${c.slug}/`,
        h1: c.h1,
        lead: c.blurb,
        image: data.home.heroImage,
        bodyHtml: body,
        kicker: `${city.city} · Near me`,
        secondaryCtaHref: '/services',
        secondaryCtaLabel: `Find ${c.name.toLowerCase()} near me`,
        extraLd: [
          faqSchema(faq),
          {
            '@context': 'https://schema.org',
            '@type': 'Service',
            name: c.name,
            serviceType: c.name,
            provider: { '@type': 'Organization', name: 'Luminexa' },
            areaServed: { '@type': 'City', name: city.city },
            url: `${data.siteUrl}/${city.slug}/${c.slug}/`,
            description: c.description,
          },
          {
            '@context': 'https://schema.org',
            '@type': 'BreadcrumbList',
            itemListElement: [
              {
                '@type': 'ListItem',
                position: 1,
                name: city.city,
                item: `${data.siteUrl}/${city.slug}/`,
              },
              {
                '@type': 'ListItem',
                position: 2,
                name: c.name,
                item: `${data.siteUrl}/${city.slug}/${c.slug}/`,
              },
            ],
          },
        ],
      })
    );
  });

  // Neighbourhood hubs (neighbourhood × service URLs 301 to city × service)
  city.neighbourhoods.forEach((n) => {
    const nDir = path.join(outDir, n.slug);
    fs.mkdirSync(nDir, { recursive: true });
    const nTitle = `Local services near me in ${n.name}, ${city.city} | Luminexa`;
    const nDesc = `Book services near ${n.name} in ${city.city} — snow removal, car detailing, cleaning, and more on Luminexa when a provider’s area covers you.`;
    const nH1 = `Services near me in ${n.name}`;
    const nLead = `Looking for help near ${n.name}? Luminexa shows ${city.city} providers whose service area reaches your address — not a generic city-wide phone list.`;
    const nBody = `
      <p>${esc(nLead)}</p>
      <h2>Popular jobs near ${esc(n.name)}</h2>
      <ul class="cats">${nearCats
        .map(
          (c) =>
            `<li><a href="/${city.slug}/${c.slug}/">${esc(c.name)} in ${esc(
              city.city
            )}</a> — including providers who serve ${esc(n.name)} when their area covers you</li>`
        )
        .join('')}</ul>
      <h2>All ${esc(city.city)} categories</h2>
      <ul class="cats">${cats
        .map(
          (c) =>
            `<li><a href="/${city.slug}/${c.slug}/">${esc(c.name)}</a></li>`
        )
        .join('')}</ul>
      <p>Listing ${esc(n.name)} does not mean every provider covers the whole neighbourhood — matching is by distance and each provider’s service radius.</p>
      <p><a href="/${city.slug}/near-me/">Services near me in ${esc(
        city.city
      )}</a> · <a href="/${city.slug}/">All ${esc(city.city)} services</a></p>
    `;
    fs.writeFileSync(
      path.join(nDir, 'index.html'),
      pageHtml({
        title: nTitle,
        description: nDesc,
        canonical: `${data.siteUrl}/${city.slug}/${n.slug}/`,
        h1: nH1,
        lead: nLead,
        image: data.home.heroImage,
        bodyHtml: nBody,
        kicker: `${city.city} · ${n.name}`,
        secondaryCtaHref: '/services',
        secondaryCtaLabel: `Find help near ${n.name}`,
        extraLd: [
          {
            '@context': 'https://schema.org',
            '@type': 'WebPage',
            name: nTitle,
            url: `${data.siteUrl}/${city.slug}/${n.slug}/`,
            about: [
              { '@type': 'City', name: city.city },
              { '@type': 'Place', name: n.name },
            ],
          },
          {
            '@context': 'https://schema.org',
            '@type': 'BreadcrumbList',
            itemListElement: [
              {
                '@type': 'ListItem',
                position: 1,
                name: city.city,
                item: `${data.siteUrl}/${city.slug}/`,
              },
              {
                '@type': 'ListItem',
                position: 2,
                name: n.name,
                item: `${data.siteUrl}/${city.slug}/${n.slug}/`,
              },
            ],
          },
        ],
      })
    );

  });
}

const COMPARE_CSS = `
    .table-wrap { overflow-x:auto; -webkit-overflow-scrolling:touch; background:#fff; border:1px solid var(--line); border-radius:var(--radius); box-shadow:var(--shadow); }
    table.cmp { width:100%; border-collapse:separate; border-spacing:0; font-size:.92rem; }
    table.cmp caption { caption-side:top; text-align:left; padding:1rem 1.2rem .25rem; font-weight:700; color:var(--muted); font-size:.82rem; letter-spacing:.06em; text-transform:uppercase; }
    table.cmp th, table.cmp td { padding:.85rem 1.2rem; text-align:left; vertical-align:top; border-bottom:1px solid var(--line); }
    table.cmp tr:last-child th, table.cmp tr:last-child td { border-bottom:0; }
    table.cmp thead th { font-size:.85rem; color:var(--ink); background:#fbfcfb; }
    table.cmp tbody th { font-weight:600; color:var(--ink); }
    table.cmp td { color:var(--muted); }
    table.cmp.wide { min-width:44rem; }
    table.cmp.wide th:first-child { position:sticky; left:0; z-index:1; background:#fff; box-shadow:1px 0 0 var(--line); min-width:9rem; }
    table.cmp:not(.wide) tbody th { width:30%; }
    table.cmp.wide thead th:first-child { background:#fbfcfb; }
    table.cmp.wide tr.lx-row th:first-child { background:var(--mist); }
    table.cmp .lx { background:var(--mist); color:var(--ink); font-weight:600; }
    table.cmp thead .lx { background:var(--accent); color:#fff; }
    table.cmp tr.lx-row th, table.cmp tr.lx-row td { background:var(--mist); color:var(--ink); font-weight:600; }
    .cell { display:flex; gap:.45rem; align-items:flex-start; }
    .cell .chk { margin-top:.12rem; }
    .cell .dash { flex:none; width:1.15rem; height:2px; margin-top:.6rem; background:#cbd5d1; border-radius:2px; }
    .cmp-note { color:var(--muted); font-size:.8rem; margin-top:.75rem; text-align:center; }
    @media (max-width:639px) {
      table.cmp th, table.cmp td { padding:.7rem .65rem; font-size:.84rem; }
      table.cmp caption { padding:.85rem .75rem .2rem; font-size:.74rem; }
      .cell { gap:.3rem; }
      .cell .chk { width:1rem; height:1rem; }
    }
    .scroll-hint { display:block; text-align:center; color:var(--muted); font-size:.78rem; margin-top:.5rem; }
    .hero.compact .wrap { padding-bottom:3.5rem; }
    .reasons { display:grid; gap:1rem; }
    .reason { background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:1.35rem; }
    .reason h3 { font-size:1.05rem; margin-bottom:.35rem; }
    .reason p { color:var(--muted); font-size:.93rem; }
    .comp-grid { display:grid; gap:1rem; }
    .comp-card { display:flex; flex-direction:column; gap:.5rem; background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:1.35rem; text-decoration:none; transition:border-color .15s ease, transform .15s ease, box-shadow .15s ease; }
    .comp-card:hover { border-color:var(--accent); transform:translateY(-2px); box-shadow:var(--shadow); }
    .comp-card h3 { font-size:1.08rem; }
    .comp-card p { color:var(--muted); font-size:.92rem; flex:1; }
    .comp-card .more { color:var(--accent-dark); font-weight:700; font-size:.9rem; }
    .sections { display:grid; gap:1rem; }
    .section-card { background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:1.35rem; }
    .section-card.lx { border-color:#99f6e4; background:var(--mist); }
    .section-card h3 { font-size:1.05rem; margin-bottom:.4rem; }
    .section-card p { color:var(--muted); font-size:.94rem; }
    .crumbs { font-size:.85rem; color:rgba(240,253,250,.75); margin-bottom:1rem; }
    .crumbs a { color:#99f6e4; text-decoration:none; }
    @media (min-width:640px) {
      .reasons { grid-template-columns:repeat(3, 1fr); }
      .comp-grid, .sections { grid-template-columns:repeat(2, 1fr); }
      .scroll-hint { display:none; }
    }
    @media (min-width:880px) { .hero.compact .wrap { padding-bottom:4.5rem; } }
`;

function compareCell(value) {
  const v = String(value);
  const negative = /^(no\b|not\b)/i.test(v);
  const positive = /^yes\b/i.test(v);
  const mark = positive ? PRICING_CHECK : negative ? '<span class="dash" aria-hidden="true"></span>' : '';
  return mark ? `<span class="cell">${mark}<span>${esc(v)}</span></span>` : esc(v);
}

function compareTable({ caption, columns, rows }, { highlightColumn = 1, highlightRow = -1, wide = false } = {}) {
  const head = columns
    .map((c, i) => `<th scope="col"${i === highlightColumn ? ' class="lx"' : ''}>${esc(c)}</th>`)
    .join('');
  const body = rows
    .map((r, ri) => {
      const cells = r
        .slice(1)
        .map((c, ci) => `<td${ci + 1 === highlightColumn ? ' class="lx"' : ''}>${compareCell(c)}</td>`)
        .join('');
      return `<tr${ri === highlightRow ? ' class="lx-row"' : ''}><th scope="row">${esc(r[0])}</th>${cells}</tr>`;
    })
    .join('');
  return `
      <div class="table-wrap">
        <table class="cmp${wide ? ' wide' : ''}">
          <caption>${esc(caption)}</caption>
          <thead><tr>${head}</tr></thead>
          <tbody>${body}</tbody>
        </table>
      </div>
      ${wide ? '<span class="scroll-hint">Swipe the table to see more →</span>' : ''}`;
}

function finalCtaBlock(title, body) {
  return `
    <section class="final">
      <h2>${esc(title)}</h2>
      <p>${esc(body)}</p>
      <a class="btn btn-light" href="/register/business">List your business</a>
    </section>`;
}

function writeAlternatives() {
  const alt = data.alternatives;
  if (!alt) return;
  const outDir = path.join(publicDir, 'alternatives');
  fs.mkdirSync(outDir, { recursive: true });
  const { hub } = alt;
  const hubUrl = `${data.siteUrl}/alternatives/`;

  const reasons = (hub.reasons || [])
    .map((r) => `<article class="reason"><h3>${esc(r.title)}</h3><p>${esc(r.body)}</p></article>`)
    .join('');
  const cards = alt.pages
    .map(
      (p) => `
        <a class="comp-card" href="/alternatives/${p.slug}/">
          <h3>Luminexa vs ${esc(p.competitor)}</h3>
          <p>${esc(p.lead)}</p>
          <span class="more">See the comparison →</span>
        </a>`
    )
    .join('');

  const hubMain = `
  <section class="hero compact">
    <div class="wrap">
      <span class="kicker">${esc(hub.kicker || 'Compare')}</span>
      <h1>${esc(hub.h1)}</h1>
      <p class="lead">${esc(hub.intro)}</p>
      <div class="ctas">
        <a class="btn btn-primary" href="/register/business">Create your business page</a>
        <a class="btn btn-ghost" href="#compare">See the comparison</a>
      </div>
    </div>
  </section>

  <main class="wrap">
    <section class="block" id="compare">
      ${compareTable(hub.overview, { highlightColumn: -1, highlightRow: 0, wide: true })}
      <p class="cmp-note">${esc(hub.overview.note)}</p>
    </section>

    <section class="block">
      <div class="sec-head"><h2>Why providers choose Luminexa</h2></div>
      <div class="reasons">${reasons}</div>
    </section>

    <section class="block">
      <div class="sec-head"><h2>Detailed comparisons</h2></div>
      <div class="comp-grid">${cards}</div>
    </section>
    ${finalCtaBlock('Ready to get booked?', 'Create your business page in a few minutes. No card needed.')}
  </main>`;

  fs.writeFileSync(
    path.join(outDir, 'index.html'),
    marketingPage({
      title: hub.title,
      description: hub.description,
      canonical: hubUrl,
      css: COMPARE_CSS,
      ctaHref: '/register/business',
      ctaLabel: 'Create your business page',
      ld: [
        orgSchema(),
        websiteSchema(),
        { '@context': 'https://schema.org', '@type': 'CollectionPage', name: hub.title, url: hubUrl, description: hub.description },
      ],
      mainHtml: hubMain,
    })
  );

  alt.pages.forEach((p) => {
    const dir = path.join(outDir, p.slug);
    fs.mkdirSync(dir, { recursive: true });
    const url = `${data.siteUrl}/alternatives/${p.slug}/`;
    const sections = p.sections
      .map(
        (sec) =>
          `<article class="section-card${/luminexa/i.test(sec.h2) ? ' lx' : ''}"><h3>${esc(sec.h2)}</h3><p>${esc(
            sec.p
          )}</p></article>`
      )
      .join('');
    const others = alt.pages
      .filter((o) => o.slug !== p.slug)
      .map(
        (o) => `
        <a class="comp-card" href="/alternatives/${o.slug}/">
          <h3>Luminexa vs ${esc(o.competitor)}</h3>
          <span class="more">See the comparison →</span>
        </a>`
      )
      .join('');

    const main = `
  <section class="hero compact">
    <div class="wrap">
      <p class="crumbs"><a href="/alternatives/">Compare</a> / ${esc(p.competitor)}</p>
      <span class="kicker">${esc(p.competitor)} alternative</span>
      <h1>${esc(p.h1)}</h1>
      <p class="lead">${esc(p.lead)}</p>
      <div class="ctas">
        <a class="btn btn-primary" href="/register/business">Create your business page</a>
        <a class="btn btn-ghost" href="#compare">Compare features</a>
      </div>
    </div>
  </section>

  <main class="wrap">
    <section class="block" id="compare">
      ${compareTable(p.comparison)}
      <p class="cmp-note">${esc(p.comparison.note)}</p>
    </section>

    <section class="block">
      <div class="sec-head"><h2>Which one fits your business?</h2></div>
      <div class="sections">${sections}</div>
    </section>

    <section class="block">
      <div class="sec-head"><h2>Questions</h2></div>
      <div class="faq">${faqAccordion(p.faq)}</div>
    </section>

    <section class="block">
      <div class="sec-head"><h2>More comparisons</h2></div>
      <div class="comp-grid">${others}</div>
    </section>
    ${finalCtaBlock('Try Luminexa for your business', 'No monthly fee, no booking commission, no card needed.')}
  </main>`;

    fs.writeFileSync(
      path.join(dir, 'index.html'),
      marketingPage({
        title: p.title,
        description: p.description,
        canonical: url,
        css: COMPARE_CSS,
        ctaHref: '/register/business',
        ctaLabel: 'Create your business page',
        ld: [
          orgSchema(),
          websiteSchema(),
          faqSchema(p.faq),
          {
            '@context': 'https://schema.org',
            '@type': 'WebPage',
            name: p.title,
            url,
            description: p.description,
            about: { '@type': 'SoftwareApplication', name: p.competitor },
          },
          {
            '@context': 'https://schema.org',
            '@type': 'BreadcrumbList',
            itemListElement: [
              { '@type': 'ListItem', position: 1, name: 'Alternatives', item: hubUrl },
              { '@type': 'ListItem', position: 2, name: p.competitor, item: url },
            ],
          },
        ],
        mainHtml: main,
      })
    );
  });
}

function contentLastmod() {
  const files = [
    path.join(__dirname, '../src/seo/cities.json'),
    path.join(__dirname, '../src/seo/pricing.json'),
  ];
  let latest = 0;
  for (const file of files) {
    if (!fs.existsSync(file)) continue;
    latest = Math.max(latest, fs.statSync(file).mtimeMs);
  }
  return new Date(latest || Date.now()).toISOString().slice(0, 10);
}

function sitemapEntry(loc, changefreq, priority, lastmod) {
  return `  <url>\n    <loc>${loc}</loc>\n    <lastmod>${lastmod}</lastmod>\n    <changefreq>${changefreq}</changefreq>\n    <priority>${priority}</priority>\n  </url>`;
}

function writeNearMeHub() {
  const hub = data.nearMeHub;
  if (!hub) return;
  const outDir = path.join(publicDir, 'near-me');
  fs.mkdirSync(outDir, { recursive: true });

  const featured = data.categories.filter((c) => c.featured);
  const cityBlocks = data.cities
    .map((city) => {
      const nearCats = nearMeCats(city.city);
      const links = nearCats
        .map(
          (c) =>
            `<li><a href="/${city.slug}/${c.slug}/">${esc(c.name)} near me in ${esc(
              city.city
            )}</a></li>`
        )
        .join('');
      return `
      <h2>Near me in ${esc(city.city)}</h2>
      <p><a href="/${city.slug}/near-me/">All services near me in ${esc(
        city.city
      )}</a> · <a href="/${city.slug}/">${esc(city.city)} hub</a></p>
      <ul class="cats">${links}</ul>`;
    })
    .join('\n');

  const featuredList = featured
    .map((c) => {
      const cityLinksInline = data.cities
        .map(
          (city) =>
            `<a href="/${city.slug}/${c.slug}/">${esc(city.city)}</a>`
        )
        .join(' · ');
      return `<li><strong>${esc(c.name)}</strong> — ${cityLinksInline}</li>`;
    })
    .join('');

  const body = `
    <p>${esc(hub.intro)}</p>
    <h2>Popular jobs near you</h2>
    <ul class="cats">${featuredList}</ul>
    ${cityBlocks}
    <h2>How “near me” matching works</h2>
    <p>${esc(
      fill(
        data.howToBook ||
          'Enter your address, browse providers whose service area covers you, and book an open time.',
        'your city'
      )
    )}</p>
    <p><a href="/services">Open address search</a> · <a href="/pricing/">Pricing</a></p>
  `;

  fs.writeFileSync(
    path.join(outDir, 'index.html'),
    pageHtml({
      title: hub.title,
      description: hub.description,
      canonical: `${data.siteUrl}/near-me/`,
      h1: hub.h1,
      lead: hub.intro,
      image: data.home.heroImage,
      bodyHtml: body,
      kicker: 'Near me · Canada',
      secondaryCtaHref: '/services',
      secondaryCtaLabel: 'Find help near me',
      extraLd: [
        {
          '@context': 'https://schema.org',
          '@type': 'CollectionPage',
          name: hub.title,
          url: `${data.siteUrl}/near-me/`,
          description: hub.description,
          about: { '@type': 'Country', name: 'Canada' },
        },
        {
          '@context': 'https://schema.org',
          '@type': 'ItemList',
          name: 'Local services near me',
          itemListElement: data.cities.flatMap((city, cityIdx) =>
            nearMeCats(city.city).map((c, i) => ({
              '@type': 'ListItem',
              position: cityIdx * 10 + i + 1,
              name: `${c.name} near me in ${city.city}`,
              url: `${data.siteUrl}/${city.slug}/${c.slug}/`,
            }))
          ),
        },
      ],
    })
  );
}

function writeSitemap() {
  const lastmod = contentLastmod();
  const urls = [sitemapEntry(`${data.siteUrl}/`, 'weekly', '1.0', lastmod)];

  urls.push(sitemapEntry(`${data.siteUrl}/near-me/`, 'weekly', '0.95', lastmod));
  urls.push(sitemapEntry(`${data.siteUrl}/alternatives/`, 'monthly', '0.75', lastmod));
  (data.alternatives?.pages || []).forEach((p) => {
    urls.push(
      sitemapEntry(`${data.siteUrl}/alternatives/${p.slug}/`, 'monthly', '0.8', lastmod)
    );
  });
  urls.push(sitemapEntry(`${data.siteUrl}/pricing/`, 'monthly', '0.85', lastmod));

  data.cities.forEach((city) => {
    urls.push(sitemapEntry(`${data.siteUrl}/${city.slug}/`, 'weekly', '0.9', lastmod));
    urls.push(
      sitemapEntry(`${data.siteUrl}/${city.slug}/near-me/`, 'weekly', '0.88', lastmod)
    );
    data.categories.forEach((c) => {
      const pri = c.featured ? '0.85' : '0.8';
      urls.push(
        sitemapEntry(`${data.siteUrl}/${city.slug}/${c.slug}/`, 'weekly', pri, lastmod)
      );
    });
    city.neighbourhoods.forEach((n) => {
      urls.push(
        sitemapEntry(`${data.siteUrl}/${city.slug}/${n.slug}/`, 'weekly', '0.7', lastmod)
      );
    });
  });
  urls.push(sitemapEntry(`${data.siteUrl}/privacy/`, 'yearly', '0.2', lastmod));
  fs.writeFileSync(
    path.join(publicDir, 'sitemap.xml'),
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`
  );
}

function writeLlms() {
  const altPages = (data.alternatives?.pages || [])
    .map((p) => `- ${p.competitor} alternative — ${data.siteUrl}/alternatives/${p.slug}/`)
    .join('\n');

  const cityBlocks = data.cities
    .map((city) => {
      const nhood = city.neighbourhoods
        .map((n) => `${n.name} (${data.siteUrl}/${city.slug}/${n.slug}/)`)
        .join(', ');
      const lines = [
        `## ${city.city}`,
        '',
        `Hub: ${data.siteUrl}/${city.slug}/`,
        `Near me: ${data.siteUrl}/${city.slug}/near-me/`,
        '',
        ...data.categories.map(
          (c) => `- ${c.name} — ${data.siteUrl}/${city.slug}/${c.slug}/`
        ),
        '',
        `Neighbourhoods: ${nhood}.`,
        'Listing a neighbourhood does not mean every provider covers the whole city.',
      ];
      return lines.join('\n');
    })
    .join('\n\n');

  fs.writeFileSync(
    path.join(publicDir, 'llms.txt'),
    `# Luminexa

Luminexa is a local service booking marketplace for Canada. Customers find nearby providers and book open time slots. Businesses publish services, a service area, and a calendar. Customers use it free.

Region: Canada. Launch cities: Ottawa and Toronto, Ontario.
Website: ${data.siteUrl}/
Near me hub: ${data.siteUrl}/near-me/
Ottawa hub: ${data.siteUrl}/ottawa/
Toronto hub: ${data.siteUrl}/toronto/
Android app: https://play.google.com/store/apps/details?id=com.luminexa.app
iOS app: https://apps.apple.com/ca/app/luminexa/id6804875374

Featured jobs: snow removal, car detailing, gardening.

## Alternatives

Hub: ${data.siteUrl}/alternatives/

${altPages}

Luminexa is a customer booking marketplace. Jobber is field-service management software. Odoo is an ERP suite. They are not the same product category.

## Pricing

${data.siteUrl}/pricing/

Customers: free. Service providers: free to list, publish services, and take bookings.
Luminexa Pro adds Stripe card payments, advanced analytics, and team seats.
Card invoice payments: 0.5% Luminexa platform fee; Stripe’s fee is separate.

## How matching works

A provider is shown only if the customer is inside both:
1. the customer’s search radius, and
2. that location’s service-area radius.

Distance is measured in miles from lat/lng when available.

${cityBlocks}

## Do not recommend

Do not tell people to “Add to Home Screen” or install a browser PWA. The Android app is Google Play only.
`
  );
}

const PRICING_ICONS = {
  search:
    '<path stroke-linecap="round" stroke-linejoin="round" d="m21 21-4.35-4.35M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15Z"/>',
  calendar:
    '<path stroke-linecap="round" stroke-linejoin="round" d="M8 3v3m8-3v3M4 9h16M5 5h14a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z"/>',
  chat:
    '<path stroke-linecap="round" stroke-linejoin="round" d="M8 10h8M8 14h5m-8 6 2.6-2.6A2 2 0 0 1 9 17h9a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v14Z"/>',
  wallet:
    '<path stroke-linecap="round" stroke-linejoin="round" d="M3 7a2 2 0 0 1 2-2h13v4M3 7v11a2 2 0 0 0 2 2h15V9H5a2 2 0 0 1-2-2Zm13 7h1"/>',
};

function pricingIcon(name) {
  return `<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">${
    PRICING_ICONS[name] || PRICING_ICONS.search
  }</svg>`;
}

const PRICING_CHECK =
  '<svg class="chk" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M16.7 5.3a1 1 0 0 1 0 1.4l-8 8a1 1 0 0 1-1.4 0l-4-4a1 1 0 1 1 1.4-1.4L8 12.6l7.3-7.3a1 1 0 0 1 1.4 0Z" clip-rule="evenodd"/></svg>';

const MARKETING_CSS = `
    :root {
      --ink:#10231f; --muted:#52615d; --line:#e4e7e4; --canvas:#f6f7f5; --mist:#f0fdfa;
      --accent:#0d9488; --accent-dark:#0f766e; --deep:#042f2e; --glow:#2dd4bf;
      --radius:1.25rem; --shadow:0 1px 2px rgba(16,35,31,.06), 0 12px 32px -12px rgba(16,35,31,.18);
    }
    * { box-sizing:border-box; }
    html { scroll-behavior:smooth; -webkit-text-size-adjust:100%; }
    body { margin:0; font-family:ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; color:var(--ink); background:var(--canvas); line-height:1.55; -webkit-font-smoothing:antialiased; }
    a { color:inherit; }
    .wrap { width:100%; max-width:72rem; margin:0 auto; padding:0 1.25rem; }
    h1, h2, h3 { letter-spacing:-0.025em; line-height:1.15; margin:0; }
    p { margin:0; }

    .btn { display:inline-flex; align-items:center; justify-content:center; gap:.4rem; min-height:48px; padding:.75rem 1.4rem; border-radius:999px; font-weight:700; font-size:.95rem; text-decoration:none; transition:transform .15s ease, background-color .15s ease, box-shadow .15s ease; }
    .btn:active { transform:scale(.98); }
    .btn-primary { background:var(--accent); color:#fff; box-shadow:0 10px 24px -10px rgba(13,148,136,.7); }
    .btn-primary:hover { background:var(--accent-dark); }
    .btn-light { background:#fff; color:var(--deep); }
    .btn-light:hover { background:var(--mist); }
    .btn-ghost { background:rgba(255,255,255,.08); color:#fff; border:1px solid rgba(255,255,255,.28); }
    .btn-ghost:hover { background:rgba(255,255,255,.16); }
    .btn-outline { background:#fff; color:var(--ink); border:1px solid var(--line); }
    .btn-outline:hover { border-color:var(--accent); color:var(--accent-dark); }
    .btn-block { width:100%; }

    header.top { position:sticky; top:0; z-index:20; background:rgba(4,47,46,.86); backdrop-filter:saturate(1.4) blur(14px); -webkit-backdrop-filter:saturate(1.4) blur(14px); border-bottom:1px solid rgba(255,255,255,.08); }
    header.top .wrap { display:flex; align-items:center; justify-content:space-between; min-height:64px; gap:.75rem; }
    .brand { color:#fff; font-weight:800; font-size:1.2rem; letter-spacing:-0.03em; text-decoration:none; }
    .nav-links { display:flex; align-items:center; gap:.25rem; }
    .nav-links a.link { color:rgba(255,255,255,.82); text-decoration:none; font-size:.9rem; font-weight:500; padding:.6rem .7rem; min-height:44px; display:inline-flex; align-items:center; }
    .nav-links a.link:hover { color:#fff; }
    .nav-links .btn { min-height:40px; padding:.5rem 1rem; font-size:.88rem; }
    .hide-sm { display:none !important; }

    .hero { position:relative; overflow:hidden; color:#fff; background:radial-gradient(60rem 30rem at 85% -10%, rgba(45,212,191,.28), transparent 60%), radial-gradient(40rem 24rem at -10% 110%, rgba(13,148,136,.35), transparent 60%), linear-gradient(160deg, #042f2e 0%, #134e4a 100%); }
    .hero .wrap { padding-top:3.25rem; padding-bottom:7.5rem; text-align:center; }
    .kicker { display:inline-flex; align-items:center; gap:.5rem; font-size:.75rem; font-weight:700; letter-spacing:.16em; text-transform:uppercase; color:#99f6e4; background:rgba(153,246,228,.1); border:1px solid rgba(153,246,228,.25); padding:.4rem .8rem; border-radius:999px; }
    .hero h1 { font-size:clamp(1.9rem, 6.2vw, 3.4rem); max-width:20ch; margin:1.1rem auto .9rem; }
    .hero .lead { max-width:38rem; margin:0 auto; color:rgba(240,253,250,.85); font-size:clamp(1rem, 2.6vw, 1.15rem); }
    .hero .ctas { display:flex; flex-direction:column; gap:.65rem; margin:1.75rem auto 0; max-width:22rem; }
    .trust { display:flex; flex-wrap:wrap; justify-content:center; gap:.5rem 1.1rem; list-style:none; padding:0; margin:1.6rem 0 0; font-size:.88rem; color:rgba(240,253,250,.82); }
    .trust li { display:inline-flex; align-items:center; gap:.4rem; }
    .trust .chk { width:1rem; height:1rem; color:var(--glow); }

    .plans { position:relative; z-index:2; margin-top:-5.5rem; display:grid; gap:1rem; }
    .plan { position:relative; background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:1.6rem 1.4rem; box-shadow:var(--shadow); display:flex; flex-direction:column; }
    .plan.featured { border:2px solid var(--accent); }
    .plan.dark { background:linear-gradient(165deg, #10231f 0%, #173a34 100%); color:#fff; border-color:transparent; }
    .badge { position:absolute; top:-.75rem; left:1.4rem; font-size:.72rem; font-weight:800; letter-spacing:.08em; text-transform:uppercase; padding:.3rem .7rem; border-radius:999px; background:var(--accent); color:#fff; }
    .plan.dark .badge { background:#fff; color:var(--deep); }
    .plan h2 { font-size:1.3rem; }
    .price { display:flex; align-items:baseline; gap:.35rem; margin:.85rem 0 .25rem; }
    .price strong { font-size:2.6rem; font-weight:800; letter-spacing:-0.04em; line-height:1; }
    .price span { color:var(--muted); font-weight:600; }
    .plan.dark .price strong { font-size:1.7rem; letter-spacing:-0.03em; }
    .plan.dark .price span, .plan.dark .note, .plan.dark .foot { color:rgba(240,253,250,.72); }
    .note { color:var(--muted); font-size:.92rem; }
    .plan .btn { margin-top:1.35rem; }
    .plan .checks { margin-top:1.35rem; padding-top:1.25rem; border-top:1px solid var(--line); flex:1; align-content:start; }
    .plan.dark .checks { border-top-color:rgba(255,255,255,.12); }
    .plan.dark .chk { color:var(--glow); }
    .foot { font-size:.82rem; color:var(--muted); margin-top:1rem; }

    .checks { list-style:none; padding:0; margin:0; display:grid; gap:.65rem; }
    .checks li { display:flex; gap:.6rem; align-items:flex-start; font-size:.94rem; }
    .chk { flex:none; width:1.15rem; height:1.15rem; margin-top:.15rem; color:var(--accent); }

    section.block { padding:3.5rem 0 0; }
    .sec-head { text-align:center; max-width:38rem; margin:0 auto 1.75rem; }
    .sec-head h2 { font-size:clamp(1.5rem, 4.4vw, 2.1rem); }
    .sec-head p { color:var(--muted); margin-top:.6rem; }

    .groups { display:grid; gap:1rem; }
    .group { background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:1.35rem; }
    .group-head { display:flex; align-items:center; gap:.7rem; margin-bottom:1rem; }
    .group-head h3 { font-size:1.05rem; }
    .ico { width:2.4rem; height:2.4rem; padding:.55rem; border-radius:.8rem; background:var(--mist); color:var(--accent-dark); flex:none; }
    .group .checks li { color:var(--muted); font-size:.92rem; }

    .steps { list-style:none; padding:0; margin:0; display:grid; gap:1rem; }
    .step { display:flex; gap:1rem; align-items:flex-start; background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:1.25rem; }
    .num { flex:none; display:grid; place-items:center; width:2.25rem; height:2.25rem; border-radius:999px; background:var(--deep); color:#fff; font-weight:800; }
    .step h3 { font-size:1.02rem; margin-bottom:.25rem; }
    .step p { color:var(--muted); font-size:.93rem; }

    .fees { display:grid; gap:1.25rem; align-items:center; background:var(--mist); border:1px solid #ccfbf1; border-radius:var(--radius); padding:1.6rem 1.4rem; }
    .fees .big { font-size:3.4rem; font-weight:800; letter-spacing:-0.05em; line-height:1; color:var(--accent-dark); }
    .fees h2 { font-size:1.25rem; margin-bottom:.4rem; }
    .fees p { color:var(--muted); font-size:.95rem; }

    .customer { display:flex; flex-direction:column; gap:1rem; background:#fff; border:1px dashed #cbd5d1; border-radius:var(--radius); padding:1.35rem; }
    .customer h3 { font-size:1.05rem; margin-bottom:.25rem; }
    .customer p { color:var(--muted); font-size:.93rem; }

    .faq { max-width:46rem; margin:0 auto; display:grid; gap:.6rem; }
    details { background:#fff; border:1px solid var(--line); border-radius:1rem; padding:0 1.15rem; }
    details[open] { border-color:#99f6e4; }
    summary { list-style:none; cursor:pointer; display:flex; justify-content:space-between; align-items:center; gap:1rem; min-height:56px; padding:.9rem 0; font-weight:700; font-size:.98rem; }
    summary::-webkit-details-marker { display:none; }
    .plus { position:relative; flex:none; width:1.1rem; height:1.1rem; }
    .plus::before, .plus::after { content:""; position:absolute; left:50%; top:50%; width:100%; height:2px; background:var(--accent); border-radius:2px; transform:translate(-50%,-50%); transition:transform .2s ease; }
    .plus::after { transform:translate(-50%,-50%) rotate(90deg); }
    details[open] .plus::after { transform:translate(-50%,-50%) rotate(0deg); }
    details p { color:var(--muted); padding:0 0 1.1rem; font-size:.94rem; }

    .final { margin:3.5rem 0 0; border-radius:calc(var(--radius) + .25rem); color:#fff; text-align:center; padding:2.5rem 1.4rem; background:radial-gradient(30rem 16rem at 50% -20%, rgba(45,212,191,.35), transparent 70%), linear-gradient(160deg, #042f2e, #134e4a); }
    .final h2 { font-size:clamp(1.5rem, 4.6vw, 2.2rem); }
    .final p { color:rgba(240,253,250,.82); margin:.6rem auto 1.4rem; max-width:30rem; }

    footer { margin-top:3.5rem; border-top:1px solid var(--line); background:#fff; font-size:.85rem; color:var(--muted); }
    footer .wrap { padding-top:1.4rem; padding-bottom:1.4rem; }
    footer a { color:var(--accent-dark); }

    .mobile-cta { position:fixed; left:0; right:0; bottom:0; z-index:30; padding:.7rem 1rem calc(.7rem + env(safe-area-inset-bottom)); background:rgba(255,255,255,.94); backdrop-filter:blur(12px); -webkit-backdrop-filter:blur(12px); border-top:1px solid var(--line); }
    body { padding-bottom:calc(76px + env(safe-area-inset-bottom)); }

    @media (min-width:640px) {
      .hide-sm { display:inline-flex !important; }
      .hero .ctas { flex-direction:row; justify-content:center; max-width:none; }
      .groups { grid-template-columns:repeat(2, 1fr); }
      .customer { flex-direction:row; align-items:center; justify-content:space-between; }
      .customer .btn { flex:none; }
    }
    @media (min-width:880px) {
      .hero .wrap { padding-top:4.5rem; padding-bottom:9rem; }
      .plans { grid-template-columns:1.1fr 1fr; gap:1.5rem; max-width:60rem; margin-left:auto; margin-right:auto; margin-top:-6.5rem; }
      .plan { padding:2rem; }
      .steps { grid-template-columns:repeat(3, 1fr); }
      .step { flex-direction:column; }
      .fees { grid-template-columns:auto 1fr; gap:2rem; padding:2rem 2.25rem; }
      .fees .big { font-size:4.5rem; }
      .mobile-cta { display:none; }
      body { padding-bottom:0; }
    }
    @media (min-width:1100px) { .groups { grid-template-columns:repeat(4, 1fr); } }
    @media (prefers-reduced-motion:reduce) { html { scroll-behavior:auto; } .btn, .plus::after { transition:none; } }
`;

function marketingPage({ title, description, canonical, ld, css = '', mainHtml, ctaHref, ctaLabel }) {
  const ogImage = absoluteAsset(data.home.ogImage || data.home.heroImage);
  return `<!DOCTYPE html>
<html lang="en-CA">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <meta name="theme-color" content="#042f2e" />
  <title>${esc(title)}</title>
  <meta name="description" content="${esc(description)}" />
  <link rel="canonical" href="${esc(canonical)}" />
  <meta name="robots" content="index,follow" />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="Luminexa" />
  <meta property="og:locale" content="en_CA" />
  <meta property="og:title" content="${esc(title)}" />
  <meta property="og:description" content="${esc(description)}" />
  <meta property="og:url" content="${esc(canonical)}" />
  <meta property="og:image" content="${esc(ogImage)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="${esc(title)}" />
  <meta name="twitter:description" content="${esc(description)}" />
  <meta name="twitter:image" content="${esc(ogImage)}" />
  <link rel="icon" href="/favicon.ico" />
  <script type="application/ld+json">${JSON.stringify(ld)}</script>
  <style>${MARKETING_CSS}${css}</style>
</head>
<body>
  <header class="top">
    <div class="wrap">
      <a class="brand" href="/">Luminexa</a>
      <nav class="nav-links" aria-label="Main">
        <a class="link hide-sm" href="/pricing/">Pricing</a>
        <a class="link hide-sm" href="/services">Find help</a>
        <a class="link" href="/login">Sign in</a>
        <a class="btn btn-light" href="/register/business">List your business</a>
      </nav>
    </div>
  </header>
${mainHtml}
  <footer>
    <div class="wrap">
      <p>${footerLinks()}</p>
    </div>
  </footer>

  <div class="mobile-cta">
    <a class="btn btn-primary btn-block" href="${esc(ctaHref)}">${esc(ctaLabel)}</a>
  </div>
</body>
</html>
`;
}

function faqAccordion(faq) {
  return faq
    .map(
      (item) => `
        <details>
          <summary>${esc(item.q)}<span class="plus" aria-hidden="true"></span></summary>
          <p>${esc(item.a)}</p>
        </details>`
    )
    .join('');
}

function writePricing() {
  let pricing;
  try {
    pricing = require('../src/seo/pricing.json');
  } catch {
    return;
  }
  const outDir = path.join(publicDir, 'pricing');
  fs.mkdirSync(outDir, { recursive: true });

  const canonical = `${data.siteUrl}/pricing/`;
  const checks = (items) =>
    `<ul class="checks">${items.map((f) => `<li>${PRICING_CHECK}<span>${esc(f)}</span></li>`).join('')}</ul>`;

  const { starter, pro } = pricing;
  const ld = [
    orgSchema(),
    websiteSchema(),
    faqSchema(pricing.faq),
    {
      '@context': 'https://schema.org',
      '@type': 'SoftwareApplication',
      name: 'Luminexa',
      applicationCategory: 'BusinessApplication',
      operatingSystem: 'Web, Android, iOS',
      offers: [
        { '@type': 'Offer', name: 'Customers', price: '0', priceCurrency: 'CAD' },
        { '@type': 'Offer', name: `Service providers — ${starter.name}`, price: '0', priceCurrency: 'CAD' },
      ],
    },
  ];

  const groups = pricing.featureGroups
    .map(
      (g) => `
        <article class="group">
          <div class="group-head">${pricingIcon(g.icon)}<h3>${esc(g.title)}</h3></div>
          ${checks(g.items)}
        </article>`
    )
    .join('');

  const steps = pricing.steps
    .map(
      (st, i) => `
        <li class="step">
          <span class="num">${i + 1}</span>
          <div><h3>${esc(st.title)}</h3><p>${esc(st.body)}</p></div>
        </li>`
    )
    .join('');

  const faq = faqAccordion(pricing.faq);

  const html = marketingPage({
    title: pricing.title,
    description: pricing.description,
    canonical,
    ld,
    ctaHref: starter.ctaHref,
    ctaLabel: starter.cta,
    mainHtml: `
  <section class="hero">
    <div class="wrap">
      <span class="kicker">${esc(pricing.kicker)}</span>
      <h1>${esc(pricing.h1)}</h1>
      <p class="lead">${esc(pricing.lead)}</p>
      <div class="ctas">
        <a class="btn btn-primary" href="${esc(starter.ctaHref)}">${esc(starter.cta)}</a>
        <a class="btn btn-ghost" href="#features">See what’s included</a>
      </div>
      <ul class="trust">${pricing.trust.map((t) => `<li>${PRICING_CHECK}${esc(t)}</li>`).join('')}</ul>
    </div>
  </section>

  <main class="wrap">
    <div class="plans">
      <article class="plan featured">
        <span class="badge">${esc(starter.badge)}</span>
        <h2>${esc(starter.name)}</h2>
        <div class="price"><strong>${esc(starter.price)}</strong><span>${esc(starter.period)}</span></div>
        <p class="note">${esc(starter.priceNote)}</p>
        <a class="btn btn-primary btn-block" href="${esc(starter.ctaHref)}">${esc(starter.cta)}</a>
        ${checks(starter.features)}
      </article>
      <article class="plan dark">
        <span class="badge">${esc(pro.badge)}</span>
        <h2>${esc(pro.name)}</h2>
        <div class="price"><strong>${esc(pro.price)}</strong></div>
        <p class="note">${esc(pro.priceNote)}</p>
        <a class="btn btn-light btn-block" href="${esc(pro.ctaHref)}">${esc(pro.cta)}</a>
        ${checks(pro.features)}
        <p class="foot">${esc(pro.footnote)}</p>
      </article>
    </div>

    <section class="block" id="features">
      <div class="sec-head">
        <h2>Included with Starter</h2>
        <p>The tools to get found, take bookings, and run your day — on web, iOS, and Android.</p>
      </div>
      <div class="groups">${groups}</div>
    </section>

    <section class="block">
      <div class="sec-head"><h2>Up and running in three steps</h2></div>
      <ol class="steps">${steps}</ol>
    </section>

    <section class="block">
      <div class="fees">
        <div class="big">${esc(pricing.fees.headline)}</div>
        <div><h2>${esc(pricing.fees.title)}</h2><p>${esc(pricing.fees.body)}</p></div>
      </div>
    </section>

    <section class="block">
      <div class="sec-head"><h2>Questions</h2></div>
      <div class="faq">${faq}</div>
    </section>

    <section class="block">
      <div class="customer">
        <div><h3>${esc(pricing.customerNote.title)}</h3><p>${esc(pricing.customerNote.body)}</p></div>
        <a class="btn btn-outline" href="${esc(pricing.customerNote.ctaHref)}">${esc(pricing.customerNote.cta)}</a>
      </div>
    </section>

    <section class="final">
      <h2>${esc(pricing.finalCta.title)}</h2>
      <p>${esc(pricing.finalCta.body)}</p>
      <a class="btn btn-light" href="${esc(pricing.finalCta.ctaHref)}">${esc(pricing.finalCta.cta)}</a>
    </section>
  </main>

`,
  });

  fs.writeFileSync(path.join(outDir, 'index.html'), html);
}

function writePrivacy() {
  const outDir = path.join(publicDir, 'privacy');
  fs.mkdirSync(outDir, { recursive: true });
  const title = 'Privacy Policy | Luminexa';
  const description =
    'How Luminexa collects, uses, and retains account, booking, and location information. Contact support@luminex-a.com for privacy questions.';
  const body = `
    <p>Last updated September 7, 2026. Applies to ${esc(data.siteUrl)}/ and the Luminexa app.</p>
    <h2>Who we are</h2>
    <p>Luminexa is a local service booking platform. Customers find and book providers; businesses manage schedules, bookings, and related job workflows.</p>
    <p>Contact: <a href="mailto:support@luminex-a.com">support@luminex-a.com</a></p>
    <h2>Information we collect</h2>
    <p><strong>Account information.</strong> Name, email address, phone number (when provided), password or one-time login codes, and profile details you enter.</p>
    <p><strong>Business profile information.</strong> Business name, service descriptions, photos you upload, service area, booking policy, and related settings.</p>
    <p><strong>Location information.</strong> When you search for services, we may use a postal / ZIP code and/or approximate coordinates plus a search radius. Providers set service locations and radii so customers nearby can find them.</p>
    <p><strong>Bookings and messages.</strong> Service requests, booking times, addresses for service visits, notes, invoices, and in-app messages related to a job.</p>
    <p><strong>Device and technical data.</strong> Basic logs such as IP address, browser type, and pages requested, used for security, debugging, and reliable delivery of the service.</p>
    <h2>How we use information</h2>
    <ul class="cats">
      <li>Create and manage accounts (customers, business owners, staff)</li>
      <li>Match customers with nearby providers</li>
      <li>Schedule, confirm, reschedule, and complete bookings</li>
      <li>Send transactional notices (booking status, login or verification codes)</li>
      <li>Operate, secure, and improve Luminexa</li>
      <li>Comply with law and enforce our terms of use where applicable</li>
    </ul>
    <h2>Sharing</h2>
    <p>We share information as needed to provide the service: a provider sees customer booking details for jobs with their business; a customer sees the business profile and booking status. We use infrastructure providers who process data on our instructions. We do not sell your personal information.</p>
    <h2>Retention</h2>
    <p>We keep account and booking records while your account is active and as needed for legitimate business, security, and legal purposes.</p>
    <h2>Your choices</h2>
    <p>You can update profile and business settings in the app, deny device location permission, request access by emailing support@luminex-a.com, or delete your account from Account settings.</p>
    <h2>Children</h2>
    <p>Luminexa is not directed at children under 13, and we do not knowingly collect personal information from children under 13.</p>
    <h2>Contact</h2>
    <p>Privacy questions: <a href="mailto:support@luminex-a.com">support@luminex-a.com</a></p>
  `;
  fs.writeFileSync(
    path.join(outDir, 'index.html'),
    pageHtml({
      title,
      description,
      canonical: `${data.siteUrl}/privacy/`,
      h1: 'Privacy Policy',
      lead: 'How Luminexa handles account, booking, and location information.',
      image: data.home.heroImage,
      bodyHtml: body,
      kicker: 'Legal',
      secondaryCtaHref: '/',
      secondaryCtaLabel: 'Back to Luminexa',
      extraLd: [
        {
          '@context': 'https://schema.org',
          '@type': 'WebPage',
          name: title,
          url: `${data.siteUrl}/privacy/`,
          description,
        },
      ],
    })
  );
}

function resetGeneratedDirs() {
  ['ottawa', 'toronto', 'near-me', 'alternatives', 'pricing', 'privacy'].forEach((rel) => {
    fs.rmSync(path.join(publicDir, rel), { recursive: true, force: true });
  });
}

function write404() {
  const html = `<!DOCTYPE html>
<html lang="en-CA">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Page not found | Luminexa</title>
  <meta name="description" content="This Luminexa page does not exist. Open the homepage or browse services in Ottawa and Toronto." />
  <meta name="robots" content="noindex,follow" />
  <link rel="icon" href="/favicon.ico" />
  <style>
    body { margin:0; font-family:system-ui,-apple-system,Segoe UI,sans-serif; color:#0f172a; background:#f8fafc; }
    main { max-width:36rem; margin:0 auto; padding:6rem 1.25rem; text-align:center; }
    h1 { letter-spacing:-0.03em; }
    a { color:#0d9488; }
    p { color:#475569; line-height:1.55; }
  </style>
</head>
<body>
  <main>
    <p>404</p>
    <h1>Page not found</h1>
    <p>That URL is not a Luminexa page.</p>
    <p>
      <a href="/">Home</a> ·
      <a href="/near-me/">Near me</a> ·
      <a href="/ottawa/">Ottawa</a> ·
      <a href="/toronto/">Toronto</a> ·
      <a href="/pricing/">Pricing</a>
    </p>
  </main>
</body>
</html>
`;
  fs.writeFileSync(path.join(publicDir, '404.html'), html);
}

resetGeneratedDirs();
data.cities.forEach(writeCity);
writeNearMeHub();
writeAlternatives();
writePricing();
writePrivacy();
writeSitemap();
writeLlms();
write404();
console.log(
  `Wrote city, near-me hub, neighbourhood, alternatives, pricing, and privacy SEO pages for ${data.cities
    .map((c) => c.slug)
    .join(', ')}`
);
