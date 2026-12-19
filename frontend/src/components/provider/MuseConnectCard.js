import React, { useState } from 'react';

export default function MuseConnectCard() {
  const [copied, setCopied] = useState(false);
  const mcpUrl = `${window.location.origin}/mcp/`;
  const prompt = `Connect my Luminexa business. Server: ${mcpUrl}`;

  const copyPrompt = async () => {
    try {
      await navigator.clipboard.writeText(prompt);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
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
        <li>Open Meta Muse and send the message below.</li>
        <li>When Luminexa opens, sign in and tap Allow.</li>
      </ol>
      <div className="mt-3 flex flex-col gap-2 rounded-xl bg-slate-50 p-3 sm:flex-row sm:items-center">
        <code className="flex-1 break-all text-xs text-slate-800">{prompt}</code>
        <button
          type="button"
          onClick={copyPrompt}
          className="min-h-[40px] shrink-0 rounded-full border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-700 hover:bg-slate-100"
        >
          {copied ? 'Copied' : 'Copy message'}
        </button>
      </div>
    </section>
  );
}
