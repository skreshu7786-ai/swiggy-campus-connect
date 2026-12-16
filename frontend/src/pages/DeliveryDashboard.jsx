import { useEffect, useState } from 'react';
import { CheckCircle2, MapPin, Navigation, Power, QrCode, Truck, XCircle } from 'lucide-react';
import { apiRequest } from '../api/client';

export default function DeliveryDashboard() {
  const [data, setData] = useState(null);
  const [qrInput, setQrInput] = useState('');
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const loadData = async () => {
    try {
      const res = await apiRequest('/dashboards/delivery/overview');
      setData(res);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const toggleAvailability = async () => {
    setError('');
    try {
      await apiRequest(`/dashboards/delivery/availability?is_available=${!data.is_available}`, {
        method: 'POST',
      });
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const acceptAssignment = async (orderId) => {
    setError('');
    try {
      await apiRequest(`/dashboards/delivery/assignments/${orderId}/accept`, { method: 'POST' });
      setMsg(`Accepted delivery assignment #${orderId}`);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const rejectAssignment = async (orderId) => {
    setError('');
    try {
      await apiRequest(`/dashboards/delivery/assignments/${orderId}/reject`, { method: 'POST' });
      setMsg(`Released delivery #${orderId} back to campus pool.`);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const updateStatus = async (orderId, status) => {
    setError('');
    try {
      await apiRequest(`/dashboards/orders/${orderId}/status?status=${status}`, {
        method: 'PATCH',
      });
      setMsg(`Updated order #${orderId} to '${status.replaceAll('_', ' ')}'`);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  const verifyQr = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const res = await apiRequest('/orders/verify-qr', {
        method: 'POST',
        body: JSON.stringify({ qr_token: qrInput }),
      });
      setMsg(res.message);
      setQrInput('');
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  };

  if (!data) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-10 text-sm text-slate-500">
        {error || 'Loading Delivery Partner Hub...'}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold text-slate-900">
            <Truck className="h-6 w-6 text-swiggy-600" />
            Delivery Partner Campus Console
          </h1>
          <p className="text-xs text-slate-500">
            Rider: {data.rider_name} ({data.vehicle_type}) • Status:{' '}
            <strong className="uppercase">{data.approval_status}</strong>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={toggleAvailability}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-bold ${
              data.is_available
                ? 'bg-emerald-100 text-emerald-700'
                : 'bg-slate-200 text-slate-700'
            }`}
          >
            <Power className="h-3.5 w-3.5" />
            {data.is_available ? 'Online & Available' : 'Offline'}
          </button>

          <form onSubmit={verifyQr} className="flex items-center gap-2">
            <input
              required
              value={qrInput}
              onChange={(e) => setQrInput(e.target.value)}
              placeholder="Scan / enter QR token (e.g. QR-GANGA-LIVE01)"
              className="w-60 rounded-xl border border-slate-200 bg-white px-3 py-2 font-mono text-xs outline-none focus:border-swiggy-500"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white"
            >
              <QrCode className="h-3.5 w-3.5" /> Verify QR
            </button>
          </form>
        </div>
      </div>

      {msg && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
          {msg}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-700">
          {error}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-4">
        {[
          ['Active Campus Drops', data.kpis.active_deliveries],
          ['Available Pool', data.kpis.available_pool],
          ['Completed Drops', data.kpis.completed_deliveries],
          ['Total Earnings', `₹${data.kpis.estimated_earnings_inr}`],
        ].map(([label, val]) => (
          <div key={label} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="mt-1 text-xl font-extrabold text-slate-900">{val}</p>
          </div>
        ))}
      </div>

      {data.available_assignments?.length > 0 && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50/40 p-5 shadow-sm">
          <h2 className="mb-3 text-base font-bold text-slate-900">Available Unassigned Campus Orders</h2>
          <div className="space-y-2.5">
            {data.available_assignments.map((o) => (
              <div key={o.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-white p-4 text-xs">
                <div>
                  <p className="font-bold text-slate-900">{o.order_code} • {o.restaurant_name} → {o.pickup_point_name}</p>
                  <p className="text-slate-500">Earning: ₹{o.delivery_details?.rider_earning || 28}</p>
                </div>
                <button
                  onClick={() => acceptAssignment(o.id)}
                  className="rounded-xl bg-swiggy-500 px-4 py-2 font-bold text-white"
                >
                  Accept Delivery
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="mb-3 text-base font-bold text-slate-900">My Assigned Campus Deliveries</h2>
        {data.active_orders.length === 0 ? (
          <p className="text-xs text-slate-500">No active deliveries assigned to you right now.</p>
        ) : (
          <div className="space-y-3">
            {data.active_orders.map((o) => {
              const dd = o.delivery_details || {};
              const mapsUrl = `https://www.google.com/maps/dir/?api=1&origin=${dd.pickup_lat},${dd.pickup_lng}&destination=${dd.drop_lat},${dd.drop_lng}`;
              return (
                <div
                  key={o.id}
                  className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 p-4 text-xs"
                >
                  <div>
                    <p className="text-sm font-bold text-slate-900">
                      {o.order_code} • {o.restaurant_name} ({o.status.replaceAll('_', ' ')})
                    </p>
                    <p className="mt-1 flex items-center gap-1 text-slate-600">
                      <MapPin className="h-3.5 w-3.5 text-swiggy-600" />
                      Pickup: <strong>{dd.pickup_address || o.restaurant_name}</strong> → Drop:{' '}
                      <strong>{o.pickup_point_name}</strong>
                    </p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[11px]">
                      <span className="font-mono text-slate-500">QR Verified: {o.qr_verified ? 'YES' : 'Pending'}</span>
                      <a
                        href={mapsUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 font-bold text-indigo-600 hover:underline"
                      >
                        <Navigation className="h-3 w-3" /> Open Route Map
                      </a>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    {!['picked_up', 'out_for_delivery', 'delivered'].includes(o.status) && (
                      <>
                        <button
                          onClick={() => updateStatus(o.id, 'picked_up')}
                          className="rounded-xl bg-swiggy-500 px-3 py-2 font-bold text-white"
                        >
                          Mark Picked Up
                        </button>
                        <button
                          onClick={() => rejectAssignment(o.id)}
                          className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-2 font-bold text-slate-600"
                        >
                          <XCircle className="h-3.5 w-3.5" /> Reject
                        </button>
                      </>
                    )}
                    {o.status === 'picked_up' && (
                      <button
                        onClick={() => updateStatus(o.id, 'out_for_delivery')}
                        className="rounded-xl bg-indigo-600 px-3 py-2 font-bold text-white"
                      >
                        Out for Delivery
                      </button>
                    )}
                    {o.status === 'out_for_delivery' && (
                      <button
                        onClick={() => updateStatus(o.id, 'at_pickup_point')}
                        className="rounded-xl bg-indigo-600 px-3 py-2 font-bold text-white"
                      >
                        Arrived at Pickup Zone
                      </button>
                    )}
                    {o.qr_verified && o.status !== 'delivered' && (
                      <button
                        onClick={() => updateStatus(o.id, 'delivered')}
                        className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 px-3 py-2 font-bold text-white"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Complete Delivery
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {data.recent_history?.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-3 text-sm font-bold text-slate-900">Completed Campus Deliveries</h2>
          <div className="grid gap-2 sm:grid-cols-2 text-xs">
            {data.recent_history.map((o) => (
              <div key={o.id} className="flex justify-between rounded-xl bg-slate-50 px-3 py-2">
                <span className="font-bold text-slate-800">{o.order_code} • {o.pickup_point_name}</span>
                <span className="font-semibold text-emerald-700">Delivered</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
