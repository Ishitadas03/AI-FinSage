import { apiClient } from './client';

export interface SupportTicketCreatePayload {
  subject: string;
  category: string;
  message: string;
}

export interface SupportTicketItem {
  id: string;
  ticket_number: string;
  subject: string;
  category: string;
  message: string;
  status: string;
  created_at: string;
}

export const supportApi = {
  async listTickets(): Promise<SupportTicketItem[]> {
    const res = await apiClient.get<SupportTicketItem[]>('/support/tickets');
    return res.data;
  },

  async createTicket(payload: SupportTicketCreatePayload): Promise<SupportTicketItem> {
    const res = await apiClient.post<SupportTicketItem>('/support/tickets', payload);
    return res.data;
  },
};
