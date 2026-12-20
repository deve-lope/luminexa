import React, { useState } from 'react';

const APP_URL = 'https://app.luminex-a.com';
// Permanent public OAuth client (PKCE only, no secret) for Meta Muse custom connectors.
const MUSE_CLIENT_ID = 'R0VQH7BjdSBPlMlkjCGzfOf0xtT61VYhIZnjovdq';

// Must match the resource in /.well-known/oauth-protected-resource, which uses app.luminex-a.com.
function connectorOrigin() {
  return window.location.hostname.endsWith('luminex-a.com') ? APP_URL : window.location.origin;
}

export default function MuseConnectCard() {
  const [copiedKey, setCopiedKey] = useState('');
  const mcpUrl = `${connectorOrigin()}/mcp/`;
  const prompt = `Add a custom connector named Luminexa. Server URL: ${mcpUrl}, Client ID: ${MUSE_CLIENT_ID} (Streamable HTTP, sign in with OAuth, no client secret).`;

  const copyText = async (key, text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey((cur) => (cur === key ? '' : cur)), 2000);
    } catch {
      setCopiedKey('');
    }
  };

  return (
    <section className="lx-card">
      <h2 className="text-sm font-semibold uppercase text-slate-500">Meta Muse</h2>
      <p className="mt-2 text-sm text-slate-600">
        Ask Muse &ldquo;what&rsquo;s on today?&rdquo; or &ldquo;any new requests?&rdquo; and get answers from your
        Luminexa business. You will sign in to Luminexa and approve access. Muse can read your schedule and
        requests but cannot change bookings.
      </p>
      <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm text-slate-700">
        <li>Open Meta Muse and paste the message below, or go to Connectors &rarr; Add custom connector.</li>
        <li>If Muse shows a form, paste the Server URL and Client ID below (leave Client Secret blank).</li>
        <li>When Luminexa opens, sign in and tap Allow.</li>
      </ol>
      <div className="mt-3 flex flex-col gap-2 rounded-xl bg-slate-50 p-3 sm:flex-row sm:items-center">
        <code className="flex-1 break-all text-xs text-slate-800">{prompt}</code>
        <button
          type="button"
          onClick={() => copyText('prompt', prompt)}
          className="min-h-[40px] shrink-0 rounded-full border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-700 hover:bg-slate-100"
        >
          {copiedKey === 'prompt' ? 'Copied' : 'Copy message'}
        </button>
      </div>
      <div className="mt-3 grid gap-2 sm:grid-cols-2">
        <div className="flex items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2">
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase text-slate-500">Server URL</div>
            <code className="block truncate text-xs text-slate-800">{mcpUrl}</code>
          </div>
          <button
            type="button"
            onClick={() => copyText('url', mcpUrl)}
            className="shrink-0 rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            {copiedKey === 'url' ? 'Copied' : 'Copy'}
          </button>
        </div>
        <div className="flex items-center justify-between gap-2 rounded-xl bg-slate-50 px-3 py-2">
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase text-slate-500">Client ID</div>
            <code className="block truncate text-xs text-slate-800">{MUSE_CLIENT_ID}</code>
          </div>
          <button
            type="button"
            onClick={() => copyText('client', MUSE_CLIENT_ID)}
            className="shrink-0 rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            {copiedKey === 'client' ? 'Copied' : 'Copy'}
          </button>
        </div>
      </div>
    </section>
  );
}
