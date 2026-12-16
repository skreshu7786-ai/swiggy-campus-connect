import { useEffect, useState } from 'react';
import { Calculator, Plus, Sparkles } from 'lucide-react';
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
import { useAuth } from '../context/AuthContext';
import { useCart } from '../context/CartContext';

export default function BudgetPlannerPage() {
  const { selectedCollegeId } = useAuth();
  const { addItem } = useCart();

  const [budget, setBudget] = useState(150);
  const [mode, setMode] = useState('daily');
  const [diet, setDiet] = useState('all');
  const [plan, setPlan] = useState(null);
  const [loading, setLoading] = useState(false);

  const generatePlan = async (e) => {
    if (e) e.preventDefault();
    setLoading(true);
    try {
      const data = await apiRequest('/ai/budget-plan', {
        method: 'POST',
        body: JSON.stringify({
          budget: Number(budget),
          mode,
          college_id: selectedCollegeId,
          dietary_preference: diet,
        }),
      });
      setPlan(data);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    generatePlan();
  }, [selectedCollegeId, mode, diet]);

  const chartData =
    plan?.days?.map((d) => ({
      name: d.day,
      Planned: d.total_cost,
      Budget: plan.daily_budget,
    })) || [];

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6">
      <div className="rounded-3xl bg-campus-900 p-6 text-white shadow-lg">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-swiggy-500">
              <Sparkles className="h-4 w-4" /> AI Budget Meal Planner
            </p>
            <h1 className="mt-1 text-2xl font-extrabold">
              Plan Your Daily or Weekly Campus Meals Within Budget
            </h1>
            <p className="mt-1 text-xs text-slate-300">
              Enter ₹150/day (or ₹1000/week) and our AI selects real breakfast, lunch, and dinner
              options using live campus menu prices.
            </p>
          </div>
        </div>

        <form onSubmit={generatePlan} className="mt-5 grid gap-3 sm:grid-cols-4">
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-slate-300">
              Available Budget (₹)
            </label>
            <input
              type="number"
              min="50"
              max="5000"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              className="w-full rounded-xl bg-white/10 px-3.5 py-2.5 text-sm font-bold text-white outline-none ring-1 ring-white/20 focus:ring-swiggy-500"
            />
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-slate-300">Plan Mode</label>
            <select
              value={mode}
              onChange={(e) => {
                const nextMode = e.target.value;
                setMode(nextMode);
                if (nextMode === 'weekly' && budget < 500) setBudget(1050);
                if (nextMode === 'daily' && budget > 500) setBudget(150);
              }}
              className="w-full rounded-xl bg-campus-800 px-3.5 py-2.5 text-sm font-semibold text-white outline-none ring-1 ring-white/20"
            >
              <option value="daily">Daily Plan</option>
              <option value="weekly">Weekly Plan (7 Days)</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-slate-300">
              Dietary Filter
            </label>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value)}
              className="w-full rounded-xl bg-campus-800 px-3.5 py-2.5 text-sm font-semibold text-white outline-none ring-1 ring-white/20"
            >
              <option value="all">All Meals</option>
              <option value="veg">Pure Veg Only</option>
              <option value="non_veg">Non-Veg</option>
            </select>
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-swiggy-500 py-2.5 text-sm font-bold text-white hover:bg-swiggy-600"
            >
              <Calculator className="h-4 w-4" />
              {loading ? 'Calculating...' : 'Generate AI Plan'}
            </button>
          </div>
        </form>
      </div>

      {plan && (
        <>
          {/* Summary KPI Strip */}
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Total Planned Spend</p>
              <p className="mt-1 text-2xl font-extrabold text-slate-900">
                ₹{plan.total_planned_spend}
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Daily Target Cap</p>
              <p className="mt-1 text-2xl font-extrabold text-swiggy-600">₹{plan.daily_budget}</p>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">Student Savings vs Regular MRP</p>
              <p className="mt-1 text-2xl font-extrabold text-emerald-600">
                ₹{plan.total_savings_vs_mrp}
              </p>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-4 lg:col-span-2">
              {plan.days.map((day) => (
                <div
                  key={day.day}
                  className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
                >
                  <div className="mb-3 flex items-center justify-between border-b border-slate-100 pb-2.5">
                    <h2 className="text-base font-bold text-slate-900">{day.day}</h2>
                    <div className="flex items-center gap-3 text-xs">
                      <span className="font-semibold text-slate-600">
                        {day.total_calories} kcal
                      </span>
                      <span className="rounded-lg bg-emerald-50 px-2.5 py-1 font-bold text-emerald-700">
                        Total: ₹{day.total_cost} (₹{day.remaining_budget} saved)
                      </span>
                    </div>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-3">
                    {day.meals.map((m, idx) => (
                      <div
                        key={idx}
                        className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50 p-3"
                      >
                        <div>
                          <span className="text-[10px] font-bold uppercase text-swiggy-600">
                            {m.slot} {m.category ? `• ${m.category}` : ''}
                          </span>
                          <p className="mt-0.5 text-xs font-bold text-slate-900">{m.name}</p>
                          <p className="text-[11px] text-slate-500">{m.restaurant_name}</p>
                        </div>
                        <div className="mt-3 flex items-center justify-between">
                          <span className="text-sm font-extrabold text-slate-900">₹{m.price}</span>
                          <button
                            onClick={() => addItem(m)}
                            className="inline-flex items-center gap-1 rounded-lg bg-white px-2 py-1 text-[11px] font-bold text-swiggy-600 shadow-sm hover:bg-swiggy-50"
                          >
                            <Plus className="h-3 w-3" /> Add
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            {/* Spending Summary Chart & Alternatives */}
            <div className="space-y-4">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="mb-3 text-sm font-bold text-slate-900">
                  Budget Utilization Chart
                </h3>
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Bar dataKey="Planned" fill="#fc8019" radius={[6, 6, 0, 0]} />
                      <Bar dataKey="Budget" fill="#cbd5e1" radius={[6, 6, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                <h3 className="mb-3 text-sm font-bold text-slate-900">
                  Cheapest Campus Swap Options
                </h3>
                <div className="space-y-2">
                  {plan.affordable_alternatives?.map((alt) => (
                    <div
                      key={alt.id}
                      className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-slate-800">{alt.name}</p>
                        <p className="text-[11px] text-slate-500">{alt.restaurant_name}</p>
                      </div>
                      <span className="font-bold text-emerald-700">₹{alt.price}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
