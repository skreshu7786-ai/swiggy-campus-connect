import { useState } from 'react';
import { AlertTriangle, CheckCircle2, CreditCard, ShieldCheck, X } from 'lucide-react';
import { apiRequest } from '../api/client';

export default function SandboxPaymentModal({
  open,
  onClose,
  onSuccess,
  orderId = null,
  groupOrderId = null,
  amount,
  title = 'Complete Campus Payment',
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (!open) return null;

  const processPayment = async (simulateFailure = false) => {
    setError('');
    setBusy(true);
    try {
      const idempotencyKey = `pay_${orderId || `grp_${groupOrderId}`}_${Date.now()}`;
      const created = await apiRequest('/payments/create-order', {
        method: 'POST',
        body: JSON.stringify({
          order_id: orderId,
          group_order_id: groupOrderId,
          idempotency_key: idempotencyKey,
        }),
      });
      const gwOrderId = created.payment.gateway_order_id;

      const authRes = await apiRequest(
        `/payments/sandbox/authorize?gateway_order_id=${encodeURIComponent(gwOrderId)}&simulate_failure=${simulateFailure}`,
        { method: 'POST' }
      );

      await apiRequest('/payments/verify', {
        method: 'POST',
        body: JSON.stringify({
          gateway_order_id: authRes.gateway_order_id,
          gateway_payment_id: authRes.gateway_payment_id,
          gateway_signature: authRes.gateway_signature,
          simulate_failure: simulateFailure,
        }),
      });

      if (onSuccess) await onSuccess();
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 backdrop-blur-sm">
      <div className="w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl">
        <div className="flex items-start justify-between border-b border-slate-100 pb-3">
          <div>
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-0.5 text-[10px] font-bold uppercase text-amber-800">
              <ShieldCheck className="h-3 w-3" />
              Razorpay Sandbox Mode
            </span>
            <h3 className="mt-1.5 text-lg font-extrabold text-slate-900">{title}</h3>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="my-4 rounded-2xl bg-slate-50 p-4 text-center">
          <p className="text-xs font-medium text-slate-500">Payable Amount</p>
          <p className="mt-1 text-3xl font-extrabold text-slate-900">₹{Number(amount || 0).toFixed(2)}</p>
          <p className="mt-1 text-[11px] text-slate-500">
            Verified via backend HMAC-SHA256 signature. No real card or UPI money is charged in sandbox mode.
          </p>
        </div>

        {error && (
          <div className="mb-3 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-700">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="space-y-2.5">
          <button
            disabled={busy}
            onClick={() => processPayment(false)}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 py-3 text-sm font-bold text-white shadow-sm hover:bg-emerald-700 disabled:opacity-50"
          >
            <CheckCircle2 className="h-4 w-4" />
            {busy ? 'Verifying Signature...' : 'Pay & Verify (Sandbox Success)'}
          </button>
          <button
            disabled={busy}
            onClick={() => processPayment(true)}
            className="flex w-full items-center justify-center gap-2 rounded-xl border border-red-200 bg-red-50 py-2.5 text-xs font-bold text-red-700 hover:bg-red-100 disabled:opacity-50"
          >
            <CreditCard className="h-3.5 w-3.5" />
            Simulate Failed Payment
          </button>
          <button
            disabled={busy}
            onClick={onClose}
            className="w-full rounded-xl py-2 text-xs font-semibold text-slate-500 hover:bg-slate-100"
          >
            Close / Pay Later
          </button>
        </div>
      </div>
    </div>
  );
}
