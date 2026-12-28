import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import {
  Budget,
  Goal,
  Loan,
  SecurityAlert,
  MarketHolding,
  MarketIndex,
  AIInsight,
  FinancialHealth,
  UserProfile,
  NotificationItem,
  ChatMessage,
} from '@/types';
import { AuthUser } from '@/types/auth';
import { Account, AccountCreate, AccountUpdate } from '@/types/account';
import {
  ApiTransaction,
  TransactionCreate,
  TransactionFilterParams,
  TransactionPaginatedResponse,
  TransactionUpdate,
} from '@/types/transaction';
import {
  ApiBudget,
  BudgetCreate,
  BudgetFilterParams,
  BudgetUpdate,
} from '@/types/budget';
import { authApi } from '@/lib/api/auth';
import { accountsApi } from '@/lib/api/accounts';
import { transactionsApi } from '@/lib/api/transactions';
import { budgetsApi } from '@/lib/api/budgets';
import { goalsApi } from '@/lib/api/goals';
import { loansApi } from '@/lib/api/loans';
import { bankImportApi } from '@/lib/api/bankImport';
import { tokenStorage } from '@/lib/api/tokenStorage';
import {
  saasApi,
  OrganizationItem,
  SubscriptionInfo,
  UsageSummary,
} from '@/lib/api/saas';
import { getApiErrorMessage, hasAuthTokenGetter, setOnUnauthorizedCallback } from '@/lib/api/client';
import { marketApi, HoldingPayload, PortfolioSummaryResponse } from '@/lib/api/market';
import { securityApi } from '@/lib/api/security';

const hasActiveSession = (): boolean =>
  Boolean(
    tokenStorage.hasSession() ||
      hasAuthTokenGetter() ||
      (typeof window !== 'undefined' && Boolean((window as unknown as { Clerk?: { session?: unknown } }).Clerk?.session))
  );
import { useAuth, useUser, useClerk } from '@clerk/react';
import {
  BankStatementCommitParams,
  BankStatementImportCommitResponse,
  BankStatementPreviewResponse,
} from '@/types/bankStatement';
import {
  ApiGoal,
  GoalContribution,
  GoalCreate,
  GoalFilterParams,
  GoalUpdate,
} from '@/types/goal';
import {
  ApiLoan,
  LoanCreate,
  LoanUpdate,
  DebtStressAnalysisResponse,
} from '@/types/loan';
import {
  AnalyticsOverviewResponse,
  AnalyticsQueryParams,
} from '@/types/analytics';
import {
  FinancialHealthOverviewResponse,
  FinancialHealthQueryParams,
} from '@/types/financialHealth';
import {
  AmortizationRequest,
  AmortizationScheduleResponse,
} from '@/types/amortization';
import {
  RecurringBill,
  RecurringBillCreateRequest,
  RecurringBillListResponse,
  RecurringBillPaymentResult,
  RecurringBillPostPaymentRequest,
  RecurringBillUpdateRequest,
} from '@/types/recurringBill';
import {
  NotificationItem as ApiNotificationItem,
  NotificationListResponse,
} from '@/types/notification';
import { analyticsApi } from '@/lib/api/analytics';
import { financialHealthApi } from '@/lib/api/financialHealth';
import { emiApi, EmiCalculationRequest, EmiCalculationResponse } from '@/lib/api/emi';
import { recurringBillsApi } from '@/lib/api/recurringBills';
import { notificationsApi } from '@/lib/api/notifications';
import { copilotApi } from '@/lib/api/copilot';
import { synthesizeClientCopilotResponse } from '@/lib/copilotSynthesis';
import { reportsApi } from '@/lib/api/reports';
import { usersApi } from '@/lib/api/users';
import { dataManagementApi } from '@/lib/api/dataManagement';
import {
  ApiUserProfile,
  UserProfileUpdate,
  AuditLogListResponse,
  UserDeleteRequest,
  AccountDeletionResponse,
  UserDataExportResponse,
} from '@/types/dataManagement';
import { MonthlyFinancialReportResponse } from '@/types/monthlyReport';
import { ChatMessageResponse } from '@/types/copilot';

export type AuthStatus = 'idle' | 'loading' | 'authenticated' | 'unauthenticated' | 'error';

interface FinanceContextType {
  // Auth State
  user: UserProfile;
  authUser: AuthUser | null;
  isAuthenticated: boolean;
  authStatus: AuthStatus;
  authError: string | null;
  selectedPeriod: string;
  setSelectedPeriod: (period: string) => void;

  // Real Backend Accounts State & Operations
  accounts: Account[];
  isLoadingAccounts: boolean;
  accountsError: string | null;
  loadAccounts: () => Promise<Account[]>;
  createAccount: (payload: AccountCreate) => Promise<Account>;
  updateAccount: (id: string, payload: AccountUpdate) => Promise<Account>;
  deleteAccount: (id: string) => Promise<boolean>;

  // Real Backend Transactions State & Operations
  transactions: ApiTransaction[];
  transactionsTotal: number;
  transactionsPage: number;
  transactionsPageSize: number;
  transactionsTotalPages: number;
  isLoadingTransactions: boolean;
  transactionsError: string | null;
  activeTransactionFilters: TransactionFilterParams;
  loadTransactions: (filters?: TransactionFilterParams) => Promise<TransactionPaginatedResponse>;
  createTransaction: (payload: TransactionCreate) => Promise<ApiTransaction>;
  updateTransaction: (id: string, payload: TransactionUpdate) => Promise<ApiTransaction>;
  deleteTransaction: (id: string) => Promise<boolean>;
  addTransaction: (tx: TransactionCreate) => Promise<void>;
  editTransaction: (id: string, tx: TransactionUpdate) => Promise<void>;
  importTransactions: (newTxs: TransactionCreate[]) => Promise<void>;
  previewBankStatement: (file: File, previewLimit?: number, maxRows?: number) => Promise<BankStatementPreviewResponse>;
  commitBankStatement: (params: BankStatementCommitParams) => Promise<BankStatementImportCommitResponse>;

  // Derived Financial Metrics
  netWorth: number;
  monthlyIncome: number;
  monthlyExpenses: number;
  savingsRate: number;

  // Real Backend Budgets State & Operations
  budgets: ApiBudget[];
  isLoadingBudgets: boolean;
  budgetsError: string | null;
  loadBudgets: (params?: BudgetFilterParams) => Promise<ApiBudget[]>;
  createBudget: (payload: BudgetCreate) => Promise<ApiBudget>;
  updateBudget: (id: string, payload: BudgetUpdate) => Promise<ApiBudget>;
  deleteBudget: (id: string) => Promise<boolean>;
  addBudget: (budget: any) => Promise<ApiBudget>;
  editBudget: (id: string, budget: any) => Promise<ApiBudget>;

  // Real Backend Goals State & Operations
  goals: ApiGoal[];
  isLoadingGoals: boolean;
  goalsError: string | null;
  loadGoals: (params?: GoalFilterParams) => Promise<ApiGoal[]>;
  createGoal: (payload: GoalCreate) => Promise<ApiGoal>;
  updateGoal: (id: string, payload: GoalUpdate) => Promise<ApiGoal>;
  deleteGoal: (id: string) => Promise<boolean>;
  addFundsToGoal: (goalId: string, amount: number, note?: string) => Promise<GoalContribution>;
  addGoal: (goal: any) => Promise<ApiGoal>;
  editGoal: (id: string, goal: any) => Promise<ApiGoal>;

  // Real Backend Loans & Debt State & Operations
  loans: ApiLoan[];
  isLoadingLoans: boolean;
  loansError: string | null;
  debtStress: DebtStressAnalysisResponse | null;
  isLoadingDebtStress: boolean;
  debtStressError: string | null;
  totalDebt: number;
  totalMonthlyEmi: number;
  emiToIncomeRatio: number;
  loadLoans: () => Promise<ApiLoan[]>;
  createLoan: (payload: LoanCreate) => Promise<ApiLoan>;
  updateLoan: (id: string, payload: LoanUpdate) => Promise<ApiLoan>;
  deleteLoan: (id: string) => Promise<boolean>;
  addLoan: (loan: any) => Promise<ApiLoan>;
  editLoan: (id: string, loan: any) => Promise<ApiLoan>;
  loadDebtStress: () => Promise<DebtStressAnalysisResponse | null>;
  simulatePrepayment: (loanId: string, extraMonthly: number) => {
    interestSaved: number;
    monthsSaved: number;
    newTenureMonths: number;
  };


  // Scam Shield & Security
  securityAlerts: SecurityAlert[];
  securityScore: number;
  isLoadingSecurity: boolean;
  loadSecurityAlerts: () => Promise<void>;
  scanSecurityAlerts: () => Promise<{ scanned_transactions: number; new_alerts_created: number }>;
  markAlertSafe: (id: string) => Promise<void>;
  reportAlert: (id: string, reason?: string) => Promise<void>;

  // Real Backend Analytics State & Operations
  analyticsOverview: AnalyticsOverviewResponse | null;
  isLoadingAnalytics: boolean;
  analyticsError: string | null;
  loadAnalytics: (params?: AnalyticsQueryParams) => Promise<AnalyticsOverviewResponse | null>;

  // Real Backend Financial Health State & Operations
  financialHealthOverview: FinancialHealthOverviewResponse | null;
  isLoadingFinancialHealth: boolean;
  financialHealthError: string | null;
  loadFinancialHealth: (params?: FinancialHealthQueryParams) => Promise<FinancialHealthOverviewResponse | null>;

  // Real Backend EMI & Amortization Operations
  getAmortizationSchedule: (params: AmortizationRequest) => Promise<AmortizationScheduleResponse>;
  calculateEmi: (params: EmiCalculationRequest) => Promise<EmiCalculationResponse>;

  // Financial Health (legacy view-model fallback if needed)
  financialHealth: FinancialHealth;

  // Market Intel
  marketHoldings: MarketHolding[];
  marketIndices: MarketIndex[];
  marketSummary: PortfolioSummaryResponse | null;
  isLoadingMarket: boolean;
  loadMarketHoldings: () => Promise<void>;
  createMarketHolding: (payload: HoldingPayload) => Promise<void>;
  deleteMarketHolding: (id: string) => Promise<void>;
  totalPortfolioValue: number;
  totalPortfolioInvested: number;
  totalPortfolioPnl: number;
  totalPortfolioPnlPercent: number;

  // AI Insights & Reports
  insights: AIInsight[];
  dismissInsight: (id: string) => void;

  // SaaS Workspace, Subscription & Usage State (Phase C)
  organizations: OrganizationItem[];
  activeOrganization: OrganizationItem | null;
  subscription: SubscriptionInfo | null;
  usageSummary: UsageSummary | null;
  loadSaasState: () => Promise<void>;
  switchOrganization: (orgId: string) => void;
  createOrganization: (name: string) => Promise<OrganizationItem>;
  startCheckout: (plan: 'pro' | 'business') => Promise<void>;
  openBillingPortal: () => Promise<void>;

  // Real Backend Recurring Bills State & Operations
  recurringBills: RecurringBill[];
  recurringBillsTotal: number;
  recurringBillsActiveCount: number;
  monthlyCommittedTotal: number;
  isLoadingRecurringBills: boolean;
  recurringBillsError: string | null;
  loadRecurringBills: (status?: string) => Promise<RecurringBillListResponse>;
  createRecurringBill: (payload: RecurringBillCreateRequest) => Promise<RecurringBill>;
  updateRecurringBill: (id: string, payload: RecurringBillUpdateRequest) => Promise<RecurringBill>;
  deleteRecurringBill: (id: string) => Promise<boolean>;
  pauseRecurringBill: (id: string) => Promise<RecurringBill>;
  resumeRecurringBill: (id: string) => Promise<RecurringBill>;
  postRecurringBillPayment: (id: string, payload?: RecurringBillPostPaymentRequest) => Promise<RecurringBillPaymentResult>;
  isAddRecurringBillOpen: boolean;
  setIsAddRecurringBillOpen: (open: boolean) => void;
  editingRecurringBill: RecurringBill | null;
  setEditingRecurringBill: (bill: RecurringBill | null) => void;

  // Real Backend Notifications State & Operations
  notifications: ApiNotificationItem[];
  notificationsTotal: number;
  unreadNotificationsCount: number;
  isLoadingNotifications: boolean;
  notificationsError: string | null;
  loadNotifications: (autoGenerate?: boolean) => Promise<NotificationListResponse>;
  markNotificationRead: (id: string) => Promise<void>;
  markAllNotificationsRead: () => Promise<void>;
  deleteNotification: (id: string) => Promise<boolean>;

