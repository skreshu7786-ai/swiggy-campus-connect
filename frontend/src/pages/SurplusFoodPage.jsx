import { useEffect, useState } from 'react';
import { Clock, Leaf, Plus, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';

export default function SurplusFoodPage() {
  const { selectedCollegeId } = useAuth();
  const { addItem } = useCart();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    apiRequest(`/catalog/surplus?college_id=${selectedCollegeId || ''}`)
      .then(setItems)
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, [selectedCollegeId]);

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
      <div className="rounded-3xl bg-gradient-to-r from-emerald-900 to-teal-700 p-6 text-white shadow-lg">
        <div className="inline-flex items-center gap-2 rounded-full bg-white/15 px-3 py-1 text-xs font-bold text-emerald-100">
          <Leaf className="h-3.5 w-3.5" />
          Zero Food Waste Campus Initiative
        </div>
        <h1 className="mt-2 text-2xl font-extrabold md:text-3xl">
          Surplus Food Saver Marketplace (Up to 60% Off)
        </h1>
        <p className="mt-1 max-w-2xl text-xs text-emerald-100">
          Fresh, safety-checked end-of-slot meals listed by campus partners to prevent avoidable
          food waste while offering students unbeatable prices.
        </p>
      </div>

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-44 animate-pulse rounded-2xl bg-slate-200" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-600">
          No active surplus food batches on this campus right now. Check back after lunch (2 PM) or
          dinner (9:30 PM)!
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((item) => {
            const discountPct = Math.round(
              ((item.original_price - item.discounted_price) / item.original_price) * 100
            );
            const minsLeft = Math.max(
              Math.round((new Date(item.expires_at) - Date.now()) / 60000),
              15
            );
            return (
              <div
                key={item.id}
                className="flex flex-col justify-between rounded-2xl border border-emerald-200 bg-white p-5 shadow-sm"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <span className="rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-bold text-emerald-800">
                      {discountPct}% OFF • {item.quantity_available} left
                    </span>
                    <span className="flex items-center gap-1 text-[11px] font-semibold text-amber-700">
                      <Clock className="h-3.5 w-3.5" />
                      {Math.floor(minsLeft / 60)}h {minsLeft % 60}m left
                    </span>
                  </div>

                  <h2 className="mt-3 text-base font-bold text-slate-900">{item.title}</h2>
                  <p className="text-xs font-medium text-slate-500">{item.restaurant_name}</p>

                  <div className="mt-3 flex items-start gap-1.5 rounded-xl bg-emerald-50 p-2.5 text-[11px] text-emerald-800">
                    <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                    <span>{item.safety_notes}</span>
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                  <div>
                    <span className="text-xl font-extrabold text-emerald-700">
                      ₹{item.discounted_price}
                    </span>
                    <span className="ml-1.5 text-xs text-slate-400 line-through">
                      ₹{item.original_price}
                    </span>
                  </div>
                  <button
                    onClick={() => addItem(item, true)}
                    className="flex items-center gap-1 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-700"
                  >
                    <Plus className="h-3.5 w-3.5" /> Grab Deal
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
