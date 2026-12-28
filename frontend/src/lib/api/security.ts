import { apiClient } from './client';

export interface SecurityAlertItem {
  id: string;
  transaction_id?: string | null;
  title: string;
  merchant: string;
  amount: number;
  risk_score: number;
  severity: string;
  reason: string;
  status: 'pending' | 'safe' | 'reported';
  resolution_note?: string | null;
  detected_at: string;
  resolved_at?: string | null;
}

export interface SecurityAlertsOverviewResponse {
  alerts: SecurityAlertItem[];
  security_score: number;
  pending_count: number;
  safe_count: number;
  reported_count: number;
}

export interface ScanSummaryResponse {
  scanned_transactions: number;
  new_alerts_created: number;
  overview: SecurityAlertsOverviewResponse;
}

export const securityApi = {
  async listAlerts(): Promise<SecurityAlertsOverviewResponse> {
    const res = await apiClient.get<SecurityAlertsOverviewResponse>('/security/alerts');
    return res.data;
  },

  async scanTransactions(): Promise<ScanSummaryResponse> {
    const res = await apiClient.post<ScanSummaryResponse>('/security/scan');
    return res.data;
  },

  async resolveAlert(
    id: string,
    status: 'safe' | 'reported',
    resolutionNote?: string
  ): Promise<SecurityAlertItem> {
    const res = await apiClient.post<SecurityAlertItem>(`/security/alerts/${id}/resolve`, {
      status,
      resolution_note: resolutionNote,
    });
    return res.data;
  },
};
