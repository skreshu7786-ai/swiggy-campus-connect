import { useEffect, useState } from 'react';
import { ChefHat, Leaf, Plus, Star, Trash2, TrendingUp, Upload } from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '../api/client';

export default function RestaurantDashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [msg, setMsg] = useState('');

  // New Dish Form
  const [dishName, setDishName] = useState('');
  const [dishDesc, setDishDesc] = useState('');
  const [dishCategory, setDishCategory] = useState('Student Specials');
  const [dishPrice, setDishPrice] = useState(79);
  const [dishSlot, setDishSlot] = useState('lunch');
  const [dishVeg, setDishVeg] = useState(true);

  // Surplus Form
  const [surplusTitle, setSurplusTitle] = useState('');
  const [surplusOrig, setSurplusOrig] = useState(130);
  const [surplusDisc, setSurplusDisc] = useState(55);
  const [surplusQty, setSurplusQty] = useState(6);

  // Edit Menu Price inline
  const [editItem, setEditItem] = useState(null);
  const [editPrice, setEditPrice] = useState('');

  // Doc upload
  const [docFile, setDocFile] = useState(null);

  const loadOverview = async () => {
    try {
      const res = await apiRequest('/dashboards/restaurant/overview');
      setData(res);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadOverview();
  }, []);

  const handleToggleItem = async (item) => {
    setError('');
    try {
      await apiRequest(`/dashboards/restaurant/menu/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ is_available: !item.is_available }),
      });
      await loadOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSaveEditPrice = async (itemId) => {
    setError('');
    try {
      await apiRequest(`/dashboards/restaurant/menu/${itemId}`, {
        method: 'PATCH',
        body: JSON.stringify({ price: Number(editPrice) }),
      });
      setEditItem(null);
      setMsg('Menu price updated.');
      await loadOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDeleteItem = async (itemId) => {
    setError('');
    try {
      await apiRequest(`/dashboards/restaurant/menu/${itemId}`, { method: 'DELETE' });
      setMsg('Menu item removed.');
      await loadOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleUploadImage = async (itemId, file) => {
    if (!file) return;
    setError('');
    const form = new FormData();
    form.append('file', file);
    try {
      await apiRequest(`/dashboards/restaurant/menu/${itemId}/image`, {
        method: 'POST',
        body: form,
      });
      setMsg('Food image uploaded!');
      await loadOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleUploadDoc = async (e) => {
    e.preventDefault();
    if (!docFile) return;
    setError('');
    const form = new FormData();
    form.append('file', docFile);
    try {
      await apiRequest('/auth/partner/upload-doc?document_type=fssai_license', {
        method: 'POST',
        body: form,
      });
      setDocFile(null);
      setMsg('Verification document uploaded for Admin review.');
      await loadOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAddMenu = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/dashboards/restaurant/menu', {
        method: 'POST',
        body: JSON.stringify({
          name: dishName,
          description: dishDesc || 'Fresh student-friendly special',
          category: dishCategory,
          meal_slot: dishSlot,
          price: Number(dishPrice),
          original_price: Math.round(Number(dishPrice) * 1.3),
          is_veg: dishVeg,
          is_student_special: true,
        }),
      });
      setDishName('');
      setDishDesc('');
      setMsg('New student dish added to live menu!');
      await loadOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAddSurplus = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/dashboards/restaurant/surplus', {
        method: 'POST',
        body: JSON.stringify({
          title: surplusTitle,
          original_price: Number(surplusOrig),
          discounted_price: Number(surplusDisc),
          quantity_available: Number(surplusQty),
          hours_until_expiry: 3,
        }),
      });
      setSurplusTitle('');
      setMsg('Surplus batch submitted (awaiting Admin food safety approval before student visibility).');
      await loadOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleOrderStatus = async (orderId, nextStatus) => {
    setError('');
    try {
      await apiRequest(`/dashboards/orders/${orderId}/status?status=${nextStatus}`, {
        method: 'PATCH',
      });
      setMsg(`Order #${orderId} moved to ${nextStatus.replaceAll('_', ' ')}`);
      await loadOverview();
    } catch (err) {
      setError(err.message);
    }
  };

  if (error && !data) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-12 text-center">
        <p className="rounded-xl bg-red-50 p-4 text-sm font-semibold text-red-700">{error}</p>
      </div>
    );
  }
  if (!data) {
    return <div className="mx-auto max-w-7xl px-4 py-10 text-sm text-slate-500">Loading Partner Hub...</div>;
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold text-slate-900">
            <ChefHat className="h-6 w-6 text-swiggy-600" />
            {data.restaurant.name} — Partner Hub
          </h1>
          <p className="text-xs text-slate-500">
            Manage menu, incoming orders, surplus listings (safety gated), revenue reports & AI demand forecasts.
          </p>
        </div>

        <span
          className={`rounded-full px-3 py-1 text-xs font-bold uppercase ${
            data.restaurant.approval_status === 'approved'
              ? 'bg-emerald-100 text-emerald-700'
              : 'bg-amber-100 text-amber-800'
          }`}
        >
          Status: {data.restaurant.approval_status}
        </span>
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

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
        {[
          ['Total Orders', data.kpis.total_orders],
          ['Completed', data.kpis.completed_orders],
          ['Cancelled', data.kpis.cancelled_orders],
          ['Revenue', `₹${data.kpis.total_revenue}`],
          ['Avg Order Value', `₹${data.kpis.avg_order_value}`],
          ['Surplus Sales', data.kpis.surplus_sales],
        ].map(([label, val]) => (
          <div key={label} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium text-slate-500">{label}</p>
            <p className="mt-1 text-xl font-extrabold text-slate-900">{val}</p>
          </div>
        ))}
      </div>

      {/* Charts: Revenue Series & AI 7-Day Demand Prediction */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-slate-900">
            <TrendingUp className="h-4 w-4 text-swiggy-600" />
            Daily Sales Analytics (₹)
          </h2>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.sales_series}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area type="monotone" dataKey="revenue" stroke="#fc8019" fill="#ffe7d4" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-bold text-slate-900">
              <TrendingUp className="h-4 w-4 text-indigo-600" />
              AI 7-Day Campus Demand Prediction
            </h2>
            {data.demand_forecast.evaluation_metrics && (
              <span className="rounded bg-indigo-50 px-2 py-0.5 text-[10px] font-bold text-indigo-700">
                Held-out MAE: {data.demand_forecast.evaluation_metrics.mae_orders_per_day} orders/day
              </span>
            )}
          </div>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.demand_forecast.forecast_next_7_days}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="predicted_orders" fill="#4f46e5" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Incoming Orders Queue & Prep Targets */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="mb-3 text-sm font-bold text-slate-900">Incoming Orders Queue</h3>
          <div className="space-y-2.5 text-xs">
            {data.incoming_orders.slice(0, 8).map((o) => (
              <div
                key={o.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 p-3"
              >
                <div>
                  <p className="font-bold text-slate-900">
                    {o.order_code} • ₹{o.total_amount} ({o.order_type})
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Pickup: {o.pickup_point_name} • Status: <strong>{o.status}</strong>
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(o.status === 'pending' || o.status === 'confirmed' || o.status === 'placed') && (
                    <>
                      <button
                        onClick={() => handleOrderStatus(o.id, 'accepted')}
                        className="rounded-lg bg-emerald-600 px-2.5 py-1 font-bold text-white"
                      >
                        Accept
                      </button>
                      <button
                        onClick={() => handleOrderStatus(o.id, 'cancelled')}
                        className="rounded-lg border border-red-200 px-2.5 py-1 font-bold text-red-600"
                      >
                        Reject
                      </button>
                    </>
                  )}
                  {o.status === 'accepted' && (
                    <button
                      onClick={() => handleOrderStatus(o.id, 'preparing')}
                      className="rounded-lg bg-swiggy-500 px-2.5 py-1 font-bold text-white"
                    >
                      Start Preparing
                    </button>
                  )}
                  {o.status === 'preparing' && (
                    <button
                      onClick={() => handleOrderStatus(o.id, 'ready_for_pickup')}
                      className="rounded-lg bg-indigo-600 px-2.5 py-1 font-bold text-white"
                    >
                      Ready for Pickup
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h3 className="mb-3 text-sm font-bold text-slate-900">
              AI Dish Preparation Targets & Popular Items
            </h3>
            <div className="space-y-2 text-xs">
              {data.demand_forecast.popular_meal_predictions.map((p) => (
                <div
                  key={p.menu_item_id}
                  className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2"
                >
                  <div>
                    <p className="font-bold text-slate-900">{p.item_name}</p>
                    <p className="text-[11px] text-slate-500">
                      Slot: {p.meal_slot} • Waste Risk: {p.waste_risk}
                    </p>
                  </div>
                  <span className="rounded-lg bg-indigo-50 px-2.5 py-1 font-bold text-indigo-700">
                    Prep {p.recommended_daily_prep}/day
                  </span>
                </div>
              ))}
            </div>
          </div>

          <form onSubmit={handleUploadDoc} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm text-xs">
            <h3 className="mb-2 flex items-center gap-1.5 text-sm font-bold text-slate-900">
              <Upload className="h-4 w-4 text-swiggy-600" />
              Verification Documents (FSSAI / GST / ID)
            </h3>
            <div className="flex items-center gap-2">
              <input
                type="file"
                accept=".pdf,.jpg,.jpeg,.png"
                onChange={(e) => setDocFile(e.target.files?.[0] || null)}
                className="flex-1 text-[11px]"
              />
              <button
                type="submit"
                disabled={!docFile}
                className="rounded-lg bg-campus-900 px-3 py-1.5 font-bold text-white disabled:opacity-40"
              >
                Upload Doc
              </button>
            </div>
          </form>
        </div>
      </div>

      {/* Menu Management + Surplus Listing Forms */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-bold text-slate-900">Menu & Student Offer Management</h3>
          <form onSubmit={handleAddMenu} className="grid grid-cols-2 gap-2 rounded-xl bg-slate-50 p-3 text-xs">
            <input
              required
              value={dishName}
              onChange={(e) => setDishName(e.target.value)}
              placeholder="Dish name (e.g. ₹79 Poha Combo)"
              className="col-span-2 rounded-lg border border-slate-200 bg-white px-3 py-2"
            />
            <input
              value={dishDesc}
              onChange={(e) => setDishDesc(e.target.value)}
              placeholder="Description"
              className="col-span-2 rounded-lg border border-slate-200 bg-white px-3 py-2"
            />
            <input
              type="number"
              value={dishPrice}
              onChange={(e) => setDishPrice(e.target.value)}
              placeholder="Price (₹)"
              className="rounded-lg border border-slate-200 bg-white px-3 py-2"
            />
            <select
              value={dishSlot}
              onChange={(e) => setDishSlot(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2 py-2"
            >
              <option value="breakfast">Breakfast</option>
              <option value="lunch">Lunch</option>
              <option value="snacks">Snacks</option>
              <option value="dinner">Dinner</option>
              <option value="late_night">Late Night</option>
            </select>
            <input
              value={dishCategory}
              onChange={(e) => setDishCategory(e.target.value)}
              placeholder="Category"
              className="rounded-lg border border-slate-200 bg-white px-3 py-2"
            />
            <label className="flex items-center gap-2 text-xs font-medium">
              <input
                type="checkbox"
                checked={dishVeg}
                onChange={(e) => setDishVeg(e.target.checked)}
              />
              Vegetarian
            </label>
            <button
              type="submit"
              className="col-span-2 flex items-center justify-center gap-1 rounded-lg bg-swiggy-500 py-2 font-bold text-white"
            >
              <Plus className="h-3.5 w-3.5" /> Add Student Dish
            </button>
          </form>

          <div className="space-y-2 text-xs">
            {data.menu.map((m) => (
              <div
                key={m.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 px-3 py-2"
              >
                <div>
                  <p className="font-bold text-slate-800">{m.name}</p>
                  <p className="text-[11px] text-slate-500">
                    ₹{m.price} • {m.meal_slot} • {m.order_count} orders
                  </p>
                </div>
                <div className="flex items-center gap-1.5">
                  {editItem === m.id ? (
                    <>
                      <input
                        type="number"
                        value={editPrice}
                        onChange={(e) => setEditPrice(e.target.value)}
                        className="w-16 rounded border border-slate-300 px-1.5 py-0.5"
                      />
                      <button
                        onClick={() => handleSaveEditPrice(m.id)}
                        className="rounded bg-emerald-600 px-2 py-1 font-bold text-white"
                      >
                        Save
                      </button>
                    </>
                  ) : (
                    <button
                      onClick={() => {
                        setEditItem(m.id);
                        setEditPrice(String(m.price));
                      }}
                      className="rounded bg-slate-100 px-2 py-1 font-semibold text-slate-700"
                    >
                      Edit ₹
                    </button>
                  )}
                  <label className="cursor-pointer rounded bg-slate-100 px-2 py-1 font-semibold text-slate-700">
                    Img
                    <input
                      type="file"
                      accept=".jpg,.jpeg,.png,.webp"
                      className="hidden"
                      onChange={(e) => handleUploadImage(m.id, e.target.files?.[0])}
                    />
                  </label>
                  <button
                    onClick={() => handleToggleItem(m)}
                    className={`rounded-lg px-2.5 py-1 font-bold ${
                      m.is_available
                        ? 'bg-emerald-100 text-emerald-700'
                        : 'bg-slate-200 text-slate-600'
                    }`}
                  >
                    {m.is_available ? 'In Stock' : 'Paused'}
                  </button>
                  <button
                    onClick={() => handleDeleteItem(m.id)}
                    className="text-slate-400 hover:text-red-600"
                    title="Delete item"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="flex items-center gap-2 text-sm font-bold text-slate-900">
            <Leaf className="h-4 w-4 text-emerald-600" />
            Surplus Food Waste Reduction Listings
          </h3>
          <form onSubmit={handleAddSurplus} className="grid grid-cols-3 gap-2 rounded-xl bg-emerald-50 p-3 text-xs">
            <input
              required
              value={surplusTitle}
              onChange={(e) => setSurplusTitle(e.target.value)}
              placeholder="Surplus batch title"
              className="col-span-3 rounded-lg border border-emerald-200 bg-white px-3 py-2"
            />
            <input
              type="number"
              value={surplusOrig}
              onChange={(e) => setSurplusOrig(e.target.value)}
              placeholder="Orig ₹"
              className="rounded-lg border border-emerald-200 bg-white px-2.5 py-2"
            />
            <input
              type="number"
              value={surplusDisc}
              onChange={(e) => setSurplusDisc(e.target.value)}
              placeholder="Disc ₹"
              className="rounded-lg border border-emerald-200 bg-white px-2.5 py-2"
            />
            <input
              type="number"
              value={surplusQty}
              onChange={(e) => setSurplusQty(e.target.value)}
              placeholder="Qty"
              className="rounded-lg border border-emerald-200 bg-white px-2.5 py-2"
            />
            <button
              type="submit"
              className="col-span-3 rounded-lg bg-emerald-600 py-2 font-bold text-white"
            >
              Submit Surplus Batch (Pending Safety Check)
            </button>
          </form>

          <div className="space-y-2 text-xs">
            {data.surplus.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2"
              >
                <div>
                  <p className="font-bold text-slate-900">{s.title}</p>
                  <p className="text-[11px] text-slate-500">
                    ₹{s.discounted_price} (was ₹{s.original_price}) • {s.quantity_available} left
                  </p>
                </div>
                <span
                  className={`rounded px-2 py-0.5 text-[10px] font-bold uppercase ${
                    s.safety_status === 'approved'
                      ? 'bg-emerald-100 text-emerald-700'
                      : s.safety_status === 'rejected'
                      ? 'bg-red-100 text-red-700'
                      : 'bg-amber-100 text-amber-800'
                  }`}
                >
                  {s.safety_status.replace('_', ' ')}
                </span>
              </div>
            ))}
          </div>

          {data.reviews?.length > 0 && (
            <div className="border-t border-slate-100 pt-3">
              <h4 className="mb-2 flex items-center gap-1 text-xs font-bold text-slate-900">
                <Star className="h-3.5 w-3.5 text-amber-500" /> Recent Customer Reviews
              </h4>
              <div className="space-y-2 text-xs">
                {data.reviews.slice(0, 4).map((r) => (
                  <div key={r.id} className="rounded-lg bg-slate-50 p-2.5">
                    <span className="font-bold">{r.user_name}</span> ({r.rating}★): {r.comment}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