  // AI Financial Copilot Chat (Phase 4 Grounded)
  chatMessages: ChatMessage[];
  isChatOpen: boolean;
  setIsChatOpen: (open: boolean) => void;
  isLoadingChat: boolean;
  chatError: string | null;
  loadChatHistory: () => Promise<ChatMessage[]>;
  sendChatMessage: (text: string) => Promise<ChatMessage | null>;
  clearChat: () => Promise<void>;

  // Dynamic Monthly Financial Reports (Phase 4 Grounded)
  monthlyReport: MonthlyFinancialReportResponse | null;
  isLoadingMonthlyReport: boolean;
  monthlyReportError: string | null;
  loadMonthlyReport: (month?: string) => Promise<MonthlyFinancialReportResponse | null>;

  // Global Modals & Utilities
  isOnboardingOpen: boolean;
  setIsOnboardingOpen: (open: boolean) => void;
  isAddTransactionOpen: boolean;
  setIsAddTransactionOpen: (open: boolean) => void;
  isAddGoalOpen: boolean;
  setIsAddGoalOpen: (open: boolean) => void;
  isImportModalOpen: boolean;
  setIsImportModalOpen: (open: boolean) => void;
  isSearchOpen: boolean;
  setIsSearchOpen: (open: boolean) => void;

  // Real Auth Operations
  login: (email: string, password?: string, rememberMe?: boolean) => Promise<boolean>;
  register: (email: string, password: string, fullName: string) => Promise<boolean>;
  logout: () => Promise<void>;
  refreshSession: () => Promise<boolean>;
  loadCurrentUser: () => Promise<boolean>;
  clearAuthError: () => void;

  // Real Backend User Profile & Data Management (Phase 5)
  apiProfile: ApiUserProfile | null;
  isLoadingProfile: boolean;
  profileError: string | null;
  loadProfile: () => Promise<ApiUserProfile | null>;
  updateProfile: (profile: Partial<UserProfile>) => Promise<boolean>;
  exportDataJson: () => Promise<UserDataExportResponse>;
  exportDataCsvZip: () => Promise<Blob>;
  loadAuditLogs: (limit?: number, offset?: number) => Promise<AuditLogListResponse>;
  deleteUserAccount: (payload: UserDeleteRequest) => Promise<AccountDeletionResponse>;
  resetAllData: () => void;
}

const FinanceContext = createContext<FinanceContextType | undefined>(undefined);

const GUEST_USER: UserProfile = {
  name: "FinSage User",
  initials: "FU",
  email: "",
  phone: "",
  currency: "INR",
  panNumber: "",
  monthlyIncome: 0,
  riskAppetite: "Moderate",
  joinedDate: "Recently",
};

const mapAuthUserToProfile = (
  authUser: AuthUser,
  savedProfile?: Partial<UserProfile>
): UserProfile => {
  const name = authUser.full_name?.trim() || authUser.email.split('@')[0];
  const initials = name
    .split(' ')
    .filter(Boolean)
    .map((part) => part[0])
    .join('')
    .toUpperCase()
    .slice(0, 2) || 'FS';

  const joinedDate = authUser.created_at
    ? new Date(authUser.created_at).toLocaleDateString('en-US', {
        month: 'long',
        year: 'numeric',
      })
    : 'Recently';

  return {
    name,
    initials,
    email: authUser.email,
    phone: savedProfile?.phone || '',
    currency: savedProfile?.currency || 'INR',
    panNumber: savedProfile?.panNumber || '',
    monthlyIncome: savedProfile?.monthlyIncome ?? 0,
    riskAppetite: savedProfile?.riskAppetite || 'Moderate',
    joinedDate,
    avatarUrl: savedProfile?.avatarUrl,
  };
};






const INITIAL_ACCOUNTS: Account[] = [
  {
    id: "acc-1",
    user_id: "usr-guest",
    name: "HDFC Salary Account",
    account_type: "savings",
    balance: 545000,
    current_balance: 545000,
    credit_limit: null,
    currency: "INR",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-09-01T00:00:00Z",
  },
  {
    id: "acc-2",
    user_id: "usr-guest",
    name: "ICICI Sapphiro Card",
    account_type: "credit_card",
    balance: 18450,
    current_balance: 18450,
    credit_limit: 300000,
    currency: "INR",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-09-01T00:00:00Z",
  },
  {
    id: "acc-3",
    user_id: "usr-guest",
    name: "Zerodha Demat & MF",
    account_type: "investment",
    balance: 515000,
    current_balance: 515000,
    credit_limit: null,
    currency: "INR",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-09-01T00:00:00Z",
  },
  {
    id: "acc-4",
    user_id: "usr-guest",
    name: "SBI Emergency Liquid Fund",
    account_type: "savings",
    balance: 180000,
    current_balance: 180000,
    credit_limit: null,
    currency: "INR",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-09-01T00:00:00Z",
  },
];

const INITIAL_TRANSACTIONS: ApiTransaction[] = [
  {
    id: "tx-1",
    user_id: "usr-guest",
    account_id: "acc-1",
    destination_account_id: null,
    amount: 85000,
    transaction_type: "income",
    category: "salary",
    merchant: "Tech Corp India Pvt Ltd",
    description: "Monthly Salary Credit - September 2026",
    reference: "SAL-SEP2026",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-01T09:00:00Z",
    created_at: "2026-09-01T09:00:00Z",
    updated_at: "2026-09-01T09:00:00Z",
  },
  {
    id: "tx-2",
    user_id: "usr-guest",
    account_id: "acc-2",
    destination_account_id: null,
    amount: 1240,
    transaction_type: "expense",
    category: "food_dining",
    merchant: "Swiggy Gourmet",
    description: "Weekend Dinner Delivery",
    reference: "UPI-9821389",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-02T20:30:00Z",
    created_at: "2026-09-02T20:30:00Z",
    updated_at: "2026-09-02T20:30:00Z",
  },
  {
    id: "tx-3",
    user_id: "usr-guest",
    account_id: "acc-1",
    destination_account_id: null,
    amount: 1499,
    transaction_type: "expense",
    category: "utilities",
    merchant: "Airtel Fiber",
    description: "Monthly Gigabit Broadband Subscription",
    reference: "BB-SEP26-88",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-05T08:15:00Z",
    created_at: "2026-09-05T08:15:00Z",
    updated_at: "2026-09-05T08:15:00Z",
  },
  {
    id: "tx-4",
    user_id: "usr-guest",
    account_id: "acc-1",
    destination_account_id: null,
    amount: 4850,
    transaction_type: "expense",
    category: "shopping",
    merchant: "Nature's Basket Organic",
    description: "Bi-weekly household groceries and pantry",
    reference: "POS-NB-441",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-08T16:45:00Z",
    created_at: "2026-09-08T16:45:00Z",
    updated_at: "2026-09-08T16:45:00Z",
  },
  {
    id: "tx-5",
    user_id: "usr-guest",
    account_id: "acc-2",
    destination_account_id: null,
    amount: 620,
    transaction_type: "expense",
    category: "transportation",
    merchant: "Uber India",
    description: "Airport express transit ride",
    reference: "UBR-901284",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-10T09:20:00Z",
    created_at: "2026-09-10T09:20:00Z",
    updated_at: "2026-09-10T09:20:00Z",
  },
  {
    id: "tx-6",
    user_id: "usr-guest",
    account_id: "acc-2",
    destination_account_id: null,
    amount: 18450,
    transaction_type: "expense",
    category: "shopping",
    merchant: "Unknown Intl Gateway - London",
    description: "Flagged by Scam Shield: Abnormal foreign debit attempt",
    reference: "INTL-TX-8812",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-13T03:42:00Z",
    created_at: "2026-09-13T03:42:00Z",
    updated_at: "2026-09-13T03:42:00Z",
  },
  {
    id: "tx-7",
    user_id: "usr-guest",
    account_id: "acc-1",
    destination_account_id: "acc-4",
    amount: 8000,
    transaction_type: "transfer",
    category: "investment",
    merchant: "Nippon India MF",
    description: "Automated Liquid Mutual Fund SIP Transfer",
    reference: "SIP-MF-7712",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-15T09:00:00Z",
    created_at: "2026-09-15T09:00:00Z",
    updated_at: "2026-09-15T09:00:00Z",
  },
  {
    id: "tx-8",
    user_id: "usr-guest",
    account_id: "acc-1",
    destination_account_id: null,
    amount: 28500,
    transaction_type: "expense",
    category: "housing",
    merchant: "HDFC Home Loans",
    description: "Monthly Affordable Housing Principal & Interest EMI",
    reference: "EMI-HDFC-991",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-18T11:00:00Z",
    created_at: "2026-09-18T11:00:00Z",
    updated_at: "2026-09-18T11:00:00Z",
  },
  {
    id: "tx-9",
    user_id: "usr-guest",
    account_id: "acc-1",
    destination_account_id: null,
    amount: 25000,
    transaction_type: "income",
    category: "freelance",
    merchant: "Global Fintech Ventures",
    description: "Q3 Financial Advisory consultation payout",
    reference: "INV-FIN-2026",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-20T14:30:00Z",
    created_at: "2026-09-20T14:30:00Z",
    updated_at: "2026-09-20T14:30:00Z",
  },
  {
    id: "tx-10",
    user_id: "usr-guest",
    account_id: "acc-1",
    destination_account_id: null,
    amount: 2450,
    transaction_type: "expense",
    category: "utilities",
    merchant: "Tata Power Mumbai",
    description: "Residential Power Utility Bill",
    reference: "TATA-POW-44",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-22T17:10:00Z",
    created_at: "2026-09-22T17:10:00Z",
    updated_at: "2026-09-22T17:10:00Z",
  },
  {
    id: "tx-11",
    user_id: "usr-guest",
    account_id: "acc-2",
    destination_account_id: null,
    amount: 3890,
    transaction_type: "expense",
    category: "shopping",
    merchant: "Amazon India",
    description: "Ergonomic workspace accessories & monitor stand",
    reference: "AMZN-IN-882",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-24T19:05:00Z",
    created_at: "2026-09-24T19:05:00Z",
    updated_at: "2026-09-24T19:05:00Z",
  },
  {
    id: "tx-12",
    user_id: "usr-guest",
    account_id: "acc-2",
    destination_account_id: null,
    amount: 2100,
    transaction_type: "expense",
    category: "entertainment",
    merchant: "Cult.fit Elite",
    description: "Monthly fitness center pass",
    reference: "CULT-FIT-102",
    source: "manual",
    import_fingerprint: null,
    transaction_date: "2026-09-26T07:30:00Z",
    created_at: "2026-09-26T07:30:00Z",
    updated_at: "2026-09-26T07:30:00Z",
  },
];

const INITIAL_SECURITY_ALERTS: SecurityAlert[] = [
  {
    id: "sec-1",
    transactionId: "tx-6",
    merchant: "Unknown Intl Gateway - London",
    amount: 18450,
    date: "2026-09-13 03:42 AM",
    riskScore: 92,
    riskLevel: "high",
    reasons: [
      "Foreign IP (United Kingdom) detected during off-hours",
      "Transaction amount 4.2x above your 90-day typical shopping spend",
      "Device fingerprint (Linux Desktop) does not match your trusted profile",
    ],
    status: "pending",
    location: "London, United Kingdom",
    device: "Linux x86_64 • Firefox 129",
    ipAddress: "185.220.101.5",
  },
  {
    id: "sec-2",
    transactionId: "tx-17",
    merchant: "Crypto-Fast Trade Global",
    amount: 5000,
    date: "2026-09-02 11:15 PM",
    riskScore: 84,
    riskLevel: "high",
    reasons: [
      "Merchant entity flagged in international cybercrime risk registry",
      "High-risk crypto exchange categorized under speculative transfers",
    ],
    status: "pending",
    location: "Nicosia, Cyprus",
    device: "Android 14 • Chrome Mobile",
    ipAddress: "194.26.29.112",
  },
  {
    id: "sec-3",
    merchant: "Steam Games EU Store",
    amount: 3200,
    date: "2026-08-25 09:12 PM",
    riskScore: 28,
    riskLevel: "low",
    reasons: [
      "Frequent recurring digital entertainment vendor",
      "Verified 3D Secure OTP authentication succeeded",
    ],
    status: "safe",
    location: "Luxembourg",
    device: "MacBook Pro • Safari 17.5",
    ipAddress: "49.37.142.9",
  },
];

