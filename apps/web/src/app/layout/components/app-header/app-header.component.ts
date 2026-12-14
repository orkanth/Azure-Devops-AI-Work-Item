import { CommonModule } from '@angular/common';
import { Component, inject, Input, OnInit, signal } from '@angular/core';
import { Router } from '@angular/router';
import { ApiService } from '../../../core/services/api.service';

interface CurrentUser {
  id?: number;
  name?: string;
  email?: string;
  role?: string;
}

@Component({
  selector: 'app-header',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './app-header.component.html',
  styleUrl: './app-header.component.css',
})
export class AppHeaderComponent implements OnInit {
  @Input() title = 'AI command center';

  private readonly apiService = inject(ApiService);
  private readonly router = inject(Router);

  readonly apiStatus = signal<'checking' | 'online' | 'offline'>('checking');
  readonly apiError = signal('');

  get currentUser(): CurrentUser | null {
    return this.getCurrentUser();
  }

  get userName(): string {
    return this.currentUser?.name || 'User';
  }

  get userEmail(): string {
    return this.currentUser?.email || '';
  }

  get userInitials(): string {
    return this.getInitials(this.userName);
  }
  ngOnInit(): void {
    this.checkApiConnection();
  }

  checkApiConnection(): void {
    this.apiStatus.set('checking');
    this.apiError.set('');

    this.apiService.getHealth().subscribe({
      next: () => {
        this.apiStatus.set('online');
      },
      error: (error: unknown) => {
        this.apiStatus.set('offline');
        this.apiError.set(
          'Cannot connect to the NestJS API. Check that the API is running and CORS allows the frontend origin.',
        );
        console.error('API health check failed:', error);
      },
    });
  }

  private getCurrentUser(): CurrentUser | null {
    try {
      const user = sessionStorage.getItem('current_user');
      return user ? (JSON.parse(user) as CurrentUser) : null;
    } catch {
      return null;
    }
  }

  private getInitials(name: string): string {
    return (
      name
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((part) => part.charAt(0).toUpperCase())
        .join('') || 'AD'
    );
  }

  logout(): void {
    sessionStorage.removeItem('access_token');
    sessionStorage.removeItem('current_user');

    this.router.navigate(['/login']);
  }
}
