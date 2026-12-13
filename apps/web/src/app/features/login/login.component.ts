
import { Component, inject } from '@angular/core';
import {
  FormBuilder,
  ReactiveFormsModule,
  Validators,
} from '@angular/forms';
import { HttpClient } from '@angular/common/http';
import { Router } from '@angular/router';
import { environment } from '../../../environments/environment';

interface LoginUser {
  id: number;
  email: string;
  name: string;
  role: string;
  providers: string[];
}

interface LoginResponse {
  access_token?: string;
  accessToken?: string;
  user?: LoginUser;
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

  private readonly apiUrl = `${environment.apiBaseUrl}/auth/login`;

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

          if (!token || !response.user) {
            this.errorMessage = 'Invalid login response from server.';
            this.loading = false;
            return;
          }

          sessionStorage.setItem('access_token', token);
          sessionStorage.setItem(
            'current_user',
            JSON.stringify(response.user),
          );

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
