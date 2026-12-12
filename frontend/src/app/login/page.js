'use client';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { middlewareApi } from '@/lib/middleware-client';

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState('signup'); // 'signup' | 'confirm' | 'login'
  const [organizationName, setOrganizationName] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');
    setLoading(true);
    try {
      if (mode === 'signup') {
        const res = await middlewareApi.signup(organizationName, email, password, fullName);
        if (res?.data?.needs_confirmation) {
          setNotice(`Verification code sent to ${email}. Enter the 6-digit code from your inbox.`);
          setMode('confirm');
        } else {
          await middlewareApi.login(email, password);
          router.push('/');
        }
      } else if (mode === 'confirm') {
        await middlewareApi.confirmSignup(email, code);
        if (password) {
          await middlewareApi.login(email, password);
          router.push('/');
        } else {
          setNotice('Email verified! Please sign in.');
          setMode('login');
        }
      } else {
        await middlewareApi.login(email, password);
        router.push('/');
      }
    } catch (err) {
      setError(err.message || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F5F6F8] flex flex-col">
      <div className="bg-[#1B2330] text-white pt-10 pb-28 text-center">
        <div className="inline-flex items-center gap-2.5 mb-2">
          <span className="w-8 h-8 rounded-lg bg-emerald-500/15 flex items-center justify-center">
            <svg className="w-4 h-4 text-[#22C55E]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 3v18M4.5 7.5l15 9M19.5 7.5l-15 9" />
            </svg>
          </span>
          <span className="text-xl font-bold tracking-tight">Vanguard DQ</span>
        </div>
        <p className="text-slate-400 text-sm">
          {mode === 'signup'
            ? 'Create your isolated organization workspace'
            : mode === 'confirm'
            ? 'Verify your email address'
            : 'Sign in to your organization workspace'}
        </p>
      </div>

      <div className="flex-1 flex items-start justify-center px-6 -mt-16 pb-12">
        <div className="w-full max-w-md bg-white border border-[#EAECF0] rounded-2xl p-8 shadow-[0_12px_32px_rgba(15,23,42,0.08)]">
          {mode !== 'confirm' && (
            <div className="flex bg-[#F5F6F8] rounded-xl p-1 mb-6 border border-slate-200">
              <button
                type="button"
                onClick={() => { setMode('signup'); setError(''); setNotice(''); }}
                className={`flex-1 py-2 text-xs font-semibold rounded-lg transition-all ${
                  mode === 'signup' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-900'
                }`}
              >
                Create Workspace
              </button>
              <button
                type="button"
                onClick={() => { setMode('login'); setError(''); setNotice(''); }}
                className={`flex-1 py-2 text-xs font-semibold rounded-lg transition-all ${
                  mode === 'login' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-900'
                }`}
              >
                Sign In
              </button>
            </div>
          )}

          {notice && (
            <div className="mb-4 bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded-xl p-3">
              {notice}
            </div>
          )}

          {error && (
            <div className="mb-4 bg-rose-50 border border-rose-200 text-rose-700 text-xs rounded-xl p-3">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'signup' && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    Organization Name
                  </label>
                  <input
                    type="text"
                    required
                    value={organizationName}
                    onChange={(e) => setOrganizationName(e.target.value)}
                    placeholder="Acme Analytics Inc."
                    className="w-full bg-[#F9FAFB] border border-slate-200 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:border-emerald-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    Full Name
                  </label>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="Jane Doe"
                    className="w-full bg-[#F9FAFB] border border-slate-200 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:border-emerald-500"
                  />
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Work Email
              </label>
              <input
                type="email"
                required
                disabled={mode === 'confirm'}
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="jane@acme.com"
                className="w-full bg-[#F9FAFB] border border-slate-200 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:border-emerald-500 disabled:opacity-60"
              />
            </div>

            {mode === 'confirm' ? (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  6-Digit Verification Code
                </label>
                <input
                  type="text"
                  required
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                  placeholder="123456"
                  className="w-full bg-[#F9FAFB] border border-slate-200 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 tracking-widest font-mono focus:outline-none focus:border-emerald-500"
                />
              </div>
            ) : (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Password (8+ chars, upper + lower + number)
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full bg-[#F9FAFB] border border-slate-200 rounded-xl px-3.5 py-2.5 text-sm text-slate-900 focus:outline-none focus:border-emerald-500"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full bg-[#1B2330] hover:bg-slate-800 text-white py-2.5 rounded-xl font-semibold text-sm transition-all shadow-sm disabled:opacity-50"
            >
              {loading
                ? 'Processing...'
                : mode === 'signup'
                ? 'Create Tenant Workspace'
                : mode === 'confirm'
                ? 'Verify & Enter Workspace'
                : 'Sign In to Workspace'}
            </button>
          </form>

          <div className="mt-6 text-center text-[11px] text-slate-400">
            Zero-extraction pushdown architecture · AWS Cognito &amp; PostgreSQL RLS
          </div>
        </div>
      </div>
    </div>
  );
}
