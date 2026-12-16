import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Copy, Lock, LogOut, Minus, Plus, Share2, Sparkles, Trash2, Users } from 'lucide-react';
import { apiRequest } from '../api/client';
import SandboxPaymentModal from '../components/SandboxPaymentModal';
import { useAuth } from '../context/AuthContext';

export default function GroupOrderPage() {
  const { user, colleges, selectedCollegeId } = useAuth();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [groups, setGroups] = useState([]);
  const [activeGroup, setActiveGroup] = useState(null);
  const [restaurants, setRestaurants] = useState([]);
  const [restaurantMenu, setRestaurantMenu] = useState([]);
  const [inviteCode, setInviteCode] = useState(searchParams.get('code') || 'HOSTEL5');

  const [newTitle, setNewTitle] = useState('');
  const [newRestId, setNewRestId] = useState('');
  const [newPickupId, setNewPickupId] = useState('');
  const [payModalOpen, setPayModalOpen] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [error, setError] = useState('');

  const currentCollege = colleges.find((c) => c.id === selectedCollegeId);
  const pickupPoints = currentCollege?.pickup_points || [];

  const loadGroups = async () => {
    try {
      const [grpData, restData] = await Promise.all([
        apiRequest(`/group-orders?college_id=${selectedCollegeId || ''}`),
        apiRequest(`/catalog/restaurants?college_id=${selectedCollegeId || ''}`),
      ]);
      setGroups(grpData);
      setRestaurants(restData);
      if (restData.length > 0 && !newRestId) setNewRestId(String(restData[0].id));
      if (pickupPoints.length > 0 && !newPickupId) setNewPickupId(String(pickupPoints[0].id));

      if (activeGroup) {
        const updated = grpData.find((g) => g.id === activeGroup.id);
        if (updated) setActiveGroup(updated);
      } else if (grpData.length > 0) {
        setActiveGroup(grpData[0]);
      }
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadGroups();
  }, [selectedCollegeId, colleges]);

  useEffect(() => {
    if (!activeGroup) return;
    apiRequest(`/catalog/meals?restaurant_id=${activeGroup.restaurant_id}`)
      .then(setRestaurantMenu)
      .catch(() => {});
  }, [activeGroup?.restaurant_id]);

  const requireLogin = () => {
    if (!user) {
      navigate('/login');
      return false;
    }
    return true;
  };

  const handleCreateGroup = async (e) => {
    e.preventDefault();
    if (!requireLogin()) return;
    setError('');
    try {
      const created = await apiRequest('/group-orders', {
        method: 'POST',
        body: JSON.stringify({
          title: newTitle || 'Hostel Squad Order',
          restaurant_id: Number(newRestId),
          pickup_point_id: Number(newPickupId || pickupPoints[0]?.id),
          expires_in_hours: 3,
        }),
      });
      setNewTitle('');
      setActiveGroup(created);
      setStatusMsg(`Created group order! Share code ${created.invite_code} with friends.`);
      await loadGroups();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleJoinByCode = async (e) => {
    e.preventDefault();
    if (!requireLogin()) return;
    setError('');
    try {
      const joined = await apiRequest('/group-orders/join', {
        method: 'POST',
        body: JSON.stringify({ invite_code: inviteCode }),
      });
      setActiveGroup(joined);
      setStatusMsg(`Joined '${joined.title}' (${joined.invite_code})!`);
      await loadGroups();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleAddItem = async (menuItemId) => {
    if (!requireLogin() || !activeGroup) return;
    setError('');
    try {
      const updated = await apiRequest(`/group-orders/${activeGroup.id}/items`, {
        method: 'POST',
        body: JSON.stringify({ menu_item_id: menuItemId, quantity: 1 }),
      });
      setActiveGroup(updated);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleUpdateQty = async (ci, delta) => {
    if (!requireLogin() || !activeGroup) return;
    setError('');
    const nextQty = ci.quantity + delta;
    if (nextQty <= 0) return handleRemoveItem(ci.id);
    try {
      const updated = await apiRequest(`/group-orders/${activeGroup.id}/items/${ci.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ quantity: nextQty }),
      });
      setActiveGroup(updated);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleRemoveItem = async (cartItemId) => {
    if (!requireLogin() || !activeGroup) return;
    setError('');
    try {
      const updated = await apiRequest(`/group-orders/${activeGroup.id}/items/${cartItemId}`, {
        method: 'DELETE',
      });
      setActiveGroup(updated);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleLeaveGroup = async () => {
    if (!requireLogin() || !activeGroup) return;
    setError('');
    try {
      await apiRequest(`/group-orders/${activeGroup.id}/leave`, { method: 'POST' });
      setStatusMsg(`Left group '${activeGroup.title}'.`);
      setActiveGroup(null);
      await loadGroups();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCloseGroup = async () => {
    if (!requireLogin() || !activeGroup) return;
    setError('');
    try {
      const updated = await apiRequest(`/group-orders/${activeGroup.id}/close`, { method: 'POST' });
      setActiveGroup(updated);
      setStatusMsg('Group cart locked! Ready for final checkout.');
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCheckout = async () => {
    if (!requireLogin() || !activeGroup) return;
    setError('');
    try {
      const order = await apiRequest(`/group-orders/${activeGroup.id}/checkout`, {
        method: 'POST',
      });
      setStatusMsg(`Group order placed! Order code: ${order.order_code}`);
      navigate('/orders');
    } catch (err) {
      setError(err.message);
    }
  };

  const myMember = activeGroup?.members?.find((m) => m.user_id === user?.id);
  const isHost = user && activeGroup && activeGroup.host_user_id === user.id;

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold text-slate-900">
            <Users className="h-6 w-6 text-swiggy-600" />
            Smart Group Ordering & Auto Bill Split
          </h1>
          <p className="text-xs text-slate-500">
            2+ friends = 5% off • 5+ friends = 10% off • 10+ friends = 15% off + shared campus delivery fee
          </p>
        </div>

        <form onSubmit={handleJoinByCode} className="flex items-center gap-2">
          <input
            value={inviteCode}
            onChange={(e) => setInviteCode(e.target.value.toUpperCase())}
            placeholder="Invite code (e.g. HOSTEL5)"
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-bold uppercase outline-none focus:border-swiggy-500"
          />
          <button
            type="submit"
            className="rounded-xl bg-campus-900 px-4 py-2 text-xs font-bold text-white hover:bg-swiggy-600"
          >
            Join Squad
          </button>
        </form>
      </div>

      {statusMsg && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-800">
          {statusMsg}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-semibold text-red-700">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-5">
          <form
            onSubmit={handleCreateGroup}
            className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h2 className="text-sm font-bold text-slate-900">Start a New Group Order</h2>
            <input
              required
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="e.g. Library Late Night Study Crew"
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none focus:border-swiggy-500"
            />
            <select
              value={newRestId}
              onChange={(e) => setNewRestId(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none"
            >
              {restaurants.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name} (₹{r.delivery_fee} shared delivery)
                </option>
              ))}
            </select>
            <select
              value={newPickupId}
              onChange={(e) => setNewPickupId(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs outline-none"
            >
              {pickupPoints.map((pp) => (
                <option key={pp.id} value={pp.id}>
                  {pp.name} ({pp.zone_type})
                </option>
              ))}
            </select>
            <button
              type="submit"
              className="w-full rounded-xl bg-swiggy-500 py-2.5 text-xs font-bold text-white hover:bg-swiggy-600"
            >
              Create Shared Cart
            </button>
          </form>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-sm font-bold text-slate-900">
              Open Campus Groups ({groups.length})
            </h2>
            <div className="space-y-2.5">
              {groups.map((g) => (
                <button
                  key={g.id}
                  onClick={() => setActiveGroup(g)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    activeGroup?.id === g.id
                      ? 'border-swiggy-500 bg-swiggy-50'
                      : 'border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-900">{g.title}</span>
                    <span className="rounded bg-campus-900 px-2 py-0.5 text-[10px] font-bold text-white">
                      {g.invite_code}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">
                    {g.restaurant_name} • {g.members.length} students • {g.discount_percent}% off ({g.status})
                  </p>
                </button>
              ))}
            </div>
          </div>
        </div>

        {activeGroup && (
          <div className="space-y-5 lg:col-span-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-extrabold text-slate-900">{activeGroup.title}</h2>
                    <button
                      onClick={() => {
                        navigator.clipboard?.writeText(activeGroup.invite_code);
                        setStatusMsg(`Copied invite code ${activeGroup.invite_code}!`);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-bold text-slate-700 hover:bg-slate-200"
                    >
                      <Copy className="h-3 w-3" /> {activeGroup.invite_code}
                    </button>
                    <button
                      onClick={() => {
                        const url = `${window.location.origin}/group-order?code=${activeGroup.invite_code}`;
                        navigator.clipboard?.writeText(url);
                        setStatusMsg(`Copied shareable link: ${url}`);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg bg-swiggy-50 px-2.5 py-1 text-xs font-bold text-swiggy-700 hover:bg-swiggy-100"
                    >
                      <Share2 className="h-3 w-3" /> Copy Link
                    </button>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {activeGroup.restaurant_name} → Pickup at {activeGroup.pickup_point_name} • Status:{' '}
                    <strong className="uppercase">{activeGroup.status}</strong>
                  </p>
                </div>

                <div className="rounded-xl bg-emerald-50 px-3.5 py-2 text-right">
                  <p className="flex items-center justify-end gap-1 text-xs font-bold text-emerald-700">
                    <Sparkles className="h-3.5 w-3.5" />
                    {activeGroup.discount_percent}% Group Discount Active
                  </p>
                  <p className="text-[11px] text-emerald-600">{activeGroup.next_tier_hint}</p>
                </div>
              </div>

              <div className="mt-4 grid gap-5 md:grid-cols-2">
                <div>
                  <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">
                    Automatic Bill Split ({activeGroup.members.length} Students)
                  </h3>
                  <div className="space-y-2">
                    {activeGroup.members.map((m) => (
                      <div
                        key={m.id}
                        className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="font-bold text-slate-800">{m.user_name}</p>
                          <p className="text-[11px] text-slate-500">
                            Items: ₹{m.subtotal.toFixed(2)} • Split Share: ₹{m.share_amount.toFixed(2)}
                          </p>
                        </div>
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                            m.payment_status === 'paid'
                              ? 'bg-emerald-100 text-emerald-700'
                              : 'bg-amber-100 text-amber-700'
                          }`}
                        >
                          {m.payment_status}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">
                    Shared Cart Items ({activeGroup.cart_items.length})
                  </h3>
                  <div className="space-y-2">
                    {activeGroup.cart_items.map((ci) => (
                      <div
                        key={ci.id}
                        className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="font-semibold text-slate-800">{ci.item_name}</p>
                          <p className="text-[11px] text-slate-500">Added by {ci.user_name}</p>
                        </div>
                        <div className="flex items-center gap-1.5">
                          {user && ci.user_id === user.id && activeGroup.status === 'open' && (
                            <>
                              <button
                                onClick={() => handleUpdateQty(ci, -1)}
                                className="rounded border border-slate-200 bg-white p-0.5 hover:bg-slate-100"
                              >
                                <Minus className="h-3 w-3" />
                              </button>
                              <span className="w-4 text-center font-bold">{ci.quantity}</span>
                              <button
                                onClick={() => handleUpdateQty(ci, 1)}
                                className="rounded border border-slate-200 bg-white p-0.5 hover:bg-slate-100"
                              >
                                <Plus className="h-3 w-3" />
                              </button>
                            </>
                          )}
                          {(!user || ci.user_id !== user.id || activeGroup.status !== 'open') && (
                            <span className="text-slate-600">×{ci.quantity}</span>
                          )}
                          <span className="ml-1 font-bold">₹{ci.line_total}</span>
                          {(ci.user_id === user?.id || isHost) && activeGroup.status === 'open' && (
                            <button
                              onClick={() => handleRemoveItem(ci.id)}
                              className="text-slate-400 hover:text-red-600"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <div className="mt-5 flex flex-wrap items-center justify-between gap-4 border-t border-slate-100 pt-4">
                <div className="flex flex-wrap gap-3 text-xs">
                  <span>Subtotal: <strong>₹{activeGroup.subtotal}</strong></span>
                  <span className="text-emerald-700">Discount: <strong>-₹{activeGroup.discount_amount}</strong></span>
                  <span>GST (5%): <strong>₹{activeGroup.tax_amount}</strong></span>
                  <span>Delivery: <strong>₹{activeGroup.delivery_fee}</strong></span>
                  <span className="text-sm font-extrabold text-slate-900">
                    Total: ₹{activeGroup.total_amount}
                  </span>
                </div>

                <div className="flex flex-wrap gap-2">
                  {myMember && !isHost && myMember.payment_status !== 'paid' && activeGroup.status === 'open' && (
                    <button
                      onClick={handleLeaveGroup}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100"
                    >
                      <LogOut className="h-3.5 w-3.5" /> Leave
                    </button>
                  )}
                  {myMember && myMember.payment_status !== 'paid' && myMember.share_amount > 0 && (
                    <button
                      onClick={() => setPayModalOpen(true)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-600 px-3.5 py-2 text-xs font-bold text-emerald-700 hover:bg-emerald-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Pay My Share (₹{myMember.share_amount.toFixed(2)})
                    </button>
                  )}
                  {isHost && activeGroup.status === 'open' && (
                    <button
                      onClick={handleCloseGroup}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-300 px-3 py-2 text-xs font-bold text-slate-700 hover:bg-slate-100"
                    >
                      <Lock className="h-3.5 w-3.5" /> Lock Cart
                    </button>
                  )}
                  {isHost && (
                    <button
                      onClick={handleCheckout}
                      className="rounded-xl bg-swiggy-500 px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-swiggy-600"
                    >
                      Place Group Order
                    </button>
                  )}
                </div>
              </div>
            </div>

            {activeGroup.status === 'open' && (
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="mb-3 text-sm font-bold text-slate-900">
                  Add Your Dishes from {activeGroup.restaurant_name}
                </h3>
                {!myMember ? (
                  <p className="text-xs text-amber-700">
                    Join this group using invite code <strong>{activeGroup.invite_code}</strong> above to add your items.
                  </p>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {restaurantMenu.map((item) => (
                      <div
                        key={item.id}
                        className="flex items-center justify-between rounded-xl border border-slate-200 p-3"
                      >
                        <div>
                          <p className="text-xs font-bold text-slate-900">{item.name}</p>
                          <p className="text-[11px] text-slate-500">
                            ₹{item.price} • {item.meal_slot}
                          </p>
                        </div>
                        <button
                          onClick={() => handleAddItem(item.id)}
                          className="flex items-center gap-1 rounded-lg bg-swiggy-50 px-2.5 py-1.5 text-xs font-bold text-swiggy-700 hover:bg-swiggy-100"
                        >
                          <Plus className="h-3.5 w-3.5" /> Add
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      <SandboxPaymentModal
        open={payModalOpen}
        groupOrderId={activeGroup?.id}
        amount={myMember?.share_amount}
        title={`Pay Group Split Share — ${activeGroup?.invite_code || ''}`}
        onClose={() => setPayModalOpen(false)}
        onSuccess={async () => {
          setStatusMsg('Your split share payment has been verified!');
          await loadGroups();
        }}
      />
    </div>
  );
}
