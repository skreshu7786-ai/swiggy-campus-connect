import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CheckCircle2, Flame, KeyRound, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';

const DEMO_ACCOUNTS = [
  { label: 'Verified Student (IITM)', email: 'aarav@smail.iitm.ac.in', role: 'student', route: '/' },
  { label: 'Restaurant Partner', email: 'partner@campusbites.in', role: 'restaurant', route: '/partner' },
  { label: 'Delivery Partner', email: 'rider@swiggycampus.in', role: 'delivery', route: '/delivery' },
  { label: 'Platform Admin', email: 'admin@swiggycampus.in', role: 'admin', route: '/admin' },
];

export default function LoginPage() {
  const [mode, setMode] = useState('login'); // 'login' | 'student' | 'partner' | 'reset'
  const [name, setName] = useState('');
  const [email, setEmail] = useState('aarav@smail.iitm.ac.in');
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('Campus@123');
  const [collegeId, setCollegeId] = useState(1);
  const [hostel, setHostel] = useState('Ganga Hostel');
  const [diet, setDiet] = useState('all');
  const [budget, setBudget] = useState(150);
  const [referralCode, setReferralCode] = useState('');

  // Partner onboarding fields
  const [partnerRole, setPartnerRole] = useState('restaurant');
  const [restaurantName, setRestaurantName] = useState('');
  const [cuisine, setCuisine] = useState('South Indian, Combos');
  const [address, setAddress] = useState('');
  const [fssai, setFssai] = useState('');
  const [vehicleType, setVehicleType] = useState('e-bicycle');
  const [vehicleNumber, setVehicleNumber] = useState('');

  // Password reset OTP fields
  const [otpCode, setOtpCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [otpInfo, setOtpInfo] = useState('');

  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const { login, register, registerPartner, colleges } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      let user;
      if (mode === 'student') {
        user = await register({
          name,
          email,
          phone: phone || null,
          password,
          role: 'student',
          college_id: Number(collegeId),
          college_email: email,
          hostel_or_building: hostel,
          dietary_preference: diet,
          daily_budget: Number(budget),
          referral_code: referralCode || null,
        });
        navigate('/profile');
        return;
      } else if (mode === 'partner') {
        user = await registerPartner({
          name,
          email,
          phone: phone || null,
          password,
          role: partnerRole,
          college_id: Number(collegeId),
          restaurant_name: partnerRole === 'restaurant' ? restaurantName : null,
          cuisine: partnerRole === 'restaurant' ? cuisine : null,
          address: partnerRole === 'restaurant' ? address : null,
          fssai_license: partnerRole === 'restaurant' ? fssai : null,
          vehicle_type: partnerRole === 'delivery' ? vehicleType : null,
          vehicle_number: partnerRole === 'delivery' ? vehicleNumber : null,
        });
      } else {
        user = await login(email, password);
      }

      if (user.role === 'restaurant') navigate('/partner');
      else if (user.role === 'delivery') navigate('/delivery');
      else if (user.role === 'admin') navigate('/admin');
      else navigate('/');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRequestResetOtp = async () => {
    setError('');
    setOtpInfo('');
    try {
      const res = await apiRequest('/auth/otp/request', {
        method: 'POST',
        body: JSON.stringify({ email, purpose: 'password_reset' }),
      });
      setOtpInfo(
        res.sandbox_otp_preview
          ? `Sandbox OTP preview: ${res.sandbox_otp_preview} (expires in ${res.expires_in_minutes}m)`
          : res.message
      );
    } catch (err) {
      setError(err.message);
    }
  };

  const handleConfirmReset = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const res = await apiRequest('/auth/password-reset/confirm', {
        method: 'POST',
        body: JSON.stringify({ email, otp_code: otpCode, new_password: newPassword }),
      });
      setOtpInfo(res.message);
      setMode('login');
      setPassword(newPassword);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const quickLogin = async (demo) => {
    setError('');
    setBusy(true);
    try {
      await login(demo.email, 'Campus@123');
      navigate(demo.route);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-5xl gap-8 px-4 py-10 md:grid-cols-2">
      <div className="flex flex-col justify-between rounded-3xl bg-campus-900 p-8 text-white shadow-xl">
        <div>
          <div className="mb-5 inline-flex items-center gap-2 rounded-full bg-swiggy-500/20 px-3 py-1 text-xs font-bold text-swiggy-500">
            <Flame className="h-3.5 w-3.5" />
            Swiggy Campus Connect
          </div>
          <h1 className="text-3xl font-extrabold leading-tight">
            Good Food. Better Prices. Together.
          </h1>
          <p className="mt-3 text-sm text-slate-300">
            Verify your college email via OTP to unlock meals under ₹49, group ordering discounts up to
            15%, AI daily meal plans, and QR campus pickup passes.
          </p>

          <div className="mt-6 space-y-2.5 text-xs text-slate-300">
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              Argon2id security + OTP college email verification
            </div>
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              Smart group cart with automatic per-student bill splitting
            </div>
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
              Protected Admin approval workflow for restaurants & riders
            </div>
          </div>
        </div>

        <div className="mt-8 border-t border-white/10 pt-5">
          <p className="mb-2.5 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-400">
            <ShieldCheck className="h-4 w-4 text-swiggy-500" />
            1-Click Demo Role Access (Password: Campus@123)
          </p>
          <div className="grid grid-cols-2 gap-2">
            {DEMO_ACCOUNTS.map((d) => (
              <button
                key={d.email}
                type="button"
                disabled={busy}
                onClick={() => quickLogin(d)}
                className="rounded-xl border border-white/15 bg-white/5 px-3 py-2 text-left text-xs transition hover:border-swiggy-500 hover:bg-white/10"
              >
                <span className="block font-bold text-white">{d.label}</span>
                <span className="block truncate text-[10px] text-slate-400">{d.email}</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="rounded-3xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-6 grid grid-cols-3 gap-1 rounded-xl bg-slate-100 p-1">
          {[
            ['login', 'Sign In'],
            ['student', 'Student Sign Up'],
            ['partner', 'Partner Join'],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setMode(key);
                setError('');
              }}
              className={`rounded-lg py-2 text-xs font-bold ${
                mode === key ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {mode === 'reset' ? (
          <form onSubmit={handleConfirmReset} className="space-y-4">
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <KeyRound className="h-4 w-4 text-swiggy-600" /> Reset Password via OTP
            </h2>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">Registered Email</label>
              <div className="flex gap-2">
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none"
                />
                <button
                  type="button"
                  onClick={handleRequestResetOtp}
                  className="rounded-xl bg-campus-900 px-3 py-2 text-xs font-bold text-white"
                >
                  Send OTP
                </button>
              </div>
            </div>
            {otpInfo && (
              <div className="rounded-xl bg-amber-50 p-3 text-xs font-semibold text-amber-800">{otpInfo}</div>
            )}
            <input
              required
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value)}
              placeholder="6-digit OTP code"
              className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm outline-none"
            />
            <input
              required
              minLength={8}
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="New password (min 8 chars)"
              className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-sm outline-none"
            />
            {error && <div className="rounded-xl bg-red-50 p-3 text-xs text-red-700">{error}</div>}
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-swiggy-500 py-3 text-sm font-bold text-white"
            >
              Confirm Password Reset
            </button>
            <button
              type="button"
              onClick={() => setMode('login')}
              className="w-full text-xs font-semibold text-slate-500 hover:underline"
            >
              Back to Sign In
            </button>
          </form>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            {mode !== 'login' && (
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">Full Name</label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Priya Krishnan"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-swiggy-500"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">Phone</label>
                  <input
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="9876543210"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none"
                  />
                </div>
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                {mode === 'student' ? 'College / Personal Email' : 'Email Address'}
              </label>
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="name@smail.iitm.ac.in"
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm outline-none focus:border-swiggy-500"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Password {mode !== 'login' && '(min 8 chars)'}
              </label>
              <input
                required
                minLength={mode === 'login' ? 1 : 8}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm outline-none focus:border-swiggy-500"
              />
            </div>

            {mode === 'student' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">College</label>
                    <select
                      value={collegeId}
                      onChange={(e) => setCollegeId(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium outline-none"
                    >
                      {colleges.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Hostel / Building
                    </label>
                    <input
                      value={hostel}
                      onChange={(e) => setHostel(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">Diet</label>
                    <select
                      value={diet}
                      onChange={(e) => setDiet(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-2.5 py-2 text-xs outline-none"
                    >
                      <option value="all">All</option>
                      <option value="veg">Veg Only</option>
                      <option value="non_veg">Non-Veg</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Daily Budget (₹)
                    </label>
                    <input
                      type="number"
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                      className="w-full rounded-xl border border-slate-200 px-2.5 py-2 text-xs outline-none"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Referral Code
                    </label>
                    <input
                      value={referralCode}
                      onChange={(e) => setReferralCode(e.target.value)}
                      placeholder="AARAV26"
                      className="w-full rounded-xl border border-slate-200 px-2.5 py-2 text-xs uppercase outline-none"
                    />
                  </div>
                </div>
              </>
            )}

            {mode === 'partner' && (
              <div className="space-y-3 rounded-xl bg-slate-50 p-3 text-xs">
                <div className="grid grid-cols-2 gap-2">
                  <select
                    value={partnerRole}
                    onChange={(e) => setPartnerRole(e.target.value)}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 font-semibold"
                  >
                    <option value="restaurant">Restaurant Partner</option>
                    <option value="delivery">Delivery Partner</option>
                  </select>
                  <select
                    value={collegeId}
                    onChange={(e) => setCollegeId(e.target.value)}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 font-semibold"
                  >
                    {colleges.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.short_name}
                      </option>
                    ))}
                  </select>
                </div>

                {partnerRole === 'restaurant' ? (
                  <>
                    <input
                      required
                      value={restaurantName}
                      onChange={(e) => setRestaurantName(e.target.value)}
                      placeholder="Restaurant Name"
                      className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2"
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        value={cuisine}
                        onChange={(e) => setCuisine(e.target.value)}
                        placeholder="Cuisine"
                        className="rounded-lg border border-slate-200 bg-white px-3 py-2"
                      />
                      <input
                        value={fssai}
                        onChange={(e) => setFssai(e.target.value)}
                        placeholder="FSSAI License No."
                        className="rounded-lg border border-slate-200 bg-white px-3 py-2"
                      />
                    </div>
                    <input
                      required
                      value={address}
                      onChange={(e) => setAddress(e.target.value)}
                      placeholder="Restaurant Campus Road Address"
                      className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2"
                    />
                  </>
                ) : (
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={vehicleType}
                      onChange={(e) => setVehicleType(e.target.value)}
                      className="rounded-lg border border-slate-200 bg-white px-2.5 py-2"
                    >
                      <option value="bicycle">Bicycle</option>
                      <option value="e-bicycle">E-Bicycle</option>
                      <option value="scooter">Scooter</option>
                    </select>
                    <input
                      value={vehicleNumber}
                      onChange={(e) => setVehicleNumber(e.target.value)}
                      placeholder="Vehicle / ID Number"
                      className="rounded-lg border border-slate-200 bg-white px-3 py-2"
                    />
                  </div>
                )}
                <p className="text-[11px] text-slate-500">
                  Partner accounts require Admin approval before going live on campus.
                </p>
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-swiggy-500 py-3 text-sm font-bold text-white shadow-sm hover:bg-swiggy-600 disabled:opacity-60"
            >
              {busy
                ? 'Please wait...'
                : mode === 'student'
                ? 'Create Student Account'
                : mode === 'partner'
                ? 'Submit Partner Onboarding'
                : 'Sign In'}
            </button>

            {mode === 'login' && (
              <button
                type="button"
                onClick={() => setMode('reset')}
                className="w-full text-center text-xs font-semibold text-swiggy-600 hover:underline"
              >
                Forgot password? Reset via OTP
              </button>
            )}
          </form>
        )}
      </div>
    </div>
  );
}
