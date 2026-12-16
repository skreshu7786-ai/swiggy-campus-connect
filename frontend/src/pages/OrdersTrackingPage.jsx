import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Clock, CreditCard, FileText, MapPin, MessageSquareWarning, QrCode, XCircle } from 'lucide-react';
import { apiRequest } from '../api/client';
import SandboxPaymentModal from '../components/SandboxPaymentModal';
import { useAuth } from '../context/AuthContext';

const STATUS_STEPS = [
  'pending',
  'confirmed',
  'accepted',
  'preparing',
  'ready_for_pickup',
  'out_for_delivery',
  'delivered',
];

export default function OrdersTrackingPage() {
  const { user, colleges, selectedCollegeId, refreshMe } = useAuth();
  const [orders, setOrders] = useState([]);
  const [complaints, setComplaints] = useState([]);
  const [selectedQr, setSelectedQr] = useState(null);
  const [payOrder, setPayOrder] = useState(null);
  const [invoice, setInvoice] = useState(null);
  const [complaintOrder, setComplaintOrder] = useState(null);
  const [compSubject, setCompSubject] = useState('');
  const [compDesc, setCompDesc] = useState('');
  const [loading, setLoading] = useState(true);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  const currentCollege = colleges.find((c) => c.id === selectedCollegeId);
  const pickupPoints = currentCollege?.pickup_points || [];

  const loadOrders = async () => {
    if (!user) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [ordData, compData] = await Promise.all([
        apiRequest('/orders/my'),
        apiRequest('/dashboards/complaints/my'),
      ]);
      setOrders(ordData);
      setComplaints(compData);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOrders();
  }, [user]);

  const handleCancel = async (orderId) => {
    setError('');
    try {
      await apiRequest(`/orders/${orderId}/cancel`, {
        method: 'POST',
        body: JSON.stringify({ reason: 'Cancelled by student before dispatch' }),
      });
      setMsg('Order cancelled and stock/refund updated.');
      await loadOrders();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleViewInvoice = async (orderId) => {
    setError('');
    try {
      const data = await apiRequest(`/orders/${orderId}/invoice`);
      setInvoice(data);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSubmitComplaint = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await apiRequest('/dashboards/complaints', {
        method: 'POST',
        body: JSON.stringify({
          order_id: complaintOrder.id,
          subject: compSubject,
          description: compDesc,
        }),
      });
      setComplaintOrder(null);
      setCompSubject('');
      setCompDesc('');
      setMsg('Support ticket submitted to Campus Admin.');
      await loadOrders();
    } catch (err) {
      setError(err.message);
    }
  };

  if (!user) {
    return (
      <div className="mx-auto max-w-xl px-4 py-16 text-center">
        <h1 className="text-xl font-bold text-slate-900">Sign in to track your campus orders</h1>
        <p className="mt-2 text-xs text-slate-500">
          View live hostel delivery status, tax invoices, and your QR code pickup passes.
        </p>
        <Link
          to="/login"
          className="mt-5 inline-block rounded-xl bg-swiggy-500 px-5 py-2.5 text-xs font-bold text-white"
        >
          Sign In
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900">
            Campus Orders, Invoices & QR Pickup Passes
          </h1>
          <p className="text-xs text-slate-500">
            Show your order QR pass at the designated hostel or campus pickup zone for verified handoff.
          </p>
        </div>
        <button
          onClick={loadOrders}
          className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
        >
          Refresh Live Status
        </button>
      </div>

      {pickupPoints.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="mb-2.5 flex items-center gap-1.5 text-xs font-bold text-slate-800">
            <MapPin className="h-4 w-4 text-swiggy-600" />
            Designated Pickup Zones at {currentCollege?.name}
          </p>
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {pickupPoints.map((pp) => (
              <div key={pp.id} className="rounded-xl bg-slate-50 p-3 text-xs">
                <span className="rounded bg-swiggy-100 px-2 py-0.5 text-[10px] font-bold text-swiggy-700">
                  {pp.zone_type}
                </span>
                <p className="mt-1 font-bold text-slate-900">{pp.name}</p>
                <p className="text-[11px] text-slate-500">{pp.landmark}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {msg && <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-semibold text-emerald-800">{msg}</div>}
      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">{error}</div>}

      {loading ? (
        <div className="h-40 animate-pulse rounded-2xl bg-slate-200" />
      ) : orders.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-600">
          You haven't placed any campus orders yet. Explore affordable meals on the Discover tab!
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map((o) => {
            const normalizedStatus =
              o.status === 'placed' ? 'pending' :
              o.status === 'assigned_to_delivery' || o.status === 'picked_up' || o.status === 'at_pickup_point' ? 'out_for_delivery' :
              o.status;
            const stepIdx = STATUS_STEPS.indexOf(normalizedStatus);
            const isCancelled = ['cancelled', 'refund_pending', 'refunded'].includes(o.status);

            return (
              <div
                key={o.id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-extrabold text-slate-900">{o.order_code}</span>
                      <span className="rounded-full bg-swiggy-50 px-2.5 py-0.5 text-[11px] font-bold uppercase text-swiggy-700">
                        {o.order_type}
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase ${
                          o.status === 'delivered'
                            ? 'bg-emerald-100 text-emerald-700'
                            : isCancelled
                            ? 'bg-red-100 text-red-700'
                            : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        {o.status.replaceAll('_', ' ')}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          o.payment_status === 'paid'
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        Pay: {o.payment_status}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {o.restaurant_name} → <strong>{o.pickup_point_name}</strong> • ETA{' '}
                      {o.estimated_arrival_mins} mins
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {o.payment_status !== 'paid' && !isCancelled && (
                      <button
                        onClick={() => setPayOrder(o)}
                        className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 px-3 py-2 text-xs font-bold text-white hover:bg-emerald-700"
                      >
                        <CreditCard className="h-3.5 w-3.5" /> Pay Now (Sandbox)
                      </button>
                    )}
                    <button
                      onClick={() => setSelectedQr(o)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-campus-900 px-3 py-2 text-xs font-bold text-white hover:bg-swiggy-600"
                    >
                      <QrCode className="h-3.5 w-3.5" />
                      {o.qr_verified ? 'QR Verified' : 'Show QR Pass'}
                    </button>
                    <button
                      onClick={() => handleViewInvoice(o.id)}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-50"
                    >
                      <FileText className="h-3.5 w-3.5" /> Invoice
                    </button>
                    <button
                      onClick={() => {
                        setComplaintOrder(o);
                        setCompSubject(`Issue with ${o.order_code}`);
                      }}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 hover:bg-slate-50"
                    >
                      <MessageSquareWarning className="h-3.5 w-3.5" /> Help
                    </button>
                    {['pending', 'placed', 'confirmed', 'accepted'].includes(o.status) && (
                      <button
                        onClick={() => handleCancel(o.id)}
                        className="inline-flex items-center gap-1 rounded-xl border border-red-200 px-3 py-2 text-xs font-bold text-red-600 hover:bg-red-50"
                      >
                        <XCircle className="h-3.5 w-3.5" /> Cancel
                      </button>
                    )}
                  </div>
                </div>

                {!isCancelled && (
                  <div className="mt-4 grid grid-cols-3 gap-2 sm:grid-cols-7">
                    {STATUS_STEPS.map((st, idx) => {
                      const done = idx <= stepIdx;
                      return (
                        <div key={st} className="text-center">
                          <div
                            className={`mx-auto mb-1 flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold ${
                              done ? 'bg-emerald-500 text-white' : 'bg-slate-100 text-slate-400'
                            }`}
                          >
                            {done ? <CheckCircle2 className="h-3.5 w-3.5" /> : <Clock className="h-3 w-3" />}
                          </div>
                          <p
                            className={`text-[10px] font-semibold capitalize ${
                              done ? 'text-slate-800' : 'text-slate-400'
                            }`}
                          >
                            {st.replaceAll('_', ' ')}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                )}

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 px-4 py-3 text-xs">
                  <div className="space-y-0.5">
                    {o.items.map((it) => (
                      <span key={it.id} className="mr-3 inline-block font-medium text-slate-700">
                        {it.quantity}× {it.item_name} (₹{it.total_price})
                      </span>
                    ))}
                  </div>
                  <div className="font-extrabold text-slate-900">
                    Total: ₹{o.total_amount}
                    {o.discount_amount > 0 && (
                      <span className="ml-2 font-semibold text-emerald-700">
                        (Saved ₹{o.discount_amount})
                      </span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Support Tickets List */}
      {complaints.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-3 text-sm font-bold text-slate-900">My Support Tickets</h2>
          <div className="grid gap-3 sm:grid-cols-2">
            {complaints.map((c) => (
              <div key={c.id} className="rounded-xl border border-slate-200 p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">{c.subject}</span>
                  <span className="rounded bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase">{c.status}</span>
                </div>
                <p className="mt-1 text-slate-600">{c.description}</p>
                {c.resolution_notes && (
                  <p className="mt-1.5 rounded bg-emerald-50 p-2 text-[11px] font-medium text-emerald-800">
                    Admin: {c.resolution_notes}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* QR Code Modal */}
      {selectedQr && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <div className="w-full max-w-sm rounded-3xl bg-white p-6 text-center shadow-2xl">
            <h3 className="text-lg font-extrabold text-slate-900">Campus Pickup QR Pass</h3>
            <p className="mt-1 text-xs text-slate-500">
              {selectedQr.order_code} • {selectedQr.pickup_point_name}
            </p>
            {selectedQr.qr_image_base64 && (
              <img
                src={selectedQr.qr_image_base64}
                alt="Pickup QR Code"
                className="mx-auto my-4 h-48 w-48 rounded-xl border border-slate-200 p-2"
              />
            )}
            <p className="rounded-xl bg-slate-100 px-3 py-2 font-mono text-xs font-bold text-slate-800">
              {selectedQr.qr_token}
            </p>
            <button
              onClick={() => setSelectedQr(null)}
              className="mt-4 w-full rounded-xl bg-swiggy-500 py-2.5 text-xs font-bold text-white"
            >
              Close
            </button>
          </div>
        </div>
      )}

      {/* Invoice Modal */}
      {invoice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-3xl bg-white p-6 shadow-2xl text-xs">
            <div className="flex items-start justify-between border-b border-slate-100 pb-3">
              <div>
                <h3 className="text-base font-extrabold text-slate-900">Tax Invoice — {invoice.invoice_number}</h3>
                <p className="text-slate-500">{invoice.restaurant.name} • {invoice.customer.college}</p>
              </div>
              <button onClick={() => setInvoice(null)} className="text-slate-400 hover:text-slate-700 font-bold">✕</button>
            </div>
            <div className="my-4 space-y-2">
              {invoice.items.map((it, idx) => (
                <div key={idx} className="flex justify-between">
                  <span>{it.quantity}× {it.item_name}</span>
                  <span className="font-semibold">₹{it.total_price.toFixed(2)}</span>
                </div>
              ))}
              <div className="border-t border-slate-100 pt-2 space-y-1 text-slate-600">
                <div className="flex justify-between"><span>Subtotal</span><span>₹{invoice.summary.subtotal.toFixed(2)}</span></div>
                <div className="flex justify-between text-emerald-700"><span>Discount ({invoice.summary.coupon_code || 'None'})</span><span>-₹{invoice.summary.discount_amount.toFixed(2)}</span></div>
                <div className="flex justify-between"><span>GST Tax</span><span>₹{invoice.summary.tax_amount.toFixed(2)}</span></div>
                <div className="flex justify-between"><span>Delivery Fee</span><span>₹{invoice.summary.delivery_fee.toFixed(2)}</span></div>
                <div className="flex justify-between text-sm font-extrabold text-slate-900 pt-1 border-t border-slate-100">
                  <span>Grand Total</span><span>₹{invoice.summary.total_amount.toFixed(2)}</span>
                </div>
              </div>
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => {
                  const blob = new Blob([JSON.stringify(invoice, null, 2)], { type: 'application/json' });
                  const a = document.createElement('a');
                  a.href = URL.createObjectURL(blob);
                  a.download = `${invoice.invoice_number}.json`;
                  a.click();
                }}
                className="flex-1 rounded-xl bg-campus-900 py-2.5 font-bold text-white"
              >
                Download Invoice JSON
              </button>
              <button onClick={() => window.print()} className="rounded-xl border border-slate-200 px-4 py-2.5 font-bold text-slate-700">
                Print
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Support Complaint Modal */}
      {complaintOrder && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-sm">
          <form onSubmit={handleSubmitComplaint} className="w-full max-w-md space-y-3 rounded-3xl bg-white p-6 shadow-2xl text-xs">
            <h3 className="text-base font-extrabold text-slate-900">Raise Support Ticket ({complaintOrder.order_code})</h3>
            <input
              required
              value={compSubject}
              onChange={(e) => setCompSubject(e.target.value)}
              placeholder="Subject"
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
            <textarea
              required
              rows={3}
              value={compDesc}
              onChange={(e) => setCompDesc(e.target.value)}
              placeholder="Describe the delivery, food quality, or payment issue..."
              className="w-full rounded-xl border border-slate-200 px-3 py-2"
            />
            <div className="flex gap-2">
              <button type="button" onClick={() => setComplaintOrder(null)} className="flex-1 rounded-xl border border-slate-200 py-2 font-bold">
                Cancel
              </button>
              <button type="submit" className="flex-1 rounded-xl bg-swiggy-500 py-2 font-bold text-white">
                Submit Ticket
              </button>
            </div>
          </form>
        </div>
      )}

      <SandboxPaymentModal
        open={Boolean(payOrder)}
        orderId={payOrder?.id}
        amount={payOrder?.total_amount}
        title={`Pay for ${payOrder?.order_code || ''}`}
        onClose={() => setPayOrder(null)}
        onSuccess={async () => {
          setMsg('Payment verified successfully!');
          await refreshMe();
          await loadOrders();
        }}
      />
    </div>
  );
}
