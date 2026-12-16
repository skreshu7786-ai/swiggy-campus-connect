import { useEffect, useState } from 'react';
import { CheckCircle, LayoutDashboard, Plus, ShieldAlert, ShieldCheck, Sliders } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '../api/client';

export default function AdminDashboard() {
  const [data, setData] = useState(null);
  const [tab, setTab] = useState('overview');
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');

  const [couponCode, setCouponCode] = useState('');
  const [couponTitle, setCouponTitle] = useState('');
  const [couponValue, setCouponValue] = useState(20);

  const [collegeName, setCollegeName] = useState('');
  const [collegeShort, setCollegeShort] = useState('');
  const [collegeCity, setCollegeCity] = useState('');
  const [collegeDomain, setCollegeDomain] = useState('');

  const [settingKey, setSettingKey] = useState('gst_rate_percent');
  const [settingVal, setSettingVal] = useState('5');

  const loadData = async () => {
    try {
      const res = await apiRequest('/dashboards/admin/overview');
      setData(res);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const verifyStudent = async (id, approve) => {
    await apiRequest(`/dashboards/admin/students/${id}/verify?approve=${approve}`, { method: 'POST' });
    setMsg(`Updated student #${id} verification.`);
    await loadData();
  };

  const toggleUserActive = async (id, nextActive) => {
    await apiRequest(`/dashboards/admin/users/${id}/status?is_active=${nextActive}`, { method: 'POST' });
    setMsg(`Updated user #${id} active=${nextActive}.`);
    await loadData();
  };

  const approveRestaurant = async (id, approvalStatus) => {
    await apiRequest(`/dashboards/admin/restaurants/${id}/approval`, {
      method: 'POST',
      body: JSON.stringify({ approval_status: approvalStatus }),
    });
    setMsg(`Restaurant #${id} marked ${approvalStatus}.`);
    await loadData();
  };

  const approveDelivery = async (userId, approvalStatus) => {
    await apiRequest(`/dashboards/admin/delivery-partners/${userId}/approval`, {
      method: 'POST',
      body: JSON.stringify({ approval_status: approvalStatus }),
    });
    setMsg(`Delivery partner #${userId} marked ${approvalStatus}.`);
    await loadData();
  };

  const reviewSurplusSafety = async (id, safetyStatus) => {
    await apiRequest(`/dashboards/admin/surplus/${id}/safety`, {
      method: 'POST',
      body: JSON.stringify({
        safety_status: safetyStatus,
        safety_notes:
          safetyStatus === 'approved'
            ? 'Temp & freshness verified by Campus Food Safety Ops'
            : 'Failed campus surplus hygiene/expiry check',
      }),
    });
    setMsg(`Surplus batch #${id} marked ${safetyStatus}.`);
    await loadData();
  };

  const createCoupon = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/dashboards/admin/coupons', {
        method: 'POST',
        body: JSON.stringify({
          code: couponCode,
          title: couponTitle,
          description: 'Admin promotional campus coupon',
          discount_type: 'percent',
          discount_value: Number(couponValue),
          min_order_amount: 99,
          max_discount: 60,
          promo_tag: 'CAMPUS PROMO',
        }),
      });
      setCouponCode('');
      setCouponTitle('');
      setMsg('New student coupon activated!');
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const createCollege = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/dashboards/admin/colleges', {
        method: 'POST',
        body: JSON.stringify({
          name: collegeName,
          short_name: collegeShort,
          city: collegeCity,
          email_domain: collegeDomain,
          address: `${collegeCity} Campus`,
        }),
      });
      setCollegeName('');
      setCollegeShort('');
      setCollegeCity('');
      setCollegeDomain('');
      setMsg('New college campus onboarded!');
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const resolveComplaint = async (id) => {
    await apiRequest(`/dashboards/admin/complaints/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({
        status: 'resolved',
        resolution_notes: 'Resolved with campus logistics credit issued.',
      }),
    });
    await loadData();
  };

  const moderateReport = async (id, action) => {
    await apiRequest(`/dashboards/admin/reports/${id}/moderate?action=${action}`, { method: 'POST' });
    setMsg(`Report #${id} moderated (${action}).`);
    await loadData();
  };

  const saveSetting = async (e) => {
    e.preventDefault();
    await apiRequest('/dashboards/admin/settings', {
      method: 'PUT',
      body: JSON.stringify({ key: settingKey, value: settingVal }),
    });
    setMsg(`Updated setting ${settingKey}=${settingVal}`);
    await loadData();
  };

  if (!data) {
    return (
      <div className="mx-auto max-w-6xl px-4 py-10 text-sm text-slate-500">
        {error || 'Loading Admin Operations Console...'}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold text-slate-900">
            <LayoutDashboard className="h-6 w-6 text-swiggy-600" />
            Swiggy Campus Connect — Admin Operations
          </h1>
          <p className="text-xs text-slate-500">
            Approve partners & surplus food safety, monitor payments/orders, moderate content, and inspect audit logs.
          </p>
        </div>

        <div className="flex flex-wrap gap-1 rounded-xl bg-slate-200/70 p-1 text-xs font-bold">
          {[
            ['overview', 'Analytics'],
            ['approvals', 'Partners & Safety'],
            ['operations', 'Orders & Payments'],
            ['governance', 'Audit & Settings'],
          ].map(([k, lbl]) => (
            <button
              key={k}
              onClick={() => setTab(k)}
              className={`rounded-lg px-3 py-1.5 ${tab === k ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'}`}
            >
              {lbl}
            </button>
          ))}
        </div>
      </div>

      {msg && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-semibold text-emerald-800">
          {msg}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs font-semibold text-red-700">
          {error}
        </div>
      )}

      {/* Platform KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {[
          ['Verified / Total Students', `${data.kpis.verified_students} / ${data.kpis.total_students}`],
          ['Active Restaurants / Riders', `${data.kpis.active_restaurants} / ${data.kpis.approved_delivery_partners}`],
          ['Platform GMV', `₹${data.kpis.total_gmv_inr}`],
          ['Group Adoption', `${data.kpis.group_order_adoption_pct}%`],
          ['Open Tickets', data.kpis.open_complaints],
        ].map(([label, val]) => (
          <div key={label} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="mt-1 text-xl font-extrabold text-slate-900">{val}</p>
          </div>
        ))}
      </div>

      {tab === 'overview' && (
        <>
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="mb-3 text-sm font-bold text-slate-900">Campus-Wise Revenue (₹)</h2>
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.campus_performance}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="college" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="revenue" fill="#fc8019" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="mb-3 text-sm font-bold text-slate-900">
                AI Peak Ordering Periods (Predicted Tomorrow)
              </h2>
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.demand_forecast.peak_periods}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="period" tick={{ fontSize: 9 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="predicted_tomorrow" fill="#0f766e" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="mb-3 text-sm font-bold text-slate-900">Student Verification & Access</h3>
              <div className="space-y-2 text-xs">
                {data.students.map((s) => (
                  <div key={s.id} className="flex items-center justify-between rounded-xl border border-slate-200 p-2.5">
                    <div>
                      <p className="font-bold text-slate-900">{s.name}</p>
                      <p className="text-[11px] text-slate-500">{s.college_email || s.email}</p>
                    </div>
                    <div className="flex gap-1">
                      {!s.is_verified && (
                        <button onClick={() => verifyStudent(s.id, true)} className="rounded bg-swiggy-500 px-2 py-1 font-bold text-white">
                          Verify
                        </button>
                      )}
                      <button
                        onClick={() => toggleUserActive(s.id, !s.is_active)}
                        className={`rounded px-2 py-1 font-bold ${
                          s.is_active ? 'bg-slate-100 text-slate-700' : 'bg-red-100 text-red-700'
                        }`}
                      >
                        {s.is_active ? 'Suspend' : 'Activate'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="mb-3 text-sm font-bold text-slate-900">Coupons & Colleges</h3>
              <form onSubmit={createCoupon} className="mb-3 space-y-2 rounded-xl bg-slate-50 p-3 text-xs">
                <input required value={couponCode} onChange={(e) => setCouponCode(e.target.value.toUpperCase())} placeholder="Coupon Code" className="w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 uppercase" />
                <div className="flex gap-2">
                  <input required value={couponTitle} onChange={(e) => setCouponTitle(e.target.value)} placeholder="Offer title" className="flex-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5" />
                  <input type="number" value={couponValue} onChange={(e) => setCouponValue(e.target.value)} className="w-16 rounded-lg border border-slate-200 bg-white px-2 py-1.5" />
                </div>
                <button type="submit" className="flex w-full items-center justify-center gap-1 rounded-lg bg-campus-900 py-1.5 font-bold text-white">
                  <Plus className="h-3.5 w-3.5" /> Launch Coupon
                </button>
              </form>
              <form onSubmit={createCollege} className="space-y-2 rounded-xl bg-slate-50 p-3 text-xs">
                <p className="font-bold text-slate-700">Onboard College</p>
                <input required value={collegeName} onChange={(e) => setCollegeName(e.target.value)} placeholder="College Name" className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5" />
                <div className="grid grid-cols-3 gap-1.5">
                  <input required value={collegeShort} onChange={(e) => setCollegeShort(e.target.value)} placeholder="Short" className="rounded-lg border border-slate-200 bg-white px-2 py-1.5" />
                  <input required value={collegeCity} onChange={(e) => setCollegeCity(e.target.value)} placeholder="City" className="rounded-lg border border-slate-200 bg-white px-2 py-1.5" />
                  <input required value={collegeDomain} onChange={(e) => setCollegeDomain(e.target.value)} placeholder="Domain" className="rounded-lg border border-slate-200 bg-white px-2 py-1.5" />
                </div>
                <button type="submit" className="w-full rounded-lg bg-swiggy-500 py-1.5 font-bold text-white">Add College</button>
              </form>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-slate-900">
                <ShieldAlert className="h-4 w-4 text-amber-600" /> Complaints & Moderation
              </h3>
              <div className="space-y-2 text-xs">
                {data.complaints.map((comp) => (
                  <div key={comp.id} className="rounded-xl border border-slate-200 p-3">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">{comp.subject}</span>
                      <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase">{comp.status}</span>
                    </div>
                    <p className="mt-1 text-[11px] text-slate-500">{comp.description}</p>
                    {comp.status !== 'resolved' && (
                      <button onClick={() => resolveComplaint(comp.id)} className="mt-2 inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 text-[11px] font-bold text-white">
                        <CheckCircle className="h-3 w-3" /> Resolve
                      </button>
                    )}
                  </div>
                ))}
                {data.content_reports.map((rep) => (
                  <div key={rep.id} className="rounded-xl border border-amber-200 bg-amber-50 p-3">
                    <p className="font-bold">Report #{rep.id}: {rep.reason}</p>
                    {rep.status === 'open' && (
                      <div className="mt-2 flex gap-2">
                        <button onClick={() => moderateReport(rep.id, 'hide')} className="rounded bg-red-600 px-2 py-1 font-bold text-white">Hide Content</button>
                        <button onClick={() => moderateReport(rep.id, 'dismiss')} className="rounded bg-slate-200 px-2 py-1 font-bold">Dismiss</button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </>
      )}

      {tab === 'approvals' && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Restaurant Approvals</h3>
            <div className="space-y-2">
              {data.restaurants.map((r) => (
                <div key={r.id} className="rounded-xl border border-slate-200 p-3">
                  <div className="flex justify-between">
                    <span className="font-bold text-slate-900">{r.name}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase">{r.approval_status}</span>
                  </div>
                  <p className="text-[11px] text-slate-500">{r.cuisine} • FSSAI: {r.fssai_license || 'N/A'}</p>
                  <div className="mt-2 flex gap-1.5">
                    <button onClick={() => approveRestaurant(r.id, 'approved')} className="rounded bg-emerald-600 px-2 py-1 font-bold text-white">Approve</button>
                    <button onClick={() => approveRestaurant(r.id, 'rejected')} className="rounded bg-red-100 px-2 py-1 font-bold text-red-700">Reject</button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Delivery Partner Approvals</h3>
            <div className="space-y-2">
              {data.delivery_partners.map((d) => (
                <div key={d.user_id} className="rounded-xl border border-slate-200 p-3">
                  <div className="flex justify-between">
                    <span className="font-bold text-slate-900">{d.name}</span>
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase">{d.approval_status}</span>
                  </div>
                  <p className="text-[11px] text-slate-500">{d.vehicle_type} • {d.total_deliveries} drops</p>
                  <div className="mt-2 flex gap-1.5">
                    <button onClick={() => approveDelivery(d.user_id, 'approved')} className="rounded bg-emerald-600 px-2 py-1 font-bold text-white">Approve</button>
                    <button onClick={() => approveDelivery(d.user_id, 'suspended')} className="rounded bg-red-100 px-2 py-1 font-bold text-red-700">Suspend</button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs">
            <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <ShieldCheck className="h-4 w-4 text-emerald-600" /> Surplus Food Safety Inspection
            </h3>
            <div className="space-y-2">
              {data.surplus_items.map((s) => (
                <div key={s.id} className="rounded-xl border border-slate-200 p-3">
                  <div className="flex justify-between">
                    <span className="font-bold text-slate-900">{s.title}</span>
                    <span className="rounded bg-amber-100 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-800">{s.safety_status}</span>
                  </div>
                  <p className="text-[11px] text-slate-500">{s.restaurant_name} • ₹{s.discounted_price} • Qty {s.quantity_available}</p>
                  <div className="mt-2 flex gap-1.5">
                    <button onClick={() => reviewSurplusSafety(s.id, 'approved')} className="rounded bg-emerald-600 px-2 py-1 font-bold text-white">Approve Safe</button>
                    <button onClick={() => reviewSurplusSafety(s.id, 'rejected')} className="rounded bg-red-100 px-2 py-1 font-bold text-red-700">Reject</button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'operations' && (
        <div className="grid gap-6 lg:grid-cols-2 text-xs">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Recent Platform Orders</h3>
            <div className="space-y-2">
              {data.recent_orders.map((o) => (
                <div key={o.id} className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2">
                  <div>
                    <span className="font-bold text-slate-900">{o.order_code}</span> ({o.order_type}) • {o.restaurant_name}
                  </div>
                  <div className="text-right">
                    <span className="font-bold">₹{o.total_amount}</span>
                    <span className="ml-2 rounded bg-white px-2 py-0.5 text-[10px] font-bold uppercase">{o.status}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Payment Transactions & Settlements</h3>
            <div className="space-y-2">
              {data.recent_payments.map((p) => (
                <div key={p.id} className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2">
                  <div>
                    <span className="font-mono font-bold">{p.gateway_order_id}</span>
                    <span className="ml-2 text-slate-500">{p.is_sandbox ? 'Sandbox' : 'Live'}</span>
                  </div>
                  <div>
                    <span className="font-bold">₹{p.amount}</span>
                    <span className="ml-2 rounded bg-emerald-100 px-2 py-0.5 text-[10px] font-bold uppercase text-emerald-700">{p.status}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === 'governance' && (
        <div className="grid gap-6 lg:grid-cols-2 text-xs">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 text-sm font-bold text-slate-900">Security & Audit Logs</h3>
            <div className="max-h-96 space-y-2 overflow-y-auto">
              {data.audit_logs.map((a) => (
                <div key={a.id} className="rounded-xl border border-slate-100 bg-slate-50 p-2.5">
                  <div className="flex justify-between">
                    <span className="font-bold text-slate-900">{a.action}</span>
                    <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                      a.severity === 'critical' ? 'bg-red-100 text-red-700' :
                      a.severity === 'warning' ? 'bg-amber-100 text-amber-800' : 'bg-slate-200 text-slate-700'
                    }`}>{a.severity}</span>
                  </div>
                  <p className="mt-0.5 text-slate-600">{a.details}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Sliders className="h-4 w-4 text-swiggy-600" /> System Settings
            </h3>
            <form onSubmit={saveSetting} className="mb-4 flex gap-2">
              <select value={settingKey} onChange={(e) => setSettingKey(e.target.value)} className="rounded-lg border border-slate-200 px-2.5 py-2">
                <option value="gst_rate_percent">gst_rate_percent</option>
                <option value="group_max_discount_percent">group_max_discount_percent</option>
                <option value="platform_fee_percent">platform_fee_percent</option>
              </select>
              <input value={settingVal} onChange={(e) => setSettingVal(e.target.value)} className="w-24 rounded-lg border border-slate-200 px-2.5 py-2" />
              <button type="submit" className="rounded-lg bg-campus-900 px-3 py-2 font-bold text-white">Save</button>
            </form>
            <div className="space-y-2">
              {data.system_settings.map((s) => (
                <div key={s.id} className="flex justify-between rounded-xl bg-slate-50 px-3 py-2">
                  <span className="font-mono font-bold text-slate-800">{s.key}</span>
                  <span className="font-bold text-swiggy-700">{s.value}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
