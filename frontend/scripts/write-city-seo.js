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

function writeAlternatives() {
  const alt = data.alternatives;
  if (!alt) return;
  const outDir = path.join(publicDir, 'alternatives');
  fs.mkdirSync(outDir, { recursive: true });

  const pageLinks = alt.pages
    .map(
      (p) =>
        `<li><a href="/alternatives/${p.slug}/">${esc(p.competitor)} alternative</a> — ${esc(
          p.lead
        )}</li>`
    )
    .join('');

  const hubBody = `
    <p>${esc(alt.hub.intro)}</p>
    <h2>Compare</h2>
    <ul class="cats">${pageLinks}</ul>
    <h2>Book local services instead</h2>
    <p>If you need help near you — not ERP or field-service back office — start in a launch city: <a href="/ottawa/">Ottawa</a> or <a href="/toronto/">Toronto</a>, or open <a href="/ottawa/near-me/">services near me in Ottawa</a>. Luminexa is built for Canada; matching is by address and service area.</p>
  `;

  fs.writeFileSync(
    path.join(outDir, 'index.html'),
    pageHtml({
      title: alt.hub.title,
      description: alt.hub.description,
      canonical: `${data.siteUrl}/alternatives/`,
      h1: alt.hub.h1,
      lead: alt.hub.intro,
      image: data.home.heroImage,
      bodyHtml: hubBody,
      kicker: 'Compare',
      secondaryCtaHref: '/services',
      secondaryCtaLabel: 'Find local help',
      extraLd: [
        {
          '@context': 'https://schema.org',
          '@type': 'CollectionPage',
          name: alt.hub.title,
          url: `${data.siteUrl}/alternatives/`,
          description: alt.hub.description,
        },
      ],
    })
  );

  alt.pages.forEach((p) => {
    const dir = path.join(outDir, p.slug);
    fs.mkdirSync(dir, { recursive: true });
    const sections = p.sections
      .map((s) => `<h2>${esc(s.h2)}</h2><p>${esc(s.p)}</p>`)
      .join('\n');
    const faqHtml = p.faq
      .map((item) => `<h2>${esc(item.q)}</h2><p>${esc(item.a)}</p>`)
      .join('\n');
    const body = `
      <p>${esc(p.lead)}</p>
      ${sections}
      ${faqHtml}
      <p>Also see <a href="/alternatives/">all alternatives</a>, <a href="/ottawa/near-me/">Ottawa near me</a>, and <a href="/toronto/near-me/">Toronto near me</a>.</p>
    `;
    fs.writeFileSync(
      path.join(dir, 'index.html'),
      pageHtml({
        title: p.title,
        description: p.description,
        canonical: `${data.siteUrl}/alternatives/${p.slug}/`,
        h1: p.h1,
        lead: p.lead,
        image: p.image || data.home.heroImage,
        bodyHtml: body,
        kicker: `${p.competitor} alternative`,
        secondaryCtaHref: '/services',
        secondaryCtaLabel: 'Book local services',
        extraLd: [
          faqSchema(p.faq),
          {
            '@context': 'https://schema.org',
            '@type': 'WebPage',
            name: p.title,
            url: `${data.siteUrl}/alternatives/${p.slug}/`,
            description: p.description,
            about: { '@type': 'SoftwareApplication', name: p.competitor },
          },
          {
            '@context': 'https://schema.org',
            '@type': 'BreadcrumbList',
            itemListElement: [
              {
                '@type': 'ListItem',
                position: 1,
                name: 'Alternatives',
                item: `${data.siteUrl}/alternatives/`,
              },
              {
                '@type': 'ListItem',
                position: 2,
                name: p.competitor,
                item: `${data.siteUrl}/alternatives/${p.slug}/`,
              },
            ],
          },
        ],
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

function writePricing() {
  let pricing;
  try {
    pricing = require('../src/seo/pricing.json');
  } catch {
    return;
  }
  const outDir = path.join(publicDir, 'pricing');
  fs.mkdirSync(outDir, { recursive: true });

  const featureList = (items) =>
    `<ul class="cats">${items.map((f) => `<li>${esc(f)}</li>`).join('')}</ul>`;

  const faqHtml = pricing.faq
    .map((item) => `<h2>${esc(item.q)}</h2><p>${esc(item.a)}</p>`)
    .join('\n');

  const body = `
    <p>${esc(pricing.lead)}</p>
    <h2>${esc(pricing.customer.name)} — ${esc(pricing.customer.price)}</h2>
    <p>${esc(pricing.customer.priceNote)}</p>
    ${featureList(pricing.customer.features)}
    <p><a href="${esc(pricing.customer.ctaHref)}">${esc(pricing.customer.cta)}</a></p>
    <h2>${esc(pricing.provider.name)} — ${esc(pricing.provider.price)}</h2>
    <p>${esc(pricing.provider.priceNote)}</p>
    ${featureList(pricing.provider.features)}
    <p><a href="${esc(pricing.provider.ctaHref)}">${esc(pricing.provider.cta)}</a></p>
    <h2>${esc(pricing.pro.name)}</h2>
    <p>${esc(pricing.pro.priceNote)}</p>
    ${featureList(pricing.pro.features)}
    <h2>${esc(pricing.fees.title)}</h2>
    <p>${esc(pricing.fees.body)}</p>
    ${faqHtml}
  `;

  fs.writeFileSync(
    path.join(outDir, 'index.html'),
    pageHtml({
      title: pricing.title,
      description: pricing.description,
      canonical: `${data.siteUrl}/pricing/`,
      h1: pricing.h1,
      lead: pricing.lead,
      image: data.home.heroImage,
      bodyHtml: body,
      kicker: 'Pricing',
      secondaryCtaHref: '/register/business',
      secondaryCtaLabel: 'Offer services',
      extraLd: [
        faqSchema(pricing.faq),
        {
          '@context': 'https://schema.org',
          '@type': 'SoftwareApplication',
          name: 'Luminexa',
          applicationCategory: 'BusinessApplication',
          operatingSystem: 'Web, Android, iOS',
          offers: [
            {
              '@type': 'Offer',
              name: 'Customers',
              price: '0',
              priceCurrency: 'CAD',
            },
            {
              '@type': 'Offer',
              name: 'Service providers',
              price: '0',
              priceCurrency: 'CAD',
            },
          ],
        },
      ],
    })
  );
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
