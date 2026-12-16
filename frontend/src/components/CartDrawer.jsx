import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { MapPin, Minus, Plus, ShoppingBag, Tag, Trash2, X } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';
import SandboxPaymentModal from './SandboxPaymentModal';

export default function CartDrawer() {
  const { items, subtotal, drawerOpen, setDrawerOpen, updateQty, clearCart } = useCart();
  const { user, colleges, selectedCollegeId, refreshMe } = useAuth();
  const [pickupPointId, setPickupPointId] = useState('');
  const [couponCode, setCouponCode] = useState('CAMPUS25');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [createdOrder, setCreatedOrder] = useState(null);
  const navigate = useNavigate();

  const currentCollege = colleges.find((c) => c.id === selectedCollegeId);
  const pickupPoints = currentCollege?.pickup_points || [];

  useEffect(() => {
    if (pickupPoints.length > 0) {
      const valid = pickupPoints.some((p) => String(p.id) === String(pickupPointId));
      if (!valid) setPickupPointId(String(pickupPoints[0].id));
    }
  }, [selectedCollegeId, colleges]);

  if (!drawerOpen && !createdOrder) return null;

  const handleCheckout = async () => {
    setError('');
    if (!user) {
      setDrawerOpen(false);
      navigate('/login');
      return;
    }
    if (items.length === 0) return;

    setSubmitting(true);
    try {
      const payload = {
        restaurant_id: items[0].restaurant_id,
        pickup_point_id: Number(pickupPointId || pickupPoints[0]?.id),
        items: items.map((i) =>
          i.isSurplus
            ? { surplus_item_id: i.id, quantity: i.quantity }
            : { menu_item_id: i.id, quantity: i.quantity }
        ),
        coupon_code: couponCode.trim() || null,
        notes: notes.trim() || null,
        order_type: items.some((i) => i.isSurplus) ? 'surplus' : 'individual',
        idempotency_key: `ord_${user.id}_${Date.now()}`,
      };
      const order = await apiRequest('/orders', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      clearCart();
      setDrawerOpen(false);
      setCreatedOrder(order);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-sm">
          <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
              <div className="flex items-center gap-2">
                <ShoppingBag className="h-5 w-5 text-swiggy-600" />
                <h2 className="text-base font-bold text-slate-900">Your Campus Cart</h2>
              </div>
              <button
                onClick={() => setDrawerOpen(false)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-5">
              {items.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-slate-200 p-8 text-center">
                  <p className="text-sm font-semibold text-slate-700">Your cart is empty</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Add affordable meals under ₹49, ₹79, ₹99, or ₹149 to get started!
                  </p>
                </div>
              ) : (
                <>
                  <div className="rounded-xl bg-swiggy-50 px-3.5 py-2.5 text-xs font-semibold text-swiggy-700">
                    Ordering from: {items[0].restaurant_name}
                  </div>

                  <div className="space-y-2.5">
                    {items.map((item) => (
                      <div
                        key={item.key}
                        className="flex items-center justify-between rounded-xl border border-slate-200 p-3"
                      >
                        <div>
                          <p className="text-sm font-semibold text-slate-800">{item.name}</p>
                          <p className="text-xs text-slate-500">₹{item.price} each</p>
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            onClick={() => updateQty(item.key, -1)}
                            className="rounded-lg border border-slate-200 p-1 hover:bg-slate-100"
                          >
                            <Minus className="h-3.5 w-3.5" />
                          </button>
                          <span className="w-5 text-center text-xs font-bold">{item.quantity}</span>
                          <button
                            onClick={() => updateQty(item.key, 1)}
                            className="rounded-lg border border-slate-200 p-1 hover:bg-slate-100"
                          >
                            <Plus className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>

                  <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <div>
                      <label className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                        <MapPin className="h-3.5 w-3.5 text-swiggy-600" />
                        Campus Pickup Point / Hostel
                      </label>
                      <select
                        value={pickupPointId}
                        onChange={(e) => setPickupPointId(e.target.value)}
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium outline-none focus:border-swiggy-500"
                      >
                        {pickupPoints.map((pp) => (
                          <option key={pp.id} value={pp.id}>
                            {pp.name} ({pp.zone_type}) — {pp.landmark}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                        <Tag className="h-3.5 w-3.5 text-swiggy-600" />
                        Student Coupon Code
                      </label>
                      <input
                        value={couponCode}
                        onChange={(e) => setCouponCode(e.target.value)}
                        placeholder="e.g. CAMPUS25 or EXAMNIGHT"
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs uppercase outline-none focus:border-swiggy-500"
                      />
                    </div>

                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        Delivery Note (Optional)
                      </label>
                      <input
                        value={notes}
                        onChange={(e) => setNotes(e.target.value)}
                        placeholder="e.g. Call at Hostel Main Gate"
                        className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs outline-none focus:border-swiggy-500"
                      />
                    </div>
                  </div>
                </>
              )}

              {error && (
                <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs font-medium text-red-700">
                  {error}
                </div>
              )}
            </div>

            {items.length > 0 && (
              <div className="border-t border-slate-200 bg-white p-5">
                <div className="mb-3 flex items-center justify-between text-sm">
                  <span className="font-medium text-slate-600">Item Subtotal (+5% GST & Delivery at checkout)</span>
                  <span className="font-bold text-slate-900">₹{subtotal.toFixed(2)}</span>
                </div>
                <div className="flex gap-2">
                  <button
                    onClick={clearCart}
                    className="flex items-center justify-center rounded-xl border border-slate-200 px-3 py-2.5 text-slate-600 hover:bg-slate-100"
                    title="Clear cart"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                  <button
                    disabled={submitting}
                    onClick={handleCheckout}
                    className="flex-1 rounded-xl bg-swiggy-500 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-swiggy-600 disabled:opacity-50"
                  >
                    {submitting ? 'Creating Order...' : 'Proceed to Sandbox Pay'}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      <SandboxPaymentModal
        open={Boolean(createdOrder)}
        orderId={createdOrder?.id}
        amount={createdOrder?.total_amount}
        title={`Pay for ${createdOrder?.order_code || 'Order'}`}
        onClose={() => {
          setCreatedOrder(null);
          navigate('/orders');
        }}
        onSuccess={async () => {
          await refreshMe();
          setCreatedOrder(null);
          navigate('/orders');
        }}
      />
    </>
  );
}
