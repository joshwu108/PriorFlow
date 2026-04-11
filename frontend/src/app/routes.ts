import { createBrowserRouter } from 'react-router';

export const router = createBrowserRouter([
  {
    path: '/signin',
    lazy: async () => ({ Component: (await import('./pages/SignIn')).SignIn }),
  },
  {
    path: '/',
    lazy: async () => ({ Component: (await import('./pages/Layout')).Layout }),
    children: [
      { index: true, lazy: async () => ({ Component: (await import('./pages/Home')).Home }) },
      { path: 'patients', lazy: async () => ({ Component: (await import('./pages/Patients')).Patients }) },
      { path: 'eligibility', lazy: async () => ({ Component: (await import('./pages/Eligibility')).Eligibility }) },
      { path: 'pa-requests', lazy: async () => ({ Component: (await import('./pages/PARequests')).PARequests }) },
      { path: 'human-review', lazy: async () => ({ Component: (await import('./pages/HumanReview')).HumanReview }) },
      { path: 'agent-activity', lazy: async () => ({ Component: (await import('./pages/AgentActivity')).AgentActivity }) },
      { path: 'mock-portal', lazy: async () => ({ Component: (await import('./pages/MockPortal')).MockPortal }) },
      { path: 'settings', lazy: async () => ({ Component: (await import('./pages/Settings')).Settings }) },
      { path: '*', lazy: async () => ({ Component: (await import('./pages/NotFound')).NotFound }) },
    ],
  },
]);
