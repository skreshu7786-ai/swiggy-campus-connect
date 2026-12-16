import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Clock,
  Flame,
  Plus,
  Search,
  Sparkles,
  Star,
  Tag,
  TrendingDown,
  Users,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';

const BUDGET_TABS = [
  { label: 'All Budgets', value: null },
  { label: 'Under ₹49', value: 49 },
  { label: 'Under ₹79', value: 79 },
  { label: 'Under ₹99', value: 99 },
  { label: 'Under ₹149', value: 149 },
  { label: 'Under ₹199', value: 199 },
];

const MEAL_SLOTS = [
  { label: 'All Times', value: '' },
  { label: 'Breakfast', value: 'breakfast' },
  { label: 'Lunch', value: 'lunch' },
  { label: 'Snacks', value: 'snacks' },
  { label: 'Dinner', value: 'dinner' },
  { label: 'Late Night', value: 'late_night' },
];

export default function StudentHome() {
  const { user, selectedCollegeId } = useAuth();
  const { addItem } = useCart();

  const [maxPrice, setMaxPrice] = useState(null);
  const [mealSlot, setMealSlot] = useState('');
  const [vegFilter, setVegFilter] = useState('all');
  const [category, setCategory] = useState('');
  const [minRating, setMinRating] = useState('');
  const [maxDistance, setMaxDistance] = useState('');
  const [sortBy, setSortBy] = useState('price_asc');
  const [specialOnly, setSpecialOnly] = useState(false);
  const [comboOnly, setComboOnly] = useState(false);
  const [search, setSearch] = useState('');

  const [categories, setCategories] = useState([]);
  const [meals, setMeals] = useState([]);
  const [recommendations, setRecommendations] = useState([]);
  const [recMode, setRecMode] = useState('');
  const [comparison, setComparison] = useState([]);
  const [coupons, setCoupons] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest('/catalog/categories')
      .then(setCategories)
      .catch(() => {});
  }, []);

  useEffect(() => {
    const fetchAll = async () => {
      setLoading(true);
      try {
        const params = new URLSearchParams();
        if (selectedCollegeId) params.set('college_id', selectedCollegeId);
        if (maxPrice) params.set('max_price', maxPrice);
        if (mealSlot) params.set('meal_slot', mealSlot);
        if (category) params.set('category', category);
        if (vegFilter === 'veg') params.set('is_veg', 'true');
        if (vegFilter === 'non_veg') params.set('is_veg', 'false');
        if (minRating) params.set('min_rating', minRating);
        if (maxDistance) params.set('max_distance_km', maxDistance);
        if (specialOnly) params.set('student_special_only', 'true');
        if (comboOnly) params.set('combo_only', 'true');
        if (sortBy) params.set('sort_by', sortBy);
        if (search.trim()) params.set('search', search.trim());

        const [mealsData, recData, cmpData, couponData] = await Promise.all([
          apiRequest(`/catalog/meals?${params.toString()}`),
          apiRequest(`/ai/recommendations?college_id=${selectedCollegeId || ''}&limit=4`),
          apiRequest(`/catalog/compare?college_id=${selectedCollegeId || ''}`),
          apiRequest(`/catalog/coupons?college_id=${selectedCollegeId || ''}`),
        ]);
        setMeals(mealsData);
        setRecommendations(recData.recommendations || []);
        setRecMode(recData.personalization_mode || '');
        setComparison(cmpData);
        setCoupons(couponData);
      } catch {
        // handled cleanly
      } finally {
        setLoading(false);
      }
    };
    fetchAll();
  }, [selectedCollegeId, maxPrice, mealSlot, category, vegFilter, minRating, maxDistance, sortBy, specialOnly, comboOnly, search]);

  return (
    <div className="mx-auto max-w-7xl space-y-8 px-4 py-6">
      {/* Hero Banner */}
      <section className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-campus-900 via-campus-800 to-swiggy-700 p-6 text-white shadow-lg md:p-8">
        <div className="grid items-center gap-6 md:grid-cols-3">
          <div className="md:col-span-2">
            <div className="mb-3 inline-flex items-center gap-2 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-swiggy-100">
              <Sparkles className="h-3.5 w-3.5 text-swiggy-500" />
              {user?.is_verified
                ? `Verified Student • ${user.loyalty_tier} Member`
                : 'Campus Food Ecosystem • Verified Student Savings'}
            </div>
            <h1 className="text-2xl font-extrabold tracking-tight md:text-4xl">
              Good Food. Better Prices. Together.
            </h1>
            <p className="mt-2 max-w-2xl text-sm text-slate-200">
              Discover meals starting at ₹42, team up with hostel friends for up to 15% group
              discounts, or let our AI Budget Planner stretch ₹150 across Breakfast, Lunch & Dinner.
            </p>
            <div className="mt-5 flex flex-wrap gap-3">
              <Link
                to="/group-order"
                className="inline-flex items-center gap-2 rounded-xl bg-swiggy-500 px-4 py-2.5 text-xs font-bold text-white shadow-sm hover:bg-swiggy-600"
              >
                <Users className="h-4 w-4" />
                Start / Join Group Order
              </Link>
              <Link
                to="/budget-planner"
                className="inline-flex items-center gap-2 rounded-xl bg-white/15 px-4 py-2.5 text-xs font-bold text-white hover:bg-white/25"
              >
                <Sparkles className="h-4 w-4 text-amber-300" />
                Open AI ₹150 Meal Planner
              </Link>
              {user && !user.is_verified && (
                <Link
                  to="/profile"
                  className="inline-flex items-center gap-2 rounded-xl border border-amber-300/60 bg-amber-400/20 px-4 py-2.5 text-xs font-bold text-amber-100 hover:bg-amber-400/30"
                >
                  Verify College Email (+50 pts)
                </Link>
              )}
            </div>
          </div>

          <div className="space-y-2 rounded-2xl border border-white/15 bg-white/10 p-4 backdrop-blur-sm">
            <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-amber-200">
              <Tag className="h-3.5 w-3.5" />
              Student Offers Live Now
            </p>
            {coupons.slice(0, 3).map((c) => (
              <div
                key={c.id}
                className="flex items-center justify-between rounded-xl bg-black/25 px-3 py-2 text-xs"
              >
                <div>
                  <p className="font-bold text-white">{c.code}</p>
                  <p className="text-[11px] text-slate-300">{c.title}</p>
                </div>
                <span className="rounded-md bg-swiggy-500 px-2 py-0.5 text-[10px] font-bold">
                  {c.promo_tag}
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* AI Personalized Recommendations */}
      {recommendations.length > 0 && (
        <section>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
              <Sparkles className="h-5 w-5 text-swiggy-600" />
              AI Picks For Your Budget & Taste
            </h2>
            <span className="text-xs font-medium text-slate-500">
              {recMode === 'tfidf_order_history'
                ? 'Personalized via TF-IDF Order History + Budget Fit'
                : 'Campus Value & Popularity Fallback'}
            </span>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {recommendations.map((rec) => (
              <div
                key={rec.id}
                className="flex flex-col justify-between rounded-2xl border border-swiggy-100 bg-white p-4 shadow-sm transition hover:border-swiggy-500"
              >
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="rounded-full bg-swiggy-50 px-2.5 py-0.5 text-[11px] font-bold text-swiggy-700">
                      {rec.match_score}% AI Match
                    </span>
                    <span
                      className={`h-3 w-3 rounded-sm border-2 ${
                        rec.is_veg ? 'border-emerald-600 bg-emerald-500' : 'border-red-600 bg-red-500'
                      }`}
                      title={rec.is_veg ? 'Veg' : 'Non-Veg'}
                    />
                  </div>
                  <h3 className="text-sm font-bold text-slate-900">{rec.name}</h3>
                  <p className="text-xs text-slate-500">{rec.restaurant_name}</p>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {rec.reasons.map((r, i) => (
                      <span
                        key={i}
                        className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-600"
                      >
                        {r}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                  <div>
                    <span className="text-base font-extrabold text-slate-900">₹{rec.price}</span>
                    <span className="ml-1.5 text-xs text-slate-400 line-through">
                      ₹{rec.original_price}
                    </span>
                  </div>
                  <button
                    onClick={() => addItem(rec)}
                    className="flex items-center gap-1 rounded-xl bg-swiggy-500 px-3 py-1.5 text-xs font-bold text-white hover:bg-swiggy-600"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Multi-Criteria Discovery Filter Bar */}
      <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            {BUDGET_TABS.map((tab) => (
              <button
                key={tab.label}
                onClick={() => setMaxPrice(tab.value)}
                className={`rounded-xl px-3 py-2 text-xs font-bold transition ${
                  maxPrice === tab.value
                    ? 'bg-swiggy-500 text-white shadow-sm'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search dosa, thali, maggi..."
                className="rounded-xl border border-slate-200 py-2 pl-8 pr-3 text-xs outline-none focus:border-swiggy-500"
              />
            </div>

            <select
              value={vegFilter}
              onChange={(e) => setVegFilter(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-2.5 py-2 text-xs font-semibold text-slate-700 outline-none"
            >
              <option value="all">Veg & Non-Veg</option>
              <option value="veg">Pure Veg Only</option>
              <option value="non_veg">Non-Veg</option>
            </select>

            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-2.5 py-2 text-xs font-semibold text-slate-700 outline-none"
            >
              <option value="">All Categories</option>
              {categories.map((c) => (
                <option key={c.id} value={c.name}>
                  {c.name}
                </option>
              ))}
            </select>

            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="rounded-xl border border-slate-200 bg-white px-2.5 py-2 text-xs font-semibold text-slate-700 outline-none"
            >
              <option value="price_asc">Price: Low to High</option>
              <option value="popular">Most Popular</option>
              <option value="rating">Top Rated</option>
              <option value="distance">Nearest</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
          <div className="flex flex-wrap gap-1.5">
            {MEAL_SLOTS.map((slot) => (
              <button
                key={slot.label}
                onClick={() => setMealSlot(slot.value)}
                className={`rounded-lg px-3 py-1 text-xs font-semibold ${
                  mealSlot === slot.value
                    ? 'bg-campus-900 text-white'
                    : 'bg-slate-50 text-slate-600 hover:bg-slate-100'
                }`}
              >
                {slot.label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={minRating}
              onChange={(e) => setMinRating(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700"
            >
              <option value="">Any Rating</option>
              <option value="4.0">4.0★ & above</option>
              <option value="4.5">4.5★ & above</option>
            </select>
            <select
              value={maxDistance}
              onChange={(e) => setMaxDistance(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs text-slate-700"
            >
              <option value="">Any Distance</option>
              <option value="1.0">Within 1 km</option>
              <option value="2.0">Within 2 km</option>
            </select>
            <button
              onClick={() => setSpecialOnly((v) => !v)}
              className={`rounded-lg px-2.5 py-1 font-semibold ${
                specialOnly ? 'bg-swiggy-500 text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              Student Deals
            </button>
            <button
              onClick={() => setComboOnly((v) => !v)}
              className={`rounded-lg px-2.5 py-1 font-semibold ${
                comboOnly ? 'bg-swiggy-500 text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              Combos
            </button>
          </div>
        </div>
      </section>

      {/* Food Catalog Grid */}
      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-lg font-bold text-slate-900">
            <Flame className="h-5 w-5 text-swiggy-600" />
            Budget Campus Meals ({meals.length})
          </h2>
        </div>

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="h-44 animate-pulse rounded-2xl bg-slate-200" />
            ))}
          </div>
        ) : meals.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
            <p className="text-sm font-semibold text-slate-700">No meals match those filters.</p>
            <button
              onClick={() => {
                setMaxPrice(null);
                setMealSlot('');
                setCategory('');
                setVegFilter('all');
                setMinRating('');
                setMaxDistance('');
                setSpecialOnly(false);
                setComboOnly(false);
                setSearch('');
              }}
              className="mt-3 rounded-xl bg-swiggy-500 px-4 py-2 text-xs font-bold text-white"
            >
              Reset Filters
            </button>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {meals.map((meal) => (
              <div
                key={meal.id}
                className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:shadow-md"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <span className="inline-block rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-600">
                        {meal.meal_slot.replace('_', ' ')} • {meal.category}
                      </span>
                      <h3 className="mt-1.5 text-base font-bold text-slate-900">{meal.name}</h3>
                    </div>
                    <span
                      className={`mt-1 h-3.5 w-3.5 shrink-0 rounded-sm border-2 ${
                        meal.is_veg
                          ? 'border-emerald-600 bg-emerald-500'
                          : 'border-red-600 bg-red-500'
                      }`}
                    />
                  </div>

                  <p className="mt-1 text-xs text-slate-500">{meal.description}</p>

                  <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-600">
                    <span className="font-semibold text-slate-800">{meal.restaurant_name}</span>
                    <span className="flex items-center gap-1 font-bold text-amber-600">
                      <Star className="h-3.5 w-3.5 fill-amber-500" />
                      {meal.restaurant_rating}
                    </span>
                    <span className="flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5 text-slate-400" />
                      {meal.avg_prep_mins}m • {meal.distance_km}km
                    </span>
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3">
                  <div>
                    <span className="text-lg font-extrabold text-slate-900">₹{meal.price}</span>
                    <span className="ml-1.5 text-xs text-slate-400 line-through">
                      ₹{meal.original_price}
                    </span>
                    <span className="ml-2 text-[11px] font-semibold text-emerald-600">
                      Save ₹{Math.round(meal.original_price - meal.price)}
                    </span>
                  </div>

                  <button
                    onClick={() => addItem(meal)}
                    className="flex items-center gap-1 rounded-xl bg-swiggy-500 px-3.5 py-2 text-xs font-bold text-white hover:bg-swiggy-600"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Restaurant Price Comparison Table */}
      {comparison.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-3 flex items-center gap-2 text-base font-bold text-slate-900">
            <TrendingDown className="h-5 w-5 text-emerald-600" />
            Campus Restaurant Price Comparison
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 text-slate-500">
                  <th className="py-2 pr-4">Restaurant</th>
                  <th className="py-2 pr-4">Cuisine</th>
                  <th className="py-2 pr-4">Cheapest Meal</th>
                  <th className="py-2 pr-4">Avg Price</th>
                  <th className="py-2 pr-4">Meals ≤ ₹99</th>
                  <th className="py-2 pr-4">Delivery Fee</th>
                  <th className="py-2">Late Night</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {comparison.map((row) => (
                  <tr key={row.restaurant_id} className="hover:bg-slate-50">
                    <td className="py-2.5 pr-4 font-bold text-slate-900">{row.restaurant_name}</td>
                    <td className="py-2.5 pr-4 text-slate-600">{row.cuisine}</td>
                    <td className="py-2.5 pr-4 font-bold text-emerald-700">₹{row.min_meal_price}</td>
                    <td className="py-2.5 pr-4">₹{row.avg_meal_price}</td>
                    <td className="py-2.5 pr-4">{row.meals_under_99} items</td>
                    <td className="py-2.5 pr-4">₹{row.delivery_fee}</td>
                    <td className="py-2.5">
                      {row.delivers_late_night ? (
                        <span className="rounded bg-indigo-50 px-2 py-0.5 font-semibold text-indigo-700">
                          Until 1 AM
                        </span>
                      ) : (
                        <span className="text-slate-400">Daytime</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
