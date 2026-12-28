import { apiClient } from './client';

export interface OrganizationItem {
  id: string;
  name: string;
  slug: string;
  is_personal: boolean;
  created_at: string;
  role: string;
}

export interface MembershipItem {
  id: string;
  user_id: string;
  organization_id: string;
  role: string;
  email?: string | null;
  full_name?: string | null;
  created_at: string;
}

export interface SubscriptionInfo {
  id: string;
  organization_id: string;
  plan: 'free' | 'pro' | 'business' | string;
  status: string;
  current_period_end?: string | null;
}

export interface UsageSummary {
  organization_id: string;
  plan: string;
  period: string;
  limits: {
    max_accounts: number;
    max_members: number;
    monthly_imports: number;
    monthly_copilot_messages: number;
  };
  usage: {
    accounts: number;
    members: number;
    bank_import: number;
    copilot_chat: number;
  };
}

export const saasApi = {
  listOrganizations: async (): Promise<OrganizationItem[]> => {
    const res = await apiClient.get<OrganizationItem[]>('/organizations');
    return res.data;
  },
  createOrganization: async (name: string): Promise<OrganizationItem> => {
    const res = await apiClient.post<OrganizationItem>('/organizations', { name });
    return res.data;
  },
  listMembers: async (orgId: string): Promise<MembershipItem[]> => {
    const res = await apiClient.get<MembershipItem[]>(`/organizations/${orgId}/members`);
    return res.data;
  },
  addMember: async (orgId: string, email: string, role: string): Promise<MembershipItem> => {
    const res = await apiClient.post<MembershipItem>(`/organizations/${orgId}/members`, { email, role });
    return res.data;
  },
  getSubscription: async (): Promise<SubscriptionInfo> => {
    const res = await apiClient.get<SubscriptionInfo>('/billing/subscription');
    return res.data;
  },
  getUsage: async (): Promise<UsageSummary> => {
    const res = await apiClient.get<UsageSummary>('/billing/usage');
    return res.data;
  },
  createCheckout: async (plan: 'pro' | 'business', successUrl: string, cancelUrl: string): Promise<{ checkout_url: string; session_id: string }> => {
    const res = await apiClient.post<{ checkout_url: string; session_id: string }>('/billing/checkout', {
      plan,
      success_url: successUrl,
      cancel_url: cancelUrl,
    });
    return res.data;
  },
  createPortal: async (returnUrl: string): Promise<{ portal_url: string }> => {
    const res = await apiClient.post<{ portal_url: string }>('/billing/portal', {
      return_url: returnUrl,
    });
    return res.data;
  },
};
