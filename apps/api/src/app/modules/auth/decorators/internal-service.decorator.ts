import { SetMetadata } from '@nestjs/common';

export const INTERNAL_SERVICE_KEY = 'internalService';

export const InternalService = () =>
  SetMetadata(INTERNAL_SERVICE_KEY, true);