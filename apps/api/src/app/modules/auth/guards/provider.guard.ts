
import {
  CanActivate,
  ExecutionContext,
  ForbiddenException,
  Injectable,
} from '@nestjs/common';
import { Reflector } from '@nestjs/core';
import {
  REQUIRED_PROVIDER_KEY,
  Provider,
} from '../decorators/require-provider.decorator';

interface AuthenticatedUser {
  id: number;
  role: string;
  providers: string[];
}

@Injectable()
export class ProviderGuard implements CanActivate {
  constructor(private readonly reflector: Reflector) {}

  canActivate(context: ExecutionContext): boolean {
    const requiredProvider =
      this.reflector.getAllAndOverride<Provider>(
        REQUIRED_PROVIDER_KEY,
        [context.getHandler(), context.getClass()],
      );

    if (!requiredProvider) {
      return true;
    }

    const request = context.switchToHttp().getRequest();
    const user = request.user as AuthenticatedUser | undefined;

    if (!user) {
      throw new ForbiddenException('Authenticated user not found.');
    }

    if (user.role?.toLowerCase() === 'admin') {
      return true;
    }

    if (!user.providers?.includes(requiredProvider)) {
      throw new ForbiddenException(
        `You do not have permission to access ${requiredProvider}.`,
      );
    }

    return true;
  }
}
