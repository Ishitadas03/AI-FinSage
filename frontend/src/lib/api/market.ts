import { apiClient } from './client';

export interface HoldingPayload {
  symbol: string;
  name: string;
  asset_class: string;
  quantity: number;
  avg_buy_price: number;
  current_price: number;
  previous_close_price?: number | null;
  notes?: string | null;
}

export interface HoldingItem {
  id: string;
  symbol: string;
  name: string;
  asset_class: string;
  quantity: number;
  avg_buy_price: number;
  current_price: number;
  previous_close_price?: number | null;
  invested_value: number;
  current_value: number;
  pnl: number;
  pnl_percent: number;
  day_change: number;
  notes?: string | null;
}

export interface AllocationSlice {
  name: string;
  value: number;
  percentage: number;
}

export interface PortfolioSummaryResponse {
  holdings: HoldingItem[];
  total_invested: number;
  total_value: number;
  total_pnl: number;
  total_pnl_percent: number;
  day_change: number;
  day_change_percent: number;
  allocation: AllocationSlice[];
}

export const marketApi = {
  async listHoldings(): Promise<PortfolioSummaryResponse> {
    const res = await apiClient.get<PortfolioSummaryResponse>('/market/holdings');
    return res.data;
  },

  async createHolding(payload: HoldingPayload): Promise<HoldingItem> {
    const res = await apiClient.post<HoldingItem>('/market/holdings', payload);
    return res.data;
  },

  async updateHolding(id: string, payload: Partial<HoldingPayload>): Promise<HoldingItem> {
    const res = await apiClient.patch<HoldingItem>(`/market/holdings/${id}`, payload);
    return res.data;
  },

  async deleteHolding(id: string): Promise<void> {
    await apiClient.delete(`/market/holdings/${id}`);
  },
};
