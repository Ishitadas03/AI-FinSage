import React, { useState } from 'react';
import {
  TrendingUp,
  Plus,
  Trash2,
  PieChart as PieIcon,
} from 'lucide-react';
import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
} from 'recharts';
import { useFinance } from '@/context/FinanceContext';
import { formatCurrency } from '@/lib/formatters';
import { cn } from '@/lib/utils';
import { toast } from 'sonner';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';

const ALLOCATION_COLORS = ['#0F766E', '#3B82F6', '#F59E0B', '#10B981', '#8B5CF6', '#EC4899'];

export const MarketIntel: React.FC = () => {
  const {
    marketHoldings,
    marketSummary,
    isLoadingMarket,
    createMarketHolding,
    deleteMarketHolding,
    totalPortfolioValue,
    totalPortfolioInvested,
    totalPortfolioPnl,
    totalPortfolioPnlPercent,
  } = useFinance();

  const [assetFilter, setAssetFilter] = useState('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [isAddOpen, setIsAddOpen] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [form, setForm] = useState({
    symbol: '',
    name: '',
    asset_class: 'Stocks',
    quantity: '',
    avg_buy_price: '',
    current_price: '',
    previous_close_price: '',
  });

  const allocationData = (marketSummary?.allocation || []).map((slice, idx) => ({
    name: slice.name,
    value: slice.value,
    percentage: slice.percentage,
    color: ALLOCATION_COLORS[idx % ALLOCATION_COLORS.length],
  }));

  const dayChange = marketSummary?.day_change ?? 0;
  const dayChangePercent = marketSummary?.day_change_percent ?? 0;

  const handleAddHolding = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.symbol.trim() || !form.name.trim() || Number(form.quantity) <= 0) {
      toast.error('Please enter valid symbol, name, and quantity.');
      return;
    }
    setIsSaving(true);
    try {
      await createMarketHolding({
        symbol: form.symbol.trim().toUpperCase(),
        name: form.name.trim(),
        asset_class: form.asset_class,
        quantity: Number(form.quantity),
        avg_buy_price: Number(form.avg_buy_price || 0),
        current_price: Number(form.current_price || 0),
        previous_close_price: form.previous_close_price ? Number(form.previous_close_price) : null,
      });
      toast.success(`Added ${form.symbol.trim().toUpperCase()} to your portfolio.`);
      setIsAddOpen(false);
      setForm({
        symbol: '',
        name: '',
        asset_class: 'Stocks',
        quantity: '',
        avg_buy_price: '',
        current_price: '',
        previous_close_price: '',
      });
    } catch {
      toast.error('Failed to add holding.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleDeleteHolding = async (id: string, symbol: string) => {
    try {
      await deleteMarketHolding(id);
      toast.success(`Removed ${symbol} from portfolio.`);
    } catch {
      toast.error('Failed to remove holding.');
    }
  };

  // Filtered holdings
  const filteredHoldings = marketHoldings.filter((h) => {
    if (assetFilter !== 'All' && h.assetClass !== assetFilter) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      return h.symbol.toLowerCase().includes(q) || h.name.toLowerCase().includes(q);
    }
    return true;
  });

  // Curated Educational News / Market Intelligence
  const marketNews = [
    {
      title: 'RBI Keeps Repo Rate Steady: Favorable Window for Long-Term Home Loan Prepayments',
      source: 'FinSage Macro Intel',
      time: '3 hours ago',
      category: 'Monetary Policy',
    },
    {
      title: 'Nifty 50 Large-Cap Inflows Surge 14% as Retail SIP Participation Hits New High',
      source: 'Capital Market Journal',
      time: '6 hours ago',
      category: 'Equities',
    },
    {
      title: 'Sovereign Gold Bond Tranche Yields vs Physical Gold ETF Cost-Efficiency Breakdown',
      source: 'Wealth Analytics',
      time: '1 day ago',
      category: 'Commodities',
    },
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 flex items-center gap-2">
            <TrendingUp className="h-6 w-6 text-teal-700" />
            Market Intel & Portfolio Analytics
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Real-time equity valuations, asset allocation balance, and institutional market intelligence.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setIsAddOpen(true)}
            className="flex items-center gap-1.5 rounded-xl bg-teal-700 px-3.5 py-2 text-xs font-bold text-white shadow-sm hover:bg-teal-800 transition-colors"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Add Holding</span>
          </button>
        </div>
      </div>

      {/* Portfolio Overview Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-2.5 sm:gap-4">
        <div className="card-fintech p-3 sm:p-4">
          <span className="text-[11px] sm:text-xs font-semibold text-slate-500">Total Portfolio Value</span>
          <div className="mt-1 sm:mt-2 text-base sm:text-xl font-bold text-slate-900 font-numeric">
            {formatCurrency(totalPortfolioValue)}
          </div>
          <p className="text-[10px] sm:text-[11px] text-slate-400 mt-0.5 sm:mt-1">Live market valuation</p>
        </div>

        <div className="card-fintech p-3 sm:p-4">
          <span className="text-[11px] sm:text-xs font-semibold text-slate-500">Capital Invested</span>
          <div className="mt-1 sm:mt-2 text-base sm:text-xl font-bold text-slate-900 font-numeric">
            {formatCurrency(totalPortfolioInvested)}
          </div>
          <p className="text-[10px] sm:text-[11px] text-slate-400 mt-0.5 sm:mt-1">Net acquisition cost</p>
        </div>

        <div className="card-fintech p-3 sm:p-4">
          <span className="text-[11px] sm:text-xs font-semibold text-slate-500">All-Time Returns</span>
          <div className={cn("mt-1 sm:mt-2 text-base sm:text-xl font-bold font-numeric", totalPortfolioPnl >= 0 ? "text-emerald-700" : "text-rose-600")}>
            {totalPortfolioPnl >= 0 ? '+' : ''}{formatCurrency(totalPortfolioPnl)}
          </div>
          <p className={cn("text-[10px] sm:text-[11px] font-semibold mt-0.5 sm:mt-1", totalPortfolioPnl >= 0 ? "text-emerald-600" : "text-rose-600")}>
            {totalPortfolioPnl >= 0 ? '+' : ''}{totalPortfolioPnlPercent}% Return
          </p>
        </div>

        <div className="card-fintech p-3 sm:p-4">
          <span className="text-[11px] sm:text-xs font-semibold text-slate-500">1-Day Change</span>
          <div className={cn("mt-1 sm:mt-2 text-base sm:text-xl font-bold font-numeric", dayChange >= 0 ? "text-emerald-700" : "text-rose-600")}>
            {dayChange >= 0 ? '+' : ''}{formatCurrency(dayChange)}
          </div>
          <p className={cn("text-[10px] sm:text-[11px] font-semibold mt-0.5 sm:mt-1", dayChange >= 0 ? "text-emerald-600" : "text-rose-600")}>
            {dayChange >= 0 ? '+' : ''}{dayChangePercent}% Today
          </p>
        </div>
      </div>

      {/* 2-Column: Holdings Table (8 cols) + Asset Allocation Donut (4 cols) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Holdings Table */}
        <div className="lg:col-span-8 card-fintech p-4 sm:p-5 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Your Investment Holdings</h3>
              <p className="text-xs text-slate-400">Persisted in your workspace portfolio ledger</p>
            </div>

            <div className="flex items-center gap-2 text-xs flex-wrap">
              <select
                value={assetFilter}
                onChange={(e) => setAssetFilter(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-slate-700 focus:outline-none"
              >
                <option value="All">All Assets</option>
                <option value="Stocks">Stocks</option>
                <option value="Mutual Funds">Mutual Funds</option>
                <option value="Gold">Gold</option>
                <option value="Fixed Deposit">Fixed Deposit</option>
              </select>

              <input
                type="text"
                placeholder="Search symbol..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs text-slate-900 focus:bg-white focus:outline-none flex-1 sm:flex-initial sm:w-40"
              />
            </div>
          </div>

          {isLoadingMarket ? (
            <div className="py-10 text-center text-xs text-slate-400">Loading portfolio holdings...</div>
          ) : filteredHoldings.length === 0 ? (
            <div className="py-10 text-center space-y-2">
              <p className="text-xs font-semibold text-slate-600">No investment holdings recorded yet.</p>
              <button
                onClick={() => setIsAddOpen(true)}
                className="inline-flex items-center gap-1 rounded-lg bg-teal-50 px-3 py-1.5 text-xs font-bold text-teal-800 hover:bg-teal-100"
              >
                <Plus className="h-3.5 w-3.5" /> Add your first holding
              </button>
            </div>
          ) : (
            <>
              {/* Mobile Holdings Card List (Hidden on desktop) */}
              <div className="block md:hidden divide-y divide-slate-100">
                {filteredHoldings.map((h) => (
                  <div key={h.id} className="py-3 first:pt-0 last:pb-0 space-y-2">
                    <div className="flex items-start justify-between">
                      <div>
                        <span className="font-bold text-slate-900 text-xs">{h.symbol}</span>
                        <span className="block text-[10px] text-slate-400 truncate max-w-[180px]">{h.name}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[9px] font-medium text-slate-700">
                          {h.assetClass}
                        </span>
                        <button
                          onClick={() => handleDeleteHolding(h.id, h.symbol)}
                          className="text-slate-400 hover:text-rose-600 p-1"
                          title="Delete holding"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-2 text-[11px] bg-slate-50/70 p-2 rounded-lg">
                      <div>
                        <span className="text-[10px] text-slate-400 block">Current LTP</span>
                        <span className="font-semibold text-slate-800 font-numeric">₹{h.currentPrice.toLocaleString()}</span>
                      </div>
                      <div className="text-right">
                        <span className="text-[10px] text-slate-400 block">Holding Value</span>
                        <span className="font-bold text-slate-900 font-numeric">{formatCurrency(h.currentValue)}</span>
                      </div>
                      <div className="col-span-2 pt-1 border-t border-slate-100 flex items-center justify-between">
                        <span className="text-[10px] text-slate-400">Total Gain / Loss</span>
                        <span className={cn("font-bold font-numeric", h.pnl >= 0 ? 'text-emerald-700' : 'text-rose-600')}>
                          {h.pnl >= 0 ? '+' : ''}{formatCurrency(h.pnl)} ({h.pnlPercent}%)
                        </span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>

              {/* Desktop Table */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-slate-100 text-slate-400 font-semibold">
                      <th className="py-2.5 px-3">Asset</th>
                      <th className="py-2.5 px-3">Type</th>
                      <th className="py-2.5 px-3 text-right">Qty</th>
                      <th className="py-2.5 px-3 text-right">Avg Price</th>
                      <th className="py-2.5 px-3 text-right">Current LTP</th>
                      <th className="py-2.5 px-3 text-right">Holding Value</th>
                      <th className="py-2.5 px-3 text-right">Total Gain</th>
                      <th className="py-2.5 px-2 text-right"></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredHoldings.map((h) => (
                      <tr key={h.id} className="hover:bg-slate-50/70 transition-colors">
                        <td className="py-3 px-3">
                          <div className="font-bold text-slate-900">{h.symbol}</div>
                          <div className="text-[10px] text-slate-400 truncate max-w-[140px]">{h.name}</div>
                        </td>
                        <td className="py-3 px-3">
                          <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-700">
                            {h.assetClass}
                          </span>
                        </td>
                        <td className="py-3 px-3 text-right font-numeric text-slate-600">{h.quantity}</td>
                        <td className="py-3 px-3 text-right font-numeric text-slate-600">
                          ₹{h.avgBuyPrice.toLocaleString()}
                        </td>
                        <td className="py-3 px-3 text-right font-numeric font-semibold text-slate-900">
                          ₹{h.currentPrice.toLocaleString()}
                        </td>
                        <td className="py-3 px-3 text-right font-numeric font-bold text-slate-900">
                          {formatCurrency(h.currentValue)}
                        </td>
                        <td className="py-3 px-3 text-right font-numeric font-bold">
                          <span className={h.pnl >= 0 ? 'text-emerald-700' : 'text-rose-600'}>
                            {h.pnl >= 0 ? '+' : ''}{formatCurrency(h.pnl)} ({h.pnlPercent}%)
                          </span>
                        </td>
                        <td className="py-3 px-2 text-right">
                          <button
                            onClick={() => handleDeleteHolding(h.id, h.symbol)}
                            className="text-slate-400 hover:text-rose-600 p-1"
                            title="Delete holding"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>

        {/* Asset Allocation Donut */}
        <div className="lg:col-span-4 space-y-6">
          <div className="card-fintech p-5">
            <h3 className="text-sm font-bold text-slate-900">Asset Allocation</h3>
            <p className="text-xs text-slate-400">Computed from your active holdings</p>

            {allocationData.length === 0 ? (
              <div className="py-12 text-center text-xs text-slate-400">
                <PieIcon className="h-8 w-8 mx-auto mb-2 text-slate-300" />
                Add holdings to visualize your live asset allocation.
              </div>
            ) : (
              <>
                <div className="relative h-48 w-full mt-3 flex items-center justify-center">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={allocationData}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={50}
                        outerRadius={68}
                        paddingAngle={3}
                        stroke="none"
                      >
                        {allocationData.map((entry, index) => (
                          <Cell key={`cell-${index}`} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(val: number) => [`₹${val.toLocaleString()}`, '']} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="absolute text-center">
                    <span className="text-xs font-bold text-slate-900">{allocationData.length} Classes</span>
                    <span className="block text-[9px] text-slate-400">Diversified</span>
                  </div>
                </div>

                <div className="space-y-1.5 text-xs mt-3">
                  {allocationData.map((item) => (
                    <div key={item.name} className="flex items-center justify-between">
                      <div className="flex items-center gap-1.5">
                        <span className="h-2 w-2 rounded-full" style={{ backgroundColor: item.color }} />
                        <span className="text-slate-600 font-medium text-[11px]">{item.name}</span>
                      </div>
                      <span className="font-bold text-slate-900 font-numeric text-[11px]">
                        {formatCurrency(item.value)} ({item.percentage}%)
                      </span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>

          {/* Educational Market Intel */}
          <div className="card-fintech p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Curated Market Intel</h3>
            <div className="space-y-3">
              {marketNews.map((news, idx) => (
                <div key={idx} className="space-y-1 pb-2 border-b border-slate-100 last:border-0 text-xs">
                  <span className="text-[10px] font-bold text-teal-800 bg-teal-50 px-1.5 py-0.5 rounded">
                    {news.category}
                  </span>
                  <h4 className="font-semibold text-slate-900 leading-snug hover:text-teal-700 cursor-pointer">
                    {news.title}
                  </h4>
                  <p className="text-[10px] text-slate-400">{news.source} • {news.time}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Add Holding Modal */}
      <Dialog open={isAddOpen} onOpenChange={setIsAddOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Add Investment Holding</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleAddHolding} className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-semibold text-slate-700">Symbol</label>
                <input
                  type="text"
                  required
                  value={form.symbol}
                  onChange={(e) => setForm({ ...form, symbol: e.target.value })}
                  placeholder="e.g. NIFTYBEES"
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Asset Class</label>
                <select
                  value={form.asset_class}
                  onChange={(e) => setForm({ ...form, asset_class: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                >
                  <option value="Stocks">Stocks</option>
                  <option value="Mutual Funds">Mutual Funds</option>
                  <option value="Gold">Gold</option>
                  <option value="Fixed Deposit">Fixed Deposit</option>
                  <option value="ETF">ETF</option>
                  <option value="Other">Other</option>
                </select>
              </div>
            </div>

            <div>
              <label className="font-semibold text-slate-700">Asset Name</label>
              <input
                type="text"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Nippon India Nifty 50 BeES"
                className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-semibold text-slate-700">Quantity</label>
                <input
                  type="number"
                  step="any"
                  min="0.000001"
                  required
                  value={form.quantity}
                  onChange={(e) => setForm({ ...form, quantity: e.target.value })}
                  placeholder="100"
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Avg Buy Price (₹)</label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  required
                  value={form.avg_buy_price}
                  onChange={(e) => setForm({ ...form, avg_buy_price: e.target.value })}
                  placeholder="240"
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="font-semibold text-slate-700">Current Price (₹)</label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  required
                  value={form.current_price}
                  onChange={(e) => setForm({ ...form, current_price: e.target.value })}
                  placeholder="265"
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
              <div>
                <label className="font-semibold text-slate-700">Prev Close (₹, optional)</label>
                <input
                  type="number"
                  step="any"
                  min="0"
                  value={form.previous_close_price}
                  onChange={(e) => setForm({ ...form, previous_close_price: e.target.value })}
                  placeholder="260"
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={isSaving}
              className="w-full rounded-xl bg-teal-700 py-2.5 text-xs font-bold text-white hover:bg-teal-800 disabled:opacity-50"
            >
              {isSaving ? 'Saving...' : 'Save Holding'}
            </button>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
};