const INITIAL_HOLDINGS: MarketHolding[] = [
  {
    id: "h-1",
    symbol: "NIFTYBEES",
    name: "Nippon India ETF Nifty 50 BeES",
    assetClass: "Mutual Funds",
    units: 680,
    avgBuyPrice: 245.5,
    currentPrice: 278.4,
    investedValue: 166940,
    currentValue: 189312,
    pnl: 22372,
    pnlPercentage: 13.4,
    dailyChangePercentage: 0.42,
  },
  {
    id: "h-2",
    symbol: "HDFCBANK",
    name: "HDFC Bank Limited",
    assetClass: "Stocks",
    units: 95,
    avgBuyPrice: 1520.0,
    currentPrice: 1672.5,
    investedValue: 144400,
    currentValue: 158887,
    pnl: 14487,
    pnlPercentage: 10.03,
    dailyChangePercentage: 0.65,
  },
  {
    id: "h-3",
    symbol: "RELIANCE",
    name: "Reliance Industries Limited",
    assetClass: "Stocks",
    units: 24,
    avgBuyPrice: 2780.0,
    currentPrice: 2990.6,
    investedValue: 66720,
    currentValue: 71774,
    pnl: 5054,
    pnlPercentage: 7.57,
    dailyChangePercentage: -0.15,
  },
  {
    id: "h-4",
    symbol: "GOLDBEES",
    name: "Nippon India ETF Gold BeES",
    assetClass: "Gold",
    units: 950,
    avgBuyPrice: 58.2,
    currentPrice: 72.8,
    investedValue: 55290,
    currentValue: 69160,
    pnl: 13870,
    pnlPercentage: 25.08,
    dailyChangePercentage: 0.28,
  },
  {
    id: "h-5",
    symbol: "FD-HDFC-01",
    name: "HDFC High-Yield Fixed Deposit",
    assetClass: "Fixed Deposit",
    units: 1,
    avgBuyPrice: 50000,
    currentPrice: 53600,
    investedValue: 50000,
    currentValue: 53600,
    pnl: 3600,
    pnlPercentage: 7.2,
    dailyChangePercentage: 0.02,
  },
];

const INITIAL_INDICES: MarketIndex[] = [
  { name: "NIFTY 50", value: 25375.4, change: 104.2, changePercent: 0.41, isPositive: true },
  { name: "SENSEX", value: 83184.8, change: 312.6, changePercent: 0.38, isPositive: true },
  { name: "BANK NIFTY", value: 52140.2, change: -82.4, changePercent: -0.16, isPositive: false },
  { name: "GOLD 24K (10g)", value: 75420, change: 95.0, changePercent: 0.13, isPositive: true },
  { name: "USD / INR", value: 83.92, change: -0.04, changePercent: -0.05, isPositive: false },
];

const INITIAL_INSIGHTS: AIInsight[] = [
  {
    id: "ins-1",
    title: "Spending increased",
    description: "Your dining expenses are 18% higher this month compared to your 3-month average. Consider cooking at home this weekend.",
    timestamp: "2h ago",
    type: "spending",
    priority: "warning",
  },
  {
    id: "ins-2",
    title: "Savings improved",
    description: "Your savings rate is now 28%, up from 23% last month. You saved an extra ₹4,250 towards your Emergency Fund.",
    timestamp: "1d ago",
    type: "savings",
    priority: "success",
  },
  {
    id: "ins-3",
    title: "High EMI burden",
    description: "Your EMI payments are 28% of your monthly income. Consider refinancing your car loan or making a lump-sum principal prepayment.",
    timestamp: "2d ago",
    type: "debt",
    priority: "warning",
  },
  {
    id: "ins-4",
    title: "Emergency buffer healthy",
    description: "At ₹1,80,000, your emergency fund covers 3.3 months of mandatory expenses. Aim for 6 months (₹3,00,000) for complete resilience.",
    timestamp: "3d ago",
    type: "goal",
    priority: "info",
  },
];

const INITIAL_HEALTH: FinancialHealth = {
  overallScore: 72,
  status: "Good Progress",
  summary: "You're on the right track. Focus on building your emergency fund to 6 months and accelerating debt prepayment.",
  pillars: [
    { name: "Savings Discipline", score: 78, maxScore: 100, status: "Good", metric: "28.0% Savings Rate", benchmark: "Target: >20%", description: "Consistent monthly allocation into goals and liquid assets." },
    { name: "Debt Management", score: 61, maxScore: 100, status: "Fair", metric: "28.0% EMI / Income", benchmark: "Healthy: <30%", description: "Loans are manageable, but home loan interest carries long-term weight." },
    { name: "Emergency Readiness", score: 54, maxScore: 100, status: "Needs Attention", metric: "3.3 Months Covered", benchmark: "Ideal: 6.0 Months", description: "Liquid emergency reserves currently stand at ₹1.80L out of ₹3.00L." },
    { name: "Spending Control", score: 73, maxScore: 100, status: "Good", metric: "83% Budget Utilized", benchmark: "Safe: <88%", description: "Discretionary spends stayed within planned thresholds." },
    { name: "Investment Habits", score: 81, maxScore: 100, status: "Excellent", metric: "Active Monthly SIPs", benchmark: "Regular SIPs active", description: "Disciplined auto-investing into diversified index and equity funds." },
  ],
  history: [
    { month: "Apr", score: 58 },
    { month: "May", score: 63 },
    { month: "Jun", score: 66 },
    { month: "Jul", score: 68 },
    { month: "Aug", score: 70 },
    { month: "Sep", score: 72 },
  ],
  positiveHabits: [
    "Zero credit card rollover debt — balance paid in full every month.",
    "Automated SIP deductions on salary day prevent impulse spending.",
    "Housing expenses contained at 21% of gross household income.",
    "Diversified equity exposure across large-cap and gold hedges.",
  ],
  improvementAreas: [
    {
      title: "Boost Emergency Fund by ₹1.2L",
      impact: "+8 Health Points",
      action: "Redirect freelance or bonus inflows to achieve 6 full months of living costs.",
    },
    {
      title: "Slash Home Loan Interest by ₹4.8L",
      impact: "+5 Health Points",
      action: "Add ₹5,000 extra monthly prepayment to reduce tenure by 38 months.",
    },
    {
      title: "Optimize Swiggy / Dining Out",
      impact: "+3 Health Points",
      action: "Cap weekend delivery spends to ₹1,500/week to recover ₹3,200 monthly.",
    },
  ],
};

const INITIAL_NOTIFICATIONS: NotificationItem[] = [
  {
    id: "notif-1",
    title: "Scam Shield Alert: Foreign IP Attempt",
    message: "A ₹18,450 transaction was attempted from London, UK. Review & approve if valid.",
    timestamp: "10m ago",
    read: false,
    type: "security",
  },
  {
    id: "notif-2",
    title: "SIP Deduction Completed",
    message: "₹8,000 auto-invested into Emergency Fund Goal for September.",
    timestamp: "2h ago",
    read: false,
    type: "goal",
  },
  {
    id: "notif-3",
    title: "Budget Warning: Food & Dining",
    message: "You have used 77% (₹9,200/₹12,00,000) of your dining budget with 12 days left.",
    timestamp: "1d ago",
    read: true,
    type: "alert",
  },
  {
    id: "notif-4",
    title: "Monthly Financial Audit Ready",
    message: "Your September 2026 AI Financial Diagnostic Report has been generated.",
    timestamp: "3d ago",
    read: true,
    type: "insight",
  },
];

const INITIAL_CHAT: ChatMessage[] = [
  {
    id: "chat-1",
    sender: "assistant",
    text: "Hello! 👋 I'm FinSage, your AI Financial Copilot. I have full context on your net worth, monthly cash flow, budgets, and goals. How can I assist you today?",
    timestamp: "Just now",
    suggestions: [
      "How can I save ₹10,000 more this month?",
      "Can I afford to buy a ₹8L car in 2 years?",
      "Explain the Scam Shield alert",
      "Simulate paying ₹5,000 extra on my Home Loan",
    ],
  },
];

const INITIAL_ANALYTICS_OVERVIEW: AnalyticsOverviewResponse = {
  period: {
    start_date: '2026-04-01T00:00:00Z',
    end_date: '2026-09-30T23:59:59Z',
  },
  summary: {
    total_income: 110000,
    total_expenses: 54200,
    net_cash_flow: 55800,
    savings_rate: 28.0,
  },
  spending_by_category: [
    { category: 'Housing', amount: 28500, percentage: 52.6 },
    { category: 'Shopping', amount: 27190, percentage: 25.4 },
    { category: 'Utilities', amount: 3949, percentage: 7.3 },
    { category: 'Food & Dining', amount: 1240, percentage: 2.3 },
    { category: 'Entertainment', amount: 2100, percentage: 3.9 },
    { category: 'Transportation', amount: 620, percentage: 1.1 },
  ],
  income_by_category: [
    { category: 'Salary', amount: 85000, percentage: 77.3 },
    { category: 'Freelance Advisory', amount: 25000, percentage: 22.7 },
  ],
  account_breakdown: [
    {
      account_id: 'acc-1',
      account_name: 'HDFC Salary Account',
      account_type: 'savings',
      income: 110000,
      expenses: 32449,
      net_cash_flow: 77551,
    },
    {
      account_id: 'acc-2',
      account_name: 'ICICI Sapphiro Card',
      account_type: 'credit_card',
      income: 0,
      expenses: 26300,
      net_cash_flow: -26300,
    },
  ],
  trend: [
    { period: '2026-04', income: 85000, expenses: 51200, net_cash_flow: 33800 },
    { period: '2026-05', income: 85000, expenses: 53100, net_cash_flow: 31900 },
    { period: '2026-06', income: 90000, expenses: 52400, net_cash_flow: 37600 },
    { period: '2026-07', income: 85000, expenses: 54900, net_cash_flow: 30100 },
    { period: '2026-08', income: 95000, expenses: 53800, net_cash_flow: 41200 },
    { period: '2026-09', income: 110000, expenses: 54200, net_cash_flow: 55800 },
  ],
  top_expenses: [
    {
      id: 'tx-8',
      amount: 28500,
      category: 'Housing',
      merchant: 'HDFC Home Loans',
      description: 'Monthly Affordable Housing Principal & Interest EMI',
      transaction_date: '2026-09-18T11:00:00Z',
      account_id: 'acc-1',
      account_name: 'HDFC Salary Account',
    },
    {
      id: 'tx-6',
      amount: 18450,
      category: 'Shopping',
      merchant: 'Unknown Intl Gateway - London',
      description: 'Flagged by Scam Shield: Abnormal foreign debit attempt',
      transaction_date: '2026-09-13T03:42:00Z',
      account_id: 'acc-2',
      account_name: 'ICICI Sapphiro Card',
    },
    {
      id: 'tx-4',
      amount: 4850,
      category: 'Shopping',
      merchant: "Nature's Basket Organic",
      description: 'Bi-weekly household groceries and pantry',
      transaction_date: '2026-09-08T16:45:00Z',
      account_id: 'acc-1',
      account_name: 'HDFC Salary Account',
    },
    {
      id: 'tx-11',
      amount: 3890,
      category: 'Shopping',
      merchant: 'Amazon India',
      description: 'Ergonomic workspace accessories & monitor stand',
      transaction_date: '2026-09-24T19:05:00Z',
      account_id: 'acc-2',
      account_name: 'ICICI Sapphiro Card',
    },
    {
      id: 'tx-10',
      amount: 2450,
      category: 'Utilities',
      merchant: 'Tata Power Mumbai',
      description: 'Residential Power Utility Bill',
      transaction_date: '2026-09-22T17:10:00Z',
      account_id: 'acc-1',
      account_name: 'HDFC Salary Account',
    },
  ],
};

const INITIAL_FINANCIAL_HEALTH_OVERVIEW: FinancialHealthOverviewResponse = {
  start_date: '2026-09-01T00:00:00Z',
  end_date: '2026-09-30T23:59:59Z',
  days_in_period: 30,

  liquid_assets: 725000,
  credit_card_debt: 18450,
  investment_assets: 515000,
  total_assets: 1240000,

  total_income: 110000,
  total_expenses: 54200,
  net_cashflow: 55800,

  total_outstanding_loan_principal: 2850000,
  total_monthly_emi: 28500,
  active_loan_count: 1,

  savings_rate: {
    value: 28.0,
    unit: '%',
    status: 'healthy',
    benchmark: '> 20%',
    explanation: 'Your savings rate of 28.0% exceeds standard financial benchmarks.',
  },
  expense_ratio: {
    value: 49.3,
    unit: '%',
    status: 'healthy',
    benchmark: '< 70%',
    explanation: 'Operating expenses are well contained relative to verified income.',
  },
  emergency_fund_coverage_months: {
    value: 3.3,
    unit: 'months',
    status: 'moderate',
    benchmark: '6.0 months',
    explanation: 'Liquid emergency reserves cover 3.3 months of mandatory commitments.',
  },
  debt_to_liquid_ratio: {
    value: 2.5,
    unit: '%',
    status: 'healthy',
    benchmark: '< 20%',
    explanation: 'Unsecured debt is negligible compared to available liquid reserves.',
  },
  investment_allocation_ratio: {
    value: 41.5,
    unit: '%',
    status: 'healthy',
    benchmark: '> 30%',
    explanation: 'A healthy portion of net worth is allocated into compounding assets.',
  },
  credit_card_utilization: {
    value: 6.2,
    unit: '%',
    status: 'healthy',
    benchmark: '< 30%',
    explanation: 'Credit card utilization is at an excellent 6.2% across your lines.',
  },
  debt_to_income_ratio: {
    value: 25.9,
    unit: '%',
    status: 'healthy',
    benchmark: '< 35%',
    explanation: 'Monthly debt obligations are within safe, healthy boundaries.',
  },
};

