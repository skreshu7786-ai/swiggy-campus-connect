import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, CreditCard, MailCheck, ShieldCheck, UserCircle } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function ProfilePage() {
  const { user, colleges, refreshMe } = useAuth();
  const [name, setName] = useState('');
  const [phone, setPhone] = useState('');
  const [collegeId, setCollegeId] = useState(1);
  const [collegeEmail, setCollegeEmail] = useState('');
  const [hostel, setHostel] = useState('');
  const [diet, setDiet] = useState('all');
  const [budget, setBudget] = useState(150);

  const [otpCode, setOtpCode] = useState('');
  const [otpPreview, setOtpPreview] = useState('');
  const [payments, setPayments] = useState([]);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    if (!user) return;
    setName(user.name || '');
    setPhone(user.phone || '');
    setCollegeId(user.college_id || colleges[0]?.id || 1);
    setCollegeEmail(user.college_email || user.email || '');
    setHostel(user.hostel_or_building || '');
    setDiet(user.dietary_preference || 'all');
    setBudget(user.daily_budget || 150);

    apiRequest('/payments/my')
      .then(setPayments)
      .catch(() => {});
  }, [user]);

  if (!user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <h1 className="text-xl font-bold text-slate-900">Sign in to manage your campus profile</h1>
        <Link to="/login" className="mt-4 inline-block rounded-xl bg-swiggy-500 px-5 py-2.5 text-xs font-bold text-white">
          Sign In
        </Link>
      </div>
    );
  }

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setError('');
    setMsg('');
    try {
      await apiRequest('/auth/me', {
        method: 'PUT',
        body: JSON.stringify({
          name,
          phone: phone || null,
          college_id: Number(collegeId),
          college_email: collegeEmail || null,
          hostel_or_building: hostel || null,
          dietary_preference: diet,
          daily_budget: Number(budget),
        }),
      });
      await refreshMe();
      setMsg('Profile updated successfully.');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleRequestOtp = async () => {
    setError('');
    setMsg('');
    try {
      const res = await apiRequest('/auth/otp/request', {
        method: 'POST',
        body: JSON.stringify({
          email: collegeEmail,
          college_id: Number(collegeId),
          purpose: 'email_verify',
        }),
      });
      setOtpPreview(
        res.sandbox_otp_preview
          ? `Sandbox OTP: ${res.sandbox_otp_preview} (valid ${res.expires_in_minutes} mins)`
          : res.message
      );
    } catch (err) {
      setError(err.message);
    }
  };

  const handleVerifyOtp = async (e) => {
    e.preventDefault();
    setError('');
    setMsg('');
    try {
      await apiRequest('/auth/otp/verify-college-email', {
        method: 'POST',
        body: JSON.stringify({
          college_email: collegeEmail,
          college_id: Number(collegeId),
          otp_code: otpCode,
        }),
      });
      await refreshMe();
      setOtpPreview('');
      setOtpCode('');
      setMsg('College email verified! +50 bonus loyalty points credited.');
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold text-slate-900">
            <UserCircle className="h-6 w-6 text-swiggy-600" />
            Campus Profile & Verification
          </h1>
          <p className="text-xs text-slate-500">
            Manage hostel preferences, verify institutional email via OTP, and review payment history.
          </p>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-bold ${
            user.is_verified ? 'bg-emerald-100 text-emerald-700' : 'bg-amber-100 text-amber-800'
          }`}
        >
          <ShieldCheck className="h-4 w-4" />
          {user.is_verified ? 'Verified Campus Account' : `Status: ${user.verification_status}`}
        </span>
      </div>

      {msg && <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-semibold text-emerald-800">{msg}</div>}
      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs font-semibold text-red-700">{error}</div>}

      <div className="grid gap-6 md:grid-cols-2">
        <form onSubmit={handleSaveProfile} className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs">
          <h2 className="text-sm font-bold text-slate-900">Profile & Preferences</h2>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-semibold text-slate-600">Full Name</label>
              <input value={name} onChange={(e) => setName(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-600">Phone</label>
              <input value={phone} onChange={(e) => setPhone(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-semibold text-slate-600">College</label>
              <select value={collegeId} onChange={(e) => setCollegeId(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2">
                {colleges.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-600">Hostel / Building</label>
              <input value={hostel} onChange={(e) => setHostel(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block font-semibold text-slate-600">Dietary Preference</label>
              <select value={diet} onChange={(e) => setDiet(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2">
                <option value="all">All</option>
                <option value="veg">Pure Veg</option>
                <option value="non_veg">Non-Veg</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block font-semibold text-slate-600">Daily Budget (₹)</label>
              <input type="number" value={budget} onChange={(e) => setBudget(e.target.value)} className="w-full rounded-xl border border-slate-200 px-3 py-2" />
            </div>
          </div>
          <button type="submit" className="w-full rounded-xl bg-swiggy-500 py-2.5 font-bold text-white hover:bg-swiggy-600">
            Save Profile Changes
          </button>
        </form>

        <div className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs">
          <h2 className="flex items-center gap-1.5 text-sm font-bold text-slate-900">
            <MailCheck className="h-4 w-4 text-swiggy-600" />
            College Email OTP Verification
          </h2>
          {user.is_verified ? (
            <div className="rounded-xl bg-emerald-50 p-4 text-emerald-800">
              <p className="flex items-center gap-1.5 font-bold">
                <CheckCircle2 className="h-4 w-4" /> Verified: {user.college_email || user.email}
              </p>
              <p className="mt-1">Student-exclusive coupons and campus perks are unlocked.</p>
            </div>
          ) : (
            <form onSubmit={handleVerifyOtp} className="space-y-3">
              <div>
                <label className="mb-1 block font-semibold text-slate-600">Institutional Email (.edu / .ac.in)</label>
                <div className="flex gap-2">
                  <input
                    required
                    type="email"
                    value={collegeEmail}
                    onChange={(e) => setCollegeEmail(e.target.value)}
                    className="flex-1 rounded-xl border border-slate-200 px-3 py-2"
                  />
                  <button
                    type="button"
                    onClick={handleRequestOtp}
                    className="rounded-xl bg-campus-900 px-3 py-2 font-bold text-white"
                  >
                    Send OTP
                  </button>
                </div>
              </div>
              {otpPreview && (
                <div className="rounded-xl bg-amber-50 p-3 font-semibold text-amber-800">{otpPreview}</div>
              )}
              <input
                required
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder="Enter 6-digit OTP"
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
              <button type="submit" className="w-full rounded-xl bg-emerald-600 py-2.5 font-bold text-white">
                Verify OTP & Unlock Student Perks
              </button>
            </form>
          )}
        </div>
      </div>

      {/* Payment History */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900">
          <CreditCard className="h-4 w-4 text-swiggy-600" />
          Payment History
        </h2>
        {payments.length === 0 ? (
          <p className="text-xs text-slate-500">No online payment transactions recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-3">Gateway Order</th>
                  <th className="py-2 pr-3">Payment ID</th>
                  <th className="py-2 pr-3">Amount</th>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {payments.map((p) => (
                  <tr key={p.id}>
                    <td className="py-2 pr-3 font-mono">{p.gateway_order_id}</td>
                    <td className="py-2 pr-3 font-mono text-slate-500">{p.gateway_payment_id || '—'}</td>
                    <td className="py-2 pr-3 font-bold">₹{p.amount}</td>
                    <td className="py-2 pr-3">{p.is_sandbox ? 'Sandbox' : 'Live'}</td>
                    <td className="py-2">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                        p.status === 'captured' ? 'bg-emerald-100 text-emerald-700' :
                        p.status === 'failed' ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-800'
                      }`}>
                        {p.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
