
import {
  ExecutionContext,
  Injectable,
  UnauthorizedException,
} from '@nestjs/common';
import { AuthGuard } from '@nestjs/passport';
import { Reflector } from '@nestjs/core';
import { timingSafeEqual } from 'crypto';

import { IS_PUBLIC_KEY } from '../decorators/public.decorator';
import { INTERNAL_SERVICE_KEY } from '../decorators/internal-service.decorator';

@Injectable()
export class JwtAuthGuard extends AuthGuard('jwt') {
  constructor(private readonly reflector: Reflector) {
    super();
  }

  canActivate(context: ExecutionContext) {
    const isPublic = this.reflector.getAllAndOverride<boolean>(
      IS_PUBLIC_KEY,
      [context.getHandler(), context.getClass()],
    );

    if (isPublic) {
      return true;
    }

    const isInternalService =
      this.reflector.getAllAndOverride<boolean>(
        INTERNAL_SERVICE_KEY,
        [context.getHandler(), context.getClass()],
      );

    if (isInternalService) {
      const request = context.switchToHttp().getRequest();
      const suppliedKey = request.headers['x-internal-api-key'];
      const expectedKey = process.env.NESTJS_API_KEY;

      if (
        typeof suppliedKey !== 'string' ||
        !expectedKey ||
        !this.safeCompare(suppliedKey, expectedKey)
      ) {
        throw new UnauthorizedException('Invalid internal service credentials.');
      }

      return true;
    }

    return super.canActivate(context);
  }

  private safeCompare(supplied: string, expected: string): boolean {
    const suppliedBuffer = Buffer.from(supplied);
    const expectedBuffer = Buffer.from(expected);

    return (
      suppliedBuffer.length === expectedBuffer.length &&
      timingSafeEqual(suppliedBuffer, expectedBuffer)
    );
  }
}