export const FinanceProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const clerkAuth = useAuth();
  const clerkUser = useUser();
  const clerk = useClerk();

  // Real Backend Auth State
  const [authUser, setAuthUser] = useState<AuthUser | null>(null);
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(() => tokenStorage.hasSession());
  const [authStatus, setAuthStatus] = useState<AuthStatus>('idle');
  const [authError, setAuthError] = useState<string | null>(null);

  // User Profile representation
  const [customProfile, setCustomProfile] = useState<Partial<UserProfile>>(() => {
    try {
      const saved = localStorage.getItem('finsage_custom_profile');
      return saved ? JSON.parse(saved) : {};
    } catch {
      return {};
    }
  });

  const user: UserProfile = authUser
    ? mapAuthUserToProfile(authUser, customProfile)
    : { ...GUEST_USER, ...customProfile };

  // Real Backend User Profile State (Phase 5)
  const [apiProfile, setApiProfile] = useState<ApiUserProfile | null>(null);
  const [isLoadingProfile, setIsLoadingProfile] = useState<boolean>(false);
  const [profileError, setProfileError] = useState<string | null>(null);

  const [selectedPeriod, setSelectedPeriod] = useState<string>(() =>
    new Date().toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
  );

  // SaaS Workspace, Subscription & Usage State (Phase C)
  const [organizations, setOrganizations] = useState<OrganizationItem[]>([]);
  const [activeOrganizationId, setActiveOrganizationId] = useState<string | null>(() => {
    try {
      return localStorage.getItem('finsage_active_org_id');
    } catch {
      return null;
    }
  });
  const [subscription, setSubscription] = useState<SubscriptionInfo | null>(null);
  const [usageSummary, setUsageSummary] = useState<UsageSummary | null>(null);

  // Real Backend Accounts State
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [isLoadingAccounts, setIsLoadingAccounts] = useState<boolean>(false);
  const [accountsError, setAccountsError] = useState<string | null>(null);

  // Real Backend Transactions State
  const [transactions, setTransactions] = useState<ApiTransaction[]>([]);
  const [transactionsTotal, setTransactionsTotal] = useState<number>(0);
  const [transactionsPage, setTransactionsPage] = useState<number>(1);
  const [transactionsPageSize, setTransactionsPageSize] = useState<number>(10);
  const [transactionsTotalPages, setTransactionsTotalPages] = useState<number>(1);
  const [isLoadingTransactions, setIsLoadingTransactions] = useState<boolean>(false);
  const [transactionsError, setTransactionsError] = useState<string | null>(null);
  const [activeTransactionFilters, setActiveTransactionFilters] = useState<TransactionFilterParams>({});

  // Real Backend Budgets State
  const [budgets, setBudgets] = useState<ApiBudget[]>([]);
  const [isLoadingBudgets, setIsLoadingBudgets] = useState<boolean>(false);
  const [budgetsError, setBudgetsError] = useState<string | null>(null);

  // Real Backend Goals State
  const [goals, setGoals] = useState<ApiGoal[]>([]);
  const [isLoadingGoals, setIsLoadingGoals] = useState<boolean>(false);
  const [goalsError, setGoalsError] = useState<string | null>(null);

  // Real Backend Loans & Debt Stress State
  const [loans, setLoans] = useState<ApiLoan[]>([]);
  const [isLoadingLoans, setIsLoadingLoans] = useState<boolean>(false);
  const [loansError, setLoansError] = useState<string | null>(null);
  const [debtStress, setDebtStress] = useState<DebtStressAnalysisResponse | null>(null);
  const [isLoadingDebtStress, setIsLoadingDebtStress] = useState<boolean>(false);
  const [debtStressError, setDebtStressError] = useState<string | null>(null);

  // Real Backend Analytics State
  const [analyticsOverview, setAnalyticsOverview] = useState<AnalyticsOverviewResponse | null>(null);
  const [isLoadingAnalytics, setIsLoadingAnalytics] = useState<boolean>(false);
  const [analyticsError, setAnalyticsError] = useState<string | null>(null);

  // Real Backend Financial Health State
  const [financialHealthOverview, setFinancialHealthOverview] = useState<FinancialHealthOverviewResponse | null>(null);
  const [isLoadingFinancialHealth, setIsLoadingFinancialHealth] = useState<boolean>(false);
  const [financialHealthError, setFinancialHealthError] = useState<string | null>(null);

  // Real Backend Recurring Bills State
  const [recurringBills, setRecurringBills] = useState<RecurringBill[]>([]);
  const [recurringBillsTotal, setRecurringBillsTotal] = useState<number>(0);
  const [recurringBillsActiveCount, setRecurringBillsActiveCount] = useState<number>(0);
  const [monthlyCommittedTotal, setMonthlyCommittedTotal] = useState<number>(0);
  const [isLoadingRecurringBills, setIsLoadingRecurringBills] = useState<boolean>(false);
  const [recurringBillsError, setRecurringBillsError] = useState<string | null>(null);
  const [isAddRecurringBillOpen, setIsAddRecurringBillOpen] = useState<boolean>(false);
  const [editingRecurringBill, setEditingRecurringBill] = useState<RecurringBill | null>(null);

  // Real Backend Notifications State
  const [notifications, setNotifications] = useState<ApiNotificationItem[]>([]);
  const [notificationsTotal, setNotificationsTotal] = useState<number>(0);
  const [unreadNotificationsCount, setUnreadNotificationsCount] = useState<number>(0);
  const [isLoadingNotifications, setIsLoadingNotifications] = useState<boolean>(false);
  const [notificationsError, setNotificationsError] = useState<string | null>(null);

  const [securityAlerts, setSecurityAlerts] = useState<SecurityAlert[]>([]);
  const [isLoadingSecurity, setIsLoadingSecurity] = useState<boolean>(false);

  const [marketHoldings, setMarketHoldings] = useState<MarketHolding[]>([]);
  const [marketSummary, setMarketSummary] = useState<PortfolioSummaryResponse | null>(null);
  const [isLoadingMarket, setIsLoadingMarket] = useState<boolean>(false);
  const [marketIndices] = useState<MarketIndex[]>([]);
  const [insights, setInsights] = useState<AIInsight[]>([]);
  const [financialHealth] = useState<FinancialHealth>({
    score: 0,
    status: 'No Data Yet',
    summary: 'Add your accounts, income, and expenses to generate your financial health score.',
    pillars: [],
  });
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [isLoadingChat, setIsLoadingChat] = useState<boolean>(false);
  const [chatError, setChatError] = useState<string | null>(null);

  // Dynamic Monthly Financial Report State (Phase 4)
  const [monthlyReport, setMonthlyReport] = useState<MonthlyFinancialReportResponse | null>(null);
  const [isLoadingMonthlyReport, setIsLoadingMonthlyReport] = useState<boolean>(false);
  const [monthlyReportError, setMonthlyReportError] = useState<string | null>(null);

  // Modals state
  const [isChatOpen, setIsChatOpen] = useState(false);
  const [isOnboardingOpen, setIsOnboardingOpen] = useState(false);
  const [isAddTransactionOpen, setIsAddTransactionOpen] = useState(false);
  const [isAddGoalOpen, setIsAddGoalOpen] = useState(false);
  const [isImportModalOpen, setIsImportModalOpen] = useState(false);
  const [isSearchOpen, setIsSearchOpen] = useState(false);

  // Sync custom profile and preserved features to local storage
  useEffect(() => {
    localStorage.setItem('finsage_custom_profile', JSON.stringify(customProfile));
  }, [customProfile]);

  useEffect(() => {
    localStorage.setItem('finsage_alerts', JSON.stringify(securityAlerts));
  }, [securityAlerts]);

  // Derived Financial Metrics (strictly from live backend data; 0 when empty)
  const monthlyIncome =
    analyticsOverview?.summary?.total_income != null
      ? Number(analyticsOverview.summary.total_income)
      : Number(apiProfile?.monthly_income ?? user.monthlyIncome ?? 0);
  const totalAccountBalances = accounts.reduce(
    (acc, a) => acc + Number(a.current_balance ?? a.balance ?? 0),
    0
  );
  const netWorth = totalAccountBalances;
  const monthlyExpenses =
    analyticsOverview?.summary?.total_expenses != null
      ? Number(analyticsOverview.summary.total_expenses)
      : 0;
  const savingsRate =
    analyticsOverview?.summary?.savings_rate != null
      ? Number(analyticsOverview.summary.savings_rate)
      : monthlyIncome > 0
      ? Math.max(0, Math.round(((monthlyIncome - monthlyExpenses) / monthlyIncome) * 100))
      : 0;

  const activeOrganization =
    organizations.find((o) => o.id === activeOrganizationId) || organizations[0] || null;

  const rawDebtFromStress =
    (debtStress as any)?.debt_summary?.total_outstanding_loan_principal ??
    (debtStress as any)?.total_outstanding_debt;
  const totalDebt =
    rawDebtFromStress !== undefined && rawDebtFromStress !== null && !Number.isNaN(Number(rawDebtFromStress))
      ? Number(rawDebtFromStress)
      : loans.reduce((acc, l) => acc + Number(l.outstanding_principal || 0), 0);

  const rawEmiFromStress =
    (debtStress as any)?.debt_summary?.total_monthly_emi ??
    (debtStress as any)?.total_monthly_emi;
  const totalMonthlyEmi =
    rawEmiFromStress !== undefined && rawEmiFromStress !== null && !Number.isNaN(Number(rawEmiFromStress))
      ? Number(rawEmiFromStress)
      : loans.reduce((acc, l) => acc + Number(l.monthly_emi || 0), 0);

  const rawDtiFromStress =
    (debtStress as any)?.debt_burden_metrics?.emi_to_income_ratio?.value ??
    (debtStress as any)?.dti_ratio;
  const emiToIncomeRatio =
    rawDtiFromStress !== undefined && rawDtiFromStress !== null && !Number.isNaN(Number(rawDtiFromStress))
      ? Number(rawDtiFromStress)
      : monthlyIncome > 0
      ? Math.round((totalMonthlyEmi / monthlyIncome) * 100)
      : 0;


  const securityScore = Math.max(
    10,
    100 - securityAlerts.filter((a) => a.status === 'pending').reduce((acc, a) => acc + (a.riskScore > 75 ? 30 : 15), 0)
  );

  const totalPortfolioInvested = marketHoldings.reduce((acc, h) => acc + h.investedValue, 0);
  const totalPortfolioValue = marketHoldings.reduce((acc, h) => acc + h.currentValue, 0);
  const totalPortfolioPnl = totalPortfolioValue - totalPortfolioInvested;
  const totalPortfolioPnlPercent =
    totalPortfolioInvested > 0
      ? Number(((totalPortfolioPnl / totalPortfolioInvested) * 100).toFixed(2))
      : 0;

  // Clear auth error
  const clearAuthError = useCallback(() => {
    setAuthError(null);
    if (authStatus === 'error') {
      setAuthStatus(isAuthenticated ? 'authenticated' : 'unauthenticated');
    }
  }, [authStatus, isAuthenticated]);

  // Real Backend Analytics Operations
  const loadAnalytics = useCallback(
    async (params?: AnalyticsQueryParams): Promise<AnalyticsOverviewResponse | null> => {
      setIsLoadingAnalytics(true);
      setAnalyticsError(null);

      if (hasActiveSession()) {
        try {
          const data = await analyticsApi.getOverview(params);
          setAnalyticsOverview(data);
          return data;
        } catch (err) {
          const msg = getApiErrorMessage(err, 'Failed to load spending analytics.');
          setAnalyticsError(msg);
          return null;
        } finally {
          setIsLoadingAnalytics(false);
        }
      }

      setAnalyticsOverview(null);
      setIsLoadingAnalytics(false);
      return null;
    },
    []
  );

  // Real Backend Financial Health Operations
  const loadFinancialHealth = useCallback(
    async (params?: FinancialHealthQueryParams): Promise<FinancialHealthOverviewResponse | null> => {
      setIsLoadingFinancialHealth(true);
      setFinancialHealthError(null);

      if (hasActiveSession()) {
        try {
          const data = await financialHealthApi.getOverview(params);
          setFinancialHealthOverview(data);
          return data;
        } catch (err) {
          const msg = getApiErrorMessage(err, 'Failed to load financial health overview.');
          setFinancialHealthError(msg);
          return null;
        } finally {
          setIsLoadingFinancialHealth(false);
        }
      }

      setFinancialHealthOverview(null);
      setIsLoadingFinancialHealth(false);
      return null;
    },
    []
  );

  // Real Backend EMI & Amortization Operations
  const getAmortizationSchedule = useCallback(
    async (params: AmortizationRequest): Promise<AmortizationScheduleResponse> => {
      return await emiApi.getAmortizationSchedule(params);
    },
    []
  );

  const calculateEmi = useCallback(
    async (params: EmiCalculationRequest): Promise<EmiCalculationResponse> => {
      return await emiApi.calculate(params);
    },
    []
  );

  // Real Backend Notifications Operations
  const loadNotifications = useCallback(async (autoGenerate = true): Promise<NotificationListResponse> => {
    setIsLoadingNotifications(true);
    setNotificationsError(null);
    try {
      const res = await notificationsApi.list({ auto_generate: autoGenerate });
      setNotifications(res?.items || []);
      setNotificationsTotal(res?.total || 0);
      setUnreadNotificationsCount(res?.unread_count || 0);
      return res || { items: [], total: 0, unread_count: 0 };
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to load notifications.');
      setNotificationsError(msg);
      return { items: [], total: 0, unread_count: 0 };
    } finally {
      setIsLoadingNotifications(false);
    }
  }, []);

  const markNotificationRead = useCallback(async (id: string): Promise<void> => {
    try {
      await notificationsApi.markRead(id);
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true, read_at: new Date().toISOString() } : n))
      );
      setUnreadNotificationsCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      console.error('Failed to mark notification read:', err);
    }
  }, []);

  const markAllNotificationsRead = useCallback(async (): Promise<void> => {
    try {
      await notificationsApi.markAllRead();
      setNotifications((prev) =>
        prev.map((n) => ({ ...n, is_read: true, read_at: new Date().toISOString() }))
      );
      setUnreadNotificationsCount(0);
    } catch (err) {
      console.error('Failed to mark all notifications read:', err);
    }
  }, []);

  const deleteNotification = useCallback(async (id: string): Promise<boolean> => {
    try {
      await notificationsApi.delete(id);
      setNotifications((prev) => prev.filter((n) => n.id !== id));
      return true;
    } catch (err) {
      console.error('Failed to delete notification:', err);
      return false;
    }
  }, []);

  // Real Backend Recurring Bills Operations
  const loadRecurringBills = useCallback(async (status?: string): Promise<RecurringBillListResponse> => {
    setIsLoadingRecurringBills(true);
    setRecurringBillsError(null);
    try {
      const res = await recurringBillsApi.list(status);
      setRecurringBills(res?.items || []);
      setRecurringBillsTotal(res?.total || 0);
      setRecurringBillsActiveCount(res?.active_count || 0);
      setMonthlyCommittedTotal(Number(res?.monthly_committed_total || 0));
      return res || { items: [], total: 0, active_count: 0, monthly_committed_total: 0 };
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to load recurring bills.');
      setRecurringBillsError(msg);
      return { items: [], total: 0, active_count: 0, monthly_committed_total: 0 };
    } finally {
      setIsLoadingRecurringBills(false);
    }
  }, []);

  const createRecurringBill = useCallback(async (payload: RecurringBillCreateRequest): Promise<RecurringBill> => {
    setIsLoadingRecurringBills(true);
    setRecurringBillsError(null);
    try {
      const created = await recurringBillsApi.create(payload);
      await loadRecurringBills();
      await loadNotifications();
      return created;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to create recurring bill.');
      setRecurringBillsError(msg);
      throw err;
    } finally {
      setIsLoadingRecurringBills(false);
    }
  }, [loadRecurringBills, loadNotifications]);

  const updateRecurringBill = useCallback(async (id: string, payload: RecurringBillUpdateRequest): Promise<RecurringBill> => {
    setIsLoadingRecurringBills(true);
    setRecurringBillsError(null);
    try {
      const updated = await recurringBillsApi.update(id, payload);
      await loadRecurringBills();
      await loadNotifications();
      return updated;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to update recurring bill.');
      setRecurringBillsError(msg);
      throw err;
    } finally {
      setIsLoadingRecurringBills(false);
    }
  }, [loadRecurringBills, loadNotifications]);

  const deleteRecurringBill = useCallback(async (id: string): Promise<boolean> => {
    setIsLoadingRecurringBills(true);
    setRecurringBillsError(null);
    try {
      await recurringBillsApi.delete(id);
      await loadRecurringBills();
      return true;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to delete recurring bill.');
      setRecurringBillsError(msg);
      return false;
    } finally {
      setIsLoadingRecurringBills(false);
    }
  }, [loadRecurringBills]);

  const pauseRecurringBill = useCallback(async (id: string): Promise<RecurringBill> => {
    setIsLoadingRecurringBills(true);
    setRecurringBillsError(null);
    try {
      const paused = await recurringBillsApi.pause(id);
      await loadRecurringBills();
      return paused;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to pause recurring bill.');
      setRecurringBillsError(msg);
      throw err;
    } finally {
      setIsLoadingRecurringBills(false);
    }
  }, [loadRecurringBills]);

  const resumeRecurringBill = useCallback(async (id: string): Promise<RecurringBill> => {
    setIsLoadingRecurringBills(true);
    setRecurringBillsError(null);
    try {
      const resumed = await recurringBillsApi.resume(id);
      await loadRecurringBills();
      await loadNotifications();
      return resumed;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to resume recurring bill.');
      setRecurringBillsError(msg);
      throw err;
    } finally {
      setIsLoadingRecurringBills(false);
    }
  }, [loadRecurringBills, loadNotifications]);

  // Real Accounts Operations
  const loadAccounts = useCallback(async (): Promise<Account[]> => {
    setIsLoadingAccounts(true);
    setAccountsError(null);
    if (hasActiveSession()) {
      try {
        const data = await accountsApi.list();
        setAccounts(data);
        return data;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to load accounts.');
        setAccountsError(msg);
        return [];
      } finally {
        setIsLoadingAccounts(false);
      }
    }

    setAccounts([]);
    setIsLoadingAccounts(false);
    return [];
  }, []);

  const createAccount = useCallback(async (payload: AccountCreate): Promise<Account> => {
    setIsLoadingAccounts(true);
    setAccountsError(null);
    try {
      const newAcc = await accountsApi.create(payload);
      setAccounts((prev) => [...prev, newAcc]);
      return newAcc;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to create account.');
      setAccountsError(msg);
      throw err;
    } finally {
      setIsLoadingAccounts(false);
    }
  }, []);

  const updateAccount = useCallback(async (id: string, payload: AccountUpdate): Promise<Account> => {
    setIsLoadingAccounts(true);
    setAccountsError(null);
    try {
      const updated = await accountsApi.update(id, payload);
      setAccounts((prev) => prev.map((a) => (a.id === id ? updated : a)));
      return updated;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to update account.');
      setAccountsError(msg);
      throw err;
    } finally {
      setIsLoadingAccounts(false);
    }
  }, []);

  const deleteAccount = useCallback(async (id: string): Promise<boolean> => {
    setIsLoadingAccounts(true);
    setAccountsError(null);
    try {
      await accountsApi.delete(id);
      setAccounts((prev) => prev.filter((a) => a.id !== id));
      return true;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to delete account.');
      setAccountsError(msg);
      return false;
    } finally {
      setIsLoadingAccounts(false);
    }
  }, []);

  // Real Budgets Operations
  const loadBudgets = useCallback(
    async (params?: BudgetFilterParams): Promise<ApiBudget[]> => {
      setIsLoadingBudgets(true);
      setBudgetsError(null);
      try {
        const data = await budgetsApi.list(params);
        setBudgets(data);
        return data;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to load budgets.');
        setBudgetsError(msg);
        return [];
      } finally {
        setIsLoadingBudgets(false);
      }
    },
    []
  );

  const createBudget = useCallback(
    async (payload: BudgetCreate): Promise<ApiBudget> => {
      setIsLoadingBudgets(true);
      setBudgetsError(null);
      try {
        const newBudget = await budgetsApi.create(payload);
        setBudgets((prev) => [...prev, newBudget]);
        return newBudget;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to create budget.');
        setBudgetsError(msg);
        throw err;
      } finally {
        setIsLoadingBudgets(false);
      }
    },
    []
  );

  const updateBudget = useCallback(
    async (id: string, payload: BudgetUpdate): Promise<ApiBudget> => {
      setIsLoadingBudgets(true);
      setBudgetsError(null);
      try {
        const updated = await budgetsApi.update(id, payload);
        setBudgets((prev) => prev.map((b) => (b.id === id ? updated : b)));
        return updated;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to update budget.');
        setBudgetsError(msg);
        throw err;
      } finally {
        setIsLoadingBudgets(false);
      }
    },
    []
  );

  const deleteBudget = useCallback(
    async (id: string): Promise<boolean> => {
      setIsLoadingBudgets(true);
      setBudgetsError(null);
      try {
        await budgetsApi.delete(id);
        setBudgets((prev) => prev.filter((b) => b.id !== id));
        return true;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to delete budget.');
        setBudgetsError(msg);
        return false;
      } finally {
        setIsLoadingBudgets(false);
      }
    },
    []
  );

  const addBudget = useCallback(
    async (budget: any): Promise<ApiBudget> => {
      return await createBudget(budget);
    },
    [createBudget]
  );

  const editBudget = useCallback(
    async (id: string, budget: any): Promise<ApiBudget> => {
      return await updateBudget(id, budget);
    },
    [updateBudget]
  );

  // Real Goals Operations
  const loadGoals = useCallback(
    async (params?: GoalFilterParams): Promise<ApiGoal[]> => {
      setIsLoadingGoals(true);
      setGoalsError(null);
      try {
        const data = await goalsApi.list(params);
        setGoals(data);
        return data;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to load goals.');
        setGoalsError(msg);
        return [];
      } finally {
        setIsLoadingGoals(false);
      }
    },
    []
  );

  const createGoal = useCallback(
    async (payload: GoalCreate): Promise<ApiGoal> => {
      setIsLoadingGoals(true);
      setGoalsError(null);
      try {
        const newGoal = await goalsApi.create(payload);
        setGoals((prev) => [...prev, newGoal]);
        return newGoal;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to create goal.');
        setGoalsError(msg);
        throw err;
      } finally {
        setIsLoadingGoals(false);
      }
    },
    []
  );

  const updateGoal = useCallback(
    async (id: string, payload: GoalUpdate): Promise<ApiGoal> => {
      setIsLoadingGoals(true);
      setGoalsError(null);
      try {
        const updated = await goalsApi.update(id, payload);
        setGoals((prev) => prev.map((g) => (g.id === id ? updated : g)));
        return updated;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to update goal.');
        setGoalsError(msg);
        throw err;
      } finally {
        setIsLoadingGoals(false);
      }
    },
    []
  );

  const deleteGoal = useCallback(
    async (id: string): Promise<boolean> => {
      setIsLoadingGoals(true);
      setGoalsError(null);
      try {
        await goalsApi.delete(id);
        setGoals((prev) => prev.filter((g) => g.id !== id));
        return true;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to delete goal.');
        setGoalsError(msg);
        return false;
      } finally {
        setIsLoadingGoals(false);
      }
    },
    []
  );

  const addFundsToGoal = useCallback(
    async (goalId: string, amount: number, note?: string): Promise<GoalContribution> => {
      setIsLoadingGoals(true);
      setGoalsError(null);
      try {
        const today = new Date().toISOString().split('T')[0];
        const contribution = await goalsApi.createContribution(goalId, {
          amount,
          contribution_date: today,
          note: note || 'Deposit',
        });
        await loadGoals();
        return contribution;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to add funds to goal.');
        setGoalsError(msg);
        throw err;
      } finally {
        setIsLoadingGoals(false);
      }
    },
    [loadGoals]
  );

  const addGoal = useCallback(
    async (g: any): Promise<ApiGoal> => {
      return await createGoal(g);
    },
    [createGoal]
  );

  const editGoal = useCallback(
    async (id: string, g: any): Promise<ApiGoal> => {
      return await updateGoal(id, g);
    },
    [updateGoal]
  );

  // Real Backend Loans & Debt Stress Operations
  const loadLoans = useCallback(async (): Promise<ApiLoan[]> => {
    setIsLoadingLoans(true);
    setLoansError(null);
    try {
      const data = await loansApi.list();
      setLoans(data);
      return data;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to load loans.');
      setLoansError(msg);
      setLoans([]);
      return [];
    } finally {
      setIsLoadingLoans(false);
    }
  }, []);

  const loadDebtStress = useCallback(async (): Promise<DebtStressAnalysisResponse | null> => {
    setIsLoadingDebtStress(true);
    setDebtStressError(null);
    try {
      const data = await loansApi.getDebtStress();
      setDebtStress(data);
      return data;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to load debt stress overview.');
      setDebtStressError(msg);
      return null;
    } finally {
      setIsLoadingDebtStress(false);
    }
  }, []);

  const createLoan = useCallback(
    async (payload: LoanCreate): Promise<ApiLoan> => {
      setIsLoadingLoans(true);
      setLoansError(null);
      try {
        const created = await loansApi.create(payload);
        await loadLoans();
        await loadDebtStress();
        return created;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to create loan record.');
        setLoansError(msg);
        throw err;
      } finally {
        setIsLoadingLoans(false);
      }
    },
    [loadLoans, loadDebtStress]
  );

  const updateLoan = useCallback(
    async (id: string, payload: LoanUpdate): Promise<ApiLoan> => {
      setIsLoadingLoans(true);
      setLoansError(null);
      try {
        const updated = await loansApi.update(id, payload);
        await loadLoans();
        await loadDebtStress();
        return updated;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to update loan record.');
        setLoansError(msg);
        throw err;
      } finally {
        setIsLoadingLoans(false);
      }
    },
    [loadLoans, loadDebtStress]
  );

  const deleteLoan = useCallback(
    async (id: string): Promise<boolean> => {
      setIsLoadingLoans(true);
      setLoansError(null);
      try {
        await loansApi.delete(id);
        await loadLoans();
        await loadDebtStress();
        return true;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to delete loan record.');
        setLoansError(msg);
        return false;
      } finally {
        setIsLoadingLoans(false);
      }
    },
    [loadLoans, loadDebtStress]
  );

  const addLoan = useCallback(
    async (payload: any): Promise<ApiLoan> => {
      return await createLoan(payload);
    },
    [createLoan]
  );

  const editLoan = useCallback(
    async (id: string, payload: any): Promise<ApiLoan> => {
      return await updateLoan(id, payload);
    },
    [updateLoan]
  );



  // Real Transactions Operations
  const loadTransactions = useCallback(
    async (filters?: TransactionFilterParams): Promise<TransactionPaginatedResponse> => {
      setIsLoadingTransactions(true);
      setTransactionsError(null);
      const effectiveFilters = filters || activeTransactionFilters;
      setActiveTransactionFilters(effectiveFilters);

      if (hasActiveSession()) {
        try {
          const response = await transactionsApi.list(effectiveFilters);
          setTransactions(response.items);
          setTransactionsTotal(response.total);
          setTransactionsPage(response.page);
          setTransactionsPageSize(response.page_size);
          setTransactionsTotalPages(response.total_pages);
          return response;
        } catch (err) {
          const msg = getApiErrorMessage(err, 'Failed to load transactions.');
          setTransactionsError(msg);
          return {
            items: [],
            total: 0,
            page: 1,
            page_size: 20,
            total_pages: 1,
          };
        } finally {
          setIsLoadingTransactions(false);
        }
      }

      setTransactions([]);
      setTransactionsTotal(0);
      setTransactionsPage(1);
      setTransactionsTotalPages(1);
      setIsLoadingTransactions(false);
      return {
        items: [],
        total: 0,
        page: 1,
        page_size: 20,
        total_pages: 1,
      };
    },
    [activeTransactionFilters]
  );

  const createTransaction = useCallback(
    async (payload: TransactionCreate): Promise<ApiTransaction> => {
      setIsLoadingTransactions(true);
      setTransactionsError(null);
      if (hasActiveSession()) {
        try {
          const created = await transactionsApi.create(payload);
          await loadTransactions();
          await loadAccounts();
          await loadBudgets();
          await loadAnalytics();
          await loadFinancialHealth();
          return created;
        } catch (err) {
          const msg = getApiErrorMessage(err, 'Failed to create transaction.');
          setTransactionsError(msg);
          throw err;
        } finally {
          setIsLoadingTransactions(false);
        }
      }

      setIsLoadingTransactions(false);
      const err = new Error('Please sign in to save transactions.');
      setTransactionsError(err.message);
      throw err;
    },
    [loadTransactions, loadAccounts, loadBudgets, loadAnalytics, loadFinancialHealth]
  );

  const updateTransaction = useCallback(
    async (id: string, payload: TransactionUpdate): Promise<ApiTransaction> => {
      setIsLoadingTransactions(true);
      setTransactionsError(null);
      if (hasActiveSession()) {
        try {
          const updated = await transactionsApi.update(id, payload);
          await loadTransactions();
          await loadAccounts();
          await loadBudgets();
          await loadAnalytics();
          await loadFinancialHealth();
          return updated;
        } catch (err) {
          const msg = getApiErrorMessage(err, 'Failed to update transaction.');
          setTransactionsError(msg);
          throw err;
        } finally {
          setIsLoadingTransactions(false);
        }
      }

      setIsLoadingTransactions(false);
      const err = new Error('Please sign in to update transactions.');
      setTransactionsError(err.message);
      throw err;
    },
    [loadTransactions, loadAccounts, loadBudgets, loadAnalytics, loadFinancialHealth]
  );

  const deleteTransaction = useCallback(
    async (id: string): Promise<boolean> => {
      setIsLoadingTransactions(true);
      setTransactionsError(null);
      if (hasActiveSession()) {
        try {
          await transactionsApi.delete(id);
          await loadTransactions();
          await loadAccounts();
          await loadBudgets();
          await loadAnalytics();
          await loadFinancialHealth();
          return true;
        } catch (err) {
          const msg = getApiErrorMessage(err, 'Failed to delete transaction.');
          setTransactionsError(msg);
          return false;
        } finally {
          setIsLoadingTransactions(false);
        }
      }

      setIsLoadingTransactions(false);
      setTransactionsError('Please sign in to delete transactions.');
      return false;
    },
    [loadTransactions, loadAccounts, loadBudgets, loadAnalytics, loadFinancialHealth]
  );

  const addTransaction = useCallback(
    async (tx: TransactionCreate) => {
      await createTransaction(tx);
    },
    [createTransaction]
  );

  const editTransaction = useCallback(
    async (id: string, tx: TransactionUpdate) => {
      await updateTransaction(id, tx);
    },
    [updateTransaction]
  );

  const importTransactions = useCallback(
    async (newTxs: TransactionCreate[]) => {
      for (const tx of newTxs) {
        await transactionsApi.create(tx);
      }
      await loadTransactions();
      await loadAccounts();
      await loadBudgets();
      await loadAnalytics();
      await loadFinancialHealth();
    },
    [loadTransactions, loadAccounts, loadBudgets, loadAnalytics, loadFinancialHealth]
  );


  const previewBankStatement = useCallback(
    async (file: File, previewLimit = 100, maxRows = 5000): Promise<BankStatementPreviewResponse> => {
      return await bankImportApi.preview(file, previewLimit, maxRows);
    },
    []
  );

  const commitBankStatement = useCallback(

    async (params: BankStatementCommitParams): Promise<BankStatementImportCommitResponse> => {
      const res = await bankImportApi.commit(params);
      await loadTransactions();
      await loadAccounts();
      await loadBudgets();
      await loadGoals();
      await loadLoans();
      await loadDebtStress();
      await loadAnalytics();
      await loadFinancialHealth();
      return res;
    },
    [loadTransactions, loadAccounts, loadBudgets, loadGoals, loadLoans, loadDebtStress, loadAnalytics, loadFinancialHealth]
  );

  const postRecurringBillPayment = useCallback(
    async (
      id: string,
      payload?: RecurringBillPostPaymentRequest
    ): Promise<RecurringBillPaymentResult> => {
      setIsLoadingRecurringBills(true);
      setRecurringBillsError(null);
      try {
        const res = await recurringBillsApi.postPayment(id, payload);
        await loadRecurringBills();
        await loadTransactions();
        await loadAccounts();
        await loadBudgets();
        await loadAnalytics();
        await loadFinancialHealth();
        await loadNotifications();
        return res;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Failed to post recurring bill payment.');
        setRecurringBillsError(msg);
        throw err;
      } finally {
        setIsLoadingRecurringBills(false);
      }
    },
    [loadRecurringBills, loadTransactions, loadAccounts, loadBudgets, loadAnalytics, loadFinancialHealth, loadNotifications]
  );


  // Load Current User from Backend
  const loadCurrentUser = useCallback(async (): Promise<boolean> => {
    try {
      const current = await authApi.getCurrentUser();
      setAuthUser(current);
      setIsAuthenticated(true);
      setAuthStatus('authenticated');
      setAuthError(null);
      return true;
    } catch {
      return false;
    }
  }, []);

  // Refresh Session from Backend
  const refreshSession = useCallback(async (): Promise<boolean> => {
    try {
      const res = await authApi.refresh();
      setAuthUser(res.user);
      setIsAuthenticated(true);
      setAuthStatus('authenticated');
      setAuthError(null);
      return true;
    } catch {
      tokenStorage.clearTokens();
      setAuthUser(null);
      setIsAuthenticated(false);
      setAuthStatus('unauthenticated');
      setAccounts([]);
      setTransactions([]);
      return false;
    }
  }, []);

  // Session Initialization on Mount
  useEffect(() => {
    let mounted = true;

    const restoreSession = async () => {
      if (tokenStorage.hasSession()) {
        setAuthStatus('loading');
        try {
          let userProfile: AuthUser;
          if (!tokenStorage.getAccessToken()) {
            const tokenRes = await authApi.refresh();
            userProfile = tokenRes.user;
          } else {
            try {
              userProfile = await authApi.getCurrentUser();
            } catch {
              const tokenRes = await authApi.refresh();
              userProfile = tokenRes.user;
            }
          }

          if (mounted) {
            setAuthUser(userProfile);
            setIsAuthenticated(true);
            setAuthStatus('authenticated');
            setAuthError(null);
          }
        } catch {
          if (mounted) {
            tokenStorage.clearTokens();
            setAuthUser(null);
            setIsAuthenticated(false);
            setAuthStatus('unauthenticated');
            setAccounts([]);
            setTransactions([]);
          }
        }
      } else {
        if (mounted) {
          setAuthUser(null);
          setIsAuthenticated(false);
          setAuthStatus('unauthenticated');
          setAccounts([]);
          setTransactions([]);
        }
      }
    };

    restoreSession();

    setOnUnauthorizedCallback(() => {
      if (mounted) {
        tokenStorage.clearTokens();
        setAuthUser(null);
        setIsAuthenticated(false);
        setAuthStatus('unauthenticated');
        setAccounts([]);
        setTransactions([]);
      }
    });

    return () => {
      mounted = false;
      setOnUnauthorizedCallback(null);
    };
  }, []);

  // Synchronize Clerk Auth Session
  useEffect(() => {
    let mounted = true;

    if (clerkAuth && clerkAuth.isLoaded) {
      if (clerkAuth.isSignedIn && clerkUser?.user) {
        const u = clerkUser.user;
        const email = u.primaryEmailAddress?.emailAddress || '';
        const name = u.fullName || `${u.firstName || ''} ${u.lastName || ''}`.trim() || 'FinSage User';

        const profileUser: AuthUser = {
          id: u.id,
          email,
          full_name: name,
          is_active: true,
          created_at: u.createdAt ? new Date(u.createdAt).toISOString() : new Date().toISOString(),
          updated_at: u.updatedAt ? new Date(u.updatedAt).toISOString() : null,
        };

        if (mounted) {
          setAuthUser(profileUser);
          setIsAuthenticated(true);
          setAuthStatus('authenticated');
          setAuthError(null);
        }

        // Attempt to fetch PostgreSQL backend user for canonical DB UUID
        authApi.getCurrentUser().then((backendUser) => {
          if (mounted && backendUser) {
            const isPlaceholderName =
              !backendUser.full_name ||
              backendUser.full_name === 'Clerk User' ||
              backendUser.full_name === 'FinSage User';
            const isPlaceholderEmail =
              !backendUser.email || backendUser.email.endsWith('@clerk.user');

            const resolvedName =
              isPlaceholderName && name && name !== 'FinSage User'
                ? name
                : backendUser.full_name;
            const resolvedEmail =
              isPlaceholderEmail && email ? email : backendUser.email;

            setAuthUser({
              ...backendUser,
              full_name: resolvedName,
              email: resolvedEmail,
            });

            if (isPlaceholderName && name && name !== 'FinSage User') {
              usersApi.updateProfile({ full_name: name } as any).catch(() => {});
            }
          }
        }).catch(() => {
          // Backend will auto-provision on first request
        });
      } else if (!clerkAuth.isSignedIn && !tokenStorage.hasSession()) {
        if (mounted) {
          setAuthUser(null);
          setIsAuthenticated(false);
          setAuthStatus('unauthenticated');
          setAccounts([]);
          setTransactions([]);
          setBudgets([]);
          setGoals([]);
          setLoans([]);
          setDebtStress(null);
          setAnalyticsOverview(null);
          setFinancialHealthOverview(null);
          setRecurringBills([]);
          setNotifications([]);
        }
      }
    }

    return () => {
      mounted = false;
    };
  }, [clerkAuth?.isLoaded, clerkAuth?.isSignedIn, clerkUser?.user]);

  const loadSaasState = useCallback(async () => {
    try {
      const orgs = await saasApi.listOrganizations();
      setOrganizations(orgs);
      if (orgs.length > 0) {
        const storedId = localStorage.getItem('finsage_active_org_id');
        const valid = orgs.find((o) => o.id === storedId) || orgs[0];
        localStorage.setItem('finsage_active_org_id', valid.id);
        setActiveOrganizationId(valid.id);
      }
      const [sub, usage] = await Promise.all([
        saasApi.getSubscription().catch(() => null),
        saasApi.getUsage().catch(() => null),
      ]);
      if (sub) setSubscription(sub);
      if (usage) setUsageSummary(usage);
    } catch {
      // Non-fatal if user is unauthenticated
    }
  }, []);

  const switchOrganization = useCallback(
    (orgId: string) => {
      localStorage.setItem('finsage_active_org_id', orgId);
      setActiveOrganizationId(orgId);
      loadSaasState();
      loadAccounts();
      loadTransactions();
      loadBudgets();
      loadGoals();
      loadLoans();
      loadDebtStress();
      loadAnalytics();
      loadFinancialHealth();
      loadRecurringBills();
      loadNotifications();
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [loadSaasState]
  );

  const createOrganization = useCallback(
    async (name: string) => {
      const created = await saasApi.createOrganization(name);
      await loadSaasState();
      switchOrganization(created.id);
      return created;
    },
    [loadSaasState, switchOrganization]
  );

  const startCheckout = useCallback(async (plan: 'pro' | 'business') => {
    const origin = window.location.origin;
    const res = await saasApi.createCheckout(plan, `${origin}/settings?billing=success`, `${origin}/settings?billing=cancel`);
    if (res.checkout_url) {
      window.location.href = res.checkout_url;
    }
  }, []);

  const openBillingPortal = useCallback(async () => {
    const res = await saasApi.createPortal(`${window.location.origin}/settings`);
    if (res.portal_url) {
      window.location.href = res.portal_url;
    }
  }, []);

  // Auto-fetch all data upon authentication
  useEffect(() => {
    if (isAuthenticated) {
      loadSaasState();
      loadAccounts();
      loadTransactions();
      loadBudgets();
      loadGoals();
      loadLoans();
      loadDebtStress();
      loadAnalytics();
      loadFinancialHealth();
      loadRecurringBills();
      loadNotifications();
    }
  }, [
    isAuthenticated,
    loadSaasState,
    loadAccounts,
    loadTransactions,
    loadBudgets,
    loadGoals,
    loadLoans,
    loadDebtStress,
    loadAnalytics,
    loadFinancialHealth,
    loadRecurringBills,
    loadNotifications,
  ]);



  // Real Login Method
  const login = async (email: string, password?: string, _rememberMe = true): Promise<boolean> => {
    setAuthStatus('loading');
    setAuthError(null);

    if (!email || !email.includes('@')) {
      const msg = 'Please enter a valid email address.';
      setAuthError(msg);
      setAuthStatus('error');
      return false;
    }

    if (!password) {
      const msg = 'Password is required to sign in.';
      setAuthError(msg);
      setAuthStatus('error');
      return false;
    }

    try {
      const res = await authApi.login({ email: email.trim(), password });
      setAuthUser(res.user);
      setIsAuthenticated(true);
      setAuthStatus('authenticated');
      setAuthError(null);
      return true;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Invalid email address or password.');
      setAuthError(msg);
      setAuthStatus('error');
      setIsAuthenticated(false);
      return false;
    }
  };

  // Real Registration Method
  const register = async (email: string, password: string, fullName: string): Promise<boolean> => {
    setAuthStatus('loading');
    setAuthError(null);

    if (!fullName || fullName.trim().length === 0) {
      const msg = 'Full name is required.';
      setAuthError(msg);
      setAuthStatus('error');
      return false;
    }

    if (!email || !email.includes('@')) {
      const msg = 'Please enter a valid email address.';
      setAuthError(msg);
      setAuthStatus('error');
      return false;
    }

    if (!password || password.length < 8) {
      const msg = 'Password must be at least 8 characters long.';
      setAuthError(msg);
      setAuthStatus('error');
      return false;
    }

    try {
      await authApi.register({
        email: email.trim(),
        password,
        full_name: fullName.trim(),
      });

      const loginRes = await authApi.login({
        email: email.trim(),
        password,
      });

      setAuthUser(loginRes.user);
      setIsAuthenticated(true);
      setAuthStatus('authenticated');
      setAuthError(null);
      return true;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Registration failed. An account with this email may already exist.');
      setAuthError(msg);
      setAuthStatus('error');
      setIsAuthenticated(false);
      return false;
    }
  };

  // Real Logout Method
  const logout = async (): Promise<void> => {
    try {
      if (clerk?.signOut) {
        await clerk.signOut();
      }
    } catch {
      // Local cleanup occurs regardless
    }

    try {
      await authApi.logout();
    } catch {
      // Local cleanup occurs regardless
    } finally {
      tokenStorage.clearTokens();
      setAuthUser(null);
      setIsAuthenticated(false);
      setAuthStatus('unauthenticated');
      setAuthError(null);
      setAccounts([]);
      setTransactions([]);
      setBudgets([]);
      setGoals([]);
      setLoans([]);
      setDebtStress(null);
      setAnalyticsOverview(null);
      setFinancialHealthOverview(null);
      setMonthlyReport(null);
      setChatMessages(INITIAL_CHAT);
    }
  };


  // Loans Helpers

  const simulatePrepayment = useCallback(
    (loanId: string, extraMonthly: number) => {
      const targetLoan = loans.find((l) => l.id === loanId) || loans[0];
      if (!targetLoan) return { interestSaved: 0, monthsSaved: 0, newTenureMonths: 0 };

      const P = Number(targetLoan.outstanding_principal || 0);
      const r = Number(targetLoan.interest_rate || 0) / 12 / 100;
      const baseEmi = Number(targetLoan.monthly_emi || 0);
      const newEmi = baseEmi + extraMonthly;
      const remainingTenureMonths = Number(targetLoan.tenure_months || 0);

      if (newEmi <= P * r || remainingTenureMonths <= 0 || r <= 0) {
        return { interestSaved: 0, monthsSaved: 0, newTenureMonths: remainingTenureMonths };
      }

      const nNew = Math.ceil(-Math.log(1 - (P * r) / newEmi) / Math.log(1 + r));
      const totalOriginalPayment = baseEmi * remainingTenureMonths;
      const totalNewPayment = newEmi * nNew;
      const interestSaved = Math.max(0, Math.round(totalOriginalPayment - totalNewPayment));
      const monthsSaved = Math.max(0, remainingTenureMonths - nNew);

      return {
        interestSaved,
        monthsSaved,
        newTenureMonths: Math.max(1, nNew),
      };
    },
    [loans]
  );


  const loadMarketHoldings = useCallback(async () => {
    if (!hasActiveSession()) {
      setMarketHoldings([]);
      setMarketSummary(null);
      return;
    }
    setIsLoadingMarket(true);
    try {
      const summary = await marketApi.listHoldings();
      setMarketSummary(summary);
      setMarketHoldings(
        summary.holdings.map((h) => ({
          id: h.id,
          symbol: h.symbol,
          name: h.name,
          assetClass: (h.asset_class as any) || 'Stocks',
          quantity: h.quantity,
          avgBuyPrice: h.avg_buy_price,
          currentPrice: h.current_price,
          investedValue: h.invested_value,
          currentValue: h.current_value,
          pnl: h.pnl,
          pnlPercent: h.pnl_percent,
          dayChangePercent: h.current_value > 0 ? Number(((h.day_change / h.current_value) * 100).toFixed(2)) : 0,
        }))
      );
    } catch {
      // Keep existing state on transient error
    } finally {
      setIsLoadingMarket(false);
    }
  }, []);

  const createMarketHolding = useCallback(
    async (payload: HoldingPayload) => {
      await marketApi.createHolding(payload);
      await loadMarketHoldings();
    },
    [loadMarketHoldings]
  );

  const deleteMarketHolding = useCallback(
    async (id: string) => {
      await marketApi.deleteHolding(id);
      await loadMarketHoldings();
    },
    [loadMarketHoldings]
  );

  const loadSecurityAlerts = useCallback(async () => {
    if (!hasActiveSession()) {
      setSecurityAlerts([]);
      return;
    }
    setIsLoadingSecurity(true);
    try {
      const res = await securityApi.listAlerts();
      setSecurityAlerts(
        res.alerts.map((a) => ({
          id: a.id,
          title: a.title,
          merchant: a.merchant,
          amount: a.amount,
          date: a.detected_at,
          riskScore: a.risk_score,
          reason: a.reason,
          status: a.status,
        }))
      );
    } catch {
      // Keep existing state on transient error
    } finally {
      setIsLoadingSecurity(false);
    }
  }, []);

  const scanSecurityAlerts = useCallback(async () => {
    if (!hasActiveSession()) {
      return { scanned_transactions: 0, new_alerts_created: 0 };
    }
    setIsLoadingSecurity(true);
    try {
      const res = await securityApi.scanTransactions();
      setSecurityAlerts(
        res.overview.alerts.map((a) => ({
          id: a.id,
          title: a.title,
          merchant: a.merchant,
          amount: a.amount,
          date: a.detected_at,
          riskScore: a.risk_score,
          reason: a.reason,
          status: a.status,
        }))
      );
      return {
        scanned_transactions: res.scanned_transactions,
        new_alerts_created: res.new_alerts_created,
      };
    } finally {
      setIsLoadingSecurity(false);
    }
  }, []);

  useEffect(() => {
    if (isAuthenticated) {
      loadMarketHoldings();
      loadSecurityAlerts();
    }
  }, [isAuthenticated, loadMarketHoldings, loadSecurityAlerts]);

  const markAlertSafe = async (id: string) => {
    if (hasActiveSession()) {
      await securityApi.resolveAlert(id, 'safe');
    }
    setSecurityAlerts((prev) =>
      prev.map((a) => (a.id === id ? { ...a, status: 'safe' } : a))
    );
  };

  const reportAlert = async (id: string, reason?: string) => {
    if (hasActiveSession()) {
      await securityApi.resolveAlert(id, 'reported', reason);
    }
    setSecurityAlerts((prev) =>
      prev.map((a) => (a.id === id ? { ...a, status: 'reported' } : a))
    );
  };

  const dismissInsight = (id: string) => {
    setInsights((prev) => prev.filter((i) => i.id !== id));
  };

  // Real Grounded AI Copilot Operations (Phase 4)
  const loadChatHistory = useCallback(async (): Promise<ChatMessage[]> => {
    if (!hasActiveSession()) return [];
    try {
      const res = await copilotApi.getHistory(50);
      if (res.messages && res.messages.length > 0) {
        const formatted: ChatMessage[] = res.messages.map((m) => ({
          id: m.id,
          sender: m.role,
          text: m.content,
          timestamp: new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          suggestions: m.suggested_queries,
          intent: m.intent,
          metrics_snapshot: m.metrics_snapshot,
        }));
        setChatMessages(formatted);
        return formatted;
      }
      return [];
    } catch (err) {
      console.warn("Could not load backend chat history:", err);
      return [];
    }
  }, []);

  const sendChatMessage = useCallback(
    async (text: string): Promise<ChatMessage | null> => {
      const trimmed = text.trim();
      if (!trimmed) return null;

      const userMsg: ChatMessage = {
        id: `user-${Date.now()}`,
        sender: 'user',
        text: trimmed,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };

      setChatMessages((prev) => [...prev, userMsg]);
      setIsLoadingChat(true);
      setChatError(null);

      // 1. Try backend copilot if active session exists
      if (hasActiveSession()) {
        try {
          const res = await copilotApi.chat({ message: trimmed });
          const botMsg: ChatMessage = {
            id: res.id,
            sender: 'assistant',
            text: res.content,
            timestamp: new Date(res.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
            suggestions: res.suggested_queries,
            intent: res.intent,
            metrics_snapshot: res.metrics_snapshot,
          };

          setChatMessages((prev) => [...prev, botMsg]);
          return botMsg;
        } catch (err) {
          console.warn('Backend copilot query failed, falling back to grounded client engine:', err);
        }
      }

      // 2. Fallback to Grounded Deterministic Client Engine
      try {
        const synthesized = synthesizeClientCopilotResponse(trimmed, {
          netWorth,
          monthlyIncome,
          monthlyExpenses,
          savingsRate,
          accounts,
          transactions,
          budgets,
          goals,
          loans,
          recurringBills,
          securityAlerts,
          financialHealthScore: financialHealth?.score,
        });

        const botMsg: ChatMessage = {
          id: `bot-${Date.now()}`,
          sender: 'assistant',
          text: synthesized.content,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          suggestions: synthesized.suggestions,
          intent: synthesized.intent,
          metrics_snapshot: synthesized.metrics_snapshot,
        };

        setChatMessages((prev) => [...prev, botMsg]);
        return botMsg;
      } catch (synthErr) {
        const msg = getApiErrorMessage(synthErr, 'Could not retrieve AI response. Please check your connection.');
        setChatError(msg);
        const errorMsg: ChatMessage = {
          id: `err-${Date.now()}`,
          sender: 'assistant',
          text: `⚠️ **Service Notice**: ${msg}`,
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        };
        setChatMessages((prev) => [...prev, errorMsg]);
        return null;
      } finally {
        setIsLoadingChat(false);
      }
    },
    [
      netWorth,
      monthlyIncome,
      monthlyExpenses,
      savingsRate,
      accounts,
      transactions,
      budgets,
      goals,
      loans,
      recurringBills,
      securityAlerts,
      financialHealth,
    ]
  );

  const clearChat = useCallback(async (): Promise<void> => {
    try {
      if (hasActiveSession()) {
        await copilotApi.clearHistory();
      }
    } catch (err) {
      console.warn("Failed to clear backend chat history:", err);
    } finally {
      setChatMessages([]);
      setChatError(null);
    }
  }, []);

  // Real Dynamic Monthly Financial Report Operations (Phase 4)
  const loadMonthlyReport = useCallback(
    async (month?: string): Promise<MonthlyFinancialReportResponse | null> => {
      setIsLoadingMonthlyReport(true);
      setMonthlyReportError(null);
      try {
        const data = await reportsApi.getMonthlyReport(month);
        setMonthlyReport(data);
        return data;
      } catch (err) {
        const msg = getApiErrorMessage(err, 'Unable to generate monthly financial report.');
        setMonthlyReportError(msg);
        return null;
      } finally {
        setIsLoadingMonthlyReport(false);
      }
    },
    []
  );

  // Real Persistent User Profile & Data Management Operations (Phase 5)
  const loadProfile = useCallback(async (): Promise<ApiUserProfile | null> => {
    setIsLoadingProfile(true);
    setProfileError(null);
    try {
      if (!hasActiveSession()) return null;
      const data = await usersApi.getProfile();
      setApiProfile(data);
      if (data) {
        setCustomProfile((prev) => ({
          ...prev,
          phone: data.phone || prev.phone,
          panNumber: data.pan_number || prev.panNumber,
          currency: data.currency || prev.currency,
          monthlyIncome: data.monthly_income ? Number(data.monthly_income) : prev.monthlyIncome,
          riskAppetite: (data.risk_appetite as any) || prev.riskAppetite,
        }));
      }
      return data;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to load user profile.');
      setProfileError(msg);
      return null;
    } finally {
      setIsLoadingProfile(false);
    }
  }, []);

  useEffect(() => {
    if (isAuthenticated) {
      loadProfile();
    }
  }, [isAuthenticated, loadProfile]);

  const updateProfile = useCallback(async (updated: Partial<UserProfile>): Promise<boolean> => {
    setIsLoadingProfile(true);
    setProfileError(null);
    try {
      setCustomProfile((prev) => ({ ...prev, ...updated }));
      if (hasActiveSession()) {
        const payload: UserProfileUpdate = {
          phone: updated.phone !== undefined ? updated.phone : undefined,
          pan_number: updated.panNumber !== undefined ? updated.panNumber : undefined,
          currency: updated.currency !== undefined ? updated.currency : undefined,
          monthly_income: updated.monthlyIncome !== undefined ? Number(updated.monthlyIncome) : undefined,
          risk_appetite: updated.riskAppetite !== undefined ? updated.riskAppetite : undefined,
        };
        const updatedApi = await usersApi.updateProfile(payload);
        setApiProfile(updatedApi);
      }
      return true;
    } catch (err) {
      const msg = getApiErrorMessage(err, 'Failed to update user profile.');
      setProfileError(msg);
      return false;
    } finally {
      setIsLoadingProfile(false);
    }
  }, []);

  const exportDataJson = useCallback(async (): Promise<UserDataExportResponse> => {
    return await dataManagementApi.exportDataJson();
  }, []);

  const exportDataCsvZip = useCallback(async (): Promise<Blob> => {
    return await dataManagementApi.exportDataCsvZip();
  }, []);

  const loadAuditLogs = useCallback(async (limit = 50, offset = 0): Promise<AuditLogListResponse> => {
    return await dataManagementApi.getAuditLogs(limit, offset);
  }, []);

  const deleteUserAccount = useCallback(async (payload: UserDeleteRequest): Promise<AccountDeletionResponse> => {
    const res = await dataManagementApi.deleteAccount(payload);
    resetAllData();
    tokenStorage.clearTokens();
    setIsAuthenticated(false);
    setAuthUser(null);
    setAuthStatus('unauthenticated');
    return res;
  }, []);

  const resetAllData = () => {
    setBudgets([]);
    setGoals([]);
    setLoans([]);
    setDebtStress(null);
    setAnalyticsOverview(null);
    setFinancialHealthOverview(null);
    setRecurringBills([]);
    setNotifications([]);
    setSecurityAlerts([]);
    setChatMessages([]);
    setCustomProfile({});
    localStorage.removeItem('finsage_budgets');
    localStorage.removeItem('finsage_goals');
    localStorage.removeItem('finsage_loans');
    localStorage.removeItem('finsage_alerts');
    localStorage.removeItem('finsage_custom_profile');
  };

  return (
    <FinanceContext.Provider
      value={{
        authUser,
        isAuthenticated,
        authStatus,
        authError,
        login,
        register,
        logout,
        refreshSession,
        loadCurrentUser,
        clearAuthError,
        user,
        accounts,
        isLoadingAccounts,
        accountsError,
        loadAccounts,
        createAccount,
        updateAccount,
        deleteAccount,
        transactions,
        transactionsTotal,
        transactionsPage,
        transactionsPageSize,
        transactionsTotalPages,
        isLoadingTransactions,
        transactionsError,
        activeTransactionFilters,
        loadTransactions,
        createTransaction,
        updateTransaction,
        deleteTransaction,
        addTransaction,
        editTransaction,
        importTransactions,
        previewBankStatement,
        commitBankStatement,
        netWorth,
        monthlyIncome,
        monthlyExpenses,
        savingsRate,
        selectedPeriod,
        setSelectedPeriod,
        budgets,
        isLoadingBudgets,
        budgetsError,
        loadBudgets,
        createBudget,
        updateBudget,
        deleteBudget,
        addBudget,
        editBudget,
        goals,
        isLoadingGoals,
        goalsError,
        loadGoals,
        createGoal,
        updateGoal,
        deleteGoal,
        addFundsToGoal,
        addGoal,
        editGoal,
        loans,
        isLoadingLoans,
        loansError,
        debtStress,
        isLoadingDebtStress,
        debtStressError,
        totalDebt,
        totalMonthlyEmi,
        emiToIncomeRatio,
        loadLoans,
        createLoan,
        updateLoan,
        deleteLoan,
        addLoan,
        editLoan,
        loadDebtStress,
        simulatePrepayment,

        recurringBills,
        recurringBillsTotal,
        recurringBillsActiveCount,
        monthlyCommittedTotal,
        isLoadingRecurringBills,
        recurringBillsError,
        loadRecurringBills,
        createRecurringBill,
        updateRecurringBill,
        deleteRecurringBill,
        pauseRecurringBill,
        resumeRecurringBill,
        postRecurringBillPayment,
        isAddRecurringBillOpen,
        setIsAddRecurringBillOpen,
        editingRecurringBill,
        setEditingRecurringBill,

        notifications,
        notificationsTotal,
        unreadNotificationsCount,
        isLoadingNotifications,
        notificationsError,
        loadNotifications,
        markNotificationRead,
        markAllNotificationsRead,
        deleteNotification,

        analyticsOverview,
        isLoadingAnalytics,
        analyticsError,
        loadAnalytics,

        financialHealthOverview,
        isLoadingFinancialHealth,
        financialHealthError,
        loadFinancialHealth,

        getAmortizationSchedule,
        calculateEmi,

        securityAlerts,
        securityScore,
        isLoadingSecurity,
        loadSecurityAlerts,
        scanSecurityAlerts,
        markAlertSafe,
        reportAlert,
        financialHealth,
        marketHoldings,
        marketIndices,
        marketSummary,
        isLoadingMarket,
        loadMarketHoldings,
        createMarketHolding,
        deleteMarketHolding,
        totalPortfolioValue,
        totalPortfolioInvested,
        totalPortfolioPnl,
        totalPortfolioPnlPercent,
        insights,
        dismissInsight,
        chatMessages,
        isChatOpen,
        setIsChatOpen,
        isLoadingChat,
        chatError,
        loadChatHistory,
        sendChatMessage,
        clearChat,
        monthlyReport,
        isLoadingMonthlyReport,
        monthlyReportError,
        loadMonthlyReport,

        // Phase C SaaS additions
        organizations,
        activeOrganization,
        subscription,
        usageSummary,
        loadSaasState,
        switchOrganization,
        createOrganization,
        startCheckout,
        openBillingPortal,

        // Phase 5 additions
        apiProfile,
        isLoadingProfile,
        profileError,
        loadProfile,
        updateProfile,
        exportDataJson,
        exportDataCsvZip,
        loadAuditLogs,
        deleteUserAccount,

        isOnboardingOpen,
        setIsOnboardingOpen,
        isAddTransactionOpen,
        setIsAddTransactionOpen,
        isAddGoalOpen,
        setIsAddGoalOpen,
        isImportModalOpen,
        setIsImportModalOpen,
        isSearchOpen,
        setIsSearchOpen,
        resetAllData,
      }}
    >
      {children}
    </FinanceContext.Provider>
  );
};

export const useFinance = () => {
  const context = useContext(FinanceContext);
  if (!context) {
    return {
      isAuthenticated: false,
      authStatus: 'unauthenticated',
      authUser: null,
      authError: null,
      user: GUEST_USER,
      apiProfile: null,
      isLoadingProfile: false,
      profileError: null,
      loadProfile: async () => null,
      updateProfile: async () => false,
      exportDataJson: async () => ({} as any),
      exportDataCsvZip: async () => new Blob(),
      loadAuditLogs: async () => ({ logs: [], total: 0 }),
      deleteUserAccount: async () => ({} as any),
      accounts: [],
      transactions: [],
      budgets: [],
      goals: [],
      loans: [],
      recurringBills: [],
      recurringBillsTotal: 0,
      recurringBillsActiveCount: 0,
      monthlyCommittedTotal: 0,
      isLoadingRecurringBills: false,
      recurringBillsError: null,
      debtStress: null,
      analyticsOverview: null,
      organizations: [],
      activeOrganization: null,
      subscription: null,
      usageSummary: null,
      loadSaasState: async () => {},
      switchOrganization: () => {},
      createOrganization: async () => ({} as any),
      startCheckout: async () => {},
      openBillingPortal: async () => {},
      isLoadingAnalytics: false,
      analyticsError: null,
      financialHealthOverview: null,
      isLoadingFinancialHealth: false,
      financialHealthError: null,
      securityAlerts: [],
      notifications: [],
      notificationsTotal: 0,
      unreadNotificationsCount: 0,
      isLoadingNotifications: false,
      notificationsError: null,
      chatMessages: [],
      isLoadingChat: false,
      chatError: null,
      monthlyReport: null,
      isLoadingMonthlyReport: false,
      monthlyReportError: null,
    } as unknown as FinanceContextType;
  }
  return context;
};
