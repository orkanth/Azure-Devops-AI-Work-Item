import { Routes } from '@angular/router';

import { AppShellComponent } from './layout/components/app-shell/app-shell.component';
import { LoginComponent } from './features/login/login.component';
import { authGuard, providerGuard } from './core/auth/auth.guard';

export const appRoutes: Routes = [
  // Public login page
  {
    path: 'login',
    component: LoginComponent,
  },

  // Protected application shell
  {
    path: '',
    component: AppShellComponent,
    canActivate: [authGuard],
    children: [
      {
        path: '',
        pathMatch: 'full',
        title: 'WorkBridge AI | Command Center',
        data: { pageTitle: 'AI command center' },
        loadComponent: () =>
          import('./features/overview/pages/overview-page.component').then(
            ({ OverviewPageComponent }) => OverviewPageComponent,
          ),
      },
      {
        path: 'work-items',
        canActivate: [providerGuard],
        data: {
          provider: 'azure-devops',
          pageTitle: 'Work Items',
        },
        loadComponent: () =>
          import('./features/work-items/pages/work-items-page.component').then(
            (m) => m.WorkItemsPageComponent,
          ),
      },
      {
        path: 'documents',
        title: 'WorkBridge AI | Documents & RAG',
        data: { pageTitle: 'Documents & knowledge' },
        loadComponent: () =>
          import('./features/documents/pages/documents-page.component').then(
            ({ DocumentsPageComponent }) => DocumentsPageComponent,
          ),
      },
      {
        path: 'integrations',
        title: 'WorkBridge AI | Integrations',
        data: { pageTitle: 'Integrations' },
        loadComponent: () =>
          import(
            './features/integrations/pages/integrations-page.component'
          ).then(({ IntegrationsPageComponent }) => IntegrationsPageComponent),
      },
    ],
  },

  // Protected AI generator
  {
    path: 'generator',
    canActivate: [authGuard],
    title: 'WorkBridge AI | AI Board Generator',
    data: { pageTitle: 'AI Board Generator' },
    loadComponent: () =>
      import('./features/generator/pages/generator-page.component').then(
        ({ GeneratorPageComponent }) => GeneratorPageComponent,
      ),
  },

  {
    path: '**',
    redirectTo: '',
  },
];
