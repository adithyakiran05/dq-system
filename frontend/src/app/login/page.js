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
    <div className="min-h-screen flex items-center justify-center p-6">
      <div className="w-full max-w-md bg-[#11141b] border border-white/[0.08] rounded-2xl p-8 shadow-[0_24px_80px_rgba(0,0,0,0.65)]">
        <div className="mb-7 text-center">
          <div className="inline-flex h-11 w-11 rounded-xl bg-emerald-500/15 border border-emerald-500/30 items-center justify-center mb-4 shadow-[0_0_24px_rgba(16,185,129,0.2)]">
            <svg className="w-5 h-5 text-emerald-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.2" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
            </svg>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-100">
            Vanguard DQ
          </h1>
          <p className="text-slate-400 text-xs mt-1.5">
            {mode === 'signup'
              ? 'Create your isolated organization workspace'
              : mode === 'confirm'
              ? 'Verify your email address'
              : 'Sign in to your organization workspace'}
          </p>
        </div>

        {mode !== 'confirm' && (
          <div className="flex bg-[#090b0e] rounded-xl p-1 mb-6 border border-white/[0.06]">
            <button
              type="button"
              onClick={() => { setMode('signup'); setError(''); setNotice(''); }}
              className={`flex-1 py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                mode === 'signup' ? 'bg-emerald-500 text-slate-950 shadow-sm' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Create Workspace
            </button>
            <button
              type="button"
              onClick={() => { setMode('login'); setError(''); setNotice(''); }}
              className={`flex-1 py-2 text-xs font-semibold rounded-lg transition-all cursor-pointer ${
                mode === 'login' ? 'bg-emerald-500 text-slate-950 shadow-sm' : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              Sign In
            </button>
          </div>
        )}

        {notice && (
          <div className="mb-4 bg-emerald-500/10 border border-emerald-500/25 text-emerald-300 text-xs rounded-xl p-3">
            {notice}
          </div>
        )}

        {error && (
          <div className="mb-4 bg-rose-500/10 border border-rose-500/25 text-rose-300 text-xs rounded-xl p-3">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === 'signup' && (
            <>
              <div>
                <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                  Organization Name
                </label>
                <input
                  type="text"
                  required
                  value={organizationName}
                  onChange={(e) => setOrganizationName(e.target.value)}
                  placeholder="Acme Analytics Inc."
                  className="w-full bg-[#090b0e] border border-white/[0.08] rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-emerald-500/60"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                  Full Name
                </label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Jane Doe"
                  className="w-full bg-[#090b0e] border border-white/[0.08] rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-emerald-500/60"
                />
              </div>
            </>
          )}

          <div>
            <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
              Work Email
            </label>
            <input
              type="email"
              required
              disabled={mode === 'confirm'}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="jane@acme.com"
              className="w-full bg-[#090b0e] border border-white/[0.08] rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-emerald-500/60 disabled:opacity-60"
            />
          </div>

          {mode === 'confirm' ? (
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                6-Digit Verification Code
              </label>
              <input
                type="text"
                required
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="123456"
                className="w-full bg-[#090b0e] border border-white/[0.08] rounded-xl px-3.5 py-2.5 text-sm text-white tracking-widest font-mono focus:outline-none focus:border-emerald-500/60"
              />
            </div>
          ) : (
            <div>
              <label className="block text-[11px] font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                Password (8+ chars, upper + lower + number)
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full bg-[#090b0e] border border-white/[0.08] rounded-xl px-3.5 py-2.5 text-sm text-white focus:outline-none focus:border-emerald-500/60"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full bg-emerald-500 hover:bg-emerald-400 text-slate-950 py-2.5 rounded-xl font-semibold text-sm transition-all shadow-[0_0_20px_rgba(16,185,129,0.2)] disabled:opacity-50 cursor-pointer"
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

        <div className="mt-6 text-center text-[11px] text-slate-500">
          Zero-extraction pushdown architecture · Cognito &amp; PostgreSQL RLS
        </div>
      </div>
    </div>
  );
}
