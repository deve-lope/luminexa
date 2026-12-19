import React, { useState } from 'react';
import { Navigate, useLocation, useSearchParams } from 'react-router-dom';
import SeoHead from '../components/SeoHead';
import { useAuth } from '../contexts/AuthContext';
import { museAPI } from '../utils/api';
import parseApiError from '../utils/parseApiError';

const REQUIRED_PARAMS = ['client_id', 'redirect_uri', 'code_challenge', 'code_challenge_method'];

const CAN_SEE = [
  "Today's jobs and booking times",
  'Booking requests and service inquiries',
  'Your published services and prices',
  'A short summary of your business',
];

export default function MuseConnectPage() {
  const { user, loading } = useAuth();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (loading) {
    return null;
  }
  if (!user) {
    const next = encodeURIComponent(`${location.pathname}${location.search}`);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  const missing = REQUIRED_PARAMS.filter((key) => !searchParams.get(key));
  if (missing.length) {
    return (
      <Shell>
        <h1 className="text-xl font-bold text-slate-900">This connection link is incomplete</h1>
        <p className="mt-3 text-sm text-slate-600">
          Start the connection again from Meta Muse so it can send you here with the right details.
        </p>
      </Shell>
    );
  }

  const submit = async (action) => {
    setSubmitting(true);
    setError('');
    try {
      const { data } = await museAPI.submitConsent({
        action,
        client_id: searchParams.get('client_id'),
        redirect_uri: searchParams.get('redirect_uri'),
        response_type: searchParams.get('response_type') || 'code',
        state: searchParams.get('state') || '',
        code_challenge: searchParams.get('code_challenge'),
        code_challenge_method: searchParams.get('code_challenge_method'),
        scope: searchParams.get('scope') || 'read',
      });
      window.location.assign(data.redirect_to);
    } catch (err) {
      setError(parseApiError(err, 'Could not connect Muse. Please try again.'));
      setSubmitting(false);
    }
  };

  return (
    <Shell>
      <SeoHead title="Connect Meta Muse" description="Allow Meta Muse to read your Luminexa business." app />
      <h1 className="text-xl font-bold text-slate-900">Connect Luminexa to Meta Muse</h1>
      <p className="mt-2 text-sm text-slate-600">
        Signed in as <span className="font-semibold text-slate-800">{user.email}</span>
      </p>

      <p className="mt-6 text-sm font-semibold text-slate-800">Muse will be able to see:</p>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700">
        {CAN_SEE.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
      <p className="mt-4 text-sm text-slate-600">
        Muse cannot change bookings, send messages, or take payments through this connection.
      </p>

      {error ? (
        <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {error}
        </p>
      ) : null}

      <div className="mt-6 flex flex-col gap-3 sm:flex-row">
        <button
          type="button"
          disabled={submitting}
          onClick={() => submit('allow')}
          className="min-h-[48px] flex-1 rounded-full bg-teal-700 px-6 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-800 disabled:opacity-60"
        >
          {submitting ? 'Connecting…' : 'Allow'}
        </button>
        <button
          type="button"
          disabled={submitting}
          onClick={() => submit('deny')}
          className="min-h-[48px] flex-1 rounded-full border border-slate-300 bg-white px-6 text-sm font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-60"
        >
          Don’t allow
        </button>
      </div>
    </Shell>
  );
}

function Shell({ children }) {
  return (
    <div className="flex min-h-[100dvh] items-center justify-center bg-luminexa-canvas p-4">
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">{children}</div>
    </div>
  );
}
