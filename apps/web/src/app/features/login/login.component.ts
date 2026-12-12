
import { Component, inject } from '@angular/core';
import {
  FormBuilder,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { environment } from '../../../environments/environment';

interface LoginResponse {
  access_token?: string;
  accessToken?: string;
  user?: {
    id: number;
    email: string;
    name?: string;
    role?: string;
  };
  message?: string;
}

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [ReactiveFormsModule],
  templateUrl: './login.component.html',
  styleUrl: './login.component.css',
})
export class LoginComponent {
  private readonly fb = inject(FormBuilder);
  private readonly http = inject(HttpClient);
  private readonly router = inject(Router);

  loading = false;
  showPassword = false;
  errorMessage = '';

  // Change this URL if your NestJS API uses another port.
  private readonly apiUrl =
  `${environment.apiBaseUrl}/auth/login`;

  loginForm = this.fb.nonNullable.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required]],
  });

  onSubmit(): void {
    this.errorMessage = '';

    if (this.loginForm.invalid) {
      this.loginForm.markAllAsTouched();
      return;
    }

    this.loading = true;

    this.http
      .post<LoginResponse>(this.apiUrl, this.loginForm.getRawValue())
      .subscribe({
        next: (response) => {
          const token = response.access_token ?? response.accessToken;

          if (!token) {
            this.errorMessage =
              'Login response did not contain an access token.';
            this.loading = false;
            return;
          }

          // MVP token storage. Prefer secure HttpOnly cookies for production.
          sessionStorage.setItem('access_token', token);

          if (response.user) {
            sessionStorage.setItem(
              'current_user',
              JSON.stringify(response.user)
            );
          }

         this.router.navigate(['/']);
        },
        error: (error) => {
          this.errorMessage =
            error.error?.message ||
            'Invalid email or password. Please try again.';

          this.loading = false;
        },
      });
  }
}
