
import { inject } from '@angular/core';
import {
  CanActivateFn,
  Router,
  ActivatedRouteSnapshot,
} from '@angular/router';

interface CurrentUser {
  id: number;
  name: string;
  email: string;
  role: string;
  providers: string[];
}

function getCurrentUser(): CurrentUser | null {
  try {
    const user = sessionStorage.getItem('current_user');
    return user ? JSON.parse(user) as CurrentUser : null;
  } catch {
    return null;
  }
}

export const authGuard: CanActivateFn = () => {
  const router = inject(Router);
  const token = sessionStorage.getItem('access_token');
  const user = getCurrentUser();

  if (token && user) {
    return true;
  }

  return router.createUrlTree(['/login']);
};

export const providerGuard: CanActivateFn = (
  route: ActivatedRouteSnapshot,
) => {
  const router = inject(Router);
  const token = sessionStorage.getItem('access_token');
  const user = getCurrentUser();

  if (!token || !user) {
    return router.createUrlTree(['/login']);
  }

  const requiredProvider = route.data['provider'] as string;

  if (
    user.role === 'admin' ||
    user.providers?.includes(requiredProvider)
  ) {
    return true;
  }

  return router.createUrlTree(['/']);
};
