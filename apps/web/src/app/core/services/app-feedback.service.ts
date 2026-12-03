import { Injectable, signal } from '@angular/core';

export type FeedbackKind = 'success' | 'info' | 'error';

@Injectable({ providedIn: 'root' })
export class AppFeedbackService {
  readonly message = signal('');
  readonly kind = signal<FeedbackKind>('info');

  private dismissTimer?: ReturnType<typeof setTimeout>;

  show(message: string, kind: FeedbackKind = 'info'): void {
    this.clearTimer();

    this.kind.set(kind);
    this.message.set(message);

    this.dismissTimer = setTimeout(() => {
      this.clear();
    }, 4000);
  }

  clear(): void {
    this.clearTimer();
    this.message.set('');
  }

  private clearTimer(): void {
    if (this.dismissTimer) {
      clearTimeout(this.dismissTimer);
      this.dismissTimer = undefined;
    }
  }
}