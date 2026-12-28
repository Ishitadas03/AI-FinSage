import React, { useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  TrendingUp,
  TrendingDown,
  ArrowUpRight,
  ArrowDownLeft,
  ArrowRight,
  ShieldCheck,
  Plus,
  Target,
  Upload,
  MessageSquare,
  AlertCircle,
  Car,
  CheckCircle2,
  Sparkles,
  Info,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  PieChart,
  Pie,
  Cell,
} from 'recharts';
import { useFinance } from '@/context/FinanceContext';
import { formatCurrency } from '@/lib/formatters';
import { cn } from '@/lib/utils';

const DONUT_COLORS = ['#3B82F6', '#10B981', '#06B6D4', '#F59E0B', '#8B5CF6', '#1E293B', '#EC4899', '#64748B'];

export const Dashboard: React.FC = () => {
  const navigate = useNavigate();
  const {
    user,
    accounts,
    transactions,
    netWorth,
    monthlyIncome,
    monthlyExpenses,
    savingsRate,
    financialHealth,
    analyticsOverview,
    financialHealthOverview,
    goals,
    insights,
    setIsAddTransactionOpen,
    setIsAddGoalOpen,
    setIsImportModalOpen,
    setIsChatOpen,
  } = useFinance();

  const hasLiveData = accounts.length > 0 || transactions.length > 0 || (analyticsOverview?.trend?.length ?? 0) > 0;

  // Dynamic Cash flow data from live analytics (empty when no data)
  const cashFlowData = useMemo(() => {
    if (analyticsOverview?.trend && analyticsOverview.trend.length > 0) {
      return analyticsOverview.trend.map((t) => {
        const monthLabel = t.period.length === 10
          ? new Date(t.period).toLocaleDateString('en-US', { month: 'short', day: 'numeric' })
          : t.period.length === 7
          ? new Date(`${t.period}-01`).toLocaleDateString('en-US', { month: 'short' })
          : t.period;
        return {
          month: monthLabel,
          income: Number(t.income || 0),
          expenses: Number(t.expenses || 0),
        };
      });
    }
    return [];
  }, [analyticsOverview]);

  // Dynamic Where Your Money Goes donut data from live analytics (empty when no data)
  const spendingData = useMemo(() => {
    if (analyticsOverview?.spending_by_category && analyticsOverview.spending_by_category.length > 0) {
      return analyticsOverview.spending_by_category.map((cat, idx) => ({
        name: cat.category,
        value: Number(cat.amount),
        percentage: `${Number(cat.percentage).toFixed(0)}%`,
        color: DONUT_COLORS[idx % DONUT_COLORS.length],
      }));
    }
    return [];
  }, [analyticsOverview]);

  const liveTotalExpenses = analyticsOverview?.summary?.total_expenses != null
    ? Number(analyticsOverview.summary.total_expenses)
    : monthlyExpenses;


  // SVG Sparkline helper
  const Sparkline = ({ points, color }: { points: number[]; color: string }) => {
    const min = Math.min(...points);
    const max = Math.max(...points);
    const range = max - min || 1;
    const width = 56;
    const height = 20;
    const path = points
      .map((p, i) => {
        const x = (i / (points.length - 1)) * width;
        const y = height - ((p - min) / range) * (height - 4) - 2;
        return `${i === 0 ? 'M' : 'L'} ${x} ${y}`;
      })
      .join(' ');

    return (
      <svg width={width} height={height} className="overflow-visible shrink-0 hidden xs:block">
        <path
          d={path}
          fill="none"
          stroke={color}
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  };

  return (
    <div className="space-y-4 sm:space-y-6">
      {/* Header Greeting */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 flex items-center gap-1.5">
            Good morning, {user.name.split(' ')[0]} ☀️
          </h1>
          <p className="text-[11px] sm:text-xs text-slate-500 mt-0.5">
            A little progress each day goes a long way.
          </p>
        </div>
      </div>

      {/* 4 Metric Cards: 2-Column Grid on mobile (360-430px), 4-Cols on Desktop */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 sm:gap-4">
        {/* Net Worth */}
        <div className="card-fintech p-3 sm:p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <div className="flex h-6 w-6 sm:h-7 sm:w-7 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
                <ShieldCheck className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              </div>
              <span className="text-[11px] sm:text-xs font-semibold text-slate-500 truncate">
                Net Worth
              </span>
            </div>
            <Sparkline points={[10.5, 10.8, 11.2, 11.6, 12.1, 12.4]} color="#10B981" />
          </div>
          <div className="mt-2">
            <div className="text-base sm:text-xl font-bold text-slate-900 tracking-tight font-numeric truncate">
              {formatCurrency(netWorth)}
            </div>
            <div className="flex items-center gap-1 text-[10px] sm:text-[11px] font-semibold text-slate-500 mt-0.5">
              <span>{hasLiveData ? 'Live ledger balance' : 'Add an account to start'}</span>
            </div>
          </div>
        </div>

        {/* Monthly Income */}
        <div className="card-fintech p-3 sm:p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <div className="flex h-6 w-6 sm:h-7 sm:w-7 items-center justify-center rounded-lg bg-emerald-50 text-emerald-700">
                <ArrowUpRight className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              </div>
              <span className="text-[11px] sm:text-xs font-semibold text-slate-500 truncate">
                Income
              </span>
            </div>
            <Sparkline points={[80, 82, 82, 85, 85, 85]} color="#10B981" />
          </div>
          <div className="mt-2">
            <div className="text-base sm:text-xl font-bold text-slate-900 tracking-tight font-numeric truncate">
              {formatCurrency(monthlyIncome)}
            </div>
            <div className="flex items-center gap-1 text-[10px] sm:text-[11px] font-semibold text-slate-500 mt-0.5">
              <span>{hasLiveData ? 'This period' : 'No income recorded'}</span>
            </div>
          </div>
        </div>

        {/* Monthly Expenses */}
        <div className="card-fintech p-3 sm:p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <div className="flex h-6 w-6 sm:h-7 sm:w-7 items-center justify-center rounded-lg bg-rose-50 text-rose-600">
                <ArrowDownLeft className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
              </div>
              <span className="text-[11px] sm:text-xs font-semibold text-slate-500 truncate">
                Expenses
              </span>
            </div>
            <Sparkline points={[51, 53.5, 58, 52, 56, 54.2]} color="#EF4444" />
          </div>
          <div className="mt-2">
            <div className="text-base sm:text-xl font-bold text-slate-900 tracking-tight font-numeric truncate">
              {formatCurrency(monthlyExpenses)}
            </div>
            <div className="flex items-center gap-1 text-[10px] sm:text-[11px] font-semibold text-slate-500 mt-0.5">
              <span>{hasLiveData ? 'This period' : 'No expenses recorded'}</span>
            </div>
          </div>
        </div>

        {/* Savings Rate */}
        <div className="card-fintech p-3 sm:p-4 flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <div className="flex h-6 w-6 sm:h-7 sm:w-7 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
                <span className="text-[10px] sm:text-xs font-bold">%</span>
              </div>
              <span className="text-[11px] sm:text-xs font-semibold text-slate-500 truncate">
                Savings Rate
              </span>
            </div>
            <Sparkline points={[22, 23, 20, 24, 26, 28]} color="#14B8A6" />
          </div>
          <div className="mt-2">
            <div className="text-base sm:text-xl font-bold text-slate-900 tracking-tight font-numeric truncate">
              {savingsRate}%
            </div>
            <div className="flex items-center gap-1 text-[10px] sm:text-[11px] font-semibold text-emerald-600 mt-0.5">
              <TrendingUp className="h-3 w-3 shrink-0" />
              <span>+2.4%</span>
              <span className="hidden sm:inline text-slate-400 font-normal">vs last month</span>
            </div>
          </div>
        </div>
      </div>

      {/* Main Grid: Single Column on Mobile, 12 Columns on lg+ */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
        {/* Left Section: Financial Health + Cash Flow + Donut + Goals */}
        <div className="lg:col-span-8 space-y-4 sm:space-y-5 min-w-0">
          {/* Row 1: Financial Health & Cash Flow */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 sm:gap-5">
            {/* Financial Health Card */}
            <div className="card-fintech p-4 sm:p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5">
                    <h3 className="text-xs sm:text-sm font-bold text-slate-900">Financial Health</h3>
                    <Info className="h-3.5 w-3.5 text-slate-400" />
                  </div>
                  <button
                    onClick={() => navigate('/financial-health')}
                    className="flex items-center gap-1 text-[11px] sm:text-xs font-semibold text-slate-500 hover:text-teal-700 transition-colors"
                  >
                    <span>Full Report</span>
                    <ArrowRight className="h-3 w-3" />
                  </button>
                </div>

                {/* Score Gauge & Subtitle */}
                {(() => {
                  const hasHealth = Boolean(financialHealthOverview && hasLiveData);
                  const score = hasHealth ? Math.round(Number(financialHealthOverview?.health_score ?? 0)) : 0;
                  const statusLabel = hasHealth
                    ? score >= 75
                      ? 'Strong Health'
                      : score >= 50
                      ? 'Good Progress'
                      : 'Needs Attention'
                    : 'No Data Yet';
                  const pillars = hasHealth && financialHealthOverview
                    ? [
                        { label: 'Savings Rate', value: Math.min(100, Math.max(0, Math.round(Number(financialHealthOverview.savings_rate?.value ?? 0) * 3))), color: 'bg-teal-700' },
                        { label: 'Expense Control', value: Math.min(100, Math.max(0, Math.round(100 - Number(financialHealthOverview.expense_ratio?.value ?? 0)))), color: 'bg-teal-600' },
                        { label: 'Debt Management', value: Math.min(100, Math.max(0, Math.round(100 - Number(financialHealthOverview.debt_to_income?.value ?? 0)))), color: 'bg-amber-500' },
                        { label: 'Emergency Fund', value: Math.min(100, Math.max(0, Math.round(Number(financialHealthOverview.emergency_fund_months?.value ?? 0) * 16))), color: 'bg-amber-400' },
                      ]
                    : [];
                  return (
                    <>
                      <div className="mt-3.5 flex items-center gap-3 sm:gap-4">
                        <div className="relative flex h-20 w-20 sm:h-24 sm:w-24 shrink-0 items-center justify-center">
                          <svg className="h-full w-full transform -rotate-90" viewBox="0 0 36 36">
                            <path
                              className="text-slate-100"
                              strokeWidth="3.5"
                              stroke="currentColor"
                              fill="none"
                              d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                            />
                            <path
                              className="text-teal-600"
                              strokeDasharray={`${score}, 100`}
                              strokeWidth="3.5"
                              strokeLinecap="round"
                              stroke="currentColor"
                              fill="none"
                              d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                            />
                          </svg>
                          <div className="absolute flex flex-col items-center">
                            <span className="text-xl sm:text-2xl font-black text-slate-900 font-numeric">{score}</span>
                            <span className="text-[9px] font-semibold text-slate-400 -mt-1">/ 100</span>
                          </div>
                        </div>

                        <div className="min-w-0 flex-1">
                          <h4 className="text-xs sm:text-sm font-bold text-teal-800">{statusLabel}</h4>
                          <p className="mt-0.5 text-[11px] sm:text-xs text-slate-500 leading-relaxed">
                            {hasHealth
                              ? 'Calculated live from your accounts, cash flow, and debt.'
                              : 'Add accounts or transactions to compute your live financial health score.'}
                          </p>
                        </div>
                      </div>

                      {pillars.length > 0 && (
                        <div className="mt-4 space-y-2">
                          {pillars.map((p) => (
                            <div key={p.label} className="flex items-center justify-between text-[11px] sm:text-xs gap-2 sm:gap-3">
                              <span className="text-slate-600 font-medium truncate flex-1 min-w-0">{p.label}</span>
                              <div className="w-24 sm:w-32 bg-slate-100 rounded-full h-1.5 sm:h-2 overflow-hidden shrink-0">
                                <div className={cn("h-full rounded-full", p.color)} style={{ width: `${p.value}%` }} />
                              </div>
                              <span className="text-slate-700 font-bold w-5 sm:w-6 text-right font-numeric">{p.value}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </>
                  );
                })()}
              </div>
            </div>

            {/* Cash Flow Card */}
            <div className="card-fintech p-4 sm:p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-xs sm:text-sm font-bold text-slate-900">Cash Flow</h3>
                  <div className="flex items-center gap-2 text-[10px] sm:text-[11px] font-medium text-slate-500">
                    <span className="flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-teal-600" /> Income
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="h-2 w-2 rounded-full bg-slate-800" /> Expense
                    </span>
                  </div>
                </div>

                {/* Responsive Cash Flow Chart */}
                <div className="h-48 sm:h-56 mt-3 sm:mt-4">
                  {cashFlowData.length === 0 ? (
                    <div className="flex h-full flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 p-4 text-center">
                      <p className="text-xs font-semibold text-slate-700">No cash flow data yet</p>
                      <p className="text-[11px] text-slate-500 mt-1">Add a transaction or import a bank statement to see your real cash flow.</p>
                      <div className="mt-3 flex gap-2">
                        <button
                          onClick={() => setIsAddTransactionOpen(true)}
                          className="rounded-xl bg-teal-700 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-teal-800"
                        >
                          + Add Entry
                        </button>
                        <button
                          onClick={() => setIsImportModalOpen(true)}
                          className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Import CSV
                        </button>
                      </div>
                    </div>
                  ) : (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={cashFlowData} margin={{ top: 10, right: 0, left: -25, bottom: 0 }}>
                        <XAxis dataKey="month" tickLine={false} axisLine={false} tick={{ fontSize: 10, fill: '#64748B' }} />
                        <YAxis
                          tickLine={false}
                          axisLine={false}
                          tick={{ fontSize: 9, fill: '#94A3B8' }}
                          tickFormatter={(v) => `₹${v / 1000}k`}
                        />
                        <Tooltip
                          formatter={(val: number) => [`₹${val.toLocaleString()}`, '']}
                          contentStyle={{ borderRadius: '12px', border: '1px solid #E2E8F0', fontSize: '11px' }}
                        />
                        <Bar dataKey="income" fill="#0D9488" radius={[3, 3, 0, 0]} maxBarSize={12} />
                        <Bar dataKey="expenses" fill="#1E293B" radius={[3, 3, 0, 0]} maxBarSize={12} />
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Row 2: Where Your Money Goes + Your Goals */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 sm:gap-5">
            {/* Where Your Money Goes Donut */}
            <div className="card-fintech p-4 sm:p-5">
              <div className="flex items-center justify-between">
                <h3 className="text-xs sm:text-sm font-bold text-slate-900">Where Your Money Goes</h3>
                <span className="text-[10px] sm:text-xs font-semibold text-slate-500 border border-slate-200 rounded-lg px-2 py-0.5 bg-slate-50">
                  This month
                </span>
              </div>

              {spendingData.length === 0 ? (
                <div className="mt-4 flex h-40 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50/60 p-4 text-center">
                  <p className="text-xs font-semibold text-slate-700">No expenses recorded for this period</p>
                  <p className="text-[11px] text-slate-500 mt-1">Your real category breakdown will appear here automatically.</p>
                </div>
              ) : (
                <div className="mt-3 sm:mt-4 flex flex-col sm:flex-row items-center gap-3 sm:gap-6">
                  {/* Donut Chart */}
                  <div className="relative h-36 w-36 sm:h-40 sm:w-40 shrink-0 flex items-center justify-center">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={spendingData}
                          dataKey="value"
                          nameKey="name"
                          innerRadius={44}
                          outerRadius={58}
                          paddingAngle={3}
                          stroke="none"
                        >
                          {spendingData.map((entry, index) => (
                            <Cell key={`cell-${index}`} fill={entry.color} />
                          ))}
                        </Pie>
                      </PieChart>
                    </ResponsiveContainer>
                    <div className="absolute text-center">
                      <span className="text-xs sm:text-sm font-bold text-slate-900 font-numeric">{formatCurrency(liveTotalExpenses)}</span>
                      <span className="block text-[9px] text-slate-400 font-medium">Total Spent</span>
                    </div>
                  </div>

                  {/* Legend list */}
                  <div className="flex-1 min-w-0 w-full space-y-1.5">
                    {spendingData.map((item) => (
                      <div
                        key={item.name}
                        className="flex items-center justify-between gap-2 text-[11px] sm:text-xs"
                      >
                        <div className="flex items-center gap-1.5 min-w-0 truncate">
                          <span
                            className="h-2 w-2 rounded-full shrink-0"
                            style={{ backgroundColor: item.color }}
                          />
                          <span className="text-slate-600 font-medium truncate">{item.name}</span>
                        </div>
                        <div className="flex items-center gap-2 shrink-0 font-numeric">
                          <span className="text-slate-400 text-[10px] font-medium">{item.percentage}</span>
                          <span className="text-slate-900 font-bold">₹{item.value.toLocaleString()}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Your Goals */}
            <div className="card-fintech p-4 sm:p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-xs sm:text-sm font-bold text-slate-900">Your Goals</h3>
                  <button
                    onClick={() => navigate('/goals')}
                    className="flex items-center gap-1 text-[11px] sm:text-xs font-semibold text-slate-500 hover:text-teal-700 transition-colors"
                  >
                    <span>View all</span>
                    <ArrowRight className="h-3 w-3" />
                  </button>
                </div>

                <div className="mt-3 space-y-2.5">
                  {goals.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/60 p-4 text-center">
                      <p className="text-xs font-semibold text-slate-700">No financial goals yet</p>
                      <p className="text-[11px] text-slate-500 mt-1">Create a goal to track your savings progress.</p>
                    </div>
                  ) : (
                    goals.slice(0, 2).map((g) => {
                      const targetAmt = Number(g.target_amount || 0);
                      const currentAmt = Number(g.current_amount || 0);
                      const pct = targetAmt > 0 ? Math.min(100, Math.round((currentAmt / targetAmt) * 100)) : 0;
                      return (
                        <div key={g.id} className="rounded-xl border border-slate-100 bg-slate-50/50 p-2.5 sm:p-3">
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-1.5 min-w-0">
                              <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-teal-100 text-teal-800">
                                <Target className="h-3.5 w-3.5" />
                              </div>
                              <span className="text-xs font-bold text-slate-900 truncate">{g.name}</span>
                            </div>
                            <span className="text-[10px] sm:text-[11px] font-bold text-teal-700">{pct}%</span>
                          </div>
                          <div className="mt-1.5 flex items-center justify-between text-[11px]">
                            <span className="font-bold text-slate-800 font-numeric">
                              {formatCurrency(currentAmt)} / <span className="text-slate-400 font-normal">{formatCurrency(targetAmt)}</span>
                            </span>
                            <span className="text-[10px] text-slate-400">{g.target_date}</span>
                          </div>
                          <div className="mt-1.5 h-1.5 w-full bg-slate-200 rounded-full overflow-hidden">
                            <div className="h-full bg-teal-600 rounded-full" style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>

              <button
                onClick={() => setIsAddGoalOpen(true)}
                className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl border border-dashed border-slate-300 py-2 text-xs font-semibold text-slate-600 hover:border-teal-600 hover:text-teal-700 transition-colors"
              >
                <Plus className="h-3.5 w-3.5" />
                <span>Add New Goal</span>
              </button>
            </div>
          </div>
        </div>

        {/* Right Section: AI Insights + Quick Actions + Quote */}
        <div className="lg:col-span-4 space-y-4 sm:space-y-5 min-w-0">
          {/* Quick Actions 4-Grid on mobile */}
          <div className="card-fintech p-4 sm:p-5">
            <h3 className="text-xs sm:text-sm font-bold text-slate-900">Quick Actions</h3>

            <div className="mt-3 grid grid-cols-2 gap-2">
              <button
                onClick={() => setIsAddTransactionOpen(true)}
                className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white p-2.5 sm:p-3 text-center hover:border-teal-600 hover:bg-teal-50/30 transition-all active:scale-98"
              >
                <Plus className="h-4 w-4 sm:h-5 sm:w-5 text-teal-700" />
                <span className="mt-1 text-[11px] sm:text-xs font-bold text-slate-800">Add Entry</span>
              </button>

              <button
                onClick={() => setIsAddGoalOpen(true)}
                className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white p-2.5 sm:p-3 text-center hover:border-teal-600 hover:bg-teal-50/30 transition-all active:scale-98"
              >
                <Target className="h-4 w-4 sm:h-5 sm:w-5 text-teal-700" />
                <span className="mt-1 text-[11px] sm:text-xs font-bold text-slate-800">Set Goal</span>
              </button>

              <button
                onClick={() => setIsImportModalOpen(true)}
                className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white p-2.5 sm:p-3 text-center hover:border-teal-600 hover:bg-teal-50/30 transition-all active:scale-98"
              >
                <Upload className="h-4 w-4 sm:h-5 sm:w-5 text-teal-700" />
                <span className="mt-1 text-[11px] sm:text-xs font-bold text-slate-800">Import CSV</span>
              </button>

              <button
                onClick={() => setIsChatOpen(true)}
                className="flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white p-2.5 sm:p-3 text-center hover:border-teal-600 hover:bg-teal-50/30 transition-all active:scale-98"
              >
                <MessageSquare className="h-4 w-4 sm:h-5 sm:w-5 text-teal-700" />
                <span className="mt-1 text-[11px] sm:text-xs font-bold text-slate-800">Copilot Chat</span>
              </button>
            </div>
          </div>

          {/* AI Insights Card */}
          <div className="card-fintech p-4 sm:p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs sm:text-sm font-bold text-slate-900 flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-teal-600" /> AI Insights
              </h3>
              <button
                onClick={() => navigate('/ai-report')}
                className="flex items-center gap-1 text-[11px] sm:text-xs font-semibold text-slate-500 hover:text-teal-700 transition-colors"
              >
                <span>View all</span>
                <ArrowRight className="h-3 w-3" />
              </button>
            </div>

            <div className="mt-3 space-y-2.5">
              {insights.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/60 p-4 text-center">
                  <p className="text-xs font-semibold text-slate-700">No AI insights yet</p>
                  <p className="text-[11px] text-slate-500 mt-1">
                    Add transactions or ask FinSage Copilot for personalized insights.
                  </p>
                </div>
              ) : (
                insights.slice(0, 3).map((ins) => (
                  <div
                    key={ins.id}
                    className="flex items-start gap-2.5 rounded-xl border border-slate-100 bg-slate-50/60 p-2.5 sm:p-3 hover:bg-slate-50 transition-colors"
                  >
                    <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-700 mt-0.5">
                      <Sparkles className="h-3.5 w-3.5" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center justify-between">
                        <h4 className="text-[11px] sm:text-xs font-bold text-slate-900 truncate">{ins.title}</h4>
                        <span className="text-[9px] sm:text-[10px] text-slate-400">{ins.timestamp}</span>
                      </div>
                      <p className="mt-0.5 text-[10px] sm:text-[11px] text-slate-500 leading-relaxed">
                        {ins.description}
                      </p>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Future Self Simulator CTA */}
          <div className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-[#0F3D39] via-[#0D5C54] to-[#14B8A6] p-4 sm:p-6 text-white shadow-md">
            <div className="relative z-10 space-y-1.5">
              <h3 className="text-sm sm:text-base font-bold tracking-tight text-white">
                See your future. Plan smarter.
              </h3>
              <p className="text-[11px] sm:text-xs text-teal-100 leading-relaxed">
                Simulate where your net worth could be in 5 or 10 years.
              </p>
              <div className="pt-2">
                <button
                  onClick={() => navigate('/future-self')}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-teal-950/80 hover:bg-teal-950 px-3.5 py-2 text-xs font-bold text-white shadow-xs border border-teal-500/30 transition-transform active:scale-95"
                >
                  <span>Try Simulator</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
