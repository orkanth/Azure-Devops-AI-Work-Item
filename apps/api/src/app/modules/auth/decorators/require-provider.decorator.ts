
import { SetMetadata } from '@nestjs/common';

export const REQUIRED_PROVIDER_KEY = 'requiredProvider';

export type Provider = 'azure-devops' | 'jira';

export const RequireProvider = (provider: Provider) =>
  SetMetadata(REQUIRED_PROVIDER_KEY, provider);
