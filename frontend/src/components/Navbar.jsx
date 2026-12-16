import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Award,
  Bell,
  ChefHat,
  Flame,
  LayoutDashboard,
  Leaf,
  LogIn,
  LogOut,
  MapPin,
  ShoppingBag,
  Sparkles,
  Truck,
  UserCircle,
  Users,
  UtensilsCrossed,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';

export default function Navbar() {
  const {
    user,
    colleges,
    selectedCollegeId,
    setSelectedCollegeId,
    notifications,
    unreadCount,
    markAllNotificationsRead,
    logout,
  } = useAuth();
  const { totalCount, setDrawerOpen } = useCart();
  const [notifOpen, setNotifOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  const navItems = [
    { to: '/', label: 'Discover', icon: UtensilsCrossed },
    { to: '/group-order', label: 'Group Order', icon: Users },
    { to: '/budget-planner', label: 'AI Budget', icon: Sparkles },
    { to: '/surplus', label: 'Surplus Deals', icon: Leaf },
    { to: '/orders', label: 'Orders & QR', icon: MapPin },
    { to: '/rewards', label: 'Rewards & Community', icon: Award },
  ];

  if (user?.role === 'restaurant') {
    navItems.push({ to: '/partner', label: 'Partner Hub', icon: ChefHat });
  }
  if (user?.role === 'delivery') {
    navItems.push({ to: '/delivery', label: 'Rider Hub', icon: Truck });
  }
  if (user?.role === 'admin') {
    navItems.push({ to: '/admin', label: 'Admin Ops', icon: LayoutDashboard });
  }

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3">
        <div className="flex items-center gap-4">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-swiggy-500 text-white shadow-sm">
              <Flame className="h-5 w-5" />
            </div>
            <div>
              <span className="block text-base font-bold leading-tight text-slate-900">
                Swiggy <span className="text-swiggy-600">Campus Connect</span>
              </span>
              <span className="block text-[11px] font-medium text-slate-500">
                Good Food. Better Prices. Together.
              </span>
            </div>
          </Link>

          <div className="hidden items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 md:flex">
            <MapPin className="h-4 w-4 text-swiggy-600" />
            <select
              aria-label="Select campus"
              value={selectedCollegeId || ''}
              onChange={(e) => setSelectedCollegeId(Number(e.target.value))}
              className="bg-transparent text-xs font-semibold text-slate-700 outline-none"
            >
              {colleges.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.short_name} — {c.city}
                </option>
              ))}
            </select>
          </div>
        </div>

        <nav className="hidden items-center gap-1 lg:flex">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = location.pathname === item.to;
            return (
              <Link
                key={item.to}
                to={item.to}
                className={`flex items-center gap-1.5 rounded-lg px-2.5 py-2 text-xs font-semibold transition ${
                  active
                    ? 'bg-swiggy-50 text-swiggy-700'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setDrawerOpen(true)}
            className="relative flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:border-swiggy-500 hover:text-swiggy-600"
          >
            <ShoppingBag className="h-4 w-4 text-swiggy-600" />
            <span className="hidden sm:inline">Cart</span>
            {totalCount > 0 && (
              <span className="flex h-5 w-5 items-center justify-center rounded-full bg-swiggy-500 text-[11px] font-bold text-white">
                {totalCount}
              </span>
            )}
          </button>

          {user && (
            <div className="relative">
              <button
                onClick={() => setNotifOpen((v) => !v)}
                title="Notifications"
                className="relative rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-slate-100"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-red-500 text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-2xl border border-slate-200 bg-white p-3 shadow-xl z-50">
                  <div className="mb-2 flex items-center justify-between border-b border-slate-100 pb-2">
                    <span className="text-xs font-bold text-slate-900">Notifications</span>
                    <button
                      onClick={markAllNotificationsRead}
                      className="text-[11px] font-semibold text-swiggy-600 hover:underline"
                    >
                      Mark all read
                    </button>
                  </div>
                  <div className="max-h-64 space-y-2 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="py-4 text-center text-xs text-slate-400">No notifications yet</p>
                    ) : (
                      notifications.slice(0, 8).map((n) => (
                        <div
                          key={n.id}
                          onClick={() => {
                            setNotifOpen(false);
                            if (n.link) navigate(n.link);
                          }}
                          className={`cursor-pointer rounded-xl p-2.5 text-xs ${
                            n.is_read ? 'bg-slate-50 text-slate-600' : 'bg-swiggy-50 text-slate-900'
                          }`}
                        >
                          <p className="font-bold">{n.title}</p>
                          <p className="mt-0.5 text-[11px]">{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          )}

          {user ? (
            <div className="flex items-center gap-1.5">
              <Link
                to="/profile"
                className="hidden items-center gap-1.5 rounded-xl border border-slate-200 px-2.5 py-1.5 text-right hover:bg-slate-50 sm:flex"
              >
                <UserCircle className="h-4 w-4 text-swiggy-600" />
                <div>
                  <p className="text-xs font-bold text-slate-800">{user.name}</p>
                  <p className="text-[10px] text-slate-500">
                    {user.role.toUpperCase()} • {user.loyalty_points} pts
                  </p>
                </div>
              </Link>
              <button
                onClick={async () => {
                  await logout();
                  navigate('/login');
                }}
                title="Logout"
                className="rounded-xl border border-slate-200 p-2 text-slate-600 hover:bg-slate-100"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <Link
              to="/login"
              className="flex items-center gap-1.5 rounded-xl bg-swiggy-500 px-3.5 py-2 text-xs font-bold text-white shadow-sm hover:bg-swiggy-600"
            >
              <LogIn className="h-3.5 w-3.5" />
              Sign In
            </Link>
          )}
        </div>
      </div>

      {/* Mobile Nav Strip */}
      <div className="flex gap-1 overflow-x-auto border-t border-slate-100 px-3 py-2 lg:hidden">
        {navItems.map((item) => {
          const active = location.pathname === item.to;
          return (
            <Link
              key={item.to}
              to={item.to}
              className={`whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-semibold ${
                active ? 'bg-swiggy-500 text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              {item.label}
            </Link>
          );
        })}
        {user && (
          <Link
            to="/profile"
            className={`whitespace-nowrap rounded-lg px-2.5 py-1 text-xs font-semibold ${
              location.pathname === '/profile' ? 'bg-swiggy-500 text-white' : 'bg-slate-100 text-slate-600'
            }`}
          >
            Profile
          </Link>
        )}
      </div>
    </header>
  );
}
